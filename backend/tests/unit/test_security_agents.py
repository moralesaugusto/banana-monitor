import json

import pytest
from sqlalchemy import select, update

from app.credentials.models import CredentialsBase
from app.db.session import get_databases
from app.domain import bootstrap
from app.domain.bootstrap import (
    BELLACO_PROMPT,
    LEGACY_REPORTER_PROMPT,
    LEGACY_REPORTER_PROMPT_WITH_MAESTRO,
    LEGACY_SINVERGUENZA_PROMPT,
    REPORTER_PROMPT,
    REPORTER_PROMPT_PRE_REVIEWER,
    SINVERGUENZA_PROMPT,
    ensure_default_agents,
    ensure_default_ai_mode_settings,
)
from app.domain.enums import DeviceType
from app.domain.models import (
    DISCOVERER_TOOLS,
    AiAgent,
    AiMessage,
    AiRun,
    AiRunStep,
    Device,
    Event,
    Network,
    Report,
    Site,
)
from app.domain.models import Base as AppBase
from app.llm.agent import create_run
from app.llm.orchestrator import run_agent

NEW = ("bellaco", "sinverguenza")


@pytest.fixture
async def databases():
    dbs = get_databases()
    async with dbs.app_engine.begin() as conn:
        await conn.run_sync(AppBase.metadata.create_all)
    async with dbs.credentials_engine.begin() as conn:
        await conn.run_sync(CredentialsBase.metadata.create_all)
    yield dbs
    await dbs.dispose()


async def _agents(databases) -> dict[str, AiAgent]:
    async with databases.app_session_factory() as session:
        return {a.name: a for a in await session.scalars(select(AiAgent))}


async def test_fresh_install_seeds_all_five_with_the_right_powers(databases):
    async with databases.app_session_factory() as session:
        await ensure_default_agents(session)
    agents = await _agents(databases)

    assert set(agents) == {"discoverer", "reporter", "tajonaso", *NEW}
    assert agents["bellaco"].allow_changes is True and "apply_updates" in agents["bellaco"].enabled_tools
    for name in ("sinverguenza", "reporter", "discoverer"):
        assert agents[name].allow_changes is False and "apply_updates" not in agents[name].enabled_tools
    assert "save_report" not in agents["sinverguenza"].enabled_tools  # investigates, never reports itself
    # Ticked by default; a run offers it only once a VirusTotal key is saved. No other agent goes online.
    assert "virustotal_lookup" in agents["sinverguenza"].enabled_tools
    # Both inspectors may look at a host from outside; a run offers run_nmap only while nmap is installed.
    assert all("run_nmap" in agents[n].enabled_tools for n in ("bellaco", "sinverguenza"))
    assert "run_nmap" not in agents["discoverer"].enabled_tools  # scan_host already uses nmap
    assert not any(
        "virustotal_lookup" in a.enabled_tools or "web_search" in a.enabled_tools
        for a in agents.values()
        if a.name != "sinverguenza"
    )
    assert ["result.discoverer", *(f"result.{n}" for n in NEW)] == [
        t for t in agents["reporter"].subscribes if t.startswith("result.")
    ]
    assert agents["reporter"].system_prompt == REPORTER_PROMPT
    assert agents["sinverguenza"].system_prompt == SINVERGUENZA_PROMPT
    # The discoverer finds and identifies services itself and escalates to sinverguenza.
    assert agents["discoverer"].enabled_tools == DISCOVERER_TOOLS
    assert agents["discoverer"].publishes == ["result.#", "task.sinverguenza"]
    assert agents["discoverer"].system_prompt == ""  # DEFAULT_SYSTEM_PROMPT applies
    for name in NEW:
        assert agents[name].subscribes == [f"task.{name}", f"human.{name}", "result.discoverer"]
    # The inspectors may log in with the pool (wizard logins included); the rest stay host-bound only.
    assert {n: a.credential_scope for n, a in agents.items()} == {
        "discoverer": "bound",
        "reporter": "bound",
        "tajonaso": "bound",
        "bellaco": "pool",
        "sinverguenza": "pool",
    }


