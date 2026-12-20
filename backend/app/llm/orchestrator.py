"""Runs a team of AI Mode agents that coordinate over the message bus.

A run starts by publishing a task message to the entry agent's topic. Each
agent is an asyncio task that waits on its subscription queue; when a message
arrives it runs one bounded tool-calling loop (the same loop the single-agent
version had), then acknowledges the message. Agents talk to each other only by
publishing: through the `publish_message` tool, by their final answer (published
as `result.<name>`), or automatically when they record a service
(`discovery.service.found`). The run is finished when no message is queued,
being handled, or waiting for a human.

Human-in-the-loop: an agent configured with `require_approval` has its outgoing
messages and/or tool calls parked as *held* messages; a human approves (optionally
editing), or rejects with a reason, via the API. A rejection is returned to the
agent as the tool result so it can adapt.
"""

import asyncio
import datetime
import json
import re
import time
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select

from app.background import spawn
from app.db.session import Databases
from app.domain.enums import EventSeverity
from app.domain.models import (
    AiAgentMemory,
    AiCustomTool,
    AiGuardrail,
    AiMessage,
    AiRun,
    Event,
    Integration,
    utcnow,
)
from app.llm import host_facts
from app.llm.agent import DEFAULT_SYSTEM_PROMPT, Recorder, _active, _clip
from app.llm.agent_tools import dispatch, effective_memory_limits, schemas_for, tools_missing_a_program
from app.llm.agent_tools import save_report as _save_report_tool
from app.llm.bus import APPROVAL_PREFIX, BusError, Envelope, MessageBus, get_message_bus, topic_matches
from app.llm.client import LLMRequestError, call_chat_completions
from app.llm.custom_tools import check_guardrails, run_custom_tool, string_values
from app.llm.custom_tools import schema_for as custom_schema_for
from app.llm.guardrail_scope import guardrails_for
from app.llm.inspect_tools import ALWAYS_ASK_TOOLS, MUTATING_TOOLS
from app.llm.provider import load_api_key
from app.llm.tool_base import AgentToolError
from app.llm.usage import record_usage
from app.logging_setup import get_logger
from app.prompts import load_prompt
from app.reports.builder import build_snapshot, snapshot_markdown
from app.reports.run_report import collect_scopes, run_digest, save_run_reports

logger = get_logger(__name__)

LLM_TIMEOUT_SECONDS = 300.0
MAX_REPLY_TOKENS = 8192
"""Normal replies use a few hundred tokens. A local model sometimes keeps writing without end, and Ollama
then answers nobody else until it stops: every waiting agent times out together."""
REPLY_TOO_LONG = "Your last reply was cut off because it was too long. Answer briefly or call one tool."
APPROVAL_TIMEOUT_SECONDS = 600.0
MAX_RUN_SECONDS = 1800.0
TOOL_CONCURRENCY = 4
INCOMPLETE_SUMMARY = "Stopped at the iteration limit."
"""Published instead of a real answer when an agent's loop runs out before it produces one - a sentinel
so the reporter (and anyone else reading result.<agent>) can tell a non-answer from a real one, instead
of treating this short generic string as if it were a real finding about a real host."""

GOD_SHELL_PROMPT = "\n\n" + load_prompt("god_shell")
"""Appended only while the agent holds god_shell: its stock prompt speaks of read-only tools."""


@dataclass
class AgentCfg:
    name: str
    role: str
    system_prompt: str
    base_url: str
    model: str
    temperature: float
    max_iterations: int
    enabled_tools: list[str]
    subscribes: list[str]
    publishes: list[str]
    require_approval: str
    mcp_url_override: str | None = None
    """Replaces every MCP custom tool's mcp_url for this agent's calls only."""
    mcp_timeout_seconds: float = 0.0
    """0 uses custom_tools.MCP_TIMEOUT_SECONDS."""
    allow_changes: bool = False
    allow_any_target: bool = False
    """Skip the single-IP target-scope check for this agent's MCP tool calls (lets web tools take a URL)."""
    llm_timeout_seconds: float = 0.0
    """0 uses the run's default model call timeout."""
    max_run_minutes: float = 0.0
    """0 uses the run's default time limit (AiModeSettings.max_run_minutes). Measured from the run's
    start, same as the run-wide limit - see RunContext.agent_deadlines."""
    credential_id: int | None = None
    """OpenRouter API key reference; the key is read from the credential store for each call."""
    provider: str = "ollama"
    fallback_provider: str = ""
    """'' = no fallback configured. If the primary model call fails, it is retried once here."""
    fallback_base_url: str = ""
    fallback_model: str = ""
    fallback_credential_id: int | None = None


@dataclass
class Decision:
    approved: bool
    payload: dict[str, Any] | None = None
    reason: str = ""


