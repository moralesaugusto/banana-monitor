"""discovery_settings: the new Overview is the one everybody starts with

Switching back to the classic one stays possible. An existing installation is moved too: the setting was off
for everybody and does not say who chose that.

Revision ID: f2b4c6d8e0a1
Revises: e1a3b5c7d9f0
Create Date: 2026-12-19

"""

from alembic import op

revision = "f2b4c6d8e0a1"
down_revision = "e1a3b5c7d9f0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE discovery_settings SET overview_beta = 1")


def downgrade() -> None:
    pass