async def _pre_merge_install(databases, discoverer_prompt: str = "") -> None:
    """A fresh install rewound to look like one from before the merge: a reviewer, the old discoverer
    tools and every reviewer subscription, with the merge flag cleared."""
    async with databases.app_session_factory() as session:
        await ensure_default_agents(session)
        session.add(
            AiAgent(
                name="reviewer",
                enabled_tools=["run_nmap", "run_nc", "record_service", "publish_message"],
                subscribes=["discovery.ports.found", "human.reviewer"],
                publishes=["result.#", "task.sinverguenza"],
            )
        )
        await session.execute(
            update(AiAgent)
            .where(AiAgent.name == "discoverer")
            .values(
                system_prompt=discoverer_prompt,
                enabled_tools=["run_nmap", "run_nc", "report_open_ports", "discover_hosts", "remember"],
                publishes=["result.#"],
            )
        )
        for name in (*NEW, "reporter"):
            agent = await session.scalar(select(AiAgent).where(AiAgent.name == name))
            agent.subscribes = [*agent.subscribes, "result.reviewer"]
        await session.execute(
            update(AiAgent).where(AiAgent.name == "bellaco").values(system_prompt="old stock bellaco prompt")
        )
        await session.execute(
            update(AiAgent).where(AiAgent.name == "sinverguenza").values(system_prompt="my own prompt")
        )
        (await ensure_default_ai_mode_settings(session)).reviewer_merged_into_discoverer = False
        await session.commit()


async def test_the_reviewer_is_merged_into_the_discoverer_once(databases, monkeypatch):
    import hashlib

    old = hashlib.sha256(b"old stock bellaco prompt").hexdigest()[:16]
    monkeypatch.setitem(bootstrap.PRE_MERGE_PROMPT_HASHES, "bellaco", old)
    await _pre_merge_install(databases)

    async with databases.app_session_factory() as session:
        await ensure_default_agents(session)
        events = list(await session.scalars(select(Event)))
    agents = await _agents(databases)

    assert "reviewer" not in agents
    # The old discovery tools are replaced; a tool the administrator added (remember) is kept.
    assert agents["discoverer"].enabled_tools == [*DISCOVERER_TOOLS, "remember"]
    assert agents["discoverer"].publishes == ["result.#", "task.sinverguenza"]
    assert not any("result.reviewer" in a.subscribes for a in agents.values())
    assert agents["bellaco"].system_prompt == BELLACO_PROMPT  # an unedited stock prompt is upgraded
    assert agents["sinverguenza"].system_prompt == "my own prompt"  # an edited one is kept
    assert events == []

    # A second call is a no-op: the flag is already True.
    async with databases.app_session_factory() as session:
        await session.execute(
            update(AiAgent).where(AiAgent.name == "discoverer").values(publishes=["result.#"])
        )
        await session.commit()
        await ensure_default_agents(session)
    assert (await _agents(databases))["discoverer"].publishes == ["result.#"]


async def test_an_edited_discoverer_prompt_is_kept_and_flagged_during_the_merge(databases):
    await _pre_merge_install(databases, discoverer_prompt="scan with run_nmap, then report_open_ports")

    async with databases.app_session_factory() as session:
        await ensure_default_agents(session)
        events = list(await session.scalars(select(Event)))
    discoverer = (await _agents(databases))["discoverer"]

    assert discoverer.system_prompt == "scan with run_nmap, then report_open_ports"
    # Tools are only added, so the edited prompt keeps working.
    assert discoverer.enabled_tools == [
        "run_nmap",
        "run_nc",
        "report_open_ports",
        "discover_hosts",
        "remember",
        "scan_host",
        "record_service",
        "publish_message",
    ]
    assert [e.severity for e in events] == ["warning"]
    assert "merged into the Master Discoverer" in events[0].message


