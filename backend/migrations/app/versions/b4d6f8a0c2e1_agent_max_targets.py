"""ai_agents: add max_targets

Lets an agent (tajonaso) raise how many devices a run entered by it sweeps, past the global
AiModeSettings.max_targets. 0 keeps the global default.

Revision ID: b4d6f8a0c2e1
Revises: a3c5e7f9b1d2
Create Date: 2026-12-20

"""

import sqlalchemy as sa
from alembic import op

revision = "b4d6f8a0c2e1"
down_revision = "a3c5e7f9b1d2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ai_agents",
        sa.Column("max_targets", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("ai_agents", "max_targets")
