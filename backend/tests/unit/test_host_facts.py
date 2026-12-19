"""Facts Banana reads from a host itself, so a model cannot invent or forget them."""

import asyncio
import json

import pytest
from sqlalchemy import select

from app.credentials.models import CredentialsBase
from app.db.session import get_databases
from app.domain.bootstrap import (
    ensure_default_agents,
    ensure_default_ai_mode_settings,
    ensure_default_discovery_settings,
)
from app.domain.enums import DeviceType, ServiceType
from app.domain.models import (
    AiAgent,
    AiRunStep,
    Base,
    Device,
    HostFinding,
    Integration,
    Network,
    Report,
    Service,
    Site,
)
from app.llm import host_facts
from app.llm.agent import Recorder, create_run
from app.llm.agent_tools import dispatch
from app.llm.host_facts import Fact, parse_linux, parse_windows
from app.llm.orchestrator import run_agent
from app.llm.tool_base import AgentToolError
from app.reports.builder import build_snapshot
from app.reports.problems import group_problems

DEBIAN = """#os
PRETTY_NAME="Debian GNU/Linux 13 (trixie)"
ID=debian
#debian
13.6
#kernel
7.0.14-33-pve
#cpu
4
model name\t: Intel(R) N100
#memory
MemTotal:        1548288 kB
#apt
Listing...
bash/stable-security 5.2.37-2+deb13u1 amd64 [upgradable from: 5.2.37-2]
curl/stable 8.14.1-2+deb13u3 amd64 [upgradable from: 8.14.1-2]
#apt-ok
#sshd
port 22
permitrootlogin yes
passwordauthentication yes
kbdinteractiveauthentication no
"""


def test_debian_facts_are_exact() -> None:
    system, updates, root = parse_linux(DEBIAN)
    assert system.title == "Debian GNU/Linux 13 (trixie)"
    assert "version 13.6, kernel 7.0.14-33-pve, 4 CPU threads, Intel(R) N100, 1512 MB" in system.detail
    assert (updates.title, updates.severity) == ("2 pending updates", "medium")
    assert updates.detail == "Security updates: 1. Packages: bash, curl"
    assert root.kind == "vulnerability" and "Root can log in" in root.title


@pytest.mark.parametrize(
    "change",
    [
        ("permitrootlogin yes", "permitrootlogin without-password"),
        ("passwordauthentication yes", "passwordauthentication no"),
        (DEBIAN[DEBIAN.index("port 22") :], ""),  # sshd -T needs root: unreadable is not a finding
    ],
)
def test_root_login_is_reported_only_when_a_password_is_enough(change: tuple[str, str]) -> None:
    assert [f.kind for f in parse_linux(DEBIAN.replace(*change))] == ["os", "patch"]


def test_updates_that_could_not_be_listed_are_not_reported_as_none() -> None:
    assert "patch" not in [f.kind for f in parse_linux(DEBIAN.replace("#apt-ok\n", ""))]


def test_dnf_updates() -> None:
    fedora = (
        "#os\nPRETTY_NAME=\"Fedora Linux 44\"\n#dnf\nbash.x86_64  5.3.1-1.fc44  updates\n"
        "Obsoleting Packages\nold.noarch  1-1  updates\n#dnf-exit 100\n"
    )
    assert parse_linux(fedora)[1].title == "1 pending update"
    none = '#os\nPRETTY_NAME="Fedora Linux 44"\n#dnf\n#dnf-exit 0\n'
    assert parse_linux(none)[1].title == "No pending updates"
    assert len(parse_linux(none.replace("exit 0", "exit 1"))) == 1


async def test_proxmox_without_permission_says_not_checked(monkeypatch: pytest.MonkeyPatch) -> None:
    async def get(databases: object, arguments: dict) -> dict:
        if arguments["path"] == "/version":
            return {"data": json.dumps({"version": "9.3.1"})}
        if arguments["path"] == "/nodes":
            return {"data": json.dumps([{"node": "pve"}])}
        raise AgentToolError("Proxmox answered 403")

    monkeypatch.setattr(host_facts, "proxmox_get", get)
    system, health, updates = await host_facts._proxmox(None, 1)  # type: ignore[arg-type]
    assert (system.title, system.detail) == ("Proxmox VE 9.3.1", "Node names: pve")
    assert (health.kind, health.title) == ("performance", "Health could not be checked")
    assert updates.title == "Pending updates could not be checked" and "PVEAuditor" in updates.detail


HEALTHY = """#load
0.30 0.25 0.20 1/200 999
#memavail
MemAvailable:     774144 kB
#disk
Filesystem 1024-blocks Used Available Capacity Mounted on
/dev/sda1 30000000 12000000 18000000 40% /
#failed
#reboot
"""


