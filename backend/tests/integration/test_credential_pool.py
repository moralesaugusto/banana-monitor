import asyncio
import base64
import json
from collections.abc import AsyncIterator

import asyncssh
import pytest
from sqlalchemy import select

from app.credentials.crypto import get_secret_box
from app.credentials.models import CredentialsBase
from app.credentials.service import CredentialService
from app.db.session import get_databases
from app.domain.bootstrap import (
    ensure_default_ai_mode_settings,
    ensure_default_discovery_settings,
    ensure_default_site,
)
from app.domain.enums import CredentialType, DeviceType, ServiceType
from app.domain.models import AiAgent, Device, Event, Integration, Service, SshHostKey
from app.domain.models import Base as AppBase
from app.integrations.generic_ssh import hostkey
from app.llm import agent_tools, credential_pool, inspect_tools
from app.llm.tool_base import AgentToolError

GOOD = "the-good-password"
BAD = "a-wrong-password"
attempts: list[str] = []


async def _handle(process: asyncssh.SSHServerProcess) -> None:
    process.stdout.write("Linux lab\n")
    process.exit(0)


class _PasswordServer(asyncssh.SSHServer):
    def begin_auth(self, username: str) -> bool:
        return True

    def password_auth_supported(self) -> bool:
        return True

    def validate_password(self, username: str, password: str) -> bool:
        attempts.append(password)
        return password == GOOD


@pytest.fixture
async def ssh_server() -> AsyncIterator[tuple[int, str]]:
    attempts.clear()
    key = asyncssh.generate_private_key("ssh-ed25519")
    server = await asyncssh.listen(
        "127.0.0.1", 0, server_factory=_PasswordServer, server_host_keys=[key], process_factory=_handle
    )
    yield server.sockets[0].getsockname()[1], hostkey.key_line(key)
    server.close()
    await server.wait_closed()


@pytest.fixture
async def databases():
    dbs = get_databases()
    async with dbs.app_engine.begin() as conn:
        await conn.run_sync(AppBase.metadata.create_all)
    async with dbs.credentials_engine.begin() as conn:
        await conn.run_sync(CredentialsBase.metadata.create_all)
    yield dbs
    await dbs.dispose()


async def _credential(dbs, label: str, password: str, *, pool: bool = True) -> int:
    async with dbs.credentials_session_factory() as session:
        credential = await CredentialService(get_secret_box()).create(
            session,
            label,
            CredentialType.SSH_PASSWORD,
            {"username": "banana", "password": password},
            in_agent_pool=pool,
        )
        return credential.id


async def _agent(dbs, scope: str = "pool", ids: list[int] | None = None) -> None:
    async with dbs.app_session_factory() as session:
        session.add(AiAgent(name="bellaco", credential_scope=scope, credential_scope_ids=ids or []))
        await session.commit()


async def _approve_key(dbs, port: int, line: str) -> None:
    async with dbs.app_session_factory() as session:
        session.add(
            SshHostKey(
                host="127.0.0.1",
                port=port,
                public_key=line,
                fingerprint=hostkey.fingerprint(line),
                approved=True,
            )
        )
        await session.commit()


async def _set_flags(dbs, **flags: bool) -> None:
    async with dbs.app_session_factory() as session:
        settings = await ensure_default_ai_mode_settings(session)
        for name, value in flags.items():
            setattr(settings, name, value)
        await session.commit()


async def _require_host_key_approval(dbs) -> None:
    async with dbs.app_session_factory() as session:
        (await ensure_default_discovery_settings(session)).ssh_hostkey_approval = True
        await session.commit()


async def _call(dbs, port: int, name: str = "ssh_readonly", **extra):
    arguments = {"host": "127.0.0.1", "port": port, "command": "uname -a", **extra}
    return await agent_tools.dispatch(dbs, name, arguments, agent_name="bellaco")