@dataclass
class RunContext:
    run_id: int
    databases: Databases
    bus: MessageBus
    recorder: Recorder
    agents: dict[str, AgentCfg]
    base_url: str
    dry_run: bool
    custom_tools: dict[str, AiCustomTool]
    guardrails: list[AiGuardrail]
    running: asyncio.Event = field(default_factory=asyncio.Event)
    """Set while the run is active; cleared while a human has paused it."""
    decisions: dict[int, Decision] = field(default_factory=dict)
    waiters: dict[int, asyncio.Future[Decision]] = field(default_factory=dict)
    summaries: dict[str, str] = field(default_factory=dict)
    facts: list[str] = field(default_factory=list)
    """What Banana read from the hosts itself when the run started - see host_facts."""
    conclusions: dict[str, list[str]] = field(default_factory=dict)
    """What each inspector already answered in this run, after using tools - see _earlier_conclusions."""
    errors: list[str] = field(default_factory=list)
    recorded: int = 0
    entry_agent: str = ""
    capture_narrative: bool = False
    """True while the reporter writes its run-end summary: its save_report then fills `narrative`
    instead of saving a report of its own, because the run's per-network reports are assembled from
    the database and only carry the narrative on top."""
    narrative: str | None = None
    stopped: bool = False
    stop_reason: str | None = None
    """manual | time_limit"""
    task: asyncio.Task[None] | None = None
    started_at: datetime.datetime = field(default_factory=utcnow)
    max_seconds: float = MAX_RUN_SECONDS
    default_max_run_minutes: float = 0.0
    """AiModeSettings.max_run_minutes at run start - the time budget an agent with its own
    max_run_minutes == 0 uses. Falls back to max_seconds/60 when unset (e.g. a RunContext built
    without it, such as in a test)."""
    agent_deadlines: dict[str, datetime.datetime] = field(default_factory=dict)
    """Each agent's own stop point, computed once at run start from its max_run_minutes (or the
    default above when unset) - independent of max_seconds, the run-wide backstop. Populated in
    __post_init__."""
    deadline_task: asyncio.Task[None] | None = None
    """Watches agent_deadlines and stops an agent whose own budget ran out; cancelled alongside the
    per-agent workers when the run ends."""
    llm_timeout_seconds: float = LLM_TIMEOUT_SECONDS
    """How long a single model call may take - configurable (AiModeSettings.llm_call_timeout_seconds)
    since self-hosted Ollama on modest hardware can genuinely need more than the 120s default."""
    agent_state: dict[str, str] = field(default_factory=dict)
    """working (handling a message) | waiting (nothing to do right now)"""
    doing: dict[str, dict[str, Any]] = field(default_factory=dict)
    """Per agent, the tool call it made last: the tool and the host or command, for the live workflow."""
    workers: dict[str, asyncio.Task[None]] = field(default_factory=dict)
    stopped_agents: set[str] = field(default_factory=set)
    """Agents a human stopped during this run; they receive nothing until started again."""
    ollama_gate: asyncio.Semaphore = field(default_factory=lambda: asyncio.Semaphore(1))
    """Caps in-flight model calls to an Ollama host across every agent in this run - see
    AiModeSettings.ollama_max_concurrent_calls. Independent of TOOL_CONCURRENCY, which only bounds
    tool-call fan-out within one agent's turn."""
    openrouter_gate: asyncio.Semaphore = field(default_factory=lambda: asyncio.Semaphore(4))
    """Same cap for OpenRouter - see AiModeSettings.openrouter_max_concurrent_calls."""

    @property
    def report_reserve(self) -> float:
        """Seconds at the end of the time limit kept for the reporter's analysis, so that a run which uses
        up its time still says what to fix first."""
        if self.dry_run or self.entry_agent == "reporter" or "reporter" not in self.agents:
            return 0.0
        return min(MAX_REPORT_RESERVE_SECONDS, self.max_seconds * 0.2)

    @property
    def deadline(self) -> datetime.datetime:
        return self.started_at + datetime.timedelta(seconds=self.max_seconds)

    def provider_gate(self, provider: str) -> asyncio.Semaphore:
        return self.openrouter_gate if provider == "openrouter" else self.ollama_gate

    def set_state(self, agent: str, state: str) -> None:
        if self.agent_state.get(agent) != state:
            self.agent_state[agent] = state
            self.bus.emit_run_event(self.run_id, "run")

    def __post_init__(self) -> None:
        self.running.set()
        default_minutes = self.default_max_run_minutes or (self.max_seconds / 60)
        for name, cfg in self.agents.items():
            minutes = cfg.max_run_minutes or default_minutes
            self.agent_deadlines[name] = self.started_at + datetime.timedelta(minutes=minutes)

    def decide(self, message_id: int, decision: Decision) -> None:
        """Called by the API when a human answers a held message."""
        self.decisions[message_id] = decision
        waiter = self.waiters.get(message_id)
        if waiter is not None and not waiter.done():
            waiter.set_result(decision)

    async def wait_for_decision(self, message_id: int) -> Decision:
        if message_id in self.decisions:
            return self.decisions.pop(message_id)
        waiter: asyncio.Future[Decision] = asyncio.get_running_loop().create_future()
        self.waiters[message_id] = waiter
        try:
            return await asyncio.wait_for(waiter, APPROVAL_TIMEOUT_SECONDS)
        except TimeoutError:
            return Decision(False, reason="approval timed out")
        finally:
            self.waiters.pop(message_id, None)
            self.decisions.pop(message_id, None)

    def pause(self) -> None:
        self.running.clear()
        self.bus.emit_run_event(self.run_id, "run")

    def resume(self) -> None:
        self.running.set()
        self.bus.emit_run_event(self.run_id, "run")

    def stop(self, reason: str = "manual") -> None:
        self.stopped = True
        self.stop_reason = reason
        self.running.set()
        if self.task is not None:
            self.task.cancel()


_contexts: dict[int, RunContext] = {}


def _patterns(cfg: AgentCfg) -> list[str]:
    """Every agent can always be given a task directly, which is how a human starts a run at one agent."""
    task_topic = f"task.{cfg.name}"
    return cfg.subscribes if task_topic in cfg.subscribes else [*cfg.subscribes, task_topic]


