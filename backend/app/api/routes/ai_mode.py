from fastapi import APIRouter, HTTPException
from sqlalchemy import delete, func, select

from app.api.deps import AppSession, CredentialServiceDep, CredentialsSession, require_credential
from app.api.schemas.ai_mode import (
    AiModeSettingsRead,
    AiModeSettingsUpdate,
    AiModeTools,
    AiRunDetail,
    AiRunStart,
    AiRunStepRead,
    AiRunSummary,
    CustomToolBase,
    CustomToolRead,
    GuardrailBase,
    GuardrailRead,
    ToolAgent,
    ToolAvailability,
    ToolInfo,
    ToolTestResult,
    ToolTrace,
    ToolUsage,
    TryCallRequest,
)
from app.background import named_lock, spawn
from app.db.session import get_databases
from app.domain.bootstrap import (
    ensure_default_agents,
    ensure_default_ai_mode_settings,
    ensure_default_discovery_settings,
)
from app.domain.enums import AssistantProvider, EventSeverity
from app.domain.models import (
    AiAgent,
    AiAgentMemory,
    AiCustomTool,
    AiGuardrail,
    AiMcpServer,
    AiMessage,
    AiMessageDelivery,
    AiModeSettings,
    AiRun,
    AiRunStep,
    Event,
)
from app.llm.agent import (
    DEFAULT_SYSTEM_PROMPT,
    create_run,
    network_scope,
    reap_orphaned_runs,
    running_run_id,
)
from app.llm.agent_tools import _ALLOWED_FLAG, ALL_TOOL_NAMES, TOOL_SCHEMAS
from app.llm.credential_pool import SAFEGUARD_LABELS
from app.llm.custom_tools import mcp_reachable
from app.llm.orchestrator import get_context, run_agent
from app.llm.schedule import next_targets
from app.llm.tool_availability import tool_availability
from app.llm.tool_guide import RUNS_ON_LABELS, TOOL_GUIDES
from app.llm.tool_pipeline import trace_call
from app.llm.tool_test import test_all_custom_tools, test_custom_tool
from app.llm.tool_usage import tool_usage
from app.reports.run_result import run_results

router = APIRouter(prefix="/ai-mode", tags=["ai-mode"])

RUN_START_LOCK = "ai-run-start"

GUARDRAILS = [
    "No shell: every command is an argument list, never a string passed to a shell.",
    "Targets must be a single IP address inside a configured network (loopback is allowed for testing).",
    "nmap flags come from a fixed allowlist: no scripts, no file input or output, no UDP or OS scans.",
    "Output is truncated and every tool call has a hard timeout.",
    "The only write the agent can make is creating an unmanaged service; it cannot delete or monitor.",
    "One run at a time; the loop is bounded by the iteration limit.",
]


async def _read_settings(session: AppSession) -> AiModeSettingsRead:
    settings = await ensure_default_ai_mode_settings(session)
    discovery = await ensure_default_discovery_settings(session)
    read = AiModeSettingsRead.model_validate(settings)
    read.enabled = discovery.ai_mode_enabled
    return read


@router.get("/settings", response_model=AiModeSettingsRead)
async def get_settings(session: AppSession) -> AiModeSettingsRead:
    return await _read_settings(session)