async def test_pool_tries_credentials_until_one_is_accepted(databases, ssh_server) -> None:
    port, line = ssh_server
    await _credential(databases, "wrong", BAD)
    await _credential(databases, "right", GOOD)
    await _agent(databases)
    await _approve_key(databases, port, line)

    result = await _call(databases, port)

    assert result["stdout"].startswith("Linux")
    assert result["credential_used"] == {"label": "right", "source": "pool"}
    assert attempts[:2] == [BAD, GOOD]
    assert GOOD not in json.dumps(result)
    async with databases.app_session_factory() as session:
        events = (await session.scalars(select(Event).where(Event.category == "ai_credential_use"))).all()
    assert len(events) == 1 and "right" in events[0].message and GOOD not in events[0].message


async def test_a_host_bound_integration_wins_over_the_pool(databases, ssh_server) -> None:
    port, line = ssh_server
    bound = await _credential(databases, "bound-one", GOOD, pool=False)
    await _credential(databases, "pool-one", GOOD)
    await _agent(databases)
    async with databases.app_session_factory() as session:
        site = await ensure_default_site(session)
        device = Device(
            site_id=site.id, display_name="lab", primary_ip="127.0.0.1", device_type=DeviceType.LINUX
        )
        session.add(device)
        await session.flush()
        session.add(
            Integration(
                integration_type="generic_ssh",
                name="lab ssh",
                config={"device_id": device.id, "host": "127.0.0.1", "port": port, "host_key": line},
                credential_id=bound,
            )
        )
        await session.commit()

    result = await _call(databases, port)

    assert result["credential_used"] == {"label": "bound-one", "source": "host-bound"}


async def test_host_bound_only_agents_do_not_use_the_pool(databases, ssh_server) -> None:
    port, line = ssh_server
    await _credential(databases, "pool-one", GOOD)
    await _agent(databases, scope="bound")
    await _approve_key(databases, port, line)

    with pytest.raises(AgentToolError, match="no stored credential may be used"):
        await _call(databases, port)
    assert attempts == []


async def test_selected_agents_only_use_the_ticked_credentials(databases, ssh_server) -> None:
    port, line = ssh_server
    await _credential(databases, "not-ticked", GOOD)
    ticked = await _credential(databases, "ticked", GOOD, pool=False)
    await _agent(databases, scope="selected", ids=[ticked])
    await _approve_key(databases, port, line)

    result = await _call(databases, port)

    assert result["credential_used"]["label"] == "ticked"


async def test_an_unapproved_ssh_host_key_stops_before_any_password_is_sent(databases, ssh_server) -> None:
    port, _ = ssh_server
    await _credential(databases, "right", GOOD)
    await _agent(databases)
    await _require_host_key_approval(databases)

    with pytest.raises(AgentToolError, match="not approved"):
        await _call(databases, port)
    assert attempts == []


async def test_relaxing_the_host_key_safeguard_trusts_an_unseen_key_and_says_so(
    databases, ssh_server
) -> None:
    port, _ = ssh_server
    await _credential(databases, "right", GOOD)
    await _agent(databases)
    await _require_host_key_approval(databases)
    await _set_flags(databases, cred_trust_new_host_keys=True)

    result = await _call(databases, port)

    assert result["credential_used"]["label"] == "right"
    assert result["safeguards_relaxed"] == ["an unseen SSH host key is trusted on first use"]


async def test_attempts_are_capped_per_host_unless_the_safeguard_is_relaxed(
    databases, ssh_server, monkeypatch: pytest.MonkeyPatch
) -> None:
    port, line = ssh_server
    monkeypatch.setattr(credential_pool, "MAX_ATTEMPTS_PER_HOST", 2)
    for index in range(3):
        await _credential(databases, f"bad-{index}", BAD)
    await _credential(databases, "right", GOOD)
    await _agent(databases)
    await _approve_key(databases, port, line)

    with pytest.raises(AgentToolError, match="stopped to avoid locking an account"):
        await _call(databases, port)
    assert attempts == [BAD, BAD]

    await _set_flags(databases, cred_no_attempt_limit=True)
    credential_pool.clear_memory()
    result = await _call(databases, port)
    assert result["credential_used"]["label"] == "right"