async def stop_agent(ctx: RunContext, name: str) -> None:
    """Stops one agent mid-run: its current work is cancelled, queued messages are dropped, messages
    it had parked for approval are rejected, and it receives nothing more until started again."""
    worker = ctx.workers.pop(name, None)
    ctx.stopped_agents.add(name)
    await ctx.bus.unsubscribe(ctx.run_id, name)
    if worker is not None:
        worker.cancel()
        await asyncio.gather(worker, return_exceptions=True)
    async with ctx.databases.app_session_factory() as session:
        held = list(
            await session.scalars(
                select(AiMessage.id).where(
                    AiMessage.run_id == ctx.run_id, AiMessage.sender == name, AiMessage.status == "held"
                )
            )
        )
    for message_id in held:
        await ctx.bus.reject(message_id, "the agent was stopped")
    ctx.agent_state.pop(name, None)
    ctx.bus.emit_run_event(ctx.run_id, "run")


def start_agent(ctx: RunContext, name: str) -> None:
    """Brings a stopped agent back into the active run."""
    cfg = ctx.agents[name]
    queue = ctx.bus.subscribe(ctx.run_id, name, _patterns(cfg))
    ctx.workers[name] = asyncio.create_task(_agent_loop(ctx, cfg, queue))
    ctx.stopped_agents.discard(name)
    ctx.bus.emit_run_event(ctx.run_id, "run")


AGENT_DEADLINE_SWEEP_SECONDS = 5.0
MAX_REPORT_RESERVE_SECONDS = 300.0


async def _agent_deadline_sweep(ctx: RunContext) -> None:
    """Stops one agent at a time once its own max_run_minutes (or the AI Mode default, when unset)
    elapses, independently of the run-wide backstop (max_seconds) - the run itself keeps going for
    whichever agents still have budget left. See internal notes."""
    while True:
        await asyncio.sleep(AGENT_DEADLINE_SWEEP_SECONDS)
        await ctx.running.wait()
        now = utcnow()
        for name, deadline in list(ctx.agent_deadlines.items()):
            if now < deadline or name in ctx.stopped_agents or name not in ctx.workers:
                continue
            cfg = ctx.agents[name]
            minutes = cfg.max_run_minutes or ctx.default_max_run_minutes or (ctx.max_seconds / 60)
            ctx.summaries.setdefault(
                name, f"Stopped automatically: its own {minutes:g} minute time limit was reached."
            )
            await stop_agent(ctx, name)


def spawn_run(databases: Databases, run_id: int) -> None:
    """Runs a created run in the background (used by the scheduler and the API)."""
    spawn(run_agent(databases, run_id), f"ai-run-{run_id}")


def active_context() -> RunContext | None:
    """The run in progress, if any (only one run is active at a time)."""
    return next(iter(_contexts.values()), None)


def get_context(run_id: int) -> RunContext | None:
    return _contexts.get(run_id)


def _team_context(cfg: AgentCfg, agents: dict[str, AgentCfg]) -> str:
    others = [f"- {a.name}: {a.role or 'no description'}" for a in agents.values() if a.name != cfg.name]
    lines = [
        f"\n\nYou are agent '{cfg.name}' in a team that coordinates over a publish/subscribe message bus.",
        f"You receive messages on: {', '.join(cfg.subscribes) or 'nothing'}.",
    ]
    if "publish_message" in cfg.enabled_tools:
        allowed = ", ".join(cfg.publishes) or "none"
        lines.append(f"With publish_message you may send messages to topics matching: {allowed}.")
    lines.append("Your final answer is published automatically for the team." if cfg.publishes else "")
    if others:
        lines.append("Other agents:\n" + "\n".join(others))
    return "\n".join(line for line in lines if line)


async def _memory_context(databases: Databases, agent_name: str) -> str:
    """Injects this agent's most recent `remember` notes into its system prompt, newest first,
    up to its effective total-character budget (memory_max_inject_chars, default or override -
    see effective_memory_limits) rather than a fixed note count: this is what actually bounds
    the context-window cost of memory per call. The single most recent note is always included,
    truncated to the budget if it alone exceeds it, so a tight budget still carries the latest
    fact instead of silently injecting nothing."""
    async with databases.app_session_factory() as session:
        _, _, max_inject_chars = await effective_memory_limits(session, agent_name)
        rows = (
            (
                await session.execute(
                    select(AiAgentMemory.content)
                    .where(AiAgentMemory.agent_name == agent_name)
                    .order_by(AiAgentMemory.created_at.desc(), AiAgentMemory.id.desc())
                )
            )
            .scalars()
            .all()
        )
    if not rows:
        return ""
    selected: list[str] = []
    total = 0
    for content in rows:
        if not selected:
            selected.append(content[:max_inject_chars])
            total = len(selected[0])
            continue
        if total + len(content) > max_inject_chars:
            break
        selected.append(content)
        total += len(content)
    notes = "\n".join(f"- {note}" for note in selected)
    return f"\n\nNotes you saved for yourself in earlier runs:\n{notes}"


async def _publish(
    ctx: RunContext, cfg: AgentCfg, env: Envelope, topic: str, payload: dict[str, Any]
) -> dict[str, Any]:
    """An agent publishes: checks its allow-list, parks the message for a human if it must,
    then delivers it."""
    if not any(topic_matches(p, topic) for p in cfg.publishes):
        raise AgentToolError(f"{cfg.name} may not publish to {topic!r}; allowed: {cfg.publishes}")
    hold = cfg.require_approval in ("messages", "both")
    try:
        message = await ctx.bus.publish(
            ctx.run_id,
            topic,
            cfg.name,
            payload,
            correlation_id=env.correlation_id,
            hops=env.hops + 1,
            hold=hold,
        )
    except BusError as exc:
        raise AgentToolError(str(exc)) from exc
    if hold:
        ctx.set_state(cfg.name, "held")
        try:
            decision = await ctx.wait_for_decision(message.id)
        finally:
            ctx.set_state(cfg.name, "tool")
        if not decision.approved:
            await ctx.bus.reject(message.id, decision.reason or "rejected")
            raise AgentToolError(f"a human rejected this message: {decision.reason or 'no reason given'}")
        await ctx.bus.release(message.id, decision.payload)
    return {"published": True, "topic": topic, "message_id": message.id}


