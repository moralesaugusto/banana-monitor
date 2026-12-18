import asyncio
import contextlib
from collections.abc import AsyncIterator

import pytest

from app.db.session import get_databases
from app.domain.models import Base as AppBase
from app.llm import agent_tools
from app.llm.tool_base import AgentToolError


@pytest.fixture
async def databases():
    dbs = get_databases()
    async with dbs.app_engine.begin() as conn:
        await conn.run_sync(AppBase.metadata.create_all)
    yield dbs
    await dbs.dispose()


@contextlib.asynccontextmanager
async def _servers() -> AsyncIterator[tuple[int, int]]:
    """A server that speaks first (like SSH) and a plain web server, on loopback."""

    async def ssh(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        writer.write(b"SSH-2.0-OpenSSH_9.6 Ubuntu\r\n")
        await writer.drain()
        writer.close()

    async def web(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        await reader.readuntil(b"\r\n\r\n")
        body = b"<html><title>Router admin</title></html>"
        writer.write(
            b"HTTP/1.1 200 OK\r\nServer: tiny\r\nContent-Length: %d\r\nConnection: close\r\n\r\n%s"
            % (len(body), body)
        )
        await writer.drain()
        writer.close()

    ssh_server = await asyncio.start_server(ssh, "127.0.0.1", 0)
    web_server = await asyncio.start_server(web, "127.0.0.1", 0)
    try:
        yield ssh_server.sockets[0].getsockname()[1], web_server.sockets[0].getsockname()[1]
    finally:
        ssh_server.close()
        web_server.close()


async def test_without_nmap_banana_finds_and_identifies_services_itself(databases, monkeypatch) -> None:
    monkeypatch.setattr(agent_tools.shutil, "which", lambda program: None)
    async with _servers() as (ssh_port, web_port):
        result = await agent_tools.scan_host(
            databases, {"target": "127.0.0.1", "ports": f"{ssh_port},{web_port}"}
        )
    assert result["method"] == "builtin"
    assert result["open_ports"] == sorted([ssh_port, web_port])
    services = {s["port"]: s for s in result["services"]}
    assert services[ssh_port]["identified_by"] == "banner"
    assert services[ssh_port]["banner"].startswith("SSH-2.0-OpenSSH_9.6")
    assert services[web_port]["http"]["title"] == "Router admin"
    assert services[web_port]["service_type"] == "http"


async def test_with_nmap_both_methods_see_the_same_ports_and_nmap_guesses_are_probed(
    databases, monkeypatch
) -> None:
    monkeypatch.setattr(agent_tools.shutil, "which", lambda program: f"/usr/bin/{program}")
    scanned: list[list[int]] = []

    async def fake_scan(ip: str, ports: list[int]) -> list[int]:
        scanned.append(ports)
        return [22, 853, 7001]

    async def fake_fingerprint(ip: str, ports: list[int], tuning: object) -> dict:
        return {
            22: {"name": "ssh", "product": "OpenSSH", "version": "9.6", "method": "probed"},
            853: {"name": "domain", "product": "Unbound", "tunnel": "ssl", "method": "probed"},
            7001: {"name": "afs3-callback", "method": "table"},  # looked up from the port number only
        }

    probed: list[int] = []

    async def fake_probe(ip: str, port: int) -> dict:
        probed.append(port)
        return {"port": port, "identified_by": "probe", "service_type": "https"}

    monkeypatch.setattr(agent_tools.tcp_ports, "scan_ports", fake_scan)
    monkeypatch.setattr(agent_tools.nmap_scan, "fingerprint_services", fake_fingerprint)
    monkeypatch.setattr(agent_tools, "_probe_port", fake_probe)

    result = await agent_tools.scan_host(databases, {"target": "127.0.0.1"})

    assert scanned == [agent_tools.tcp_ports.WIDE_PORTS]  # the same list as without nmap
    assert result["method"] == "nmap" and result["open_ports"] == [22, 853, 7001]
    assert result["services"][0] == {
        "port": 22,
        "identified_by": "nmap",
        "name": "ssh",
        "product": "OpenSSH",
        "version": "9.6",
        "service_type": "tcp",
    }
    assert result["services"][1]["service_type"] == "dns"
    assert probed == [7001]


async def test_nmap_switched_off_in_settings_means_the_builtin_probes(databases, monkeypatch) -> None:
    from app.domain.bootstrap import ensure_default_discovery_settings

    async with databases.app_session_factory() as session:
        (await ensure_default_discovery_settings(session)).nmap_enabled = False
        await session.commit()
    monkeypatch.setattr(agent_tools.shutil, "which", lambda program: f"/usr/bin/{program}")
    async with _servers() as (ssh_port, _):
        result = await agent_tools.scan_host(databases, {"target": "127.0.0.1", "ports": str(ssh_port)})
    assert result["method"] == "builtin" and result["open_ports"] == [ssh_port]


def test_port_lists_are_expanded_and_checked() -> None:
    assert agent_tools._port_list("22,80,8000-8002") == [22, 80, 8000, 8001, 8002]
    assert agent_tools._port_list(None) is None
    for bad in ("22;rm", "0-10", "90-80", "70000"):
        with pytest.raises(AgentToolError):
            agent_tools._port_list(bad)


async def test_scan_host_refuses_a_target_outside_the_networks(databases) -> None:
    with pytest.raises(AgentToolError, match="not inside"):
        await agent_tools.scan_host(databases, {"target": "8.8.8.8"})


def test_a_tool_whose_program_is_missing_is_listed(monkeypatch) -> None:
    monkeypatch.setattr(agent_tools.shutil, "which", lambda program: None if program == "nmap" else "/bin/nc")
    assert agent_tools.tools_missing_a_program() == {"run_nmap"}
