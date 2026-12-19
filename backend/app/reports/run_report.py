"""Reports assembled when an AI Mode run ends: one per network the run touched, plus an 'All networks'
roll-up when it touched more than one. Built from the database (devices, services and the structured
findings agents recorded), so every host is in the report whatever order the agents finished in and
without a model. The reporter agent only contributes a short narrative on top (`narrative`)."""

import re
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import Databases
from app.domain.enums import HealthStatus
from app.domain.models import AiRun, Device, HostFinding, Report
from app.reports.builder import (
    SEVERITY_RANK,
    _cell,
    _host,
    _worst_severity,
    build_snapshot,
    compute_delta,
    delta_markdown,
    snapshot_markdown,
)
from app.reports.current import alert_problems
from app.reports.problems import group_problems, host_list, problems_count, problems_markdown, sort_problems
from app.telegram.bot import notify_report_saved

ALL_NETWORKS = "All networks"
UNASSIGNED = "Unassigned"


@dataclass
class Scope:
    name: str
    snapshot: dict[str, Any]
    problems: list[dict[str, Any]]


def _counts(items: list[str]) -> dict[str, int]:
    return {s.value: sum(1 for i in items if i == s.value) for s in HealthStatus}


def _scoped(
    snapshot: dict[str, Any], devices: list[dict[str, Any]], networks: list[dict[str, Any]]
) -> dict[str, Any]:
    ids = {d["id"] for d in devices}
    return {
        **snapshot,
        "networks": networks,
        "devices": devices,
        "device_counts": _counts([d["status"] for d in devices]),
        "service_counts": _counts([s["status"] for d in devices for s in d["services"]]),
        "unassigned_services": [],
        "active_alerts": [a for a in snapshot["active_alerts"] if a["device_id"] in ids],
    }


async def _problems(
    session: AsyncSession, devices: list[dict[str, Any]], run_id: int | None
) -> list[dict[str, Any]]:
    """What is wrong on these hosts: their firing alerts and what this run found."""
    rows = await session.scalars(select(Device).where(Device.id.in_([d["id"] for d in devices])))
    alerts = await alert_problems(session, {d.id: d for d in rows}, only_these=True)
    return sort_problems([*alerts, *group_problems(devices, run_id)])


async def _delta(session: AsyncSession, scope: Scope) -> dict[str, Any] | None:
    """What changed on these hosts. A run covers one batch of hosts, so the previous report is often about
    other ones: each host is compared with the newest report it was in."""
    wanted = {d["id"] for d in scope.snapshot["devices"]}
    # Older reports have no device ids, so their hosts are matched by address.
    ids = {d["ip"]: d["id"] for d in scope.snapshot["devices"] if d["ip"]}
    before: dict[str, Any] = {"devices": [], "active_alerts": []}
    earlier = await session.stream_scalars(
        select(Report.snapshot)
        .where(Report.scope == scope.name, Report.snapshot.is_not(None))
        .order_by(Report.id.desc())
    )
    any_earlier = False
    async for snapshot in earlier:
        if snapshot is None:
            continue
        any_earlier = True
        found = {d.get("id") or ids.get(d["ip"]): d for d in snapshot["devices"]}
        for device_id in wanted & found.keys():
            before["devices"].append(found[device_id])
            before["active_alerts"] += [
                a for a in snapshot["active_alerts"] if a.get("device_id") == device_id
            ]
        wanted -= found.keys()
        if not wanted:
            break
    await earlier.close()
    return compute_delta(before, scope.snapshot) if any_earlier else None