async def _ask_human_about_tool(
    ctx: RunContext, cfg: AgentCfg, env: Envelope, name: str, arguments: dict[str, Any]
) -> dict[str, Any]:
    """Parks a tool call as an approval request; returns the (possibly edited) arguments."""
    request = await ctx.bus.publish(
        ctx.run_id,
        f"{APPROVAL_PREFIX}tool.{cfg.name}",
        cfg.name,
        {"tool": name, "arguments": arguments},
        correlation_id=env.correlation_id,
        hops=env.hops,
        hold=True,
    )
    ctx.set_state(cfg.name, "held")
    try:
        decision = await ctx.wait_for_decision(request.id)
    finally:
        ctx.set_state(cfg.name, "tool")
    if not decision.approved:
        await ctx.bus.reject(request.id, decision.reason or "rejected")
        raise AgentToolError(f"a human rejected this tool call: {decision.reason or 'no reason given'}")
    await ctx.bus.release(request.id, decision.payload)
    edited = (decision.payload or {}).get("arguments")
    return edited if isinstance(edited, dict) else arguments


async def _run_tool(
    ctx: RunContext, cfg: AgentCfg, env: Envelope, name: str, raw_args: Any
) -> tuple[Any, dict[str, Any]]:
    started = time.monotonic()
    arguments: Any = raw_args
    try:
        arguments = raw_args if isinstance(raw_args, dict) else json.loads(raw_args or "{}")
        if name not in cfg.enabled_tools:
            raise AgentToolError(f"unknown or disabled tool {name!r}")
        shown = {k: arguments[k] for k in ("host", "ip", "target", "targets", "command") if k in arguments}
        ctx.doing[cfg.name] = {"tool": name, "request": shown}
        if name in MUTATING_TOOLS and not cfg.allow_changes:
            raise AgentToolError(f"{cfg.name} may not change hosts, so {name!r} is refused")
        asks_human = cfg.require_approval in ("tools", "both") or name in ALWAYS_ASK_TOOLS
        if asks_human and name != "publish_message":
            arguments = await _ask_human_about_tool(ctx, cfg, env, name, arguments)
        if name not in ctx.custom_tools:  # a custom tool checks its own inside run_custom_tool
            rules = guardrails_for(name, ctx.guardrails, custom_tool=False)
            check_guardrails(rules, string_values(arguments))
        if name == "publish_message":
            result: Any = await _publish(
                ctx, cfg, env, str(arguments.get("topic", "")), {"text": str(arguments.get("content", ""))}
            )
        elif name in ctx.custom_tools:
            result = await run_custom_tool(
                ctx.databases,
                ctx.custom_tools[name],
                ctx.guardrails,
                arguments,
                cfg.mcp_url_override,
                cfg.mcp_timeout_seconds,
                cfg.allow_any_target,
            )
        elif name == "save_report" and ctx.capture_narrative:
            ctx.narrative = str(arguments.get("content") or "").strip() or None
            result = {"saved": True, "note": "this becomes the analysis section of the run's reports"}
        else:
            result = await dispatch(
                ctx.databases,
                name,
                arguments,
                enabled=cfg.enabled_tools,
                dry_run=ctx.dry_run,
                agent_name=cfg.name,
                run_id=ctx.run_id,
            )
        if name == "record_service" and (result.get("recorded") or result.get("dry_run")):
            ctx.recorded += 1 if result.get("recorded") else 0
            await _announce_service(ctx, cfg, env, arguments, result)
        if name == "scan_host":
            ctx.recorded += int(result.get("saved_services") or 0)
        if name == "report_open_ports" and (result.get("reported") or result.get("dry_run")):
            await _announce_ports(ctx, cfg, env, arguments, result)
    except (AgentToolError, json.JSONDecodeError) as exc:
        if not isinstance(arguments, dict):
            arguments = {"raw": raw_args}
        result = {"error": str(exc)}
    await ctx.recorder.step(
        kind="tool",
        name=name,
        agent=cfg.name,
        request=_clip(arguments),
        response=_clip(result),
        duration_ms=int((time.monotonic() - started) * 1000),
    )
    return result, arguments


async def _announce_service(
    ctx: RunContext, cfg: AgentCfg, env: Envelope, arguments: dict[str, Any], result: dict[str, Any]
) -> None:
    """Recording a service is an event other agents may care about, so it is
    announced on the bus automatically rather than relying on the model to do so."""
    payload = {k: arguments.get(k) for k in ("ip", "port", "service_type", "name", "product", "version")}
    payload["service_id"] = result.get("service_id")
    if result.get("dry_run"):
        payload["dry_run"] = True  # announced so the team still reacts, but nothing was written
    try:
        await ctx.bus.publish(
            ctx.run_id,
            "discovery.service.found",
            cfg.name,
            payload,
            correlation_id=env.correlation_id,
            hops=env.hops + 1,
        )
    except BusError as exc:
        logger.warning("service_announcement_dropped", error=str(exc))


async def _announce_ports(
    ctx: RunContext, cfg: AgentCfg, env: Envelope, arguments: dict[str, Any], result: dict[str, Any]
) -> None:
    """Finding open ports on a host is handed off automatically, same as _announce_service, so the
    agent that identifies what is running on them (a custom agent; the built-in discoverer identifies them
    itself with scan_host) does not depend on the
    model remembering to publish_message itself."""
    payload = {"ip": arguments.get("ip"), "ports": arguments.get("ports")}
    if result.get("dry_run"):
        payload["dry_run"] = True
    try:
        await ctx.bus.publish(
            ctx.run_id,
            "discovery.ports.found",
            cfg.name,
            payload,
            correlation_id=env.correlation_id,
            hops=env.hops + 1,
        )
    except BusError as exc:
        logger.warning("ports_announcement_dropped", error=str(exc))


