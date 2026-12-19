"""reporter: a short analysis in plain sentences, only from what the run recorded

The report itself lists the problems, hosts and fixes now. The prompt is replaced only where it was never
edited.

Revision ID: d0f2a4b6c8e9
Revises: c9e1f3a5b7d8
Create Date: 2026-12-18

"""

import hashlib

import sqlalchemy as sa
from alembic import op

from app.prompts import load_prompt

revision = "d0f2a4b6c8e9"
down_revision = "c9e1f3a5b7d8"
branch_labels = None
depends_on = None

OLD_STOCK = "867366466d7f5ffc"
"""sha256 prefix of the stock reporter prompt before this change"""


def upgrade() -> None:
    connection = op.get_bind()
    prompt = connection.execute(sa.text("SELECT system_prompt FROM ai_agents WHERE name = 'reporter'")).scalar()
    if prompt is not None and hashlib.sha256(prompt.encode()).hexdigest()[:16] == OLD_STOCK:
        connection.execute(
            sa.text("UPDATE ai_agents SET system_prompt = :prompt WHERE name = 'reporter'").bindparams(
                prompt=load_prompt("reporter")
            )
        )


def downgrade() -> None:
    pass