async def collect_scopes(databases: Databases, run_id: int | None) -> list[Scope]:
    """The run's hosts grouped by network. A run given explicit targets covers those hosts and any host an
    agent recorded a finding for; a run given none covers every known host."""
    async with databases.app_session_factory() as session:
        run = await session.get(AiRun, run_id) if run_id is not None else None
        targets = set(run.targets) if run is not None else set()
        found = set(
            await session.scalars(select(HostFinding.ip).where(HostFinding.run_id == run_id).distinct())
        )
    snapshot = await build_snapshot(databases)
    wanted = targets | found
    devices = (
        [d for d in snapshot["devices"] if not wanted or d["ip"] in wanted]
        if targets
        else snapshot["devices"]
    )
    scopes = []
    async with databases.app_session_factory() as session:
        for network in [*snapshot["networks"], {"name": UNASSIGNED, "cidr": None, "vlan_id": None}]:
            members = [d for d in devices if (d["network"] or UNASSIGNED) == network["name"]]
            if members:
                real = [network] if network["name"] != UNASSIGNED else []
                problems = await _problems(session, members, run_id)
                scopes.append(Scope(network["name"], _scoped(snapshot, members, real), problems))
    return scopes


_IP = r"\d{1,3}(?:\.\d{1,3}){3}"


def _tidy(narrative: str) -> str:
    """A model's own '# Title' would outrank the report's sections, so its headings stay below them, and one
    that repeats the section's name goes. A small model also gets stuck repeating a list of addresses; each is
    kept once."""
    text = re.sub(r"\A#{1,6} Analysis\s*\n", "", narrative.strip(), flags=re.IGNORECASE)
    text = re.sub(r"^#{1,3} ", "### ", text.strip(), flags=re.MULTILINE)
    return re.sub(
        rf"{_IP}(?:, *{_IP})+", lambda m: ", ".join(dict.fromkeys(re.split(r", *", m[0]))), text
    )