async def _legacy_install(databases) -> None:
    """Three agents and no security-agents flag: what an install from before this feature looks like."""
    async with databases.app_session_factory() as session:
        await ensure_default_agents(session)
        await session.execute(
            update(AiAgent)
            .where(AiAgent.name == "reporter")
            .values(subscribes=["task.reporter", "human.reporter"], system_prompt=LEGACY_REPORTER_PROMPT)
        )
        for name in NEW:
            await session.execute(AiAgent.__table__.delete().where(AiAgent.name == name))
        (await ensure_default_ai_mode_settings(session)).security_agents_seeded = False
        await session.commit()


async def test_existing_install_gets_the_agents_once(databases):
    await _legacy_install(databases)

    async with databases.app_session_factory() as session:
        await ensure_default_agents(session)
    agents = await _agents(databases)
    assert set(NEW) <= set(agents)
    assert agents["reporter"].subscribes == ["task.reporter", "human.reporter", *(f"result.{n}" for n in NEW)]
    assert agents["reporter"].system_prompt == REPORTER_PROMPT

    async with databases.app_session_factory() as session:
        await session.execute(AiAgent.__table__.delete().where(AiAgent.name == "sinverguenza"))
        await session.commit()
        await ensure_default_agents(session)
    assert "sinverguenza" not in await _agents(databases)  # deleting one is permanent


async def test_an_edited_reporter_prompt_is_kept(databases):
    await _legacy_install(databases)
    async with databases.app_session_factory() as session:
        await session.execute(
            update(AiAgent).where(AiAgent.name == "reporter").values(system_prompt="my prompt")
        )
        await session.commit()
        await ensure_default_agents(session)
    assert (await _agents(databases))["reporter"].system_prompt == "my prompt"


async def test_a_user_agent_with_a_security_name_is_left_alone(databases):
    await _legacy_install(databases)
    async with databases.app_session_factory() as session:
        session.add(AiAgent(name="bellaco", role="mine", enabled_tools=[]))
        await session.commit()
        await ensure_default_agents(session)
    assert (await _agents(databases))["bellaco"].role == "mine"


async def test_form_tool_is_backfilled_once_and_a_removed_copy_stays_removed(databases):
    """An install that predates submit_http_form (security_agents_seeded already True, so that seed path
    never re-runs) gets the tool added to the three stock security agents exactly once; removing it
    afterward stays removed, same guarantee as security_agents_seeded itself."""
    async with databases.app_session_factory() as session:
        await ensure_default_agents(session)
        for name in NEW:
            await session.execute(
                update(AiAgent)
                .where(AiAgent.name == name)
                .values(enabled_tools=["run_nc"])  # as if seeded before this tool existed
            )
        (await ensure_default_ai_mode_settings(session)).form_tool_seeded = False
        await session.commit()

    async with databases.app_session_factory() as session:
        await ensure_default_agents(session)
    agents = await _agents(databases)
    for name in NEW:
        assert agents[name].enabled_tools.count("submit_http_form") == 1

    async with databases.app_session_factory() as session:
        await session.execute(
            update(AiAgent).where(AiAgent.name == "bellaco").values(enabled_tools=["run_nc"])
        )
        await session.commit()
        await ensure_default_agents(session)  # a second call is a no-op: the flag is already True
    assert "submit_http_form" not in (await _agents(databases))["bellaco"].enabled_tools


async def _pre_escalation_install(databases) -> None:
    """A fresh install, then rewound to look like one that predates reviewer's escalation to
    sinverguenza: the old reporter prompt restored and the flag cleared, so the backfill step runs."""
    async with databases.app_session_factory() as session:
        await ensure_default_agents(session)
        await session.execute(
            update(AiAgent)
            .where(AiAgent.name == "reporter")
            .values(
                subscribes=["task.reporter", "human.reporter", *(f"result.{n}" for n in NEW)],
                system_prompt=REPORTER_PROMPT_PRE_REVIEWER,
            )
        )
        (await ensure_default_ai_mode_settings(session)).reviewer_escalation_seeded = False
        await session.commit()


