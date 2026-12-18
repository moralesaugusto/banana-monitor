"""inspectors: prompts say to inspect pool_hosts, the hosts only a pool credential can reach

list_inspect_targets now also lists, for an agent allowed the credential pool, known hosts with SSH or
WinRM open and no integration. Prompts are replaced only where they were never edited.

Revision ID: a7c9e1f3b5d6
Revises: f6b8d0e2a4c5
Create Date: 2026-12-18

"""

import hashlib

import sqlalchemy as sa
from alembic import op

from app.prompts import load_prompt

revision = "a7c9e1f3b5d6"
down_revision = "f6b8d0e2a4c5"
branch_labels = None
depends_on = None

# sha256 prefixes of the stock prompts before this change
OLD_STOCK = {"bellaco": "40186a70bbc46bc2", "sinverguenza": "e12c4d5326481330"}


def upgrade() -> None:
    connection = op.get_bind()
    for name, digest in OLD_STOCK.items():
        prompt = connection.execute(
            sa.text("SELECT system_prompt FROM ai_agents WHERE name = :name").bindparams(name=name)
        ).scalar()
        if prompt is not None and hashlib.sha256(prompt.encode()).hexdigest()[:16] == digest:
            connection.execute(
                sa.text("UPDATE ai_agents SET system_prompt = :prompt WHERE name = :name").bindparams(
                    prompt=load_prompt(name), name=name
                )
            )


def downgrade() -> None:
    pass
