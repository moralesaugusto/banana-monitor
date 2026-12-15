"""add ssh_host_keys.login_failed

Revision ID: 9a4e6c1d3f70
Revises: 8f3d5b0c2e69
Create Date: 2026-12-15

"""

import sqlalchemy as sa
from alembic import op

revision = "9a4e6c1d3f70"
down_revision = "8f3d5b0c2e69"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("ssh_host_keys") as batch:
        batch.add_column(sa.Column("login_failed", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    with op.batch_alter_table("ssh_host_keys") as batch:
        batch.drop_column("login_failed")
