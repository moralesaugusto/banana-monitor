# ruff: noqa: E501 - data tables read better on long lines
"""Fills an EMPTY, running install with invented data, for screenshots and the example report.

Start the server with its own BANANA_DATA_DIR first, then run this with the same environment. Services are
read by the scheduler at startup only, so nothing invented is polled until a restart."""

import asyncio
import datetime
import random
import sys
from pathlib import Path

from sqlalchemy import select

from app.db.session import get_databases
from app.domain.bootstrap import ensure_default_site
from app.domain.enums import (
    AlertConditionType,
    AlertSeverity,
    AlertState,
    CandidateType,
    DeviceType,
    EntityType,
    EventSeverity,
    HealthStatus,
    ServiceType,
)
from app.domain.metrics_models import CheckResult
from app.domain.models import (
    AiRun,
    AiRunStep,
    AlertRule,
    AlertStateRow,
    Device,
    DeviceAddress,
    DiscoveredCandidate,
    Event,
    HostFinding,
    Network,
    Service,
    utcnow,
)
from app.reports.run_report import _network_markdown, collect_scopes, save_run_reports

UP, DOWN, DEGRADED = HealthStatus.UP, HealthStatus.DOWN, HealthStatus.DEGRADED
EXAMPLE_REPORT = Path(__file__).resolve().parents[2] / "frontend" / "src" / "content" / "exampleReport.md"

# name, last octet, type, status, MAC prefix, services (name, type, port, product, status, latency ms)
Port = tuple[str, ServiceType, int, str, HealthStatus, float]
HTTP, HTTPS, TCP = ServiceType.HTTP, ServiceType.HTTPS, ServiceType.TCP
DEVICES: list[tuple[str, int, DeviceType, HealthStatus, str, list[Port]]] = [
    ("edge-router", 1, DeviceType.NETWORK_EQUIPMENT, UP, "50:C7:BF", [("Router admin", HTTPS, 443, "lighttpd 1.4", UP, 14)]),
    ("pve-01", 5, DeviceType.PROXMOX_NODE, UP, "3C:EC:EF", [
        ("Proxmox web", HTTPS, 8006, "Proxmox VE 9.1", UP, 22), ("pve-01 SSH", TCP, 22, "OpenSSH 10.0", UP, 3)]),
    ("nas", 10, DeviceType.LINUX, UP, "00:11:32", [
        ("NAS web", HTTPS, 5001, "nginx 1.26", UP, 41), ("File shares", TCP, 445, "Samba 4.21", UP, 5)]),
    ("dns-01", 12, DeviceType.LINUX, UP, "BC:24:11", [("AdGuard Home", HTTP, 3000, "AdGuard Home", UP, 9)]),
    ("media", 20, DeviceType.LINUX, UP, "BC:24:11", [("Jellyfin", HTTP, 8096, "Jellyfin 10.10", UP, 187)]),
    ("web-legacy", 31, DeviceType.LINUX, DEGRADED, "BC:24:11", [
        ("Intranet", HTTP, 80, "Apache 2.4.49", UP, 320), ("web-legacy FTP", TCP, 21, "vsftpd 3.0", DOWN, 0)]),
    ("home-assistant", 40, DeviceType.LINUX, UP, "DC:A6:32", [("Home Assistant", HTTP, 8123, "aiohttp", UP, 64)]),
    ("backup", 50, DeviceType.LINUX, DOWN, "BC:24:11", [("Backup server", HTTPS, 8007, "Proxmox Backup", DOWN, 0)]),
]
UNNAMED = [(61, "24:5A:4C", "SW-24G-Lobby"), (62, "50:C7:BF", "Login"), (77, "A4:83:E7", "")]

