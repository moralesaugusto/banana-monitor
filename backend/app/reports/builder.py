"""Builds the network and services report from the database. The snapshot is plain data; the Markdown
renderer turns it into a report without any model, so a report is always available even when the
Ollama host is down. The reporter agent reads the same snapshot and writes a narrative version."""

import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.db.session import Databases
from app.domain.enums import AlertState, HealthStatus
from app.domain.models import AiAgent, AlertStateRow, Device, HostFinding, Network, Report, Service, utcnow


def _fingerprint_text(fp: dict[str, Any] | None) -> str:
    if not fp:
        return ""
    product = " ".join(str(v) for v in (fp.get("product"), fp.get("version")) if v)
    return product or str(fp.get("name") or fp.get("banner") or "")


SEVERITY_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
MAX_FINDINGS_PER_DEVICE = 30


def _findings_by_ip(rows: list[HostFinding], agent_labels: dict[str, str]) -> dict[str, list[dict[str, Any]]]:
    """The newest record per (host, kind, title), worst severity first. A finding is not dropped when a
    later run does not repeat it: the report shows when it was last observed instead. The exceptions are the
    OS, the update count and what Banana read itself: there only the latest run that looked counts, so an
    old count or a solved problem does not stay next to the current one."""
    latest: dict[tuple[str, str], int | None] = {}
    for row in sorted(rows, key=lambda r: r.observed_at):
        latest[(row.ip, row.kind)] = latest[(row.ip, row.source)] = row.run_id
    rows = [
        r
        for r in rows
        if (r.kind not in ("os", "patch") or latest[(r.ip, r.kind)] == r.run_id)
        and (r.source != "banana" or latest[(r.ip, r.source)] == r.run_id)
    ]
    newest: dict[tuple[str, str, str], HostFinding] = {}
    for row in sorted(rows, key=lambda r: r.observed_at):
        newest[(row.ip, row.kind, row.title)] = row
    by_ip: dict[str, list[dict[str, Any]]] = {}
    for row in newest.values():
        by_ip.setdefault(row.ip, []).append(
            {
                "kind": row.kind,
                "severity": row.severity,
                "title": row.title,
                "detail": row.detail,
                "source": agent_labels.get(row.source, row.source),
                "observed_at": row.observed_at.strftime("%Y-%m-%d %H:%M"),
                "run_id": row.run_id,
            }
        )
    for items in by_ip.values():
        items.sort(key=lambda f: (SEVERITY_RANK.get(f["severity"], 9), f["observed_at"]), reverse=False)
        del items[MAX_FINDINGS_PER_DEVICE:]
    return by_ip


