"""inspector prompts: one full check per run

Replaces the stock bellaco and sinverguenza prompts, only where they were never edited.

Revision ID: d8f0b2c4e6a7
Revises: c7e9a1b3d5f6
Create Date: 2026-12-16

"""

import hashlib

import sqlalchemy as sa
from alembic import op

from app.prompts import load_prompt

revision = "d8f0b2c4e6a7"
down_revision = "c7e9a1b3d5f6"
branch_labels = None
depends_on = None

# sha256 prefixes of the stock prompts shipped up to 1.8.2
OLD_STOCK = {"bellaco": "d1c3de6e68fe3685", "sinverguenza": "9b804b9077e493c1"}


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
