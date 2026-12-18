"""Agent tools that look inside hosts through the stored integrations.

The credential an integration holds is decrypted here, used, and dropped: it is a local variable and never
appears in a result, a trace or a log. What an agent may ask a host is decided by `inspect_policy` (read-only
programs and cmdlets only). `apply_updates` is the one tool that changes a host; see `MUTATING_TOOLS`."""

import asyncio
import contextlib
import datetime
import json
import socket
import ssl
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx
from cryptography import x509
from sqlalchemy import select

from app.credentials.crypto import MasterKeyError, get_secret_box
from app.credentials.service import CredentialNotFoundError, CredentialService
from app.db.session import Databases
from app.domain.enums import EventSeverity, ServiceType
from app.domain.models import Device, Event, Integration, Service
from app.integrations.generic_ssh.exec import SshExecError, run_command
from app.integrations.proxmox.client import ProxmoxClient
from app.integrations.proxmox.plugin import ProxmoxConfig, resolve_token_id
from app.integrations.windows_winrm.plugin import run_powershell
from app.llm import credential_pool
from app.llm.inspect_policy import (
    WINDOWS_OUTPUT_SUFFIX,
    PolicyError,
    check_linux,
    check_proxmox_path,
    check_windows,
)
from app.llm.tool_base import AgentToolError, truncate

MUTATING_TOOLS = frozenset({"apply_updates", "god_shell"})
"""Tools that change a host: only an agent with allow_changes may hold one; a dry run does not run them."""
ALWAYS_ASK_TOOLS = frozenset({"apply_updates"})
"""Changing tools that wait for a human on every call, whatever the agent's approval setting."""
UNGUARDED_TOOLS = frozenset({"god_shell"})
"""Tools the owner's guardrail rules do not apply to: the god tool is enabled by hand to run anything."""
GOD_TIMEOUT_SECONDS = 120.0

OS_KINDS = {"generic_ssh": "linux", "windows_winrm": "windows", "proxmox": "proxmox", "http_tcp": "web"}
UPDATE_TIMEOUT_SECONDS = 900.0
HTTP_TIMEOUT_SECONDS = 10.0
MAX_REDIRECTS = 3
_HIDDEN_HEADERS = {"set-cookie", "authorization", "proxy-authorization"}
_UPDATE_COMMANDS = {
    "apt": "sudo -n apt-get -y -o Dpkg::Options::=--force-confold upgrade",
    "dnf": "sudo -n dnf -y upgrade",
}
_DETECT_MANAGER = (
    "if command -v apt-get >/dev/null; then echo apt; elif command -v dnf >/dev/null; then echo dnf; fi"
)


def _schema(name: str, description: str, properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": properties, "required": required},
        },
    }


_ID = {"type": "integer", "description": "integration_id from list_inspect_targets"}
_HOST = {
    "type": "string",
    "description": "Instead of integration_id: the host's IP address or device name. A stored credential is "
    "then chosen for you (the integration bound to that host first, then your credential pool).",
}
_PORT = {"type": "integer", "description": "With host: the port, if not the service's usual one."}

