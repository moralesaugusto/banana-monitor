"""prompts: the reviewer hands over only suspicious ports, the investigator checks only that port

Replaces the reviewer and sinverguenza prompts of e9a1c3d5f7b8, only where they were never edited.

Revision ID: f0b2d4e6a8c9
Revises: e9a1c3d5f7b8
Create Date: 2026-12-16

"""

import hashlib

import sqlalchemy as sa
from alembic import op

from app.prompts import load_prompt

revision = "f0b2d4e6a8c9"
down_revision = "e9a1c3d5f7b8"
branch_labels = None
depends_on = None

# sha256 prefixes of the stock prompts before this change
OLD_STOCK = {"reviewer": "54d00c1a3f5f2e12", "sinverguenza": "47d9604e531d4f6b"}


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
