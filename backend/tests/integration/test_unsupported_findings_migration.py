import importlib.util
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from httpx import AsyncClient
from sqlalchemy import select

from app.db.session import get_databases
from app.domain.models import AiRun, AiRunStep, HostFinding

VERSIONS = Path(__file__).parents[2] / "migrations" / "app" / "versions"


@pytest.mark.asyncio
async def test_only_findings_made_without_a_login_are_removed(client: AsyncClient) -> None:
    async with get_databases().app_session_factory() as session:
        checked, cleared = AiRun(targets=[], settings_snapshot={}), AiRun(targets=[], settings_snapshot={})
        session.add_all([checked, cleared])
        await session.flush()
        for idx, (ip, response) in enumerate(
            [("10.0.0.1", {"stdout": "ok"}), ("10.0.0.2", {"error": "no credential accepted"})]
        ):
            session.add(
                AiRunStep(
                    run_id=checked.id,
                    idx=idx,
                    kind="tool",
                    name="ssh_readonly",
                    request={"host": ip},
                    response=response,
                )
            )

        def finding(ip: str, title: str, run: AiRun = checked, kind: str = "patch", source: str = "bellaco"):
            return HostFinding(run_id=run.id, ip=ip, kind=kind, title=title, source=source)

        session.add_all(
            [
                finding("10.0.0.1", "logged in"),
                finding("10.0.0.2", "login refused"),
                finding("10.0.0.3", "never tried", kind="os"),
                finding("10.0.0.3", "seen from outside", kind="vulnerability"),
                finding("10.0.0.3", "read by Banana", source="banana"),
                finding("10.0.0.3", "run without steps", run=cleared),
            ]
        )
        await session.commit()

        spec = importlib.util.spec_from_file_location("m", VERSIONS / "e1a3b5c7d9f0_findings_nobody_read.py")
        assert spec and spec.loader
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)

        def run(sync_session) -> None:
            with Operations.context(MigrationContext.configure(sync_session.connection())):
                migration.upgrade()

        await session.run_sync(run)
        await session.commit()
        left = set(await session.scalars(select(HostFinding.title)))
    assert left == {"logged in", "seen from outside", "read by Banana", "run without steps"}