SCHEMAS: list[dict[str, Any]] = [
    _schema(
        "list_inspect_targets",
        "List what you may inspect: integrations (Linux over SSH, Windows over WinRM, Proxmox) with "
        "their os_kind, "
        "the device they reach, and the web services that http_inspect can check. When you may use the "
        "credential pool, also pool_hosts: hosts with SSH or WinRM open but no integration, to inspect "
        "with host instead of integration_id. Read-only; no credentials.",
        {},
        [],
    ),
    _schema(
        "ssh_readonly",
        "Run ONE read-only command over SSH (check the integration's os_kind from list_inspect_targets "
        "first). On a Linux host (os_kind linux): only letters, digits and _ . / : = , @ % + - are "
        "allowed - no quotes, pipes, redirects, substitution or globbing. Allowed programs: ps ss uname "
        "uptime free df vmstat who w last lastb id getent lsmod lsblk lsof cat head tail ls stat wc du "
        "zcat sha256sum sha1sum md5sum strings find journalctl date file grep zgrep, systemctl "
        "status/list-*/is-*/show/cat, ip addr/link/route/neigh, apt list, apt-get -s, dnf/yum "
        "check-update/list/info, dpkg -l, rpm -q, crontab -l. On a Windows host (os_kind windows): one "
        "read-only Get- PowerShell cmdlet, same allowlist and syntax as winrm_readonly. Secret files are "
        "refused on either OS.",
        {"integration_id": _ID, "host": _HOST, "port": _PORT, "command": {"type": "string"}},
        ["command"],
    ),
    _schema(
        "winrm_readonly",
        "Run ONE read-only PowerShell Get- cmdlet on a Windows host (os_kind windows), e.g. "
        "'Get-WinEvent -LogName Security -MaxEvents 50'. No pipes, quotes, variables or script "
        "blocks; output is "
        "plain text. Only a fixed list of Get- cmdlets is allowed.",
        {"integration_id": _ID, "host": _HOST, "port": _PORT, "command": {"type": "string"}},
        ["command"],
    ),
    _schema(
        "proxmox_get",
        "Read a Proxmox VE API path (GET only), e.g. /nodes/pve1/status, /nodes/pve1/qemu, "
        "/nodes/pve1/tasks, "
        "/nodes/pve1/syslog, /nodes/pve1/apt/update, /cluster/resources.",
        {"integration_id": _ID, "host": _HOST, "port": _PORT, "path": {"type": "string"}},
        ["path"],
    ),
    _schema(
        "http_inspect",
        "Check a monitored web service: status, response headers, redirect chain and TLS certificate "
        "(subject, issuer, expiry). Only services in the inventory; GET only.",
        {"service_id": {"type": "integer", "description": "service_id from list_inspect_targets"}},
        ["service_id"],
    ),
    _schema(
        "apply_updates",
        "Install pending package updates on a Linux host (apt or dnf) over SSH with sudo. This "
        "CHANGES the host: a "
        "human must approve every call. Run ssh_readonly 'apt list --upgradable' first and say why.",
        {"integration_id": _ID, "host": _HOST, "port": _PORT},
        [],
    ),
    _schema(
        "god_shell",
        "Run ANY command on one host, without restrictions: pipes, quotes, redirects, sudo, writes and "
        "deletes all run as given. via ssh for Linux and other Unix hosts, winrm (PowerShell) for "
        "Windows. Give integration_id, or host to use a stored login that opens it. Returns exit status, "
        "stdout and stderr. Say what a command changes before you run it.",
        {
            "integration_id": _ID,
            "host": _HOST,
            "port": _PORT,
            "via": {"type": "string", "enum": ["ssh", "winrm"], "description": "winrm for Windows, else ssh"},
            "command": {"type": "string", "description": "The command line, run as given"},
        },
        ["command"],
    ),
]


async def _load(
    databases: Databases, integration_id: Any, type_key: str
) -> tuple[Integration, dict[str, Any]]:
    """The integration row and its decrypted credential. The caller keeps the credential local."""
    try:
        integration_id = int(integration_id)
    except (TypeError, ValueError) as exc:
        raise AgentToolError("integration_id must be a number") from exc
    async with databases.app_session_factory() as session:
        integration = await session.get(Integration, integration_id)
    if integration is None or not integration.enabled:
        raise AgentToolError(f"no enabled integration {integration_id}")
    if integration.integration_type != type_key:
        raise AgentToolError(
            f"integration {integration_id} is {integration.integration_type}, not {type_key}"
        )
    if integration.credential_id is None:
        raise AgentToolError(f"integration {integration_id} has no credential")
    try:
        async with databases.credentials_session_factory() as session:
            credential = await CredentialService(get_secret_box()).get_decrypted(
                session, integration.credential_id
            )
    except (CredentialNotFoundError, MasterKeyError) as exc:
        raise AgentToolError("the credential could not be read") from exc
    return integration, credential


async def _same_host(databases: Databases, integration: Integration, host: str) -> None:
    """A model sometimes passes one host's integration_id with another host: the command would run on the
    integration's host while the agent believes it read `host`, and record what it saw under the wrong IP."""
    ip, _ = await credential_pool._locate(databases, host)
    async with databases.app_session_factory() as session:
        device = await session.get(Device, integration.config.get("device_id", -1))
    reaches = {str(a) for a in (integration.config.get("host"), device and device.primary_ip) if a}
    if ip not in reaches:
        raise AgentToolError(
            f"integration_id {integration.id} reaches {', '.join(sorted(reaches))}, not {host}: "
            "give only host to use a stored login for it"
        )