async def test_the_escalation_backfill_upgrades_an_unedited_reporter_prompt(databases):
    await _pre_escalation_install(databases)

    async with databases.app_session_factory() as session:
        await ensure_default_agents(session)
    assert (await _agents(databases))["reporter"].system_prompt == REPORTER_PROMPT


async def _pre_maestro_merge_install(databases) -> None:
    """A fresh install, then rewound to look like one that predates the maestro merge: sinverguenza
    still has its old prompt, a maestro agent exists again (as it would before retirement), reporter
    still subscribes to its result topic, and the flag is cleared so the backfill step runs."""
    async with databases.app_session_factory() as session:
        await ensure_default_agents(session)
        await session.execute(
            update(AiAgent)
            .where(AiAgent.name == "sinverguenza")
            .values(system_prompt=LEGACY_SINVERGUENZA_PROMPT)
        )
        session.add(
            AiAgent(
                name="maestro",
                role="Forensic analysis from integration data, optional VirusTotal checks",
                system_prompt="old maestro prompt",
                temperature=0.2,
                max_iterations=45,
                enabled_tools=["list_inspect_targets", "save_report"],
                subscribes=["task.maestro", "human.maestro"],
                publishes=["result.#"],
            )
        )
        await session.execute(
            update(AiAgent)
            .where(AiAgent.name == "reporter")
            .values(
                subscribes=[
                    "task.reporter",
                    "human.reporter",
                    "result.reviewer",
                    *(f"result.{n}" for n in NEW),
                    "result.maestro",
                ],
                system_prompt=LEGACY_REPORTER_PROMPT_WITH_MAESTRO,
            )
        )
        (await ensure_default_ai_mode_settings(session)).maestro_merged_into_sinverguenza = False
        await session.commit()


async def test_maestro_is_merged_into_sinverguenza_once(databases):
    await _pre_maestro_merge_install(databases)

    async with databases.app_session_factory() as session:
        await ensure_default_agents(session)
    agents = await _agents(databases)

    assert "maestro" not in agents
    assert "result.maestro" not in agents["reporter"].subscribes
    assert agents["sinverguenza"].system_prompt == SINVERGUENZA_PROMPT
    assert agents["reporter"].system_prompt == REPORTER_PROMPT
    assert "result.maestro" not in agents["reporter"].system_prompt

    # a second call is a no-op: a maestro agent added back afterward is not touched or re-deleted
    async with databases.app_session_factory() as session:
        session.add(AiAgent(name="maestro", role="mine", enabled_tools=[]))
        await session.commit()
        await ensure_default_agents(session)
    assert "maestro" in await _agents(databases)


async def test_maestros_virustotal_permission_carries_over_to_sinverguenza(databases):
    async with databases.app_session_factory() as session:
        await ensure_default_agents(session)
        session.add(
            AiAgent(
                name="maestro",
                role="forensics",
                system_prompt="old",
                enabled_tools=["list_inspect_targets", "save_report", "virustotal_lookup"],
                subscribes=["task.maestro", "human.maestro"],
                publishes=["result.#"],
            )
        )
        (await ensure_default_ai_mode_settings(session)).maestro_merged_into_sinverguenza = False
        await session.commit()

    async with databases.app_session_factory() as session:
        await ensure_default_agents(session)
    assert "virustotal_lookup" in (await _agents(databases))["sinverguenza"].enabled_tools


async def test_maestro_without_virustotal_does_not_grant_it_to_sinverguenza(databases):
    await _pre_maestro_merge_install(databases)  # this maestro never had virustotal_lookup enabled
    async with databases.app_session_factory() as session:
        sinverguenza = await session.scalar(select(AiAgent).where(AiAgent.name == "sinverguenza"))
        assert sinverguenza is not None
        sinverguenza.enabled_tools = [t for t in sinverguenza.enabled_tools if t != "virustotal_lookup"]
        await session.commit()
    async with databases.app_session_factory() as session:
        await ensure_default_agents(session)
    assert "virustotal_lookup" not in (await _agents(databases))["sinverguenza"].enabled_tools