FINDINGS = [
    ("web-legacy", "vulnerability", "critical", "Apache 2.4.49 is open to path traversal (CVE-2021-41773)",
     "The server reports version 2.4.49. Update to a current 2.4 release.", "bellaco"),
    ("web-legacy", "incident", "high", "312 failed SSH logins for root in 24 hours",
     "All from one internal address. No successful login followed.", "sinverguenza"),
    ("backup", "performance", "high", "Backups stopped: the host is down", "Last successful backup was 3 days ago.", "bellaco"),
    ("nas", "performance", "medium", "Volume 1 is 91% full", "At the current growth it is full in about 3 weeks.", "bellaco"),
    ("pve-01", "patch", "medium", "14 pending updates", "3 of them are security updates. A reboot is needed after the kernel update.", "bellaco"),
    ("edge-router", "vulnerability", "low", "Admin page offers TLS 1.0", "Turn off TLS 1.0 and 1.1.", "bellaco"),
    ("dns-01", "patch", "info", "Up to date", "", "bellaco"),
    ("media", "patch", "info", "Up to date", "", "bellaco"),
    ("pve-01", "os", "info", "Proxmox VE 9.1 (Debian 13)", "", "bellaco"),
    ("nas", "os", "info", "Debian 12", "", "bellaco"),
    ("dns-01", "os", "info", "Debian 13", "", "bellaco"),
    ("media", "os", "info", "Ubuntu 24.04", "", "bellaco"),
    ("web-legacy", "os", "info", "CentOS 7 (no longer supported)", "", "bellaco"),
]

NARRATIVE = """Fix web-legacy first. Its Apache version has a known critical hole, and something inside the network is
guessing its root password. Update Apache or take port 80 offline today, and find out which machine is behind the failed logins.

Then bring the backup host back, because nothing has been backed up for 3 days. The updates on pve-01 and the space on the NAS can wait until this week.

This run could not see inside home-assistant, so it may have problems nobody has found."""


