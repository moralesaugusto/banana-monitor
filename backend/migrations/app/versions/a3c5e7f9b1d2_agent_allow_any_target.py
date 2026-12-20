"""ai_agents: add allow_any_target

Lets an agent (tajonaso) skip the single-IP target-scope check for its MCP tool calls, so web tools
(httpx, nuclei) may take a URL with a scheme and port instead of a bare IP.

Revision ID: a3c5e7f9b1d2
Revises: f2b4c6d8e0a1
Create Date: 2026-12-19

"""

import sqlalchemy as sa
from alembic import op

revision = "a3c5e7f9b1d2"
down_revision = "f2b4c6d8e0a1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ai_agents",
        sa.Column("allow_any_target", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("ai_agents", "allow_any_target")