async def _pre_nmap_handoff_install(databases) -> None:
    """A fresh install with the nmap hand-off flag cleared, so that backfill step runs again."""
    async with databases.app_session_factory() as session:
        await ensure_default_agents(session)
        (await ensure_default_ai_mode_settings(session)).reviewer_does_nmap_seeded = False
        await session.commit()


async def test_discoverer_gets_report_open_ports_only_if_still_on_the_old_stock_tool_list(databases):
    await _pre_nmap_handoff_install(databases)
    async with databases.app_session_factory() as session:
        await session.execute(
            update(AiAgent)
            .where(AiAgent.name == "discoverer")
            .values(enabled_tools=["run_nmap", "run_nc", "record_service", "discover_hosts"])
        )
        await session.commit()
        await ensure_default_agents(session)
    assert (await _agents(databases))["discoverer"].enabled_tools == [
        "run_nmap",
        "run_nc",
        "record_service",
        "discover_hosts",
        "report_open_ports",
    ]

    # a customized list (anything not an exact match of the old stock default) is left alone.
    async with databases.app_session_factory() as session:
        await session.execute(
            update(AiAgent).where(AiAgent.name == "discoverer").values(enabled_tools=["record_service"])
        )
        (await ensure_default_ai_mode_settings(session)).reviewer_does_nmap_seeded = False
        await session.commit()
        await ensure_default_agents(session)
    assert (await _agents(databases))["discoverer"].enabled_tools == ["record_service"]


async def test_an_edited_sinverguenza_prompt_is_kept_during_the_maestro_merge(databases):
    await _pre_maestro_merge_install(databases)
    async with databases.app_session_factory() as session:
        await session.execute(
            update(AiAgent)
            .where(AiAgent.name == "sinverguenza")
            .values(system_prompt="my sinverguenza prompt")
        )
        await session.commit()
        await ensure_default_agents(session)
    agents = await _agents(databases)
    assert agents["sinverguenza"].system_prompt == "my sinverguenza prompt"
    assert "maestro" not in agents  # deletion happens independently of the prompt backfill


async def test_an_edited_reporter_prompt_is_kept_during_the_maestro_merge(databases):
    await _pre_maestro_merge_install(databases)
    async with databases.app_session_factory() as session:
        await session.execute(
            update(AiAgent).where(AiAgent.name == "reporter").values(system_prompt="my reporter prompt")
        )
        await session.commit()
        await ensure_default_agents(session)
    agents = await _agents(databases)
    assert agents["reporter"].system_prompt == "my reporter prompt"
    assert "result.maestro" not in agents["reporter"].subscribes  # wiring still backfills independently


async def test_cross_agent_subscriptions_are_backfilled_once(databases):
    """An install from before bellaco/sinverguenza/reporter were wired to react to a plain
    discoverer result gets those subscriptions added once, additively."""
    async with databases.app_session_factory() as session:
        await ensure_default_agents(session)
        for name in NEW:
            await session.execute(
                update(AiAgent)
                .where(AiAgent.name == name)
                .values(subscribes=[f"task.{name}", f"human.{name}"])
            )
        await session.execute(
            update(AiAgent)
            .where(AiAgent.name == "reporter")
            .values(subscribes=["task.reporter", "human.reporter", *(f"result.{n}" for n in NEW)])
        )
        (await ensure_default_ai_mode_settings(session)).cross_agent_subscriptions_seeded = False
        await session.commit()

    async with databases.app_session_factory() as session:
        await ensure_default_agents(session)
    agents = await _agents(databases)
    for name in NEW:
        assert "result.discoverer" in agents[name].subscribes
    assert "result.discoverer" in agents["reporter"].subscribes

    # a second call is a no-op: the flag is already True, so a subscription removed afterward stays removed.
    async with databases.app_session_factory() as session:
        await session.execute(
            update(AiAgent)
            .where(AiAgent.name == "bellaco")
            .values(subscribes=["task.bellaco", "human.bellaco"])
        )
        await session.commit()
        await ensure_default_agents(session)
    assert (await _agents(databases))["bellaco"].subscribes == ["task.bellaco", "human.bellaco"]


