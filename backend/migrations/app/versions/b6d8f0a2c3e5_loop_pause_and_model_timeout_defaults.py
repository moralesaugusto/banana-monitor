"""default loop pause is one hour, default agent model timeout is 300 seconds

Only values still on the old default are changed, and a loop in use keeps its pause.

Revision ID: b6d8f0a2c3e5
Revises: a5c7e9f1b2d4
Create Date: 2026-12-15

"""

from alembic import op

revision = "b6d8f0a2c3e5"
down_revision = "a5c7e9f1b2d4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "UPDATE ai_mode_settings SET schedule_interval_seconds = 3600 "
        "WHERE schedule_interval_seconds = 21600 AND NOT schedule_enabled"
    )
    op.execute("UPDATE ai_mode_settings SET llm_call_timeout_seconds = 300 WHERE llm_call_timeout_seconds = 120")


def downgrade() -> None:
    pass