def _message_text(env: Envelope) -> str:
    payload = env.payload
    if set(payload) == {"text"}:
        return f"Message on topic {env.topic} from {env.sender}:\n{payload['text']}"
    text = payload.get("text", "")
    targets = payload.get("targets")
    networks = payload.get("networks")
    extra = {k: v for k, v in payload.items() if k not in ("text", "targets", "networks")}
    lines = [f"Message on topic {env.topic} from {env.sender}:", str(text)]
    if targets:
        # Spelled out plainly and separately from the task text: a target list is authoritative and
        # must not be second-guessed against wording in the text above, which may be more general
        # ("every host") than the actual, narrower list this run was started with.
        lines.append(
            f"\nTargets (the only hosts this is about, regardless of wording above): {', '.join(targets)}"
        )
    if networks:
        lines.append("\nConfigured networks (the complete list):")
        lines.extend(
            f"- {n['name']}: {n['cidr']} ({n['devices']} known devices"
            f"{'; none yet, sweep it with discover_hosts if you have that tool' if not n['devices'] else ''})"
            for n in networks
        )
    if extra:
        lines.append(f"\n{json.dumps(extra)}")
    return "\n".join(lines)


MAX_CONCLUSION_CHARS = 1500


def _known_facts(ctx: RunContext, cfg: AgentCfg) -> str:
    if not ctx.facts or "record_finding" not in cfg.enabled_tools:
        return ""
    return (
        "\n\nFacts Banana already read from the hosts and recorded. Use them as they are: do not check or "
        "record them again, also not in other words. They are only a start: still do all your other checks "
        "on these hosts.\n" + "\n".join(ctx.facts)
    )


def _earlier_conclusions(ctx: RunContext, cfg: AgentCfg) -> str:
    """Every message starts a new conversation, so without this an inspector that is asked about a host
    twice in one run does its whole check twice."""
    earlier = ctx.conclusions.get(cfg.name)
    if not earlier:
        return ""
    return (
        "\n\nYou already answered earlier messages in this run. Those checks are done and their findings "
        "saved: do not repeat them or record them again. Do only what this message still needs, and if "
        "nothing is left, say so in one sentence. Your earlier answers:\n" + "\n---\n".join(earlier)
    )