async def test_discoverer_escalates_a_suspicious_service_to_sinverguenza(databases, monkeypatch):
    """The discoverer hands a suspicious service to sinverguenza itself, through the bus."""
    async with databases.app_session_factory() as session:
        await ensure_default_agents(session)
        keep = ("discoverer", "sinverguenza")
        await session.execute(update(AiAgent).where(AiAgent.name.not_in(keep)).values(enabled=False))
        await session.commit()
    prompts: list[str] = []

    async def fake(**kwargs):
        system = kwargs["messages"][0]["content"]
        user = kwargs["messages"][1]["content"]
        prompts.append(user)
        if "scan_host" in system:  # only the discoverer's prompt names it
            return {
                "choices": [
                    {
                        "message": {
                            "content": "Escalated to sinverguenza.",
                            "tool_calls": [
                                {
                                    "id": "call_1",
                                    "type": "function",
                                    "function": {
                                        "name": "publish_message",
                                        "arguments": json.dumps(
                                            {
                                                "topic": "task.sinverguenza",
                                                "content": "10.0.0.12:443 claims https but the banner "
                                                "doesn't look like TLS - please investigate",
                                            }
                                        ),
                                    },
                                }
                            ],
                        }
                    }
                ]
            }
        return {"choices": [{"message": {"content": "Verdict: needs attention."}}]}

    monkeypatch.setattr("app.llm.orchestrator.call_chat_completions", fake)
    run_id = await create_run(
        databases,
        [],
        dry_run=False,
        entry_agent="discoverer",
        message="service found: 10.0.0.12:443 claims https",
    )
    await run_agent(databases, run_id)

    async with databases.app_session_factory() as session:
        messages = list(await session.scalars(select(AiMessage).where(AiMessage.run_id == run_id)))
        sinverguenza_steps = list(
            await session.scalars(
                select(AiRunStep).where(AiRunStep.run_id == run_id, AiRunStep.agent == "sinverguenza")
            )
        )
    assert "task.sinverguenza" in {m.topic for m in messages}
    assert sinverguenza_steps, "sinverguenza never ran"
    assert any("please investigate" in p for p in prompts)


def _tool_call(name: str, **arguments) -> dict:
    call = {"id": "1", "type": "function", "function": {"name": name, "arguments": json.dumps(arguments)}}
    return {"choices": [{"message": {"content": "", "tool_calls": [call]}}]}


def _text(content: str) -> dict:
    return {"choices": [{"message": {"content": content}}]}


