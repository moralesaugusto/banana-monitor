"""inspector prompts: exact versions and counts, own addresses, no secrets

Replaces the bellaco and sinverguenza prompts of d8f0b2c4e6a7, only where they were never edited.

Revision ID: e9a1c3d5f7b8
Revises: d8f0b2c4e6a7
Create Date: 2026-12-16

"""

import hashlib

import sqlalchemy as sa
from alembic import op

from app.prompts import load_prompt

revision = "e9a1c3d5f7b8"
down_revision = "d8f0b2c4e6a7"
branch_labels = None
depends_on = None

# sha256 prefixes of the prompts written by d8f0b2c4e6a7
OLD_STOCK = {"bellaco": "2d8bba88a44d6e71", "sinverguenza": "b6ee1068cba56ef3"}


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
