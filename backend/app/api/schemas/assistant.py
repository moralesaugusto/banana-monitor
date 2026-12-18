import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.domain.enums import AssistantMessageRole, AssistantProvider


class AssistantConfigRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    provider: AssistantProvider
    base_url: str
    model: str
    credential_id: int | None
    max_tool_iterations: int
    llm_timeout_seconds: float
    full_access: bool
    """False (default): read tools only. True: every curated tool, including safe
    writes. Enforced server-side either way - see AssistantConfig.full_access."""
    god_shell: bool
    """Separate from full_access: the web chat may run any command on a host."""
    god_shell_telegram: bool
    """With god_shell on, the Telegram bot may too. Off by default."""


class AssistantToolInfo(BaseModel):
    name: str
    description: str
    parameters: dict[str, Any]
    write: bool
    """A safe-write tool, gated by AssistantConfig.full_access - see WRITE_TOOL_NAMES
    (llm/tools.py). False: always available, read-only."""
    enabled: bool
    """Whether this tool is actually usable right now: always true for a read-only tool, true for
    a write tool only when full_access is on."""


class AssistantTools(BaseModel):
    tools: list[AssistantToolInfo]


class AssistantConfigUpdate(BaseModel):
    provider: AssistantProvider | None = None
    base_url: str | None = None
    model: str | None = None
    credential_id: int | None = None
    max_tool_iterations: int | None = Field(default=None, ge=1, le=40)
    llm_timeout_seconds: float | None = Field(default=None, ge=10, le=1800)
    full_access: bool | None = None
    god_shell: bool | None = None
    god_shell_telegram: bool | None = None


class ConnectionTest(BaseModel):
    """Values to test, usually the unsaved form. Anything left out comes from the saved configuration;
    `api_key` is used for this test only and never stored."""

    provider: AssistantProvider | None = None
    base_url: str | None = None
    model: str | None = None
    api_key: str | None = None
    credential_id: int | None = None
    """A stored key to test with when `api_key` is not typed; left out, the chat assistant's own."""
    timeout_seconds: float | None = Field(default=None, ge=10, le=1800)


class ToolCallRecord(BaseModel):
    name: str
    arguments: dict[str, Any]
    result: Any


class AssistantMessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ts: datetime.datetime
    role: AssistantMessageRole
    content: str
    tool_calls: list[ToolCallRecord] | None


class ChatRequest(BaseModel):
    message: str


class ChatResponse(BaseModel):
    reply: AssistantMessageRead
