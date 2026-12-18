"""inspectors: run_nmap ticked, and their prompts say when to use it

Adds run_nmap to bellaco's and sinverguenza's tools. A run offers it to the model only while nmap is on
PATH (orchestrator), so an installation without nmap is unaffected, and installing nmap later needs no
restart. Prompts are replaced only where they were never edited.

Revision ID: e5a7c9d1f3b4
Revises: d4f6a8b0c2e3
Create Date: 2026-12-18

"""

import hashlib
import json

import sqlalchemy as sa
from alembic import op

from app.prompts import load_prompt

revision = "e5a7c9d1f3b4"
down_revision = "d4f6a8b0c2e3"
branch_labels = None
depends_on = None

# sha256 prefixes of the stock prompts before this change
OLD_STOCK = {"bellaco": "8e6c0f616c8e8f81", "sinverguenza": "1fbeafade79e8afa"}


def upgrade() -> None:
    connection = op.get_bind()
    for name, digest in OLD_STOCK.items():
        row = connection.execute(
            sa.text("SELECT enabled_tools, system_prompt FROM ai_agents WHERE name = :name").bindparams(name=name)
        ).first()
        if row is None:
            continue
        tools = json.loads(row.enabled_tools)
        if "run_nmap" not in tools:
            tools.append("run_nmap")
        prompt = row.system_prompt
        if hashlib.sha256(prompt.encode()).hexdigest()[:16] == digest:
            prompt = load_prompt(name)
        connection.execute(
            sa.text("UPDATE ai_agents SET enabled_tools = :tools, system_prompt = :prompt WHERE name = :name").bindparams(
                tools=json.dumps(tools), prompt=prompt, name=name
            )
        )


def downgrade() -> None:
    pass
