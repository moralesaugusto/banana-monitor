"""add discovery_settings.overview_beta

Revision ID: c9e1f3a5b7d8
Revises: b8d0f2a4c6e8
Create Date: 2026-12-18

"""

import sqlalchemy as sa
from alembic import op

revision = "c9e1f3a5b7d8"
down_revision = "b8d0f2a4c6e8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("discovery_settings") as batch:
        batch.add_column(sa.Column("overview_beta", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    with op.batch_alter_table("discovery_settings") as batch:
        batch.drop_column("overview_beta")
