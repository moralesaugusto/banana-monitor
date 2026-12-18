"""assistant_config.god_shell and god_shell_telegram: the chat may run any command, both off by default

Revision ID: f6b8d0e2a4c5
Revises: e5a7c9d1f3b4
Create Date: 2026-12-18

"""

import sqlalchemy as sa
from alembic import op

revision = "f6b8d0e2a4c5"
down_revision = "e5a7c9d1f3b4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("assistant_config") as batch:
        batch.add_column(sa.Column("god_shell", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.add_column(
            sa.Column("god_shell_telegram", sa.Boolean(), nullable=False, server_default=sa.false())
        )


def downgrade() -> None:
    with op.batch_alter_table("assistant_config") as batch:
        batch.drop_column("god_shell_telegram")
        batch.drop_column("god_shell")