@router.put("/settings", response_model=AiModeSettingsRead)
async def update_settings(
    payload: AiModeSettingsUpdate,
    session: AppSession,
    credentials_session: CredentialsSession,
    credential_service: CredentialServiceDep,
) -> AiModeSettingsRead:
    updates = payload.model_dump(exclude_unset=True)
    current = await ensure_default_ai_mode_settings(session)
    provider = updates.get("llm_provider", current.llm_provider)
    if provider != current.llm_provider:
        updates.setdefault("llm_credential_id", None)  # a key is for one server: never carry it to another
    key_id = updates.get("llm_credential_id", current.llm_credential_id)
    if provider == AssistantProvider.OPENROUTER or key_id is not None:
        await require_credential(credential_service, credentials_session, key_id)
    if "enabled_tools" in updates:
        custom_names = set(await session.scalars(select(AiCustomTool.name)))
        if not set(updates["enabled_tools"]) <= set(ALL_TOOL_NAMES) | custom_names:
            raise HTTPException(status_code=422, detail="enabled_tools contains an unknown tool")
    enabled = updates.pop("enabled", None)

    settings = await ensure_default_ai_mode_settings(session)
    if "cost_budget_usd" in updates and updates["cost_budget_usd"] != settings.cost_budget_usd:
        settings.cost_budget_alert_sent = False
    for field in SAFEGUARD_LABELS:
        if field in updates and updates[field] != getattr(settings, field):
            state = "relaxed" if updates[field] else "restored"
            session.add(
                Event(
                    source="ai",
                    severity=EventSeverity.WARNING,
                    category="ai_safeguard",
                    message=f"Credential safeguard {state}: {SAFEGUARD_LABELS[field]}",
                )
            )
    for field, value in updates.items():
        setattr(settings, field, value)
    if enabled is not None:
        (await ensure_default_discovery_settings(session)).ai_mode_enabled = enabled
    await ensure_default_agents(session)
    discoverer = await session.scalar(select(AiAgent).where(AiAgent.name == "discoverer"))
    if discoverer is not None:
        # The single-agent settings page edits the default agent. Only the fields this request actually
        # changed are copied, so toggling AI Mode on or off never overwrites what was set on the Agents page.
        for field in ("system_prompt", "model_override", "max_iterations", "temperature", "enabled_tools"):
            if field in updates:
                setattr(discoverer, field, getattr(settings, field))
    await session.commit()
    return await _read_settings(session)


@router.get("/tools/usage", response_model=list[ToolUsage])
async def get_tool_usage(session: AppSession) -> list[ToolUsage]:
    return await tool_usage(session)


@router.post("/tools/{name}/try", response_model=ToolTrace)
async def try_tool_call(name: str, payload: TryCallRequest, session: AppSession) -> ToolTrace:
    """Walks a hand-written tool call through the gates a real one passes, without running anything."""
    agent = None
    if payload.agent_id is not None:
        agent = await session.get(AiAgent, payload.agent_id)
        if agent is None:
            raise HTTPException(status_code=404, detail="Agent not found")
    return await trace_call(session, get_databases(), name, payload.arguments, agent)


@router.get("/tools/availability", response_model=list[ToolAvailability])
async def get_tool_availability(session: AppSession) -> list[ToolAvailability]:
    return await tool_availability(session)


@router.get("/tools", response_model=AiModeTools)
async def get_tools(session: AppSession) -> AiModeTools:
    settings = await ensure_default_ai_mode_settings(session)
    holders = list(await session.scalars(select(AiAgent).where(AiAgent.enabled).order_by(AiAgent.name)))
    tools = []
    for t in TOOL_SCHEMAS:
        name = t["function"]["name"]
        guide = TOOL_GUIDES[name]
        tools.append(
            ToolInfo(
                name=name,
                description=t["function"]["description"],
                parameters=t["function"]["parameters"],
                enabled=name in settings.enabled_tools,
                runs_on=guide.runs_on,
                runs_on_label=RUNS_ON_LABELS[guide.runs_on],
                where=guide.where,
                safeguards=list(guide.safeguards),
                agents=[ToolAgent(id=a.id, name=a.name) for a in holders if name in a.enabled_tools],
            )
        )
    return AiModeTools(
        default_system_prompt=DEFAULT_SYSTEM_PROMPT,
        tools=tools,
        guardrails=GUARDRAILS,
        allowed_nmap_flags=_ALLOWED_FLAG.pattern,
    )


