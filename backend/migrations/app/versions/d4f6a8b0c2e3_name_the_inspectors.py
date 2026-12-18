"""Show the inspectors' nicknames in their display names

Revision ID: d4f6a8b0c2e3
Revises: c3e5a7b9d1f2
Create Date: 2026-12-18 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


revision: str = 'd4f6a8b0c2e3'
down_revision: Union[str, Sequence[str], None] = 'c3e5a7b9d1f2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Only the seeded names change; a name someone typed is kept.
RENAMES = [
    ('bellaco', 'Health inspector', 'Health Inspector (Bellaco)'),
    ('sinverguenza', 'Security investigator', 'Security Investigator (Sinverguenza)'),
]


def upgrade() -> None:
    for name, old, new in RENAMES:
        op.execute(
            f"UPDATE ai_agents SET display_name = '{new}' WHERE name = '{name}' AND display_name = '{old}'"
        )


def downgrade() -> None:
    for name, old, new in RENAMES:
        op.execute(
            f"UPDATE ai_agents SET display_name = '{old}' WHERE name = '{name}' AND display_name = '{new}'"
        )
