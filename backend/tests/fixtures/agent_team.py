"""The built-in discoverer finds and identifies services itself. The bus tests still exercise the port
hand-off a custom team can use: the discoverer reports open ports with report_open_ports, and a custom
`reviewer` agent, subscribed to discovery.ports.found, identifies them."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.bootstrap import ensure_default_agents
from app.domain.models import AiAgent


async def seed_team_with_port_reviewer(session: AsyncSession) -> None:
    await ensure_default_agents(session)
    discoverer = await session.scalar(select(AiAgent).where(AiAgent.name == "discoverer"))
    assert discoverer is not None
    discoverer.enabled_tools = [*discoverer.enabled_tools, "report_open_ports", "run_nmap"]
    session.add(
        AiAgent(
            name="reviewer",
            display_name="Reviewer",
            role="Identifies and records the services behind open ports",
            system_prompt="Identify the services on the ports named in each message and record them.",
            temperature=0.2,
            max_iterations=20,
            enabled_tools=["run_nmap", "run_nc", "record_service", "publish_message"],
            subscribes=["discovery.ports.found", "human.reviewer"],
            publishes=["result.#", "task.sinverguenza"],
        )
    )
    for name in ("bellaco", "sinverguenza", "reporter"):
        agent = await session.scalar(select(AiAgent).where(AiAgent.name == name))
        if agent is not None:
            agent.subscribes = [*agent.subscribes, "result.reviewer"]
    await session.commit()