async def test_a_run_ends_with_one_report_per_network_not_one_per_result(databases, monkeypatch):
    async with databases.app_session_factory() as session:
        await ensure_default_agents(session)
        keep = ("bellaco", "reporter")
        await session.execute(update(AiAgent).where(AiAgent.name.not_in(keep)).values(enabled=False))
        site = Site(name="home")
        session.add(site)
        await session.flush()
        lab = Network(site_id=site.id, name="Lab", cidr="10.0.0.0/24")
        session.add(lab)
        await session.flush()
        session.add_all(
            [
                Device(
                    site_id=site.id,
                    display_name="web1",
                    primary_ip="10.0.0.5",
                    device_type=DeviceType.LINUX,
                    network_id=lab.id,
                ),
                Device(
                    site_id=site.id,
                    display_name="db1",
                    primary_ip="10.0.0.6",
                    device_type=DeviceType.LINUX,
                    network_id=lab.id,
                ),
            ]
        )
        await session.commit()
    reporter_prompts: list[str] = []

    async def fake(**kwargs):
        system, history = kwargs["messages"][0]["content"], kwargs["messages"]
        if "agent 'bellaco'" in system:
            if len(history) <= 2:
                async with databases.app_session_factory() as session:  # it read the host from inside
                    run = await session.scalar(select(AiRun).order_by(AiRun.id.desc()))
                    login = AiRunStep(run_id=run.id, idx=999, kind="tool", name="ssh_readonly")
                    login.request, login.response = {"host": "10.0.0.5"}, {"stdout": "Debian"}
                    session.add(login)
                    await session.commit()
                return _tool_call(
                    "record_finding", ip="10.0.0.5", kind="os", title="Debian 12.5", detail="kernel 6.1"
                )
            return _text("web1: Debian 12.5")
        if len(history) <= 2:
            reporter_prompts.append(history[1]["content"])
            return _tool_call("save_report", title="x", content="Web1 is current; db1 was not checked.")
        return _text("Done.")

    monkeypatch.setattr("app.llm.orchestrator.call_chat_completions", fake)
    run_id = await create_run(databases, [], dry_run=False, entry_agent="bellaco", message="check web1")
    await run_agent(databases, run_id)

    async with databases.app_session_factory() as session:
        reports = list(await session.scalars(select(Report)))
    assert len(reports) == 1, "one network, one report - not one per agent result"
    assert len(reporter_prompts) == 1 and "Run-end summary request" in reporter_prompts[0]
    report = reports[0]
    assert (report.scope, report.run_id, report.source) == ("Lab", run_id, "run")
    assert "Debian 12.5" in report.content
    assert "Web1 is current; db1 was not checked." in report.content
    assert "Not assessed" in report.content and "db1" in report.content.split("Not assessed")[1]


async def test_a_result_message_does_not_make_the_reporter_write_a_report(databases, monkeypatch):
    async with databases.app_session_factory() as session:
        await ensure_default_agents(session)
        keep = ("discoverer", "reporter")
        await session.execute(update(AiAgent).where(AiAgent.name.not_in(keep)).values(enabled=False))
        await session.commit()

    async def fake(**kwargs):
        return _text("Identified: port 443 is https.")

    monkeypatch.setattr("app.llm.orchestrator.call_chat_completions", fake)
    run_id = await create_run(
        databases, [], dry_run=False, entry_agent="discoverer", message="service found: 10.0.0.12:443"
    )
    await run_agent(databases, run_id)

    async with databases.app_session_factory() as session:
        reporter_steps = list(
            await session.scalars(
                select(AiRunStep).where(AiRunStep.run_id == run_id, AiRunStep.agent == "reporter")
            )
        )
        reports = list(await session.scalars(select(Report)))
    assert reporter_steps == [] and reports == []


async def test_run_reports_backfill_adds_the_tool_and_keeps_edited_prompts(databases):
    async with databases.app_session_factory() as session:
        await ensure_default_agents(session)
        settings = await ensure_default_ai_mode_settings(session)
        agents = {a.name: a for a in await session.scalars(select(AiAgent))}
        agents["bellaco"].enabled_tools = [
            t for t in agents["bellaco"].enabled_tools if t != "record_finding"
        ]
        agents["sinverguenza"].enabled_tools = [
            t for t in agents["sinverguenza"].enabled_tools if t != "record_finding"
        ]
        agents["sinverguenza"].system_prompt = "my own prompt"
        settings.run_reports_seeded = False
        await session.commit()
    async with databases.app_session_factory() as session:
        await ensure_default_agents(session)
    agents = await _agents(databases)
    assert "record_finding" in agents["bellaco"].enabled_tools
    assert "record_finding" in agents["sinverguenza"].enabled_tools
    assert agents["sinverguenza"].system_prompt == "my own prompt"


async def test_the_seeded_hexstrike_tools_are_listed_under_an_mcp_server(databases):
    from app.domain.models import AiCustomTool, AiMcpServer

    async with databases.app_session_factory() as session:
        await ensure_default_agents(session)
    async with databases.app_session_factory() as session:
        servers = list(await session.scalars(select(AiMcpServer)))
        tools = list(await session.scalars(select(AiCustomTool)))
    assert [s.name for s in servers] == ["HexStrike"]
    assert tools and all(t.mcp_server_id == servers[0].id for t in tools)