def _unassessed(devices: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [d for d in devices if not d["findings"] and not d["os"]]


def _assessed(devices: list[dict[str, Any]]) -> str:
    return f"{len(devices) - len(_unassessed(devices))} of {len(devices)} hosts have data."


def _coverage(devices: list[dict[str, Any]], notes: list[str]) -> list[str]:
    missing = _unassessed(devices)
    lines = ["", "## Coverage", ""]
    lines.append(
        f"{len(devices) - len(missing)} of {len(devices)} hosts have OS, patch or other data recorded."
    )
    if missing:
        lines += ["", "Not assessed (nothing was recorded; this is not the same as clean):", ""]
        lines += [f"- {_host(d['name'], d['ip'])}, {d['status']}" for d in missing]
    lines += [f"- {note}" for note in notes]
    return lines


def _network_markdown(
    scope: Scope, delta: dict[str, Any] | None, narrative: str | None, notes: list[str]
) -> str:
    snap = scope.snapshot
    lines = [f"{problems_count(scope.problems)}, {_assessed(snap['devices'])}"]
    lines += problems_markdown(scope.problems)
    if narrative:
        lines += ["", "## Analysis", "", _tidy(narrative)]
    lines += [
        *delta_markdown(delta),
        *_coverage(snap["devices"], notes),
        "",
        snapshot_markdown(snap).rstrip(),
    ]
    return "\n".join(lines) + "\n"


def _rollup_markdown(
    scopes: list[Scope],
    problems: list[dict[str, Any]],
    narrative: str | None,
    notes: list[str],
) -> str:
    devices = [d for s in scopes for d in s.snapshot["devices"]]
    lines = [f"{problems_count(problems)}, {_assessed(devices)}"]
    lines += problems_markdown(problems)
    if narrative:
        lines += ["", "## Analysis", "", _tidy(narrative)]
    lines += ["", "## Networks", "", "| Network | Hosts | Up | Down | Partial | Unknown | Worst finding |"]
    lines.append("|---|---|---|---|---|---|---|")
    for scope in scopes:
        dc, hosts = scope.snapshot["device_counts"], scope.snapshot["devices"]
        worst = min(
            (SEVERITY_RANK[_worst_severity(d)] for d in hosts if _worst_severity(d) in SEVERITY_RANK),
            default=None,
        )
        assessed = any(d["findings"] for d in hosts)
        label = next(
            (n for n, r in SEVERITY_RANK.items() if r == worst),
            "no problems" if assessed else "none recorded",
        )
        lines.append(
            f"| {_cell(scope.name)} | {len(hosts)} | {dc['up']} | {dc['down']} | {dc['degraded']} | "
            f"{dc['unknown']} | {label} |"
        )
    lines += ["", "## Critical and high findings", ""]
    rows = [(f, d) for d in devices for f in d["findings"] if f["severity"] in ("critical", "high")]
    rows.sort(key=lambda r: (SEVERITY_RANK[r[0]["severity"]], r[1]["name"]))
    if rows:
        lines += ["| Severity | Host | Finding | Detail |", "|---|---|---|---|"]
        lines += [
            f"| {f['severity']} | {_host(d['name'], d['ip'])} | {_cell(f['title'])} | "
            f"{_cell(f['detail'])} |"
            for f, d in rows
        ]
    else:
        lines.append("None recorded.")
    lines += _coverage(devices, notes)
    lines += ["", "Each network has its own report with the full host inventory, findings and changes."]
    return "\n".join(lines) + "\n"


def run_digest(scopes: list[Scope]) -> str:
    """What the reporter agent is given to write its narrative from: counts, the problems and the hosts
    nobody assessed, per network. Not the agents' own answers: nothing checks those, and a small model turned
    their asides into findings the report did not have."""
    out = [
        "Run-end summary request. The run has finished and the platform is building one report per network "
        "with every problem, the hosts it is on, how to fix it, the inventory and the changes, so do not "
        "repeat those or call get_status_delta. From the digest below write the analysis the reader sees "
        "under the list of problems: at most 120 words in two or three short paragraphs of plain sentences, "
        "with no headings, tables or lists. Say what to fix first and why, what can wait, and what this run "
        "could not see. Name at most three hosts per problem. Use only the digest: never add a risk, "
        "finding or number that is not in it, and say plainly if nothing notable was found. "
        "Then call save_report once with a title and that text, and reply with one sentence."
    ]
    for scope in scopes:
        devices = scope.snapshot["devices"]
        dc = scope.snapshot["device_counts"]
        out.append(
            f"\nNetwork {scope.name}: {len(devices)} hosts ({dc['up']} up, {dc['down']} down, "
            f"{dc['unknown']} not monitored yet, which does not mean down)."
        )
        out += [
            f"- {p['level']}: {p['title']} ({host_list(p)}). For example {p['evidence'][0]['proof']}"
            for p in scope.problems[:15]
        ]
        missing = _unassessed(devices)
        if missing:
            out.append("- not assessed: " + ", ".join(d["name"] for d in missing[:20]))
    return "\n".join(out)


async def save_run_reports(
    databases: Databases, run_id: int, scopes: list[Scope], narrative: str | None, notes: list[str]
) -> list[int]:
    """Saves one report per network (plus the roll-up when there are several) and notifies once."""
    if not scopes:
        return []
    single = len(scopes) == 1
    saved: list[Report] = []
    async with databases.app_session_factory() as session:
        for scope in scopes:
            delta = await _delta(session, scope)
            saved.append(
                Report(
                    title="AI Network Findings Report: "
                    + ("Hosts without a network" if scope.name == UNASSIGNED else scope.name),
                    source="run",
                    scope=scope.name,
                    run_id=run_id,
                    snapshot={**scope.snapshot, "problem_count": len(scope.problems)},
                    content=_network_markdown(scope, delta, narrative if single else None, notes),
                )
            )
        if not single:
            devices = [d for s in scopes for d in s.snapshot["devices"]]
            problems = await _problems(session, devices, run_id)
            saved.append(
                Report(
                    title=f"AI Network Findings Report: {ALL_NETWORKS}",
                    source="run",
                    scope=ALL_NETWORKS,
                    run_id=run_id,
                    snapshot={"problem_count": len(problems)},
                    content=_rollup_markdown(scopes, problems, narrative, notes),
                )
            )
        session.add_all(saved)
        await session.commit()
        ids = [r.id for r in saved]
    notify_report_saved(databases, ids[-1])
    return ids