async def _handle(ctx: RunContext, cfg: AgentCfg, env: Envelope) -> None:
    """One bounded tool-calling loop in response to one message."""
    tools = {t["function"]["name"]: t for t in schemas_for(cfg.enabled_tools)}
    tools.update({n: custom_schema_for(t) for n, t in ctx.custom_tools.items() if n in cfg.enabled_tools})
    memory = await _memory_context(ctx.databases, cfg.name) if "remember" in cfg.enabled_tools else ""
    messages: list[dict[str, Any]] = [
        {
            "role": "system",
            "content": (cfg.system_prompt or DEFAULT_SYSTEM_PROMPT)
            + (GOD_SHELL_PROMPT if "god_shell" in tools else "")
            + _team_context(cfg, ctx.agents)
            + memory,
        },
        {
            "role": "user",
            "content": _message_text(env) + _known_facts(ctx, cfg) + _earlier_conclusions(ctx, cfg),
        },
    ]
    summary = INCOMPLETE_SUMMARY
    gate = asyncio.Semaphore(TOOL_CONCURRENCY)
    cut_off = reminded = False
    for _ in range(cfg.max_iterations):
        await ctx.running.wait()
        started = time.monotonic()
        ctx.set_state(cfg.name, "llm")
        provider_used, base_url_used, model_used, credential_used = (
            cfg.provider,
            cfg.base_url,
            cfg.model,
            cfg.credential_id,
        )
        try:
            api_key = await load_api_key(ctx.databases, credential_used)
            async with ctx.provider_gate(provider_used):
                response = await call_chat_completions(
                    base_url=base_url_used,
                    api_key=api_key,
                    model=model_used,
                    messages=messages,
                    tools=list(tools.values()),
                    timeout=cfg.llm_timeout_seconds or ctx.llm_timeout_seconds,
                    temperature=cfg.temperature,
                    max_tokens=MAX_REPLY_TOKENS,
                )
        except LLMRequestError:
            if not cfg.fallback_provider:
                raise
            logger.warning(
                "ai_model_fallback", agent=cfg.name, primary=model_used, fallback=cfg.fallback_model
            )
            provider_used, base_url_used, model_used, credential_used = (
                cfg.fallback_provider,
                cfg.fallback_base_url,
                cfg.fallback_model,
                cfg.fallback_credential_id,
            )
            api_key = await load_api_key(ctx.databases, credential_used)
            async with ctx.provider_gate(provider_used):
                response = await call_chat_completions(
                    base_url=base_url_used,
                    api_key=api_key,
                    model=model_used,
                    messages=messages,
                    tools=list(tools.values()),
                    timeout=cfg.llm_timeout_seconds or ctx.llm_timeout_seconds,
                    temperature=cfg.temperature,
                    max_tokens=MAX_REPLY_TOKENS,
                )
        message = response["choices"][0]["message"]
        usage = response.get("usage") or {}
        requested = message.get("tool_calls") or []
        prompt_tokens = int(usage.get("prompt_tokens") or 0)
        completion_tokens = int(usage.get("completion_tokens") or 0)
        await ctx.recorder.step(
            kind="llm",
            name=model_used,
            agent=cfg.name,
            request=_clip(messages),
            response=_clip(
                {
                    "content": message.get("content"),
                    "reasoning": message.get("reasoning") or message.get("thinking"),
                    "tool_calls": [
                        {"name": c["function"]["name"], "arguments": c["function"]["arguments"]}
                        for c in requested
                    ],
                }
            ),
            duration_ms=int((time.monotonic() - started) * 1000),
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )
        await ctx.recorder.add_tokens(prompt_tokens, completion_tokens)
        await record_usage(
            ctx.databases,
            source="agent",
            agent=cfg.name,
            provider=provider_used,
            model=model_used,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )

        finish_length = not requested and response["choices"][0].get("finish_reason") == "length"
        if finish_length and not cut_off:
            cut_off = True
            messages.append({"role": "user", "content": REPLY_TOO_LONG})
            continue
        if finish_length:
            # Cut off twice despite the reminder - common with reasoning models that spend the whole
            # token budget on reasoning and return empty content. A by-product summary must not fail the
            # run: keep whatever came back and finish. An empty reporter analysis falls through to the
            # "no analysis; tables are complete" path and the fallback report, so a run that did its work
            # stays "done" instead of flipping the whole run to "error".
            logger.warning("ai_reply_cut_off_twice", agent=cfg.name, max_tokens=MAX_REPLY_TOKENS)
            summary = message.get("content") or ""
            break
        if not requested:
            summary = message.get("content") or ""
            claims_it_saved = (
                ctx.capture_narrative and ctx.narrative is None and _written_analysis(summary) is None
            )
            if cfg.name == "reporter" and claims_it_saved and not reminded:
                reminded = True
                messages += [message, {"role": "user", "content": NOTHING_SAVED}]
                continue
            break
        messages.append(message)
        ctx.set_state(cfg.name, "tool")
        # A model often asks for a scan per host in one reply. Run them together (a few at a time):
        # one after another, ten 60 s timeouts turn a single model turn into ten minutes.
        async def run_one(call: dict[str, Any]) -> Any:
            async with gate:
                function = call["function"]
                result, _ = await _run_tool(ctx, cfg, env, function["name"], function["arguments"])
            return result

        results = await asyncio.gather(*(run_one(call) for call in requested))
        for call, result in zip(requested, results, strict=True):
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.get("id", call["function"]["name"]),
                    "content": json.dumps(result, default=str),
                }
            )

    if ctx.summaries.get(cfg.name, INCOMPLETE_SUMMARY) == INCOMPLETE_SUMMARY:
        ctx.summaries[cfg.name] = summary  # a later complete answer replaces "stopped at the limit"
    used_tools = any(m.get("role") == "tool" for m in messages)
    if "record_finding" in cfg.enabled_tools and used_tools and summary and summary != INCOMPLETE_SUMMARY:
        ctx.conclusions.setdefault(cfg.name, []).append(summary[:MAX_CONCLUSION_CHARS])
    topic = f"result.{cfg.name}"
    if summary and any(topic_matches(p, topic) for p in cfg.publishes):
        result_payload: dict[str, Any] = {"text": summary}
        if summary == INCOMPLETE_SUMMARY:
            # Nothing real to report - give whoever reads this the actual targets from the original
            # message instead of leaving them to guess hosts from a generic sentence (see REPORTER_PROMPT).
            result_payload["incomplete"] = True
            original_targets = env.payload.get("targets") if isinstance(env.payload, dict) else None
            if original_targets:
                result_payload["targets"] = original_targets
        try:
            await _publish(ctx, cfg, env, topic, result_payload)
        except AgentToolError as exc:
            await _record_error(ctx, cfg.name, str(exc))


async def _record_error(ctx: RunContext, agent: str, error: str) -> None:
    """Writes an error step to the trace; failing to do so must never take the agent down with it."""
    try:
        await ctx.recorder.step(kind="error", agent=agent, request={}, response={"error": error})
    except Exception:  # noqa: BLE001
        logger.warning("ai_error_step_not_recorded", agent=agent, exc_info=True)


async def _publish_failure(ctx: RunContext, cfg: AgentCfg, env: Envelope, error: str) -> None:
    """A failed agent still answers on its result topic, marked incomplete, so the agents waiting for it
    (and the trace) know it is not coming instead of never starting."""
    topic = f"result.{cfg.name}"
    if not any(topic_matches(p, topic) for p in cfg.publishes):
        return
    text = f"{cfg.name} failed before it could answer: {error}"
    payload: dict[str, Any] = {"text": text, "incomplete": True}
    targets = env.payload.get("targets") if isinstance(env.payload, dict) else None
    if targets:
        payload["targets"] = targets
    try:
        await _publish(ctx, cfg, env, topic, payload)
    except AgentToolError as exc:
        await _record_error(ctx, cfg.name, str(exc))


async def _reporter_fallback_report(ctx: RunContext, error: str) -> None:
    """If reporter itself fails (e.g. its own LLM call times out) before producing anything, a plain
    snapshot-based report is still better than nothing: the same renderer the manual "Save report"
    button already uses, so a run that gets this far still leaves something behind instead of just an
    error with nothing salvaged."""
    try:
        snapshot = await build_snapshot(ctx.databases)
        content = (
            f"**Automatic fallback.** The reporter agent's own analysis failed ({error}) before it could "
            "finish, so this is the current network snapshot rather than a narrative written from "
            "whatever triggered this run.\n\n" + snapshot_markdown(snapshot)
        )
        title = "Reporter fallback (analysis failed)"
        await _save_report_tool(ctx.databases, {"title": title, "content": content}, agent_name="reporter")
    except Exception:  # noqa: BLE001 - a failed fallback must not raise past an already-failed agent
        logger.warning("ai_reporter_fallback_failed", exc_info=True)


