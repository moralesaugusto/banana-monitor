"""Facts about a host that code can read exactly: operating system, kernel, pending updates, health (load,
memory, disks, failed services, pending reboot), whether root may log in over SSH with a password, and on
Windows whether the version is still supported and its main protections are on. Banana records them itself
when a run starts and tells the agents, because a small model sometimes invents a version or forgets to look,
and one login per host leaves the agents' limited steps for the rest."""

import asyncio
import datetime
import ipaddress
import json
import re
import time
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select

from app.db.session import Databases
from app.domain.models import AiRunStep, Device, HostFinding, Integration, Service, utcnow
from app.integrations.generic_ssh.exec import SshExecError, run_command
from app.integrations.windows_winrm.plugin import run_powershell
from app.llm import credential_pool
from app.llm.agent import Recorder
from app.llm.inspect_tools import _access, _load, _pool_hosts, own_addresses, proxmox_get
from app.llm.tool_base import AgentToolError

SOURCE = "banana"
"""`HostFinding.source` of these records, where an agent's name otherwise stands."""
EXACT_KINDS = ("os", "patch", "performance")
"""An agent's record of these kinds is ignored where Banana has one. For performance that is only a host whose
health could not be checked, which agents otherwise report as "Health OK"."""
ROOT_LOGIN = "Root can log in over SSH with a password"
_CONCURRENCY = 8
_COMMAND_TIMEOUT_SECONDS = 45.0

# Fixed text, read-only, one login per host. `sshd -T` prints the effective settings and needs root; without
# it the section stays empty and nothing is claimed.
_LINUX_SCRIPT = """export LC_ALL=C
echo '#os'; cat /etc/os-release
echo '#debian'; cat /etc/debian_version 2>/dev/null
echo '#kernel'; uname -r
echo '#cpu'; nproc; grep -m1 'model name' /proc/cpuinfo
echo '#memory'; grep MemTotal /proc/meminfo
if command -v apt >/dev/null; then echo '#apt'; apt list --upgradable 2>/dev/null && echo '#apt-ok'
elif command -v dnf >/dev/null; then echo '#dnf'; dnf -q check-update 2>/dev/null; echo "#dnf-exit $?"; fi
echo '#sshd'; /usr/sbin/sshd -T 2>/dev/null
echo '#load'; cat /proc/loadavg
echo '#memavail'; grep MemAvailable /proc/meminfo
echo '#disk'; df -P -x tmpfs -x devtmpfs -x overlay -x squashfs 2>/dev/null
echo '#failed'; systemctl list-units --failed --plain --no-legend 2>/dev/null
echo '#reboot'; ls /var/run/reboot-required 2>/dev/null
"""
# Read-only as well. WinRM takes a command line of at most 8 KB, which is about 3,000 characters of script.
_WINDOWS_SCRIPT = r"""$ErrorActionPreference='SilentlyContinue'
$v=Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
$o=Get-CimInstance Win32_OperatingSystem
'#os'; "name=$($o.Caption)"; "version=$($v.DisplayVersion)"; "build=$($v.CurrentBuild).$($v.UBR)"
"edition=$($v.EditionID)"
$h=Get-HotFix | Where-Object InstalledOn | Sort-Object InstalledOn | Select-Object -Last 1
if($h){"patched=$($h.InstalledOn.ToString('yyyy-MM-dd'))"}
'#updates'
$s=(New-Object -ComObject Microsoft.Update.Session).CreateUpdateSearcher()
$r=$s.Search('IsInstalled=0 and IsHidden=0')
foreach($u in $r.Updates){"$(($u.Categories|ForEach-Object Name) -join ',')|$($u.Title)"}
if($r.ResultCode -eq 2){'#updates-ok'}
'#defender'; $d=Get-MpComputerStatus; "$($d.AMRunningMode) $($d.RealTimeProtectionEnabled)"
$t='HKLM:\SYSTEM\CurrentControlSet\Control\Terminal Server'
'#rdp'; $l=Get-ItemProperty "$t\WinStations\RDP-Tcp"
"$((Get-ItemProperty $t).fDenyTSConnections) $($l.UserAuthentication)"
'#memory'; "$($o.TotalVisibleMemorySize) $($o.FreePhysicalMemory)"
'#disk'
Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3'|
ForEach-Object{"$($_.DeviceID) $($_.Size) $($_.FreeSpace)"}
'#reboot'
$w='HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate'
if(Test-Path "$w\Auto Update\RebootRequired"){'yes'}
"""
_WINDOWS_TIMEOUT_SECONDS = 120.0
"""Windows Update takes its time to answer what is missing."""
# Last day of security updates for Home and Pro, by build: learn.microsoft.com/lifecycle. Other editions have
# other dates, so nothing is claimed about them.
_WINDOWS_SUPPORT_ENDS = {
    19044: datetime.date(2023, 6, 13),
    19045: datetime.date(2025, 10, 14),
    22000: datetime.date(2023, 10, 10),
    22621: datetime.date(2024, 10, 8),
    22631: datetime.date(2025, 11, 11),
    26100: datetime.date(2026, 10, 13),
    26200: datetime.date(2027, 10, 12),
}
DISK_FULL_PERCENT = 90
LOW_MEMORY_PERCENT = 10
HIGH_LOAD_PER_CPU = 2.0