def test_health_ok_carries_the_numbers() -> None:
    health = parse_linux(DEBIAN + HEALTHY)[-1]
    assert (health.kind, health.severity, health.title) == ("performance", "info", "Health OK")
    assert health.detail == (
        "5-minute load 0.25 on 4 CPU threads, 50% of memory available, fullest disk / at 40%, "
        "no failed services, no reboot pending"
    )


def test_each_health_problem_is_its_own_finding() -> None:
    sick = (
        HEALTHY.replace("0.30 0.25", "9.0 9.5")
        .replace("774144", "77414")
        .replace("40% /", "95% /")
        .replace("#failed\n", "#failed\nnginx.service loaded failed failed nginx\n")
        .replace("#reboot\n", "#reboot\n/var/run/reboot-required\n")
    )
    titles = [f.title for f in parse_linux(DEBIAN + sick) if f.kind == "performance"]
    assert titles == ["High load", "Low memory", "Disk / 95% full", "1 failed service(s)", "Reboot pending"]


def test_a_shell_that_is_not_linux_claims_nothing() -> None:
    assert parse_linux("#os\n#kernel\nInvalid command\n" + HEALTHY) == []


async def test_hosts_only_a_pooled_login_opens_are_read_at_run_start(
    databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with databases.app_session_factory() as session:
        site = await session.scalar(select(Site))
        pooled = Device(
            site_id=site.id, display_name="pooled", primary_ip="10.0.0.3", device_type=DeviceType.OTHER
        )
        session.add(pooled)
        await session.flush()
        session.add(Service(device_id=pooled.id, name="ssh", service_type=ServiceType.TCP, port=22))
        await session.commit()
    read: list[tuple[str, int, str]] = []

    async def from_pool(databases: object, ip: str, port: int, agent_name: str) -> list[Fact]:
        read.append((ip, port, agent_name))
        return [Fact("os", "info", "Debian 13", "")]

    async def unreachable(databases: object, integration_id: int) -> list[Fact]:
        raise AgentToolError("no answer")

    monkeypatch.setattr(host_facts, "_pooled_linux", from_pool)
    monkeypatch.setattr(host_facts, "_linux", unreachable)
    monkeypatch.setattr(host_facts, "_proxmox", unreachable)
    run_id = await create_run(databases, [], False)
    lines = await host_facts.collect(databases, Recorder(databases, run_id), run_id, [], ["bellaco"])
    assert read == [("10.0.0.3", 22, "bellaco")] and lines[0] == "- 10.0.0.3: Debian 13. "

    async with databases.app_session_factory() as session:
        (await session.scalar(select(AiAgent).where(AiAgent.name == "bellaco"))).credential_scope = "bound"
        await session.commit()
    read.clear()
    await host_facts.collect(databases, Recorder(databases, run_id), run_id, [], ["bellaco"])
    assert read == []


WIN = "10.0.0.4"
WINDOWS = """#os
name=Microsoft Windows 11 Pro
version=23H2
build=22631.6199
edition=Professional
patched=2026-12-19
#updates
Definition Updates,Microsoft Defender Antivirus|Security Intelligence Update for Microsoft Defender Antivirus
#updates-ok
#defender
Normal False
#rdp
0 0
#memory
4192812 2293440
#disk
C: 84980789248 45224927232
#reboot
"""


def test_windows_out_of_support_is_a_problem_even_when_nothing_is_pending() -> None:
    system, support, updates, antivirus, rdp, health = parse_windows(WINDOWS)
    assert system.title == "Windows 11 Pro 23H2"
    assert system.detail == "Build 22631.6199, last update installed 2026-12-19"
    assert support.title == "Windows 11 Pro 23H2 no longer gets security updates"
    assert support.severity == "high"
    assert "2025-11-11" in support.detail
    assert updates.title == "No pending updates" and "out of support" in updates.detail
    assert antivirus.title == "Antivirus real-time protection is off"
    assert rdp.title.startswith("Remote Desktop accepts connections without")
    assert health.title == "Health OK" and "fullest disk C: at 47%" in health.detail
    problems = group_problems(
        [
            {
                "id": 1, "name": "win", "ip": "10.0.0.9",
                "findings": [
                    {"kind": f.kind, "title": f.title, "detail": f.detail, "severity": f.severity,
                     "source": "banana", "run_id": 1}
                    for f in parse_windows(WINDOWS)
                ],
            }
        ],
        1,
    )
    assert {p["key"] for p in problems} == {"windows-support", "windows-antivirus", "windows-rdp"}
    assert all(p["fix"] for p in problems)


def test_windows_claims_nothing_it_did_not_read() -> None:
    def titles(*change: str) -> list[str]:
        return [f.title for f in parse_windows(WINDOWS.replace(*change))]

    unsupported = "Windows 11 Pro 23H2 no longer gets security updates"
    assert unsupported not in titles("edition=Professional", "edition=Enterprise")  # has other dates
    assert unsupported not in titles("build=22631", "build=99999")
    assert "No pending updates" not in titles("#updates-ok\n", "")  # Windows Update did not answer
    assert "Antivirus real-time protection is off" not in titles("Normal False", "Passive Mode False")
    assert len(titles("0 0\n", "1 0\n")) == 5  # Remote Desktop is off
    assert parse_windows("") == []


def test_windows_pending_updates_and_health_problems() -> None:
    changed = (
        WINDOWS.replace("#updates-ok", "Security Updates|2026-12 Cumulative Update (KB1)\n#updates-ok")
        .replace("45224927232", "849807892")
        .replace("2293440", "100000")
        + "yes\n"
    )
    found = {f.title: f for f in parse_windows(changed)}
    assert found["1 pending update"].detail == "2026-12 Cumulative Update (KB1)"
    assert found["Disk C: 100% full"].severity == "high"
    assert {"Low memory", "Reboot pending"} <= found.keys() and "Health OK" not in found


async def test_a_windows_host_that_also_answers_on_ssh_is_read_over_winrm(
    databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with databases.app_session_factory() as session:
        site = await session.scalar(select(Site))
        device = Device(
            site_id=site.id, display_name="win", primary_ip=WIN, device_type=DeviceType.OTHER
        )
        session.add(device)
        await session.flush()
        for port in (22, 5985):
            session.add(Service(device_id=device.id, name="s", service_type=ServiceType.TCP, port=port))
        await session.commit()
    read: list[tuple[str, int]] = []

    async def winrm(databases: object, ip: str, port: int, agent_name: str) -> list[Fact]:
        read.append((ip, port))
        return parse_windows(WINDOWS)

    async def ssh(*args: object) -> list[Fact]:
        raise AssertionError("tried SSH on a Windows host")

    monkeypatch.setattr(host_facts, "_pooled_windows", winrm)
    monkeypatch.setattr(host_facts, "_pooled_linux", ssh)
    run_id = await create_run(databases, [], False)
    lines = await host_facts.collect(databases, Recorder(databases, run_id), run_id, [WIN], ["bellaco"])
    assert read == [(WIN, 5985)]
    assert "- 10.0.0.4: Windows 11 Pro 23H2. Build 22631.6199, last update installed 2026-12-19" in lines


async def test_a_failed_winrm_login_never_shows_the_password(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fail(*args: object) -> None:
        raise OSError("login with hunter2 failed")

    monkeypatch.setattr(host_facts, "run_powershell", fail)
    with pytest.raises(AgentToolError) as error:
        await host_facts._run_windows({"host": "10.0.0.4"}, {"username": "u", "password": "hunter2"})
    assert str(error.value) == "winrm failed: OSError"


@pytest.fixture
async def databases():
    dbs = get_databases()
    await dbs.apply_pragmas()
    async with dbs.app_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with dbs.credentials_engine.begin() as conn:
        await conn.run_sync(CredentialsBase.metadata.create_all)
    async with dbs.app_session_factory() as session:
        site = Site(name="s")
        session.add(site)
        await session.flush()
        network = Network(site_id=site.id, name="LAN", cidr="10.0.0.0/24")
        session.add(network)
        await session.flush()
        for name, ip, kind in (("web", "10.0.0.1", "generic_ssh"), ("down", "10.0.0.2", "proxmox")):
            device = Device(
                site_id=site.id,
                network_id=network.id,
                display_name=name,
                primary_ip=ip,
                device_type=DeviceType.OTHER,
            )
            session.add(device)
            await session.flush()
            session.add(
                Integration(
                    name=name,
                    integration_type=kind,
                    credential_id=1,
                    config={"device_id": device.id},
                )
            )
        await ensure_default_agents(session)
        await ensure_default_ai_mode_settings(session)
        (await ensure_default_discovery_settings(session)).ai_mode_enabled = True
        await session.commit()
    yield dbs
    await dbs.dispose()


async def test_a_run_records_facts_tells_the_inspectors_and_keeps_them_over_the_models_version(
    databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def linux(databases: object, integration_id: int) -> list[Fact]:
        return [Fact("os", "info", "Debian 13", "kernel 7.0"), Fact("patch", "medium", counts[0], "")]

    async def proxmox(databases: object, integration_id: int) -> list[Fact]:
        raise AgentToolError("no answer")

    counts = ["65 pending updates"]
    asked: dict[str, str] = {}

    async def fake(**kwargs: object) -> dict:
        messages = kwargs["messages"]
        system, last = messages[0]["content"], messages[-1]  # type: ignore[index]
        names = ("bellaco", "discoverer", "sinverguenza", "reporter")
        name = next(n for n in names if f"agent '{n}'" in system)
        if last["role"] == "user":
            asked.setdefault(name, last["content"])
            if name == "bellaco":
                arguments = json.dumps({"ip": "10.0.0.1", "kind": "os", "title": "Debian 12"})
                call = {
                    "id": "1",
                    "type": "function",
                    "function": {"name": "record_finding", "arguments": arguments},
                }
                message = {"role": "assistant", "content": None, "tool_calls": [call]}
                return {"choices": [{"message": message}]}
        return {"choices": [{"message": {"role": "assistant", "content": f"{name} done."}}]}

    monkeypatch.setattr(host_facts, "_linux", linux)
    monkeypatch.setattr(host_facts, "_proxmox", proxmox)
    monkeypatch.setattr("app.llm.orchestrator.call_chat_completions", fake)
    targets = ["10.0.0.1", "10.0.0.2"]
    run_id = await create_run(databases, targets, False)
    await asyncio.wait_for(run_agent(databases, run_id), 10)

    for inspector in ("bellaco", "sinverguenza"):
        assert "- 10.0.0.1: Debian 13. kernel 7.0" in asked[inspector]
    assert "Debian 13" not in asked["discoverer"]
    assert "65 pending updates" in asked["reporter"] and "does not mean down" in asked["reporter"]
    async with databases.app_session_factory() as session:
        findings = list(await session.scalars(select(HostFinding)))
        steps = list(await session.scalars(select(AiRunStep).where(AiRunStep.name == "host_facts")))
        reports = list(await session.scalars(select(Report)))
    assert {(f.title, f.source) for f in findings} == {
        ("Debian 13", "banana"),
        ("65 pending updates", "banana"),
    }
    assert sorted(s.request["ip"] for s in steps if "error" not in s.response) == ["10.0.0.1"]
    assert len(steps) == 2 and "Debian 12" not in reports[-1].content

    counts[0] = "3 pending updates"
    await asyncio.wait_for(run_agent(databases, await create_run(databases, targets, False)), 10)
    web = next(d for d in (await build_snapshot(databases))["devices"] if d["name"] == "web")
    assert [f["title"] for f in web["findings"] if f["kind"] == "patch"] == ["3 pending updates"]


async def test_the_root_login_finding_is_not_listed_twice(databases) -> None:
    fact = Fact("vulnerability", "medium", host_facts.ROOT_LOGIN, "")
    await host_facts._save(databases, 1, "10.0.0.1", None, [fact])

    async def record(run_id: int, title: str) -> bool:
        arguments = {"ip": "10.0.0.1", "kind": "vulnerability", "title": title}
        return (await dispatch(databases, "record_finding", arguments, run_id=run_id))["recorded"]

    assert not await record(1, "Root login over SSH with password enabled")
    assert await record(1, "Self-signed certificate")
    assert await record(2, "Root login over SSH with password enabled")  # Banana did not read it there


async def test_bananas_own_logins_are_not_an_incident(databases, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(host_facts, "own_addresses", lambda ips: ["10.0.0.9"])

    async def record(detail: str) -> bool:
        arguments = {"ip": "10.0.0.1", "kind": "incident", "title": "Repeated root logins", "detail": detail}
        return (await dispatch(databases, "record_finding", arguments, run_id=1))["recorded"]

    assert not await record("Accepted password for root on 10.0.0.1 from 10.0.0.9")
    assert await record("Accepted password for root from 10.0.0.9 and from 203.0.113.5")
    assert await record("Unknown process in /tmp")


async def test_a_dry_run_does_not_log_in_to_hosts(databases, monkeypatch: pytest.MonkeyPatch) -> None:
    async def collect(*args: object) -> list[str]:
        raise AssertionError("a dry run must not read hosts")

    async def fake(**kwargs: object) -> dict:
        return {"choices": [{"message": {"role": "assistant", "content": "Done."}}]}

    monkeypatch.setattr(host_facts, "collect", collect)
    monkeypatch.setattr("app.llm.orchestrator.call_chat_completions", fake)
    await asyncio.wait_for(run_agent(databases, await create_run(databases, ["10.0.0.1"], True)), 10)
