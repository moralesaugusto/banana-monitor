"""One plain sentence about how an AI Mode run ended, and the report it produced."""

from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models import AiRun, AiRunStep, Device, HostFinding, Report, Service

_ENDINGS = {"time_limit": "stopped at the time limit", "manual": "stopped by hand"}


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}{'' if number == 1 else 's'}"


def _sentence(run: AiRun, devices: int, problems: int) -> str:
    checked = f"Checked {_count(devices, 'device')}" if devices else "Checked no devices"
    # Not "no problems": an agent that recorded nothing has not shown that a device is fine.
    parts = [checked, f"found {_count(problems, 'problem')}" if problems else "no problems recorded"]
    if run.status == "error":
        parts.append("ended with an error")
    elif run.stop_reason in _ENDINGS:
        parts.append(_ENDINGS[run.stop_reason])
    return ("Dry run. " if run.dry_run else "") + ", ".join(parts) + "."


async def run_results(session: AsyncSession, runs: Sequence[AiRun]) -> dict[int, tuple[str, int | None]]:
    """(sentence, report id) per finished run. A device counts as checked when a tool call about it
    succeeded or an agent recorded a finding for it."""
    finished = [r for r in runs if r.status != "running"]
    ids = [r.id for r in finished]
    if not ids:
        return {}
    known = {ip: i for i, ip in (await session.execute(select(Device.id, Device.primary_ip))).all() if ip}
    by_service = {s: d for s, d in (await session.execute(select(Service.id, Service.device_id))).all() if d}
    checked: dict[int, set[int]] = {i: set() for i in ids}

    argument = AiRunStep.request
    calls = await session.execute(
        select(
            AiRunStep.run_id,
            func.coalesce(
                argument["ip"].as_string(), argument["host"].as_string(), argument["target"].as_string()
            ),
            argument["service_id"].as_string(),
        )
        .where(
            AiRunStep.run_id.in_(ids),
            AiRunStep.kind == "tool",
            AiRunStep.response["error"].as_string().is_(None),
        )
        .distinct()
    )
    for run_id, ip, service_id in calls.all():
        device = known.get(ip)
        if device is None and str(service_id).isdigit():  # SQLite returns a JSON number as an int
            device = by_service.get(int(service_id))
        if device is not None:
            checked[run_id].add(device)

    problems = dict.fromkeys(ids, 0)
    findings = await session.execute(
        select(HostFinding.run_id, HostFinding.ip, HostFinding.severity).where(HostFinding.run_id.in_(ids))
    )
    for run_id, ip, severity in findings.all():
        problems[run_id] += severity != "info"
        if ip in known:
            checked[run_id].add(known[ip])

    # The newest report of a run is the roll-up when there are several.
    report_rows = await session.execute(
        select(Report.run_id, func.max(Report.id)).where(Report.run_id.in_(ids)).group_by(Report.run_id)
    )
    reports = {run_id: report_id for run_id, report_id in report_rows.all()}
    # A report groups the same finding on several hosts and adds what monitoring saw; say its number.
    counts = await session.execute(
        select(Report.run_id, Report.snapshot["problem_count"].as_integer()).where(
            Report.id.in_(reports.values())
        )
    )
    problems |= {run_id: count for run_id, count in counts.all() if count is not None}
    return {r.id: (_sentence(r, len(checked[r.id]), problems[r.id]), reports.get(r.id)) for r in finished}
