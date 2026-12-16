"""health inspector prompt: use the facts Banana read itself

Replaces the bellaco prompt of f0b2d4e6a8c9, only where it was never edited.

Revision ID: a1c3e5f7b9d0
Revises: f0b2d4e6a8c9
Create Date: 2026-12-16

"""

import hashlib

import sqlalchemy as sa
from alembic import op

from app.prompts import load_prompt

revision = "a1c3e5f7b9d0"
down_revision = "f0b2d4e6a8c9"
branch_labels = None
depends_on = None

# sha256 prefixes of the stock prompts before this change
OLD_STOCK = {"bellaco": "9bc62f04dd1a5308"}


def upgrade() -> None:
    connection = op.get_bind()
    for name, digest in OLD_STOCK.items():
        prompt = connection.scalar(
            sa.text("SELECT system_prompt FROM ai_agents WHERE name = :name").bindparams(name=name)
        )
        if prompt is not None and hashlib.sha256(prompt.encode()).hexdigest()[:16] == digest:
            connection.execute(
                sa.text("UPDATE ai_agents SET system_prompt = :prompt WHERE name = :name").bindparams(
                    prompt=load_prompt(name), name=name
                )
            )


def downgrade() -> None:
    pass