async def _summaries(session: AppSession, runs: list[AiRun]) -> list[AiRunSummary]:
    ids = [r.id for r in runs]
    step_rows = await session.execute(
        select(AiRunStep.run_id, func.count()).where(AiRunStep.run_id.in_(ids)).group_by(AiRunStep.run_id)
    )
    steps: dict[int, int] = {run_id: count for run_id, count in step_rows.all()}
    recorded_rows = await session.execute(
        select(AiRunStep.run_id, func.count())
        .where(
            AiRunStep.run_id.in_(ids),
            AiRunStep.kind == "tool",
            AiRunStep.name == "record_service",
            AiRunStep.response["recorded"].as_boolean().is_(True),
        )
        .group_by(AiRunStep.run_id)
    )
    recorded: dict[int, int] = {run_id: count for run_id, count in recorded_rows.all()}
    scanned_rows = await session.execute(
        select(AiRunStep.run_id, func.sum(AiRunStep.response["saved_services"].as_integer()))
        .where(AiRunStep.run_id.in_(ids), AiRunStep.kind == "tool", AiRunStep.name == "scan_host")
        .group_by(AiRunStep.run_id)
    )
    for run_id, saved in scanned_rows.all():
        recorded[run_id] = recorded.get(run_id, 0) + int(saved or 0)
    agents: dict[int, set[str]] = {}
    tools: dict[int, set[str]] = {}
    name_rows = await session.execute(
        select(AiRunStep.run_id, AiRunStep.kind, AiRunStep.name, AiRunStep.agent)
        .where(AiRunStep.run_id.in_(ids), AiRunStep.kind.in_(("llm", "tool")))
        .distinct()
    )
    for run_id, kind, name, agent in name_rows.all():
        if agent:
            agents.setdefault(run_id, set()).add(agent)
        if kind == "tool" and name:
            tools.setdefault(run_id, set()).add(name)
    results = await run_results(session, runs)
    summaries = []
    for run in runs:
        item = AiRunSummary.model_validate(run)
        context = get_context(run.id)
        item.paused = context is not None and not context.running.is_set()
        item.result, item.report_id = results.get(run.id, (None, None))
        item.step_count = steps.get(run.id, 0)
        item.services_recorded = recorded.get(run.id, 0)
        item.entry_agent = str(run.settings_snapshot.get("entry_agent") or "")
        item.agents = sorted(agents.get(run.id, set()) | ({item.entry_agent} - {""}))
        item.tools = sorted(tools.get(run.id, set()))
        summaries.append(item)
    return summaries


@router.get("/runs", response_model=list[AiRunSummary])
async def list_runs(session: AppSession, limit: int = 50) -> list[AiRunSummary]:
    await reap_orphaned_runs(get_databases())
    result = await session.execute(select(AiRun).order_by(AiRun.id.desc()).limit(limit))
    return await _summaries(session, list(result.scalars().all()))