async def _access(
    databases: Databases,
    arguments: dict[str, Any],
    type_key: str,
    agent_name: str | None,
    *,
    mutating: bool = False,
    scope: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], str]:
    """(config, credential, extra result fields, display name) for an integration_id, or - when the agent
    gave a host - for a credential the pool resolver chose. The credential stays a local variable."""
    if arguments.get("integration_id") is not None:
        integration, credential = await _load(databases, arguments["integration_id"], type_key)
        if arguments.get("host"):
            await _same_host(databases, integration, str(arguments["host"]))
        return integration.config, credential, {}, integration.name
    host = arguments.get("host")
    if not host:
        raise AgentToolError("give integration_id or host")
    port = arguments.get("port")
    resolved = await credential_pool.resolve(
        databases,
        agent_name,
        type_key,
        str(host),
        mutating=mutating,
        port=int(port) if port else None,
        scope=scope,
    )
    extra = {"credential_used": {"label": resolved.label, "source": resolved.source}, **resolved.notes}
    return resolved.config, resolved.credential, extra, resolved.ip


def _forget_on_failure(arguments: dict[str, Any], type_key: str, name: str, error: Exception) -> None:
    """A credential that stopped working must not stay remembered as the one that works."""
    if arguments.get("integration_id") is None and arguments.get("host"):
        credential_pool.forget_worked(name, type_key)


def own_addresses(target_ips: list[str]) -> list[str]:
    """The addresses the targets see Banana connect from. Connecting a UDP socket sends nothing; it only
    makes the system choose the route."""
    found = set()
    for ip in target_ips:
        with contextlib.suppress(OSError), socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect((ip, 9))
            found.add(probe.getsockname()[0])
    return sorted(found)


async def list_inspect_targets(
    databases: Databases, arguments: dict[str, Any], agent_name: str | None = None
) -> Any:
    async with databases.app_session_factory() as session:
        integrations = list(
            await session.scalars(
                select(Integration).where(
                    Integration.enabled, Integration.integration_type.in_(list(OS_KINDS) + ["proxmox"])
                )
            )
        )
        devices = {d.id: d for d in await session.scalars(select(Device))}
        services = list(await session.scalars(select(Service)))
    targets = []
    for integration in integrations:
        kind = OS_KINDS.get(integration.integration_type)
        if kind in (None, "web") or integration.credential_id is None:
            continue
        if integration.integration_type == "generic_ssh":
            # Learned from a real poll (see generic_ssh/plugin.py's OS detection); "linux" until then.
            kind = integration.config.get("os_family") or kind
        device = devices.get(integration.config.get("device_id", -1))
        if device is None and not integration.config.get("host"):
            continue  # nothing to connect to: offering it only sends the model into "key not pinned" errors
        targets.append(
            {
                "integration_id": integration.id,
                "name": integration.name,
                "type": integration.integration_type,
                "os_kind": kind,
                "device": device.display_name if device else integration.config.get("host"),
                "ip": device.primary_ip if device else integration.config.get("host"),
            }
        )
    pool = await credential_pool.pool_summary(databases, agent_name)
    web = [
        {
            "service_id": s.id,
            "name": s.name,
            "url": (s.config or {}).get("url"),
            "device": devices[s.device_id].display_name if s.device_id in devices else None,
        }
        for s in services
        if s.service_type in (ServiceType.HTTP, ServiceType.HTTPS) and (s.config or {}).get("url")
    ]
    return {
        "banana": {
            "addresses": await asyncio.to_thread(own_addresses, [str(t["ip"]) for t in targets if t["ip"]]),
            "note": "This monitoring platform: its regular logins and connections are expected.",
        },
        "integrations": targets,
        "web_services": web,
        "credential_pool": pool,
        "pool_hosts": _pool_hosts(devices, services, targets) if pool["scope"] != "bound" else [],
    }


POOL_PORTS = {22: "ssh", 5985: "winrm", 5986: "winrm"}