def repeats_root_login(kind: str, title: str) -> bool:
    """Agents record this one again in their own words, which would list the same problem several times."""
    words = title.lower()
    return kind == "vulnerability" and "root" in words and ("password" in words or "login" in words)


def only_about_banana(ip: str, text: str) -> str | None:
    """Banana's own address, if `text` names it and no other address than the host's. Its regular logins look
    like an intrusion to a model, also when it was told whose they are."""
    named = set(re.findall(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", text)) - {ip}
    own = own_addresses([ip])
    return own[0] if named and named <= set(own) else None


@dataclass
class Fact:
    kind: str
    severity: str
    title: str
    detail: str


def _sections(output: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    current: list[str] = []
    for line in output.splitlines():
        if re.match(r"#[a-z-]+( \d+)?$", line):
            current = sections.setdefault(line[1:], [])
        elif line.strip():
            current.append(line.strip())
    return sections


def _updates(sections: dict[str, list[str]]) -> Fact | None:
    if "apt-ok" in sections:
        packages = [line for line in sections["apt"] if "/" in line]
        security = sum("-security" in line.split()[0] for line in packages)
        names = [line.split("/")[0] for line in packages]
        detail = f"Security updates: {security}. "
        severity = "medium" if security else "low"
    elif "dnf-exit 0" in sections or "dnf-exit 100" in sections:
        lines = [line.split() for line in sections["dnf"]]
        end = next((i for i, words in enumerate(lines) if words[0] == "Obsoleting"), len(lines))
        names = [words[0] for words in lines[:end] if len(words) == 3]
        detail, severity = "", "medium"
    else:
        return None
    if not names:
        return Fact("patch", "info", "No pending updates", "As of the host's last package list refresh.")
    more = ", ..." if len(names) > 8 else ""
    title = f"{len(names)} pending update{'' if len(names) == 1 else 's'}"
    return Fact("patch", severity, title, f"{detail}Packages: {', '.join(names[:8])}{more}")


def _root_login(sections: dict[str, list[str]]) -> Fact | None:
    settings = dict(line.lower().split(" ", 1) for line in sections.get("sshd", []) if " " in line)
    by_password = "yes" in (
        settings.get("passwordauthentication"),
        settings.get("kbdinteractiveauthentication"),
    )
    if settings.get("permitrootlogin") != "yes" or not by_password:
        return None
    return Fact(
        "vulnerability",
        "medium",
        ROOT_LOGIN,
        "The SSH server allows root logins and password logins, so the password is all that protects full "
        "control. Use an SSH key and set PermitRootLogin to prohibit-password.",
    )


def _health(sections: dict[str, list[str]]) -> list[Fact]:
    """One fact per problem, or "Health OK" with the numbers. Nothing when the load could not be read, since
    then the script did not run as expected and nothing is claimed."""
    load = sections.get("load", [])
    if not load:
        return []
    cpus = next((int(line) for line in sections.get("cpu", []) if line.isdigit()), 1)
    load5 = float(load[0].split()[1])
    total = re.search(r"(\d+) kB", " ".join(sections.get("memory", [])))
    avail = re.search(r"(\d+) kB", " ".join(sections.get("memavail", [])))
    free_pct = int(avail[1]) * 100 // int(total[1]) if total and avail else None
    disks = [
        (int(words[4].rstrip("%")), words[5])
        for words in (line.split() for line in sections.get("disk", [])[1:])
        if len(words) >= 6 and words[4].rstrip("%").isdigit()
    ]
    failed = [line.split()[0] for line in sections.get("failed", []) if line.split()]
    problems = []
    if load5 > HIGH_LOAD_PER_CPU * cpus:
        detail = f"5-minute load {load5} on {cpus} CPU threads"
        problems.append(Fact("performance", "medium", "High load", detail))
    if free_pct is not None and free_pct < LOW_MEMORY_PERCENT:
        problems.append(Fact("performance", "medium", "Low memory", f"{free_pct}% of memory available"))
    for used, mount in disks:
        if used >= DISK_FULL_PERCENT:
            severity = "high" if used >= 98 else "medium"
            title = f"Disk {mount} {used}% full"
            problems.append(Fact("performance", severity, title, f"{mount} is {used}% used"))
    if failed:
        title = f"{len(failed)} failed service(s)"
        problems.append(Fact("performance", "medium", title, ", ".join(failed[:10])))
    if sections.get("reboot"):
        problems.append(Fact("performance", "low", "Reboot pending", "/var/run/reboot-required exists"))
    if problems:
        return problems
    fullest = max(disks, default=None)
    parts = [
        f"5-minute load {load5} on {cpus} CPU threads",
        f"{free_pct}% of memory available" if free_pct is not None else "",
        f"fullest disk {fullest[1]} at {fullest[0]}%" if fullest else "",
        "no failed services, no reboot pending",
    ]
    return [Fact("performance", "info", "Health OK", ", ".join(p for p in parts if p))]


def parse_linux(output: str) -> list[Fact]:
    sections = _sections(output)
    release = dict(line.split("=", 1) for line in sections.get("os", []) if "=" in line)
    facts = []
    name = release.get("PRETTY_NAME", "").strip("\"'")
    if name:
        cpu = sections.get("cpu", [])
        memory = re.search(r"(\d+) kB", " ".join(sections.get("memory", [])))
        parts = [
            f"Debian version {' '.join(sections['debian'])}" if sections.get("debian") else "",
            f"kernel {' '.join(sections.get('kernel', []))}",
            f"{cpu[0]} CPU threads" if cpu else "",
            cpu[1].split(":", 1)[-1].strip() if len(cpu) > 1 else "",
            f"{int(memory[1]) // 1024} MB of memory" if memory else "",
        ]
        facts.append(Fact("os", "info", name, ", ".join(p for p in parts if p)))
    if not facts:
        return []  # not a Linux shell (a switch, a firewall, Windows OpenSSH): claim nothing
    return [*facts, *(f for f in (_updates(sections), _root_login(sections)) if f), *_health(sections)]


def _windows_support(release: dict[str, str], name: str) -> Fact | None:
    build = release.get("build", "").split(".")[0]
    if not release.get("edition", "").startswith(("Core", "Professional")) or not build.isdigit():
        return None
    ends = _WINDOWS_SUPPORT_ENDS.get(int(build))
    if ends is None or ends >= utcnow().date():
        return None
    detail = f"Microsoft ended security updates for its Home and Pro editions on {ends}."
    if int(build) == 19045:
        detail += " Only a host enrolled in Extended Security Updates still gets them."
    return Fact("vulnerability", "high", f"{name} no longer gets security updates", detail)


def parse_windows(output: str) -> list[Fact]:
    sections = _sections(output)
    release = dict(line.split("=", 1) for line in sections.get("os", []) if "=" in line)
    name = f"{release.get('name', '').removeprefix('Microsoft ')} {release.get('version', '')}".strip()
    if not name:
        return []
    patched = f", last update installed {release['patched']}" if release.get("patched") else ""
    facts = [Fact("os", "info", name, f"Build {release.get('build', 'unknown')}{patched}")]
    if unsupported := _windows_support(release, name):
        facts.append(unsupported)

    if "updates-ok" in sections:
        # Antivirus definitions arrive several times a day: waiting ones say nothing about the host.
        waiting = [line.split("|", 1) for line in sections["updates"] if "|" in line]
        titles = [title for kinds, title in waiting if "Definition Updates" not in kinds]
        if titles:
            count = f"{len(titles)} pending update{'' if len(titles) == 1 else 's'}"
            facts.append(Fact("patch", "medium", count, "; ".join(titles[:8])))
        else:
            ended = ", which offers none for a version out of support" if unsupported else ""
            facts.append(Fact("patch", "info", "No pending updates", f"According to Windows Update{ended}."))

    # Another antivirus puts Defender in passive mode or stops it; only Defender itself in charge is judged.
    if sections.get("defender") == ["Normal False"]:
        detail = "Microsoft Defender is this host's antivirus and its real-time protection is switched off."
        facts.append(Fact("vulnerability", "high", "Antivirus real-time protection is off", detail))
    if sections.get("rdp") == ["0 0"]:
        title = "Remote Desktop accepts connections without Network Level Authentication"
        detail = "Remote Desktop is on and shows the sign-in screen before anyone has logged in."
        facts.append(Fact("vulnerability", "medium", title, detail))
    return [*facts, *_windows_health(sections)]


def _windows_health(sections: dict[str, list[str]]) -> list[Fact]:
    numbers = [line.split() for line in sections.get("memory", [])]
    disks = [line.split() for line in sections.get("disk", [])]
    if not numbers or len(numbers[0]) != 2 or not disks:
        return []
    total, free = (int(n) for n in numbers[0])
    free_pct = free * 100 // total
    used = [(100 - int(d[2]) * 100 // int(d[1]), d[0]) for d in disks if len(d) == 3 and int(d[1])]
    problems = []
    if free_pct < LOW_MEMORY_PERCENT:
        problems.append(Fact("performance", "medium", "Low memory", f"{free_pct}% of memory available"))
    for percent, drive in used:
        if percent >= DISK_FULL_PERCENT:
            severity = "high" if percent >= 98 else "medium"
            title = f"Disk {drive} {percent}% full"
            problems.append(Fact("performance", severity, title, f"{drive} is {percent}% used"))
    if sections.get("reboot"):
        problems.append(Fact("performance", "low", "Reboot pending", "Windows Update waits for a restart"))
    if problems:
        return problems
    fullest = max(used, default=None)
    disk = f", fullest disk {fullest[1]} at {fullest[0]}%" if fullest else ""
    detail = f"{free_pct}% of memory available{disk}, no reboot pending"
    return [Fact("performance", "info", "Health OK", detail)]


async def _run_windows(config: dict[str, Any], credential: dict[str, Any]) -> list[Fact]:
    config = {**config, "timeout_seconds": _WINDOWS_TIMEOUT_SECONDS}
    try:
        _, stdout, _ = await run_powershell(config, credential, _WINDOWS_SCRIPT)
    except Exception as exc:  # pywinrm raises requests/winrm/OS errors; none may carry the credential
        raise AgentToolError(f"winrm failed: {type(exc).__name__}") from exc
    return parse_windows(stdout)


async def _windows(databases: Databases, integration_id: int) -> list[Fact]:
    integration, credential = await _load(databases, integration_id, "windows_winrm")
    return await _run_windows(integration.config, credential)


async def _pooled_windows(databases: Databases, ip: str, port: int, agent_name: str) -> list[Fact]:
    config, credential, _, _ = await _access(
        databases, {"host": ip, "port": port}, "windows_winrm", agent_name
    )
    return await _run_windows(config, credential)


async def _run_linux(config: dict[str, Any], credential: dict[str, Any]) -> list[Fact]:
    try:
        _, stdout, _ = await run_command(config, credential, _LINUX_SCRIPT, _COMMAND_TIMEOUT_SECONDS)
    except SshExecError as exc:
        raise AgentToolError(str(exc)) from exc
    return parse_linux(stdout)


async def _linux(databases: Databases, integration_id: int) -> list[Fact]:
    integration, credential = await _load(databases, integration_id, "generic_ssh")
    return await _run_linux(integration.config, credential)


async def _pooled_linux(databases: Databases, ip: str, port: int, agent_name: str) -> list[Fact]:
    """A host only a pooled login opens, chosen as that agent's own ssh_readonly would choose it."""
    config, credential, _, _ = await _access(databases, {"host": ip, "port": port}, "generic_ssh", agent_name)
    return await _run_linux(config, credential)


def _reason(error: AgentToolError) -> str:
    if "403" in str(error):
        return "The Proxmox API token may not read this (403). Give it the PVEAuditor role."
    return str(error)


async def _proxmox(databases: Databases, integration_id: int) -> list[Fact]:
    async def get(path: str) -> Any:
        return await proxmox_get(databases, {"integration_id": integration_id, "path": path})

    version = json.loads((await get("/version"))["data"])["version"]
    nodes = [n["node"] for n in json.loads((await get("/nodes"))["data"])]
    facts = [Fact("os", "info", f"Proxmox VE {version}", f"Node names: {', '.join(nodes) or 'none visible'}")]
    for node in nodes:
        on_node = f" on node {node}" if len(nodes) > 1 else ""
        try:
            await get(f"/nodes/{node}/status")
        except AgentToolError as exc:
            title = f"Health{on_node} could not be checked"
            facts.append(Fact("performance", "info", title, _reason(exc)))
        try:
            count = (await get(f"/nodes/{node}/apt/update"))["pending_updates"]
        except AgentToolError as exc:
            title = f"Pending updates{on_node} could not be checked"
            facts.append(Fact("patch", "info", title, _reason(exc)))
            continue
        title = f"{count} pending update{'' if count == 1 else 's'}" if count else "No pending updates"
        facts.append(Fact("patch", "medium" if count else "info", title + on_node, f"Node {node}"))
    return facts


async def _save(databases: Databases, run_id: int, ip: str, device_id: int | None, facts: list[Fact]) -> None:
    async with databases.app_session_factory() as session:
        for fact in facts:
            session.add(
                HostFinding(
                    run_id=run_id, device_id=device_id, ip=ip, kind=fact.kind, severity=fact.severity,
                    title=fact.title, detail=fact.detail, source=SOURCE,
                )
            )
        await session.commit()


async def _pool_reader(databases: Databases, readers: list[str]) -> str | None:
    """The first of the run's inspectors allowed the credential pool, whose logins Banana borrows."""
    for name in readers:
        if (await credential_pool.pool_summary(databases, name))["scope"] != "bound":
            return name
    return None


async def collect(
    databases: Databases, recorder: Recorder, run_id: int, targets: list[str], readers: list[str]
) -> list[str]:
    """Records the facts of every Linux, Windows and Proxmox host in the run that has its own integration, and
    of every host with SSH or WinRM open that only a pooled login opens when one of `readers` (the run's
    inspectors) may use the pool. Returns them as lines for the agents. A host that cannot be read is left to
    them."""
    read_with = {"generic_ssh": _linux, "windows_winrm": _windows, "proxmox": _proxmox}
    async with databases.app_session_factory() as session:
        integrations = list(
            await session.scalars(
                select(Integration).where(
                    Integration.enabled,
                    Integration.credential_id.is_not(None),
                    Integration.integration_type.in_(list(read_with)),
                )
            )
        )
        devices = {d.id: d for d in await session.scalars(select(Device))}
        services = list(await session.scalars(select(Service)))
    gate = asyncio.Semaphore(_CONCURRENCY)

    def integration_ip(integration: Integration) -> str:
        device = devices.get(integration.config.get("device_id", -1))
        return str((device and device.primary_ip) or integration.config.get("host") or "")

    async def one(integration: Integration) -> list[str]:
        ip = integration_ip(integration)
        try:
            ipaddress.ip_address(ip)
        except ValueError:
            return []
        if targets and ip not in targets or integration.config.get("os_family") == "windows":
            return []
        read = read_with[integration.integration_type]
        request = {"ip": ip, "integration": integration.name}
        return await read_host(ip, request, read(databases, integration.id))

    async def read_host(ip: str, request: dict[str, Any], reading: Any) -> list[str]:
        device_id = next((d.id for d in devices.values() if d.primary_ip == ip), None)
        started = time.monotonic()
        facts: list[Fact] = []
        async with gate:
            try:
                facts = await reading
                await _save(databases, run_id, ip, device_id, facts)
                response: dict[str, Any] = {"facts": [f"{f.title}. {f.detail}" for f in facts]}
            except (AgentToolError, ValueError, KeyError) as exc:  # unreachable, or an answer we cannot read
                response = {"error": f"{type(exc).__name__}: {exc}"}
        await recorder.step(
            kind="tool",
            name="host_facts",
            agent=SOURCE,
            request=request,
            response=response,
            duration_ms=int((time.monotonic() - started) * 1000),
        )
        lines = [f"- {ip}: {f.title}. {f.detail}" for f in facts]
        if facts and (own := own_addresses([ip])):
            lines.append(f"- {ip}: logins and connections from {own[0]} are Banana itself, not an intrusion.")
        return lines

    jobs = [one(i) for i in integrations]
    pool_agent = await _pool_reader(databases, readers)
    if pool_agent:
        covered = [{"ip": integration_ip(i)} for i in integrations]
        # Windows often answers on SSH too, where the script for Linux reads nothing: WinRM goes first.
        pooled = {host["host"]: host for host in _pool_hosts(devices, services, covered)}
        for ip, host in pooled.items():
            if not targets or ip in targets:
                read_pooled = _pooled_windows if host["via"] == "winrm" else _pooled_linux
                request = {"ip": ip, "login": f"pool of {pool_agent}"}
                jobs.append(read_host(ip, request, read_pooled(databases, ip, host["port"], pool_agent)))
    return [line for lines in await asyncio.gather(*jobs) for line in lines]


LOGIN_TOOLS = ("host_facts", "ssh_readonly", "winrm_readonly", "proxmox_get", "god_shell")
"""Tools whose successful call means someone read the host from inside, which an os, patch or performance
finding needs."""


async def hosts_read_inside(session: Any, run_id: int) -> dict[str, set[str]]:
    """Per agent, the addresses it logged in to in this run."""
    steps = await session.scalars(
        select(AiRunStep).where(
            AiRunStep.run_id == run_id, AiRunStep.kind == "tool", AiRunStep.name.in_(LOGIN_TOOLS)
        )
    )
    hosts: dict[str, set[str]] = {}
    for step in steps:
        request, response = step.request or {}, step.response
        if not isinstance(request, dict) or not isinstance(response, dict) or "error" in response:
            continue
        read = {request.get("ip"), request.get("host")}
        if request.get("integration_id") is not None:
            read |= await _integration_addresses(session, request["integration_id"])
        hosts.setdefault(step.agent or "", set()).update(str(ip) for ip in read if ip)
    return hosts


async def _integration_addresses(session: Any, integration_id: Any) -> set[str | None]:
    try:
        integration = await session.get(Integration, int(integration_id))
    except (TypeError, ValueError):
        return set()
    if integration is None:
        return set()
    device = await session.get(Device, integration.config.get("device_id", -1))
    return {integration.config.get("host"), device.primary_ip if device else None}
