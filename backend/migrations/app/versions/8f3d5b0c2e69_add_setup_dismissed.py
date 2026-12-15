"""add discovery_settings.setup_dismissed

Revision ID: 8f3d5b0c2e69
Revises: 7e2c4a9b1d58
Create Date: 2026-12-15

"""

import sqlalchemy as sa
from alembic import op

revision = "8f3d5b0c2e69"
down_revision = "7e2c4a9b1d58"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("discovery_settings") as batch:
        batch.add_column(sa.Column("setup_dismissed", sa.Boolean(), nullable=False, server_default=sa.false()))
    # An install that already has a network is set up; don't start offering it the wizard.
    op.execute("UPDATE discovery_settings SET setup_dismissed = 1 WHERE EXISTS (SELECT 1 FROM networks)")


def downgrade() -> None:
    with op.batch_alter_table("discovery_settings") as batch:
        batch.drop_column("setup_dismissed")
