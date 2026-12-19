"""What is wrong right now, for the new Overview: firing alerts and what each host's last check found."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.session import Databases
from app.domain.enums import (
    AlertConditionType,
    AlertSeverity,
    AlertState,
    DeviceType,
    EntityType,
    HealthStatus,
)
from app.domain.models import (
    AiAgent,
    AiRun,
    AiRunStep,
    AlertStateRow,
    Device,
    HostFinding,
    Integration,
    Report,
    Service,
)
from app.llm.host_facts import EXACT_KINDS, SOURCE, hosts_read_inside
from app.reports.builder import build_snapshot, snapshot_markdown
from app.reports.problems import (
    LATER,
    LEVELS,
    SOON,
    URGENT,
    group_problems,
    problems_count,
    problems_markdown,
    sort_problems,
)

_ALERT_LEVEL = {AlertSeverity.CRITICAL: URGENT, AlertSeverity.WARNING: SOON, AlertSeverity.INFO: LATER}


def _last_checks(runs: list[AiRun], findings: list[HostFinding], ips: list[str]) -> dict[str, int]:
    """Per host, the newest finished run that says something about it: one that recorded a finding, or one
    that covered it and ended by itself. A run that was cut short may not have reached a host, so silence from
    it proves nothing. Older findings are left out: they may be solved."""
    finished = {r.id for r in runs}
    last: dict[str, int] = {}
    for finding in findings:
        if finding.run_id in finished:
            last[finding.ip] = max(last.get(finding.ip, 0), finding.run_id)
    for run in runs:
        if run.status == "done" and run.stop_reason is None:
            for ip in run.targets or ips:
                last[ip] = max(last.get(ip, 0), run.id)
    return last


async def alert_problems(
    session: AsyncSession, devices: dict[int, Device], *, only_these: bool = False
) -> list[dict[str, Any]]:
    """One problem per rule with firing alerts; with `only_these`, just the alerts about `devices`."""
    services = {s.id: s for s in await session.scalars(select(Service))}
    integrations = {i.id: i for i in await session.scalars(select(Integration))}
    rows = await session.scalars(
        select(AlertStateRow)
        .where(AlertStateRow.state.in_([AlertState.FIRING, AlertState.FLAPPING]))
        .options(selectinload(AlertStateRow.rule))
        .order_by(AlertStateRow.state_changed_at.desc())
    )
    by_rule: dict[int, dict[str, Any]] = {}
    for row in rows:
        service = services.get(row.entity_id) if row.entity_type == EntityType.SERVICE else None
        integration = integrations.get(row.entity_id) if row.entity_type == EntityType.INTEGRATION else None
        device_id = service.device_id if service else row.entity_id
        device = None if integration else devices.get(device_id or -1)
        if only_these and device is None:
            continue
        named = service or integration
        unnamed = f"{row.entity_type} {row.entity_id}"
        what = named.name if named else device.display_name if device else unnamed
        since = row.state_changed_at.strftime("%Y-%m-%d %H:%M UTC")
        rule = row.rule
        down = rule.condition_type in (AlertConditionType.DEVICE_DOWN, AlertConditionType.SERVICE_DOWN)
        short = f"{what} does not answer" if down else f"{what}: {rule.name}"
        if row.state == AlertState.FLAPPING:
            short = f"{what} keeps going up and down"
        problem = by_rule.setdefault(
            rule.id,
            {
                "key": f"alert:{rule.id}",
                "level": _ALERT_LEVEL[rule.severity],
                "title": rule.name,
                "why": "",
                "fix": "",
                "found_by": ["monitoring"],
                "evidence": [],
                "condition": rule.condition_type,
            },
        )
        problem["evidence"].append(
            {
                "host": device.display_name if device else what,
                "ip": device.primary_ip if device else None,
                "device_id": device.id if device else None,
                "proof": f"{short}, since {since}",
                "short": short,
                "run_id": None,
            }
        )
    for problem in by_rule.values():
        condition, n = problem.pop("condition"), len(problem["evidence"])
        noun = {AlertConditionType.DEVICE_DOWN: "device", AlertConditionType.SERVICE_DOWN: "service"}.get(
            condition
        )
        if noun:
            problem["title"] = f"A {noun} does not answer" if n == 1 else f"{n} {noun}s do not answer"
            it = "it" if n == 1 else "them"
            problem["why"] = f"Whoever uses {it} cannot reach {it} now."
            problem["fix"] = "Check that the host is on and connected, and that the service is running."
    return list(by_rule.values())


def _host_state(device: Device, findings: list[dict[str, Any]], problems: list[dict[str, Any]]) -> Any:
    own = [p for p in problems if any(e["device_id"] == device.id for e in p["evidence"])]
    if own:
        worst = min(own, key=lambda p: LEVELS.index(p["level"]))
        more = f" and {len(own) - 1} more" if len(own) > 1 else ""
        # The group's title counts hosts; on one host's tile its own finding says more.
        short = next(e["short"] for e in worst["evidence"] if e["device_id"] == device.id)
        return worst["level"], short + more
    if device.status == HealthStatus.DOWN:
        return "down", "Does not answer"
    if any(f["kind"] in EXACT_KINDS for f in findings):
        return "ok", "No problems found"
    if findings:
        return "outside", "Looked at from outside only"
    return "not_assessed", "Not assessed"


async def _agent_results(session: AsyncSession, run: AiRun, labels: dict[str, str]) -> list[dict[str, str]]:
    """One line per agent of the run, in the order they started, from what the trace recorded."""
    steps = await session.execute(
        select(AiRunStep.agent, AiRunStep.kind, AiRunStep.name, AiRunStep.request)
        .where(AiRunStep.run_id == run.id, AiRunStep.kind.in_(("tool", "llm")))
        .order_by(AiRunStep.idx)
    )
    tools: dict[str, int] = {}
    scanned: dict[str, set[str]] = {}
    for agent, kind, name, request in steps.all():
        if not agent:
            continue
        tools[agent] = tools.get(agent, 0) + (kind == "tool")
        if kind == "tool" and name == "scan_host" and isinstance(request, dict):
            targets = request.get("targets")
            scanned.setdefault(agent, set()).update(targets if isinstance(targets, list) else [])
    inside = await hosts_read_inside(session, run.id)
    recorded: dict[str, int] = {}
    for source in await session.scalars(
        select(HostFinding.source).where(HostFinding.run_id == run.id, HostFinding.severity != "info")
    ):
        recorded[source] = recorded.get(source, 0) + 1
    analysed = await session.scalar(
        select(Report.id).where(Report.run_id == run.id, Report.content.contains("\n## Analysis\n")).limit(1)
    )

    def count(n: int, noun: str) -> str:
        return f"{n} {noun}{'' if n == 1 else 's'}"

    results = []
    for agent, calls in tools.items():
        done = []
        if scanned.get(agent):
            done.append(f"scanned {count(len(scanned[agent]), 'host')}")
        if agent in inside:
            done.append(f"logged in to {count(len(inside[agent]), 'host')}")
        if agent in inside or agent in recorded:
            done.append(f"found {count(recorded.get(agent, 0), 'problem')}")
        if agent == "reporter":
            done.append("wrote the report's analysis" if analysed else "wrote no analysis")
        sentence = ", ".join(done) or (f"used {count(calls, 'tool')}" if calls else "had nothing to do")
        label = labels.get(agent, agent)
        results.append({"name": agent, "label": label, "did": sentence[0].upper() + sentence[1:]})
    return results


async def current_problems(session: AsyncSession) -> dict[str, Any]:
    devices = {d.id: d for d in await session.scalars(select(Device).order_by(Device.display_name))}
    runs = list(
        await session.scalars(
            select(AiRun).where(AiRun.status != "running", AiRun.dry_run.is_(False)).order_by(AiRun.id)
        )
    )
    findings = list(await session.scalars(select(HostFinding).order_by(HostFinding.id)))
    agents = await session.execute(select(AiAgent.name, AiAgent.display_name))
    labels = {name: label or name for name, label in agents.all()} | {SOURCE: "Banana"}

    last = _last_checks(runs, findings, [d.primary_ip for d in devices.values() if d.primary_ip])
    current: dict[str, list[dict[str, Any]]] = {}
    for f in findings:
        if f.run_id is not None and last.get(f.ip) == f.run_id:
            current.setdefault(f.ip, []).append(
                {
                    "kind": f.kind,
                    "severity": f.severity,
                    "title": f.title,
                    "detail": f.detail,
                    "source": labels.get(f.source, f.source),
                    "run_id": f.run_id,
                }
            )
    named = {d.primary_ip: d for d in devices.values() if d.primary_ip}
    hosts = [
        {
            "id": named[ip].id if ip in named else None,
            "name": named[ip].display_name if ip in named else ip,
            "ip": ip,
            "findings": rows,
        }
        for ip, rows in current.items()
    ]
    problems = sort_problems([*await alert_problems(session, devices), *group_problems(hosts)])
    states = []
    for device in devices.values():
        if device.device_type == DeviceType.PLATFORM_SELF:
            continue
        state, label = _host_state(device, current.get(device.primary_ip or "", []), problems)
        states.append(
            {
                "device_id": device.id,
                "name": device.display_name,
                "ip": device.primary_ip,
                "state": state,
                "label": label,
            }
        )
    order = (*LEVELS, "down", "not_assessed", "outside", "ok")
    states.sort(key=lambda h: (order.index(h["state"]), h["name"]))
    run = runs[-1] if runs else None
    return {
        "problems": problems,
        "hosts": states,
        "agents": await _agent_results(session, run, labels) if run else [],
        "last_checked": run.finished_at if run else None,
        "last_run_seconds": int((run.finished_at - run.started_at).total_seconds())
        if run and run.finished_at
        else None,
    }




async def save_snapshot_report(databases: Databases, source: str) -> Report:
    """A report built straight from the database, no model involved: what is wrong, then all that is known."""
    snapshot = await build_snapshot(databases)
    async with databases.app_session_factory() as session:
        problems = (await current_problems(session))["problems"]
        content = "\n".join(
            [f"{problems_count(problems)}.", *problems_markdown(problems), "", snapshot_markdown(snapshot)]
        )
        title = "Network Findings Report: All networks"  # no "AI": no model writes this one
        report = Report(title=title, source=source, content=content, snapshot=snapshot)
        session.add(report)
        await session.commit()
        await session.refresh(report)
        return report
