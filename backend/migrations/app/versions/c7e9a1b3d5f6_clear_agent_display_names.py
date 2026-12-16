"""display names that say what the stock agents do

Only agents without a display name get one; the names used on the bus do not change.

Revision ID: c7e9a1b3d5f6
Revises: b6d8f0a2c3e5
Create Date: 2026-12-16

"""

import sqlalchemy as sa
from alembic import op

revision = "c7e9a1b3d5f6"
down_revision = "b6d8f0a2c3e5"
branch_labels = None
depends_on = None

NAMES = {
    "bellaco": "Health inspector",
    "sinverguenza": "Security investigator",
    "reviewer": "Reviewer",
    "reporter": "Reporter",
}


def upgrade() -> None:
    for name, label in NAMES.items():
        op.execute(
            sa.text(
                "UPDATE ai_agents SET display_name = :label WHERE name = :name AND coalesce(display_name, '') = ''"
            ).bindparams(label=label, name=name)
        )


def downgrade() -> None:
    pass
