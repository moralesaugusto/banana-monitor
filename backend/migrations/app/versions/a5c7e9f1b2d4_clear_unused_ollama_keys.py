"""clear API keys that were stored for Ollama but never sent

Ollama can now use a key. One left over from a switch away from OpenRouter must not start going to a local host.

Revision ID: a5c7e9f1b2d4
Revises: 9a4e6c1d3f70
Create Date: 2026-12-15

"""

from alembic import op

revision = "a5c7e9f1b2d4"
down_revision = "9a4e6c1d3f70"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE assistant_config SET credential_id = NULL WHERE provider = 'ollama'")
    op.execute(
        "UPDATE ai_agents SET credential_id = NULL WHERE provider = 'ollama' OR (provider = '' AND EXISTS "
        "(SELECT 1 FROM ai_mode_settings WHERE llm_provider = 'ollama'))"
    )
    op.execute("UPDATE ai_agents SET fallback_credential_id = NULL WHERE fallback_provider = 'ollama'")
    op.execute("UPDATE ai_mode_settings SET llm_credential_id = NULL WHERE llm_provider = 'ollama'")


def downgrade() -> None:
    pass