def _is_folded_into_run_report(ctx: RunContext, cfg: AgentCfg, env: Envelope) -> bool:
    """When another agent started the run, the reporter does not write a report per result message: the
    run's reports are assembled once, per network, when the run ends. A run the reporter was asked to
    start itself (the Reports page) still gets its own report."""
    return cfg.name == "reporter" and ctx.entry_agent != "reporter" and env.topic.startswith("result.")


MIN_ANALYSIS_CHARS = 200
NOTHING_SAVED = (
    "Nothing was saved: you did not call save_report. Call it now, with a title and the whole Markdown "
    "analysis as content."
)


def _written_analysis(answer: str) -> str | None:
    """A small model sometimes answers with the analysis instead of passing it to save_report, which is
    fine, or only claims that it saved one, which is not. It may also type out the arguments of save_report
    as JSON: the analysis is then their content."""
    fenced = re.search(r"```markdown\n(.*)```", answer, re.DOTALL)
    if fenced:
        return fenced[1].strip()
    typed = re.sub(r"\A```(?:json)?\s*|\s*```\Z", "", answer.strip())
    if typed.startswith("{"):
        try:
            arguments = json.loads(typed, strict=False)
        except ValueError:
            return None
        arguments = arguments.get("arguments", arguments)
        content = arguments.get("content") if isinstance(arguments, dict) else None
        return (content.strip() or None) if isinstance(content, str) else None
    return answer if len(answer) >= MIN_ANALYSIS_CHARS else None


async def _write_run_reports(ctx: RunContext) -> None:
    """Asks the reporter for a short narrative (if it is in the run and enabled), then saves the per-network
    reports. Never raises: a failure here must not turn a finished run into an error."""
    try:
        scopes = await collect_scopes(ctx.databases, ctx.run_id)
        if not scopes:
            return
        notes = [f"Agent error: {e}" for e in ctx.errors[:5]]
        if ctx.stop_reason:
            notes.append("The run was stopped before it finished, so some hosts may be incomplete.")
        reporter = ctx.agents.get("reporter")
        if reporter is not None:
            ctx.capture_narrative = True
            digest = run_digest(scopes)
            if ctx.stop_reason:
                digest += "\n\nThe run reached its time limit: say that some checks may be incomplete."
            await ctx.bus.publish(
                ctx.run_id, "task.reporter", "human", {"text": digest},
                reply_to="result.reporter",
            )
            remaining = (ctx.deadline - utcnow()).total_seconds()
            try:
                await asyncio.wait_for(ctx.bus.wait_idle(ctx.run_id), remaining)
            except TimeoutError:
                notes.append("The reporter did not finish its summary in time; the tables are complete.")
            if ctx.narrative is None:
                ctx.narrative = _written_analysis(ctx.summaries.get("reporter", ""))
            if ctx.narrative is None:
                notes.append("The reporter wrote no analysis; the tables are complete.")
        await save_run_reports(ctx.databases, ctx.run_id, scopes, ctx.narrative, notes)
    except Exception:  # noqa: BLE001 - reports are a by-product; the run itself already succeeded or failed
        logger.warning("ai_run_reports_failed", run_id=ctx.run_id, exc_info=True)


async def _agent_loop(ctx: RunContext, cfg: AgentCfg, queue: "asyncio.Queue[Envelope]") -> None:
    ctx.set_state(cfg.name, "waiting")
    while True:
        env = await queue.get()
        try:
            await ctx.running.wait()
            ctx.set_state(cfg.name, "working")
            if _is_folded_into_run_report(ctx, cfg, env):
                continue
            await _handle(ctx, cfg, env)
        except Exception as exc:  # noqa: BLE001 - one bad message must not kill this agent for the rest of the run
            error = f"{cfg.name}: {str(exc) or type(exc).__name__}"
            ctx.errors.append(error)
            logger.warning("ai_agent_failed", agent=cfg.name, error=error)
            await _record_error(ctx, cfg.name, error)
            await _publish_failure(ctx, cfg, env, error)
            if cfg.name == "reporter" and not ctx.capture_narrative:
                await _reporter_fallback_report(ctx, error)
        finally:
            await ctx.bus.ack(env, cfg.name)
            ctx.set_state(cfg.name, "waiting")


def _join_summaries(summaries: dict[str, str]) -> str | None:
    if len(summaries) == 1:
        return next(iter(summaries.values()))
    return "\n\n".join(f"{name}: {text}" for name, text in summaries.items()) or None