async def build_snapshot(databases: Databases) -> dict[str, Any]:
    async with databases.app_session_factory() as session:
        networks = list((await session.execute(select(Network).order_by(Network.name))).scalars())
        devices = list((await session.execute(select(Device).order_by(Device.display_name))).scalars())
        services = list(
            (await session.execute(select(Service).order_by(Service.port, Service.name))).scalars()
        )
        firing = list(
            (
                await session.execute(
                    select(AlertStateRow)
                    .where(AlertStateRow.state != AlertState.OK)
                    .options(selectinload(AlertStateRow.rule))
                )
            ).scalars()
        )

        agents = await session.execute(select(AiAgent.name, AiAgent.display_name))
        labels = {"banana": "Banana"} | {name: label for name, label in agents.all() if label}
        findings = _findings_by_ip(list(await session.scalars(select(HostFinding))), labels)
        by_device: dict[int | None, list[Service]] = {}
        for service in services:
            by_device.setdefault(service.device_id, []).append(service)

        network_names: dict[int | None, str] = {n.id: n.name for n in networks}
        def newest_title(ip: str | None, kind: str) -> str | None:
            matching = [f for f in findings.get(ip or "", []) if f["kind"] == kind]
            return max(matching, key=lambda f: f["observed_at"])["title"] if matching else None

        device_rows = [
            {
                "id": d.id,
                "name": d.display_name,
                "os": newest_title(d.primary_ip, "os"),
                "updates": newest_title(d.primary_ip, "patch"),
                "findings": findings.get(d.primary_ip or "", []),
                "ip": d.primary_ip,
                "type": d.device_type.value,
                "status": d.status.value,
                "network": network_names.get(d.network_id),
                "managed": d.managed,
                "last_seen": d.last_seen_at.isoformat() if d.last_seen_at else None,
                "services": [
                    {
                        "name": s.name,
                        "type": s.service_type.value,
                        "port": s.port,
                        "status": s.status.value,
                        "managed": s.managed,
                        "fingerprint": _fingerprint_text(s.fingerprint),
                        "latency_ms": None,
                    }
                    for s in by_device.get(d.id, [])
                ],
            }
            for d in devices
        ]

        def counts(statuses: list[HealthStatus]) -> dict[str, int]:
            result = {s.value: 0 for s in HealthStatus}
            for status in statuses:
                result[status.value] += 1
            return result

        named = {("device", d.id): (d.display_name, d.id) for d in devices} | {
            ("service", s.id): (s.name, s.device_id) for s in services
        }
        return {
            "generated_at": utcnow().isoformat(timespec="seconds"),
            "networks": [{"name": n.name, "cidr": n.cidr, "vlan_id": n.vlan_id} for n in networks],
            "device_counts": counts([d.status for d in devices]),
            "service_counts": counts([s.status for s in services]),
            "devices": device_rows,
            "unassigned_services": [
                {"name": s.name, "type": s.service_type.value, "port": s.port, "status": s.status.value}
                for s in by_device.get(None, [])
            ],
            "active_alerts": [
                {
                    "rule": a.rule.name,
                    "entity": f"{a.entity_type.value} "
                    f"{named.get((a.entity_type.value, a.entity_id), (a.entity_id, None))[0]}",
                    "device_id": named.get((a.entity_type.value, a.entity_id), (None, None))[1],
                    "state": a.state.value,
                    "since": a.state_changed_at.isoformat(timespec="seconds"),
                }
                for a in firing
            ],
        }


def _device_key(device: dict[str, Any]) -> str:
    return str(device.get("ip") or device["name"])


def _service_key(device_key: str, service: dict[str, Any]) -> str:
    return f"{device_key}:{service['name']}:{service['port']}"


def _alert_key(alert: dict[str, Any]) -> str:
    return f"{alert['rule']}|{alert['entity']}"