async def main() -> None:
    random.seed(7)
    now = utcnow()
    databases = get_databases()
    async with databases.app_session_factory() as session:
        if await session.scalar(select(Network.id).limit(1)) is not None:
            sys.exit("This install already has data; use an empty one.")
        site = await ensure_default_site(session)
        network = Network(site_id=site.id, name="Office LAN", cidr="192.168.50.0/24")
        session.add(network)
        await session.flush()

        def device(name: str, octet: int, kind: DeviceType, status: HealthStatus, mac: str) -> Device:
            ip = f"192.168.50.{octet}"
            return Device(
                site_id=site.id, network_id=network.id, display_name=name, primary_ip=ip, device_type=kind,
                status=status, managed=True, last_seen_at=now - datetime.timedelta(days=3 * (status is DOWN)),
                addresses=[DeviceAddress(ip_address=ip, mac_address=f"{mac}:10:20:{octet:02X}", is_primary=True)],
            )

        devices: dict[str, Device] = {}
        for name, octet, kind, status, mac, ports in DEVICES:
            devices[name] = device(name, octet, kind, status, mac)
            session.add(devices[name])
            await session.flush()
            for label, service_type, port, product, service_status, _ in ports:
                session.add(
                    Service(
                        device_id=devices[name].id, name=label, service_type=service_type, port=port,
                        config={"host": devices[name].primary_ip, "port": port}, status=service_status,
                        last_checked_at=now, fingerprint={"product": product},
                    )
                )
        for octet, mac, title in UNNAMED:
            unnamed = device(f"192.168.50.{octet}", octet, DeviceType.OTHER, UP, mac)
            session.add(unnamed)
            for port in (80, 443) if title else (62078,):
                web = {"http": {"title": title}} if title else {}
                session.add(
                    DiscoveredCandidate(
                        candidate_type=CandidateType.SERVICE, discovered_via="network_scan", network_id=network.id,
                        fingerprint=f"192.168.50.{octet}:{port}:tcp", times_seen=3,
                        raw_attributes={
                            "ip": f"192.168.50.{octet}", "port": port,
                            "protocol": {80: "http", 443: "https"}.get(port, "tcp"), **web,
                        },
                    )
                )

        rule = AlertRule(
            name="Device down", severity=AlertSeverity.CRITICAL, condition_type=AlertConditionType.DEVICE_DOWN,
            parameters={"staleness_seconds": 300, "for_duration_seconds": 60},
        )
        session.add(rule)
        await session.flush()
        session.add(
            AlertStateRow(
                alert_rule_id=rule.id, entity_type=EntityType.DEVICE, entity_id=devices["backup"].id,
                state=AlertState.FIRING, state_changed_at=now - datetime.timedelta(days=3),
            )
        )
        for minutes, severity, message in (
            (2, EventSeverity.INFO, "AI run #2 finished: 1 critical and 2 high findings"),
            (34, EventSeverity.WARNING, "Service web-legacy FTP is down"),
            (51, EventSeverity.INFO, "Discovered 3 new devices on Office LAN"),
            (4300, EventSeverity.ERROR, "Alert firing: Device down (backup)"),
        ):
            ts = now - datetime.timedelta(minutes=minutes)
            session.add(Event(ts=ts, source="demo", severity=severity, category="status", message=message))

        snapshot = {"entry_agent": "discoverer"}
        targets = [d.primary_ip or "" for d in devices.values()]
        runs = [
            AiRun(
                started_at=now - datetime.timedelta(minutes=start), finished_at=now - datetime.timedelta(minutes=end),
                status="running", targets=targets, model="qwen3:8b", settings_snapshot=snapshot,
                prompt_tokens=prompt, completion_tokens=completion, started_by="schedule", stop_reason=stop,
            )
            for start, end, prompt, completion, stop in ((122, 92, 388_210, 9_412, "time_limit"), (23, 2, 301_540, 8_077, None))
        ]
        session.add_all(runs)
        await session.flush()
        for run in runs:
            inside = [devices[n].primary_ip for n in ("pve-01", "nas", "dns-01", "media", "web-legacy")]
            calls = [("banana", "host_facts", {"ip": ip}) for ip in inside]
            calls += [("discoverer", "scan_host", {"targets": targets})]
            calls += [("bellaco", "ssh_readonly", {"host": ip, "command": "df -h"}) for ip in inside]
            calls += [("sinverguenza", "ssh_readonly", {"host": ip, "command": "last -n 20"}) for ip in inside]
            calls += [("reporter", "save_report", {})]
            for idx, (agent, tool, request) in enumerate(calls):
                session.add(
                    AiRunStep(
                        run_id=run.id, idx=idx, kind="tool", name=tool, agent=agent, request=request,
                        response={"stdout": "ok"}, duration_ms=random.randint(300, 9000),
                    )
                )
        for name, finding, level, title, detail, source in FINDINGS:
            host = devices[name]
            session.add(
                HostFinding(
                    run_id=runs[-1].id, device_id=host.id, ip=host.primary_ip or "", kind=finding, severity=level,
                    title=title, detail=detail, source=source, observed_at=now - datetime.timedelta(minutes=9),
                )
            )
        run_id = runs[-1].id
        await session.commit()

    scopes = await collect_scopes(databases, run_id)
    EXAMPLE_REPORT.parent.mkdir(exist_ok=True)
    EXAMPLE_REPORT.write_text(_network_markdown(scopes[0], None, NARRATIVE, []))
    await save_run_reports(databases, run_id, scopes, NARRATIVE, [])

    async with databases.app_session_factory() as session:
        for finished in await session.scalars(select(AiRun)):
            finished.status = "done"
        await session.commit()
        stored = list(await session.scalars(select(Service)))
        device_rows = list(await session.scalars(select(Device)))
    latency = {port[0]: port[5] for row in DEVICES for port in row[5]}
    async with databases.metrics_session_factory() as session:
        for step in range(24 * 12):
            ts = now - datetime.timedelta(minutes=5 * step)
            items: list[Service | Device] = [*stored, *device_rows]
            for item in items:
                bad = item.status is DOWN or (step // 12 in (6, 7) and random.random() < 0.4)
                is_service = isinstance(item, Service)
                session.add(
                    CheckResult(
                        entity_type=EntityType.SERVICE if is_service else EntityType.DEVICE, entity_id=item.id, ts=ts,
                        success=not bad,
                        latency_ms=None if bad or not isinstance(item, Service)
                        else latency[item.name] * random.uniform(0.8, 1.2),
                    )
                )
        await session.commit()


if __name__ == "__main__":
    asyncio.run(main())