async def test_apply_updates_does_not_use_pool_credentials_by_default(databases, ssh_server) -> None:
    port, line = ssh_server
    await _credential(databases, "right", GOOD)
    await _agent(databases)
    await _approve_key(databases, port, line)

    with pytest.raises(AgentToolError, match="no stored credential may be used"):
        await agent_tools.dispatch(
            databases, "apply_updates", {"host": "127.0.0.1", "port": port}, agent_name="bellaco"
        )
    assert attempts == []


@pytest.mark.parametrize("scope", [None, "bound", "pool", "selected"])
async def test_the_god_tool_always_uses_pooled_logins(databases, ssh_server, scope: str | None) -> None:
    # None is the chat, which has no agent row. cred_pool_for_updates is off, its default.
    port, line = ssh_server
    await _credential(databases, "right", GOOD)
    await _approve_key(databases, port, line)
    if scope:
        await _agent(databases, scope=scope)
    arguments = {"host": "127.0.0.1", "port": port, "command": "id"}

    result = await inspect_tools.god_shell(databases, arguments, "bellaco" if scope else None)

    assert result["stdout"].startswith("Linux")
    assert result["credential_used"] == {"label": "right", "source": "pool"}
    assert GOOD not in json.dumps(result)


async def test_the_god_tool_keeps_the_credentials_selected_for_the_agent(databases, ssh_server) -> None:
    port, line = ssh_server
    chosen = await _credential(databases, "chosen", GOOD, pool=False)
    await _approve_key(databases, port, line)
    await _agent(databases, scope="selected", ids=[chosen])
    arguments = {"host": "127.0.0.1", "port": port, "command": "id"}

    result = await inspect_tools.god_shell(databases, arguments, "bellaco")
    assert result["credential_used"]["label"] == "chosen"