def compute_delta(previous: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
    """What changed between two build_snapshot() results: devices/services that appeared or
    disappeared, status changes for ones present in both, and alerts that newly fired or resolved.
    Computed here, in code, rather than left for a model to eyeball two raw snapshots - the same
    reasoning as every other structured tool result in this codebase."""
    prev_devices = {_device_key(d): d for d in previous.get("devices", [])}
    curr_devices = {_device_key(d): d for d in current.get("devices", [])}

    devices_added = [curr_devices[k]["name"] for k in curr_devices if k not in prev_devices]
    devices_removed = [prev_devices[k]["name"] for k in prev_devices if k not in curr_devices]

    device_status_changes = []
    service_status_changes = []
    for key, curr in curr_devices.items():
        prev = prev_devices.get(key)
        if prev is None:
            continue
        if prev["status"] != curr["status"]:
            device_status_changes.append(
                {"name": curr["name"], "ip": curr.get("ip"), "from": prev["status"], "to": curr["status"]}
            )
        prev_services = {_service_key(key, s): s for s in prev.get("services", [])}
        curr_services = {_service_key(key, s): s for s in curr.get("services", [])}
        for skey, cs in curr_services.items():
            ps = prev_services.get(skey)
            if ps is not None and ps["status"] != cs["status"]:
                service_status_changes.append(
                    {
                        "device": curr["name"],
                        "service": cs["name"],
                        "port": cs["port"],
                        "from": ps["status"],
                        "to": cs["status"],
                    }
                )

    prev_alerts = {_alert_key(a): a for a in previous.get("active_alerts", [])}
    curr_alerts = {_alert_key(a): a for a in current.get("active_alerts", [])}
    new_alerts = [curr_alerts[k] for k in curr_alerts if k not in prev_alerts]
    resolved_alerts = [prev_alerts[k] for k in prev_alerts if k not in curr_alerts]

    def finding_keys(snapshot: dict[str, Any]) -> dict[str, dict[str, Any]]:
        return {
            f"{d.get('ip')}|{f['kind']}|{f['title']}": {**f, "host": d["name"]}
            for d in snapshot.get("devices", [])
            for f in d.get("findings", [])
        }

    prev_findings, curr_findings = finding_keys(previous), finding_keys(current)
    new_findings = [curr_findings[k] for k in curr_findings if k not in prev_findings]

    return {
        "new_findings": new_findings,
        "since": previous.get("generated_at"),
        "devices_added": devices_added,
        "devices_removed": devices_removed,
        "device_status_changes": device_status_changes,
        "service_status_changes": service_status_changes,
        "new_alerts": new_alerts,
        "resolved_alerts": resolved_alerts,
    }


def _cell(value: object) -> str:
    # On one line: a line break, as in quoted log lines, would end the table.
    return " ".join(str(value if value not in (None, "") else "-").split()).replace("|", "/")


def _host(name: object, ip: object) -> str:
    return _cell(name) if ip in (None, "", name) else f"{_cell(name)} ({_cell(ip)})"


def _worst_severity(device: dict[str, Any]) -> str:
    """The worst severity among a host's problem findings (info-level facts such as its OS do not count).
    A host with findings but no problem says 'no problems'; one with nothing recorded says 'none
    recorded', which is not the same thing."""
    findings = device.get("findings", [])
    ranks = [SEVERITY_RANK.get(f["severity"], 9) for f in findings if f["severity"] != "info"]
    if not ranks:
        return "no problems" if findings else "none recorded"
    return next(name for name, rank in SEVERITY_RANK.items() if rank == min(ranks))


_FINDING_SECTIONS = (
    ("Vulnerabilities and security", ("vulnerability", "incident")),
    ("Patch status", ("patch",)),
    ("Performance and health", ("performance", "other")),
)


def findings_markdown(devices: list[dict[str, Any]]) -> list[str]:
    """One table per finding group, worst severity first, across every host given. A group with nothing
    recorded says so: absence of findings means no agent recorded any, not that the hosts were audited."""
    lines: list[str] = []
    for heading, kinds in _FINDING_SECTIONS:
        rows = sorted(
            (
                (SEVERITY_RANK.get(f["severity"], 9), d, f)
                for d in devices
                for f in d.get("findings", [])
                if f["kind"] in kinds
            ),
            key=lambda row: (row[0], row[1]["name"]),
        )
        lines += ["", f"## {heading}", ""]
        if not rows:
            lines.append("None recorded.")
            continue
        lines += ["| Severity | Host | Finding | Detail | Source | Observed |", "|---|---|---|---|---|---|"]
        lines += [
            f"| {f['severity']} | {_host(d['name'], d['ip'])} | {_cell(f['title'])} | "
            f"{_cell(f['detail'])} | {_cell(f['source'])} | {f['observed_at']} |"
            for _, d, f in rows
        ]
    return lines


def delta_markdown(delta: dict[str, Any] | None) -> list[str]:
    """The 'Changes since last report' section; None means there was no earlier report to compare to."""
    lines = ["", "## Changes since last report", ""]
    if delta is None:
        return [*lines, "No earlier report for this scope to compare with."]
    entries = (
        [f"- First time in a report: {n}" for n in delta["devices_added"]]
        + [f"- Device removed: {n}" for n in delta["devices_removed"]]
        + [
            f"- {_host(c['name'], c['ip'])}: {c['from']} to {c['to']}"
            for c in delta["device_status_changes"]
        ]
        + [
            f"- {c['device']} {c['service']} (port {_cell(c['port'])}): {c['from']} to {c['to']}"
            for c in delta["service_status_changes"]
        ]
        + [f"- Alert firing: {a['rule']} ({a['entity']})" for a in delta["new_alerts"]]
        + [f"- Alert resolved: {a['rule']} ({a['entity']})" for a in delta["resolved_alerts"]]
        + [
            f"- New {f['severity']} finding on {f['host']}: {f['title']}"
            for f in delta["new_findings"]
            if f["kind"] not in ("os", "patch") or f["severity"] != "info"
        ]
    )
    compared = "Each host is compared with the last report it was in."
    return [*lines, compared, "", *(entries or ["Nothing changed."])]


def snapshot_markdown(snapshot: dict[str, Any]) -> str:
    dc, sc = snapshot["device_counts"], snapshot["service_counts"]
    lines = [
        f"Generated {snapshot['generated_at']} UTC.",
        "",
        "## Summary",
        "",
        f"- Devices: {sum(dc.values())} ({dc['up']} up, {dc['degraded']} partial, {dc['down']} down, "
        f"{dc['unknown']} unknown)",
        f"- Services: {sum(sc.values())} ({sc['up']} up, {sc['degraded']} degraded, {sc['down']} down, "
        f"{sc['unknown']} unknown)",
        f"- Active alerts: {len(snapshot['active_alerts'])}",
        "",
        "## Networks",
        "",
    ]
    if snapshot["networks"]:
        lines += ["| Name | CIDR | VLAN |", "|---|---|---|"]
        lines += [
            f"| {_cell(n['name'])} | {_cell(n['cidr'])} | {_cell(n['vlan_id'])} |"
            for n in snapshot["networks"]
        ]
    else:
        lines.append("No networks configured.")

    lines += ["", "## Devices", ""]
    if snapshot["devices"]:
        lines += [
            "| Name | IP | Type | OS | Updates | Network | Status | Services | Findings |",
            "|---|---|---|---|---|---|---|---|---|",
        ]
        lines += [
            f"| {_cell(d['name'])} | {_cell(d['ip'])} | {_cell(d['type'])} | "
            f"{_cell(d.get('os') or 'Not checked')} | {_cell(d.get('updates') or 'Not checked')} | "
            f"{_cell(d['network'])} | {d['status']} | {len(d['services'])} | {_worst_severity(d)} |"
            for d in snapshot["devices"]
        ]
    else:
        lines.append("No devices yet.")

    lines += findings_markdown(snapshot["devices"])

    lines += ["", "## Services by host", ""]
    shown = False
    for d in snapshot["devices"]:
        if not d["services"]:
            continue
        shown = True
        lines += [
            f"### {_host(d['name'], d['ip'])}",
            "",
            "| Service | Type | Port | Fingerprint | Status |",
            "|---|---|---|---|---|",
        ]
        lines += [
            f"| {_cell(s['name'])}{'' if s['managed'] else ' (discovered)'} | {s['type']} | "
            f"{_cell(s['port'])} | "
            f"{_cell(s['fingerprint'])} | {s['status']} |"
            for s in d["services"]
        ]
        lines.append("")
    if snapshot["unassigned_services"]:
        shown = True
        lines += [
            "### Not assigned to a device",
            "",
            "| Service | Type | Port | Status |",
            "|---|---|---|---|",
        ]
        lines += [
            f"| {_cell(s['name'])} | {s['type']} | {_cell(s['port'])} | {s['status']} |"
            for s in snapshot["unassigned_services"]
        ]
        lines.append("")
    if not shown:
        lines.append("No services recorded.")

    lines += ["", "## Active alerts", ""]
    if snapshot["active_alerts"]:
        lines += ["| Rule | Entity | State | Since |", "|---|---|---|---|"]
        lines += [
            f"| {_cell(a['rule'])} | {_cell(a['entity'])} | {a['state']} | {a['since']} |"
            for a in snapshot["active_alerts"]
        ]
    else:
        lines.append("None.")

    attention = [
        f"- {d['name']} is {d['status']}" for d in snapshot["devices"] if d["status"] in ("down", "degraded")
    ] + [
        f"- {d['name']}: {s['name']} on port {s['port']} is {s['status']}"
        for d in snapshot["devices"]
        for s in d["services"]
        if s["status"] == "down"
    ]
    lines += ["", "## Needs attention", ""]
    lines += attention or ["Nothing is down or degraded."]
    return "\n".join(lines) + "\n"


def report_line(report: Report) -> str:
    """When a report was made and by which run, for a file or a message; the app shows it in local time."""
    when = f"{report.created_at.day} {report.created_at:%B %Y, %H:%M} UTC"
    return f"Run #{report.run_id}, {when}" if report.run_id else when


def exported_content(report: Report) -> str:
    """The report with that line on top. One made by code starts with its counts, which complete the line."""
    joint = ", " if re.match(r"\d+ (problems?|of \d+ hosts)\b.*\.\n", report.content) else "\n\n"
    return f"{report_line(report)}{joint}{report.content}"