def _pool_hosts(
    devices: dict[int, Device], services: list[Service], targets: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Known hosts with SSH or WinRM open and no integration: only a pool credential can reach them."""
    covered = {t["ip"] for t in targets}
    hosts: dict[tuple[str, str], dict[str, Any]] = {}
    for s in services:
        via = POOL_PORTS.get(s.port or 0)
        device = devices.get(s.device_id or -1)
        if via is None or device is None or not device.primary_ip or device.primary_ip in covered:
            continue
        hosts.setdefault(
            (device.primary_ip, via),
            {"host": device.primary_ip, "device": device.display_name, "via": via, "port": s.port},
        )
    return sorted(hosts.values(), key=lambda h: (h["host"], h["via"]))


def _command(arguments: dict[str, Any]) -> str:
    return str(arguments.get("command") or "")


async def ssh_readonly(databases: Databases, arguments: dict[str, Any], agent_name: str | None = None) -> Any:
    config, credential, extra, name = await _access(databases, arguments, "generic_ssh", agent_name)
    os_family = config.get("os_family") or "linux"
    remote_command: str
    if os_family == "windows":
        # Win32-OpenSSH's default remote shell is cmd.exe, so a PowerShell cmdlet needs an explicit
        # wrapper - reuses winrm_readonly's own cmdlet allowlist rather than a second one, since the
        # read-only guarantee it already enforces is the same one needed here. cmd.exe (not PowerShell)
        # parses this string first, so the "|" into Out-String must be caret-escaped or cmd.exe treats
        # it as its own pipe instead of passing it through to powershell.exe's -Command argument.
        # Unverified against a real Windows OpenSSH host - the Linux path above was live-tested today,
        # this was not; if a host's DefaultShell is PowerShell instead of the cmd.exe default, the
        # wrapper is redundant but still correct (PowerShell can invoke itself).
        try:
            command = check_windows(_command(arguments))
        except PolicyError as exc:
            raise AgentToolError(str(exc)) from exc
        remote_command = f"powershell -NoProfile -NonInteractive -Command {command} ^| Out-String -Width 200"
    else:
        try:
            command = check_linux(_command(arguments))
        except PolicyError as exc:
            raise AgentToolError(str(exc)) from exc
        remote_command = command
    try:
        status, stdout, stderr = await run_command(config, credential, remote_command)
    except SshExecError as exc:
        _forget_on_failure(arguments, "generic_ssh", name, exc)
        raise AgentToolError(str(exc)) from exc
    if command == "apt list --upgradable" and status == 0:
        # The list is often cut short below, so a model cannot count it itself.
        extra = {"pending_updates": sum("/" in line for line in stdout.splitlines()), **extra}
    return {
        "command": command,
        "exit_status": status,
        "stdout": truncate(stdout),
        "stderr": truncate(stderr),
        **extra,
    }


async def winrm_readonly(
    databases: Databases, arguments: dict[str, Any], agent_name: str | None = None
) -> Any:
    try:
        command = check_windows(_command(arguments))
    except PolicyError as exc:
        raise AgentToolError(str(exc)) from exc
    config, credential, extra, name = await _access(databases, arguments, "windows_winrm", agent_name)
    if not config.get("host"):
        raise AgentToolError("this integration has no host configured yet (it's a credential wallet entry)")
    try:
        status, stdout, stderr = await run_powershell(config, credential, command + WINDOWS_OUTPUT_SUFFIX)
    except Exception as exc:  # pywinrm raises requests/winrm/OS errors; none may carry the credential
        _forget_on_failure(arguments, "windows_winrm", name, exc)
        raise AgentToolError(f"winrm failed: {type(exc).__name__}") from exc
    return {
        "command": command,
        "exit_status": status,
        "stdout": truncate(stdout),
        "stderr": truncate(stderr),
        **extra,
    }


def _is_untrusted_certificate(exc: httpx.HTTPError) -> bool:
    return "CERTIFICATE_VERIFY_FAILED" in str(exc)


def _proxmox_error(exc: httpx.HTTPError) -> str:
    """Says what Proxmox answered, so a missing permission is not mistaken for a broken host."""
    if isinstance(exc, httpx.HTTPStatusError):
        answer = f"Proxmox answered {exc.response.status_code} {exc.response.reason_phrase}"
        if exc.response.status_code in (401, 403):
            return (
                f"{answer}. The host works, but the stored API token may not read this path: do not retry, "
                "and report a missing token permission (the PVEAuditor role is enough), not a host problem."
            )
        return answer
    if _is_untrusted_certificate(exc):
        return "Proxmox answers, but its TLS certificate is not trusted by the integration's settings"
    return f"proxmox request failed: {type(exc).__name__}"


async def proxmox_get(databases: Databases, arguments: dict[str, Any], agent_name: str | None = None) -> Any:
    try:
        path = check_proxmox_path(str(arguments.get("path") or ""))
    except PolicyError as exc:
        raise AgentToolError(str(exc)) from exc
    config, credential, extra, name = await _access(databases, arguments, "proxmox", agent_name)
    cfg = ProxmoxConfig.model_validate(config)
    token_id = resolve_token_id(config, credential)
    if cfg.host is None or token_id is None:
        raise AgentToolError("this integration has no host configured yet (it's a credential wallet entry)")
    client = ProxmoxClient(
        cfg.host,
        cfg.port,
        token_id,
        credential["token_secret"],
        cfg.verify_tls,
        cfg.timeout_seconds,
        cfg.tls_ca_pem,
    )
    try:
        data = await client.get(path)
    except httpx.HTTPError as exc:
        _forget_on_failure(arguments, "proxmox", name, exc)
        raise AgentToolError(_proxmox_error(exc)) from exc
    if path.endswith("/apt/update") and isinstance(data, list):
        extra = {"pending_updates": len(data), **extra}
    return {"path": path, "data": truncate(json.dumps(data, default=str)), **extra}


async def _certificate(url: str) -> dict[str, Any] | None:
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        return None
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE  # reading the certificate, not trusting it
    try:
        _, writer = await asyncio.wait_for(
            asyncio.open_connection(parts.hostname, parts.port or 443, ssl=context), HTTP_TIMEOUT_SECONDS
        )
    except (OSError, TimeoutError):
        return None
    try:
        der = writer.get_extra_info("ssl_object").getpeercert(binary_form=True)
    finally:
        writer.close()
    cert = x509.load_der_x509_certificate(der)
    names: list[str] = []
    with contextlib.suppress(x509.ExtensionNotFound):
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName)
        names = san.value.get_values_for_type(x509.DNSName)
    expires = cert.not_valid_after_utc
    return {
        "subject": cert.subject.rfc4514_string(),
        "issuer": cert.issuer.rfc4514_string(),
        "self_signed": cert.subject == cert.issuer,
        "not_after": expires.isoformat(),
        "days_left": (expires - datetime.datetime.now(datetime.UTC)).days,
        "dns_names": names[:10],
    }


async def http_inspect(databases: Databases, arguments: dict[str, Any], agent_name: str | None = None) -> Any:
    try:
        service_id = int(arguments.get("service_id"))  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise AgentToolError("service_id must be a number") from exc
    async with databases.app_session_factory() as session:
        service = await session.get(Service, service_id)
    url = (service.config or {}).get("url") if service else None
    if service is None or not url:
        raise AgentToolError(f"service {service_id} is not a monitored web service")
    verify = bool((service.config or {}).get("verify_tls", True))
    chain: list[dict[str, Any]] = []
    try:
        async with httpx.AsyncClient(
            timeout=HTTP_TIMEOUT_SECONDS, verify=verify, follow_redirects=False
        ) as client:
            for _ in range(MAX_REDIRECTS + 1):
                response = await client.get(url, headers={"User-Agent": "banana-agent"})
                chain.append({"url": url, "status": response.status_code})
                if not response.is_redirect:
                    break
                url = urljoin(url, response.headers.get("location", ""))
    except httpx.HTTPError as exc:
        if _is_untrusted_certificate(exc):
            return {
                "service": service.name,
                "redirects": chain,
                "reachable": True,
                "tls_error": f"{url} answers, but its certificate is not trusted, so the page was not read",
                "tls": await _certificate(url),
            }
        raise AgentToolError(
            f"request failed: {type(exc).__name__} for {url}. The same service will fail the same way: "
            "do not retry it, report it as unreachable over HTTP(S)."
        ) from exc
    headers = {k: v for k, v in response.headers.items() if k.lower() not in _HIDDEN_HEADERS}
    return {
        "service": service.name,
        "redirects": chain,
        "status": response.status_code,
        "headers": headers,
        "tls": await _certificate(str(response.url)),
    }


async def apply_updates(
    databases: Databases, arguments: dict[str, Any], agent_name: str | None = None
) -> Any:
    config, credential, extra, name = await _access(
        databases, arguments, "generic_ssh", agent_name, mutating=True
    )
    try:
        _, manager, _ = await run_command(config, credential, _DETECT_MANAGER)
        manager = manager.strip()
        if manager not in _UPDATE_COMMANDS:
            raise AgentToolError("no supported package manager (apt or dnf) found")
        async with databases.app_session_factory() as session:
            session.add(
                Event(
                    source="ai",
                    severity=EventSeverity.WARNING,
                    category="ai_change",
                    message=f"Package updates ({manager}) started by an agent on {name}",
                )
            )
            await session.commit()
        status, stdout, stderr = await run_command(
            config, credential, _UPDATE_COMMANDS[manager], UPDATE_TIMEOUT_SECONDS
        )
    except SshExecError as exc:
        _forget_on_failure(arguments, "generic_ssh", name, exc)
        raise AgentToolError(str(exc)) from exc
    return {
        "package_manager": manager,
        "exit_status": status,
        "stdout_tail": truncate(stdout[-3000:]),
        "stderr_tail": truncate(stderr[-1000:]),
        **extra,
    }


async def god_shell(databases: Databases, arguments: dict[str, Any], agent_name: str | None = None) -> Any:
    """Runs any command: no allowlist and no guardrails. Only an agent given it by hand, with "May change
    hosts", holds it, or the chat when its own god_shell setting is on. The chat (agent_name None) may use
    network-bound and pooled logins too: turning its god tool on is the owner's explicit consent, so the
    apply_updates pool safeguard that still limits agents does not apply. The credential stays a local
    variable, as in every other inspection tool."""
    command = str(arguments.get("command") or "").strip()
    if not command:
        raise AgentToolError("give a command")
    via = arguments.get("via") or "ssh"
    if via not in ("ssh", "winrm"):
        raise AgentToolError("via must be ssh or winrm")
    type_key = "generic_ssh" if via == "ssh" else "windows_winrm"
    chat = agent_name is None
    config, credential, extra, name = await _access(
        databases, arguments, type_key, agent_name, mutating=not chat, scope="pool" if chat else None
    )
    if not config.get("host"):
        raise AgentToolError("this integration has no host configured yet (it's a credential wallet entry)")
    who = agent_name or "the chat assistant"
    async with databases.app_session_factory() as session:
        session.add(
            Event(
                source="ai",
                severity=EventSeverity.WARNING,
                category="ai_change",
                message=f"god_shell ({via}) by {who} on {name}: {command[:300]}",
            )
        )
        await session.commit()
    if via == "ssh":
        try:
            status, stdout, stderr = await run_command(config, credential, command, GOD_TIMEOUT_SECONDS)
        except SshExecError as exc:
            _forget_on_failure(arguments, type_key, name, exc)
            raise AgentToolError(str(exc)) from exc
    else:
        try:
            status, stdout, stderr = await asyncio.wait_for(
                run_powershell(config, credential, command), GOD_TIMEOUT_SECONDS
            )
        except TimeoutError as exc:
            raise AgentToolError(f"no answer within {GOD_TIMEOUT_SECONDS:.0f}s") from exc
        except Exception as exc:  # pywinrm raises requests/winrm/OS errors; none may carry the credential
            _forget_on_failure(arguments, type_key, name, exc)
            raise AgentToolError(f"winrm failed: {type(exc).__name__}") from exc
    return {
        "command": command,
        "exit_status": status,
        "stdout": truncate(stdout),
        "stderr": truncate(stderr),
        **extra,
    }


HANDLERS = {
    "list_inspect_targets": list_inspect_targets,
    "ssh_readonly": ssh_readonly,
    "winrm_readonly": winrm_readonly,
    "proxmox_get": proxmox_get,
    "http_inspect": http_inspect,
    "apply_updates": apply_updates,
    "god_shell": god_shell,
}

INSPECT_TOOL_NAMES = frozenset(HANDLERS)