@router.get("/runs/{run_id}", response_model=AiRunDetail)
async def get_run(run_id: int, session: AppSession) -> AiRunDetail:
    run = await session.get(AiRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    steps = (
        (await session.execute(select(AiRunStep).where(AiRunStep.run_id == run_id).order_by(AiRunStep.idx)))
        .scalars()
        .all()
    )
    summary = (await _summaries(session, [run]))[0]
    return AiRunDetail(
        **summary.model_dump(),
        base_url=run.base_url,
        system_prompt=run.system_prompt,
        settings_snapshot=run.settings_snapshot,
        steps=[AiRunStepRead.model_validate(s) for s in steps],
    )


@router.post("/runs", response_model=AiRunSummary, status_code=202)
async def start_run(payload: AiRunStart, session: AppSession) -> AiRunSummary:
    # One run at a time: the check for an active run and the creation of the next must not interleave
    # with another start (a second click, or the scheduler).
    async with named_lock(RUN_START_LOCK):
        return await _start_run_locked(payload, session)


MCP_PREFLIGHT_TIMEOUT_SECONDS = 5.0


async def _preflight_mcp(session: AppSession, entry_agent: str) -> None:
    """Before an MCP-backed agent starts a run, confirm its MCP server answers, so a down tool backend
    fails fast with a clear message instead of erroring on every tool call mid-run (internal notes)."""
    agent = await session.scalar(select(AiAgent).where(AiAgent.name == entry_agent))
    if agent is None or not agent.enabled:
        return
    mcp_tools = (
        await session.scalars(
            select(AiCustomTool).where(AiCustomTool.kind == "mcp", AiCustomTool.name.in_(agent.enabled_tools))
        )
    ).all()
    if not mcp_tools:
        return
    override = (agent.mcp_url_override or "").strip()
    urls = {override} if override else {t.mcp_url for t in mcp_tools if t.mcp_url}
    for url in sorted(urls):
        reason = await mcp_reachable(url, MCP_PREFLIGHT_TIMEOUT_SECONDS)
        if reason is not None:
            raise HTTPException(
                status_code=409,
                detail=f"Agent {entry_agent!r} needs the MCP server at {url}, but it did not answer "
                f"({reason}). Start the server and try again.",
            )


async def _start_run_locked(payload: AiRunStart, session: AppSession) -> AiRunSummary:
    databases = get_databases()
    discovery = await ensure_default_discovery_settings(session)
    if not discovery.ai_mode_enabled:
        raise HTTPException(
            status_code=409,
            detail="AI Mode is disabled; enable it under Settings > AI > General",
        )
    await reap_orphaned_runs(databases)
    if await running_run_id(databases) is not None:
        raise HTTPException(status_code=409, detail="An AI Mode run is already in progress")

    settings = await ensure_default_ai_mode_settings(session)
    entry = payload.entry_agent or settings.schedule_entry_agent
    if not payload.dry_run:
        await _preflight_mcp(session, entry)
    # The entry agent may raise (or lower) how many devices this run sweeps; 0 keeps the global default.
    entry_agent = await session.scalar(select(AiAgent).where(AiAgent.name == entry))
    max_targets = (entry_agent.max_targets if entry_agent else 0) or settings.max_targets
    targets = payload.targets
    new_cursor: int | None = None
    if not targets:
        # Same rotating, network-scoped selector a scheduled run uses (next_targets): a manual start
        # with no explicit targets no longer silently sticks to the same devices forever once there
        # are more than max_targets of them, and a device whose network was deleted drops out of
        # rotation along with it instead of being targeted forever.
        targets, new_cursor = await next_targets(databases, settings.schedule_cursor, max_targets)
    if not targets and not await network_scope(session):
        raise HTTPException(
            status_code=400, detail="Nothing to look at: no devices are known and no network is configured"
        )
    targets = targets[:max_targets]

    try:
        run_id = await create_run(databases, targets, payload.dry_run, payload.entry_agent, payload.message)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if new_cursor is not None:
        settings.schedule_cursor = new_cursor
        await session.commit()
    spawn(run_agent(databases, run_id), f"ai-run-{run_id}")
    run = await session.get(AiRun, run_id)
    assert run is not None
    await session.refresh(run)
    return (await _summaries(session, [run]))[0]


@router.post("/reset", status_code=204)
async def reset_ai_mode(session: AppSession) -> None:
    """Start from scratch: delete every run, message, agent, custom tool, guardrail and setting, switch
    AI Mode off, and re-create the default settings and agents."""
    async with named_lock(RUN_START_LOCK):
        await reap_orphaned_runs(get_databases())
        if await running_run_id(get_databases()) is not None:
            raise HTTPException(status_code=409, detail="Stop the running AI Mode run before resetting")
        # Children are deleted explicitly: foreign keys are not enforced on pooled connections, so
        # ON DELETE CASCADE cannot be relied on.
        await session.execute(delete(AiMessageDelivery))
        await session.execute(delete(AiMessage))
        await session.execute(delete(AiRunStep))
        await session.execute(delete(AiRun))
        for model in (AiAgent, AiAgentMemory, AiCustomTool, AiMcpServer, AiGuardrail, AiModeSettings):
            await session.execute(delete(model))
        (await ensure_default_discovery_settings(session)).ai_mode_enabled = False
        await session.commit()
        await ensure_default_agents(session)


# --- User-defined tools and guardrails ---------------------------------------


async def _custom_tool_or_404(session: AppSession, tool_id: int) -> AiCustomTool:
    tool = await session.get(AiCustomTool, tool_id)
    if tool is None:
        raise HTTPException(status_code=404, detail="Tool not found")
    return tool


async def _check_tool_name(session: AppSession, name: str, own_id: int | None) -> None:
    if name in ALL_TOOL_NAMES:
        raise HTTPException(status_code=409, detail=f"{name} is a built-in tool name")
    taken = await session.scalar(select(AiCustomTool.id).where(AiCustomTool.name == name))
    if taken is not None and taken != own_id:
        raise HTTPException(status_code=409, detail=f"A tool named {name} already exists")


@router.get("/custom-tools", response_model=list[CustomToolRead])
async def list_custom_tools(session: AppSession) -> list[AiCustomTool]:
    return list((await session.scalars(select(AiCustomTool).order_by(AiCustomTool.name))).all())


@router.post("/custom-tools", response_model=CustomToolRead, status_code=201)
async def create_custom_tool(payload: CustomToolBase, session: AppSession) -> AiCustomTool:
    await _check_tool_name(session, payload.name, None)
    tool = AiCustomTool(**payload.model_dump())
    session.add(tool)
    await session.commit()
    return tool


@router.post("/custom-tools/test-all", response_model=list[ToolTestResult])
async def test_all_custom_tools_route(session: AppSession) -> list[ToolTestResult]:
    """Actually calls every enabled custom tool (see app.llm.tool_test) - not a listing check."""
    tools = list(await session.scalars(select(AiCustomTool).where(AiCustomTool.enabled)))
    guardrails = list(await session.scalars(select(AiGuardrail).where(AiGuardrail.enabled)))
    return await test_all_custom_tools(get_databases(), tools, guardrails)


@router.put("/custom-tools/{tool_id}", response_model=CustomToolRead)
async def update_custom_tool(tool_id: int, payload: CustomToolBase, session: AppSession) -> AiCustomTool:
    tool = await _custom_tool_or_404(session, tool_id)
    await _check_tool_name(session, payload.name, tool_id)
    for field, value in payload.model_dump().items():
        setattr(tool, field, value)
    await session.commit()
    return tool


@router.delete("/custom-tools/{tool_id}", status_code=204)
async def delete_custom_tool(tool_id: int, session: AppSession) -> None:
    tool = await _custom_tool_or_404(session, tool_id)
    settings = await ensure_default_ai_mode_settings(session)
    settings.enabled_tools = [n for n in settings.enabled_tools if n != tool.name]
    for agent in await session.scalars(select(AiAgent)):
        if tool.name in agent.enabled_tools:
            agent.enabled_tools = [n for n in agent.enabled_tools if n != tool.name]
    await session.delete(tool)
    await session.commit()


@router.post("/custom-tools/{tool_id}/test", response_model=ToolTestResult)
async def test_custom_tool_route(tool_id: int, session: AppSession) -> ToolTestResult:
    """Actually calls this one tool (see app.llm.tool_test) - not a listing check."""
    tool = await _custom_tool_or_404(session, tool_id)
    guardrails = list(await session.scalars(select(AiGuardrail).where(AiGuardrail.enabled)))
    return await test_custom_tool(get_databases(), tool, guardrails)


@router.get("/guardrails", response_model=list[GuardrailRead])
async def list_guardrails(session: AppSession) -> list[AiGuardrail]:
    return list((await session.scalars(select(AiGuardrail).order_by(AiGuardrail.id))).all())


@router.post("/guardrails", response_model=GuardrailRead, status_code=201)
async def create_guardrail(payload: GuardrailBase, session: AppSession) -> AiGuardrail:
    rule = AiGuardrail(**payload.model_dump())
    session.add(rule)
    await session.commit()
    return rule


@router.put("/guardrails/{rule_id}", response_model=GuardrailRead)
async def update_guardrail(rule_id: int, payload: GuardrailBase, session: AppSession) -> AiGuardrail:
    rule = await session.get(AiGuardrail, rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="Guardrail not found")
    for field, value in payload.model_dump().items():
        setattr(rule, field, value)
    await session.commit()
    return rule


@router.delete("/guardrails/{rule_id}", status_code=204)
async def delete_guardrail(rule_id: int, session: AppSession) -> None:
    rule = await session.get(AiGuardrail, rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="Guardrail not found")
    await session.delete(rule)
    await session.commit()
