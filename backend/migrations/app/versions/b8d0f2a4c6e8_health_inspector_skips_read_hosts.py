"""health inspector: skips hosts Banana already read, records health only for hosts it logged in to

Banana now reads health too (load, memory, disks, failed services, pending reboot) at run start, also on
hosts only a pooled login opens. The prompt is replaced only where it was never edited.

Revision ID: b8d0f2a4c6e8
Revises: a7c9e1f3b5d6
Create Date: 2026-12-18

"""

import hashlib

import sqlalchemy as sa
from alembic import op

from app.prompts import load_prompt

revision = "b8d0f2a4c6e8"
down_revision = "a7c9e1f3b5d6"
branch_labels = None
depends_on = None

OLD_STOCK = "ddeeb2deaa12623b"
"""sha256 prefix of the stock bellaco prompt before this change"""


def upgrade() -> None:
    connection = op.get_bind()
    prompt = connection.execute(sa.text("SELECT system_prompt FROM ai_agents WHERE name = 'bellaco'")).scalar()
    if prompt is not None and hashlib.sha256(prompt.encode()).hexdigest()[:16] == OLD_STOCK:
        connection.execute(
            sa.text("UPDATE ai_agents SET system_prompt = :prompt WHERE name = 'bellaco'").bindparams(
                prompt=load_prompt("bellaco")
            )
        )


def downgrade() -> None:
    pass
