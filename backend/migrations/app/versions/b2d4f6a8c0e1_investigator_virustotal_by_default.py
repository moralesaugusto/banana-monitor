"""security investigator: VirusTotal lookups on by default

Adds virustotal_lookup to sinverguenza's tools. A run offers it to the model only once a VirusTotal key
is saved (orchestrator), so an installation without one is unaffected.

Revision ID: b2d4f6a8c0e1
Revises: a1c3e5f7b9d0
Create Date: 2026-12-17

"""

import json

import sqlalchemy as sa
from alembic import op

revision = "b2d4f6a8c0e1"
down_revision = "a1c3e5f7b9d0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    raw = connection.scalar(sa.text("SELECT enabled_tools FROM ai_agents WHERE name = 'sinverguenza'"))
    if raw is None:
        return
    tools = json.loads(raw)
    if "virustotal_lookup" not in tools:
        connection.execute(
            sa.text("UPDATE ai_agents SET enabled_tools = :tools WHERE name = 'sinverguenza'").bindparams(
                tools=json.dumps([*tools, "virustotal_lookup"])
            )
        )


def downgrade() -> None:
    pass