async def run_agent(databases: Databases, run_id: int) -> None:
    """Runs every agent snapshotted into the run until the team goes idle."""
    bus = get_message_bus()
    _active.add(run_id)
    error: str | None = None
    ctx: RunContext | None = None
    try:
        async with databases.app_session_factory() as session:
            run = await session.get(AiRun, run_id)
            assert run is not None
            targets, dry_run, base_url = list(run.targets), run.dry_run, run.base_url
            snapshot = dict(run.settings_snapshot)
            custom_tools = {
                t.name: t for t in await session.scalars(select(AiCustomTool).where(AiCustomTool.enabled))
            }
            guardrails = list(await session.scalars(select(AiGuardrail).where(AiGuardrail.enabled)))
            # Ticked by default, but offered to a model only once a key is saved: without one every call
            # would just return "not configured".
            virustotal_ready = (
                await session.scalar(
                    select(Integration.id).where(
                        Integration.integration_type == "virustotal",
                        Integration.enabled,
                        Integration.credential_id.is_not(None),
                    )
                )
                is not None
            )

        unavailable = tools_missing_a_program()
        if not virustotal_ready:
            unavailable.add("virustotal_lookup")
        agents = {
            a["name"]: AgentCfg(
                name=a["name"],
                role=a["role"],
                system_prompt=a["system_prompt"],
                base_url=a.get("base_url") or base_url,
                model=a["model"],
                temperature=a["temperature"],
                max_iterations=a["max_iterations"],
                enabled_tools=[t for t in a["enabled_tools"] if t not in unavailable],
                mcp_url_override=a.get("mcp_url_override"),
                mcp_timeout_seconds=float(a.get("mcp_timeout_seconds") or 0),
                subscribes=a["subscribes"],
                publishes=a["publishes"],
                require_approval=a["require_approval"],
                allow_changes=a.get("allow_changes", False),
                allow_any_target=a.get("allow_any_target", False),
                llm_timeout_seconds=float(a.get("llm_timeout_seconds") or 0),
                max_run_minutes=float(a.get("max_run_minutes") or 0),
                credential_id=a.get("credential_id"),
                provider=a.get("provider", "ollama"),
                fallback_provider=a.get("fallback_provider") or "",
                fallback_base_url=a.get("fallback_base_url") or "",
                fallback_model=a.get("fallback_model") or "",
                fallback_credential_id=a.get("fallback_credential_id"),
            )
            for a in snapshot["agents"]
        }
        ctx = RunContext(
            run_id=run_id,
            databases=databases,
            bus=bus,
            recorder=Recorder(databases, run_id),
            agents=agents,
            base_url=base_url,
            dry_run=dry_run,
            custom_tools=custom_tools,
            guardrails=guardrails,
            task=asyncio.current_task(),
            entry_agent=snapshot["entry_agent"],
            max_seconds=float(snapshot.get("max_run_seconds") or MAX_RUN_SECONDS),
            default_max_run_minutes=float(snapshot.get("default_max_run_minutes") or 0),
            llm_timeout_seconds=float(snapshot.get("llm_timeout_seconds") or LLM_TIMEOUT_SECONDS),
            ollama_gate=asyncio.Semaphore(max(1, int(snapshot.get("ollama_max_concurrent_calls") or 1))),
            openrouter_gate=asyncio.Semaphore(
                max(1, int(snapshot.get("openrouter_max_concurrent_calls") or 4))
            ),
        )
        _contexts[run_id] = ctx
        bus.open_run(run_id)
        bus.emit_run_event(run_id, "run")
        ctx.deadline_task = asyncio.create_task(_agent_deadline_sweep(ctx))
        if not dry_run and any(
            "record_finding" in a.enabled_tools and {"ssh_readonly", "proxmox_get"} & set(a.enabled_tools)
            for a in agents.values()
        ):
            readers = [
                a.name for a in agents.values() if {"record_finding", "ssh_readonly"} <= set(a.enabled_tools)
            ]
            ctx.facts = await host_facts.collect(databases, ctx.recorder, run_id, targets, readers)
        # Subscribe every agent before the first message is published, so none can be missed.
        for name in agents:
            start_agent(ctx, name)

        entry = snapshot["entry_agent"]
        text = snapshot.get("message") or (
            f"Discover and record services on: {', '.join(targets)}"
            if targets
            else "No devices are known yet, so find them yourself: sweep every configured network with "
            "discover_hosts, then probe what it finds and record every service you identify."
        )
        await bus.publish(
            run_id,
            f"task.{entry}",
            "human",
            {"text": text, "targets": targets, "networks": snapshot.get("networks", [])},
            reply_to=f"result.{entry}",
        )
        try:
            await asyncio.wait_for(bus.wait_idle(run_id), ctx.max_seconds - ctx.report_reserve)
        except TimeoutError:
            ctx.stop_reason = "time_limit"  # the budget ran out: stop automatically, keep what was found
            for name in [n for n in ctx.workers if n != "reporter"]:
                await stop_agent(ctx, name)
        if not dry_run and not ctx.stopped and ctx.entry_agent != "reporter":
            await _write_run_reports(ctx)
        if ctx.errors and error is None:
            error = "; ".join(ctx.errors[:3])
    except LLMRequestError as exc:
        error = str(exc) or type(exc).__name__
        logger.warning("ai_mode_run_failed", error=error)
    except asyncio.CancelledError:
        if ctx is None or not ctx.stopped:
            error = "cancelled"
            raise
    finally:
        running_workers = list(ctx.workers.values()) if ctx else []
        if ctx is not None and ctx.deadline_task is not None:
            running_workers.append(ctx.deadline_task)
        for worker in running_workers:
            worker.cancel()
        await asyncio.gather(*running_workers, return_exceptions=True)
        _contexts.pop(run_id, None)
        bus.close_run(run_id)
        _active.discard(run_id)
        summary = _join_summaries(ctx.summaries if ctx else {})
        if ctx is not None and ctx.stop_reason:
            notice = (
                "Stopped by a human."
                if ctx.stop_reason == "manual"
                else f"Stopped automatically: the {ctx.max_seconds / 60:g} minute time limit was reached."
            )
            summary = f"{notice}\n\n{summary}" if summary else notice
        recorded = ctx.recorded if ctx else 0
        async with databases.app_session_factory() as session:
            run_row = await session.get(AiRun, run_id)
            if run_row is not None:
                run_row.status = "error" if error else "done"
                run_row.error = error
                run_row.summary = summary
                run_row.stop_reason = ctx.stop_reason if ctx else None
                run_row.finished_at = utcnow()
            session.add(
                Event(
                    source="ai_mode",
                    severity=EventSeverity.ERROR if error else EventSeverity.INFO,
                    category="discovery",
                    message=(
                        f"AI Mode run #{run_id}: {'error' if error else 'done'}"
                        f"{f', stopped ({ctx.stop_reason})' if ctx and ctx.stop_reason else ''}"
                        f" ({recorded} services recorded)"
                    ),
                )
            )
            await session.commit()
        bus.emit_run_event(run_id, "run")