async def test_winrm_without_a_port_falls_back_to_the_default_windows_listener(
    databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _http_credential(databases, "windows", CredentialType.BASIC_AUTH, _ba(GOOD))
    probed: list[int] = []

    async def answers(ip: str, port: int) -> bool:
        return port == 5985

    async def probe(type_key: str, ip: str, port: int, credential: dict) -> bool:
        probed.append(port)
        return True

    monkeypatch.setattr(credential_pool, "_port_answers", answers)
    monkeypatch.setattr(credential_pool, "_probe", probe)
    found = await credential_pool.resolve(databases, None, "windows_winrm", "127.0.0.1", scope="pool")
    assert probed == [5985] and found.config["port"] == 5985

    with pytest.raises(AgentToolError, match="127.0.0.1:5986 does not answer"):
        await credential_pool.resolve(databases, None, "windows_winrm", "127.0.0.1", port=5986, scope="pool")


async def test_refused_ssh_on_a_windows_host_points_to_winrm(
    databases, ssh_server, monkeypatch: pytest.MonkeyPatch
) -> None:
    port, line = ssh_server
    await _credential(databases, "wrong", BAD)
    await _agent(databases)
    await _approve_key(databases, port, line)

    async def answers(ip: str, asked: int) -> bool:
        return asked in (port, 5985)

    monkeypatch.setattr(credential_pool, "_port_answers", answers)
    with pytest.raises(AgentToolError, match="was accepted by 127.0.0.1. It answers on WinRM"):
        await _call(databases, port)
    with pytest.raises(AgentToolError, match="were not tried. It answers on WinRM"):
        await _call(databases, port + 1)


async def test_a_host_outside_the_inventory_needs_the_safeguard_relaxed(databases) -> None:
    async with databases.app_session_factory() as session:
        settings = await ensure_default_ai_mode_settings(session)
    with pytest.raises(AgentToolError, match="not a known device"):
        await credential_pool._check_scope(databases, "10.9.9.9", None, settings)

    settings.cred_allow_unlisted_hosts = True
    assert await credential_pool._check_scope(databases, "10.9.9.9", None, settings) == (None, False)

    with pytest.raises(AgentToolError, match="public address"):
        await credential_pool._check_scope(databases, "8.8.8.8", None, settings)


async def test_list_inspect_targets_names_pool_credentials_but_never_secrets(databases) -> None:
    await _credential(databases, "in-pool", GOOD)
    await _credential(databases, "not-in-pool", GOOD, pool=False)
    await _agent(databases)

    result = await agent_tools.dispatch(databases, "list_inspect_targets", {}, agent_name="bellaco")

    assert result["credential_pool"] == {
        "scope": "pool",
        "credentials": [{"label": "in-pool", "credential_type": "ssh_password"}],
    }


async def test_pool_hosts_lists_ssh_and_winrm_hosts_without_an_integration(databases) -> None:
    async with databases.app_session_factory() as session:
        site = await ensure_default_site(session)
        linux, windows, bound = (
            Device(site_id=site.id, display_name=name, primary_ip=ip, device_type=DeviceType.LINUX)
            for name, ip in (("linux", "10.0.0.5"), ("windows", "10.0.0.6"), ("bound", "10.0.0.7"))
        )
        session.add_all([linux, windows, bound])
        await session.flush()
        session.add_all(
            [
                Service(device_id=linux.id, name="ssh", service_type=ServiceType.TCP, port=22),
                Service(device_id=linux.id, name="web", service_type=ServiceType.TCP, port=80),
                Service(device_id=windows.id, name="winrm", service_type=ServiceType.TCP, port=5985),
                Service(device_id=bound.id, name="ssh", service_type=ServiceType.TCP, port=22),
                Integration(
                    integration_type="generic_ssh",
                    name="bound",
                    config={"host": "10.0.0.7", "device_id": bound.id},
                    credential_id=99,
                ),
            ]
        )
        await session.commit()

    await _agent(databases, scope="bound")
    result = await agent_tools.dispatch(databases, "list_inspect_targets", {}, agent_name="bellaco")
    assert result["pool_hosts"] == []

    async with databases.app_session_factory() as session:
        agent = await session.scalar(select(AiAgent).where(AiAgent.name == "bellaco"))
        agent.credential_scope = "pool"
        await session.commit()
    result = await agent_tools.dispatch(databases, "list_inspect_targets", {}, agent_name="bellaco")
    assert result["pool_hosts"] == [
        {"host": "10.0.0.5", "device": "linux", "via": "ssh", "port": 22},
        {"host": "10.0.0.6", "device": "windows", "via": "winrm", "port": 5985},
    ]


# --- submit_http_form with stored credentials -------------------------------------------------


def _basic_header(user: str, password: str) -> str:
    return "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()


def _ba(password: str) -> dict[str, str]:
    return {"username": "admin", "password": password}


async def _http_credential(dbs, label, credential_type, secret, *, pool=True) -> int:
    async with dbs.credentials_session_factory() as session:
        credential = await CredentialService(get_secret_box()).create(
            session, label, credential_type, secret, in_agent_pool=pool
        )
        return credential.id


async def _http_server(accept: str | None):
    """A loopback HTTP server that answers 200 only when the request's Authorization header equals
    `accept` (None accepts nothing), and records every Authorization header it saw."""
    seen: list[str | None] = []

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        head = (await reader.readuntil(b"\r\n\r\n")).decode()
        auth = None
        for line in head.split("\r\n"):
            if line.lower().startswith("authorization:"):
                auth = line.split(":", 1)[1].strip()
        seen.append(auth)
        if accept is not None and auth == accept:
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok")
        else:
            writer.write(b"HTTP/1.1 401 Unauthorized\r\nContent-Length: 0\r\n\r\n")
        await writer.drain()
        writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    return server, server.sockets[0].getsockname()[1], seen


async def _submit(dbs, port: int, **extra):
    arguments = {"target": "127.0.0.1", "port": port, "method": "GET", **extra}
    return await agent_tools.dispatch(
        dbs, "submit_http_form", arguments, enabled=["submit_http_form"], agent_name="bellaco"
    )


async def test_http_pool_tries_basic_auth_until_accepted_and_reports_the_label(databases) -> None:
    credential_pool.clear_memory()
    await _http_credential(databases, "wrong", CredentialType.BASIC_AUTH, _ba(BAD))
    await _http_credential(databases, "right", CredentialType.BASIC_AUTH, _ba(GOOD))
    await _agent(databases)
    server, port, seen = await _http_server(_basic_header("admin", GOOD))
    try:
        result = await _submit(databases, port, use_stored_credentials=True)
    finally:
        server.close()
        await server.wait_closed()

    assert result["status"] == 200
    assert result["credential"] == "right"
    assert result["credential_source"] == "pool"
    # the wrong credential was sent first (lower id), got a 401, then the right one was accepted
    assert seen == [_basic_header("admin", BAD), _basic_header("admin", GOOD)]
    assert GOOD not in str(result)  # the secret itself never comes back


async def test_http_pool_uses_a_bearer_token(databases) -> None:
    credential_pool.clear_memory()
    await _http_credential(databases, "api", CredentialType.API_TOKEN, {"token": "s3cr3t"})
    await _agent(databases)
    server, port, seen = await _http_server("Bearer s3cr3t")
    try:
        result = await _submit(databases, port, use_stored_credentials=True)
    finally:
        server.close()
        await server.wait_closed()

    assert result["status"] == 200
    assert result["credential"] == "api"
    assert seen == ["Bearer s3cr3t"]


async def test_http_skips_a_token_that_cannot_form_a_bearer_header_without_counting_it(databases) -> None:
    credential_pool.clear_memory()
    # A Proxmox-shaped api_token (token_id/token_secret) cannot become a bearer header - it must be
    # skipped silently, not sent and not counted as a rejected attempt.
    await _http_credential(
        databases, "proxmox", CredentialType.API_TOKEN, {"token_id": "x", "token_secret": "y"}
    )
    await _http_credential(databases, "api", CredentialType.API_TOKEN, {"token": "good"})
    await _agent(databases)
    server, port, seen = await _http_server("Bearer good")
    try:
        result = await _submit(databases, port, use_stored_credentials=True)
    finally:
        server.close()
        await server.wait_closed()

    assert result["credential"] == "api"
    assert seen == ["Bearer good"]  # the proxmox token sent no request at all


async def test_http_attempt_cap_stops_a_run(databases, monkeypatch: pytest.MonkeyPatch) -> None:
    credential_pool.clear_memory()
    monkeypatch.setattr(credential_pool, "MAX_ATTEMPTS_PER_HOST", 2)
    for index in range(3):
        await _http_credential(
            databases, f"bad-{index}", CredentialType.BASIC_AUTH, _ba(BAD)
        )
    await _agent(databases)
    server, port, seen = await _http_server(None)
    try:
        with pytest.raises(AgentToolError, match="stopped to avoid locking an account"):
            await _submit(databases, port, use_stored_credentials=True)
    finally:
        server.close()
        await server.wait_closed()

    assert len([s for s in seen if s]) == 2


async def test_http_without_the_flag_sends_no_stored_credential(databases) -> None:
    credential_pool.clear_memory()
    await _http_credential(databases, "right", CredentialType.BASIC_AUTH, _ba(GOOD))
    await _agent(databases)
    server, port, seen = await _http_server(_basic_header("admin", GOOD))
    try:
        result = await _submit(databases, port)
    finally:
        server.close()
        await server.wait_closed()

    assert "credential" not in result
    assert seen == [None]  # no Authorization header was sent
