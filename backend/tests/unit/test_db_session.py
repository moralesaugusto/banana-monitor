import asyncio
from pathlib import Path

import pytest
from sqlalchemy import text

from app.db.session import _make_engine


@pytest.mark.asyncio
async def test_a_cancelled_write_does_not_leave_the_database_locked(tmp_path: Path) -> None:
    engine = _make_engine(f"sqlite+aiosqlite:///{tmp_path / 'x.db'}")
    async with engine.begin() as conn:
        await conn.exec_driver_sql("PRAGMA journal_mode=WAL")  # as Databases.apply_pragmas does
        await conn.execute(text("create table t (id integer primary key)"))

    async def write() -> None:
        async with engine.begin() as conn:
            for _ in range(3):
                await conn.execute(text("insert into t default values returning id"))

    for i in range(60):
        task = asyncio.create_task(write())
        await asyncio.sleep(i * 0.0002)  # cancel at a different point of the write each time
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        await asyncio.wait_for(write(), 5)
    await engine.dispose()
