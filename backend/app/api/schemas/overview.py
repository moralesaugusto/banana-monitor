import datetime
from typing import Literal

from pydantic import BaseModel

from app.api.schemas.alerts import AlertStateRead
from app.api.schemas.events import EventRead


class StatusCounts(BaseModel):
    up: int = 0
    down: int = 0
    degraded: int = 0
    unknown: int = 0


class HealthBucket(BaseModel):
    hour: str
    """Start of the hour (UTC), `YYYY-MM-DDTHH:00:00Z`."""
    devices: float | None
    services: float | None
    """Share of checks that succeeded in this hour (0 to 1); None when nothing was checked."""


class HealthTrend(BaseModel):
    buckets: list[HealthBucket]


class Attention(BaseModel):
    """What is waiting for a human, apart from devices and services that are down."""

    services_to_review: int
    approvals: int
    failed_run_id: int | None
    """The latest finished AI Mode run, when it ended with an error."""
    alerts_missing: bool
    """No alert rule is switched on, so nothing that breaks is reported."""


class OverviewSummary(BaseModel):
    attention: Attention
    devices: StatusCounts
    services: StatusCounts
    integrations_ok: int
    integrations_error: int
    firing_alerts: list[AlertStateRead]
    recent_events: list[EventRead]


class ProblemEvidence(BaseModel):
    host: str
    ip: str | None
    device_id: int | None
    proof: str
    """What was read, as it was recorded."""
    run_id: int | None
    """The AI run whose trace shows how it was found; None for a monitoring alert."""


class Problem(BaseModel):
    key: str
    level: Literal["urgent", "soon", "later"]
    title: str
    why: str
    fix: str
    found_by: list[str]
    evidence: list[ProblemEvidence]


class HostState(BaseModel):
    device_id: int
    name: str
    ip: str | None
    state: Literal["down", "urgent", "soon", "later", "ok", "outside", "not_assessed"]
    """`ok` needs a login; `outside` was only looked at from the network, with nothing found."""
    label: str


class AgentResult(BaseModel):
    name: str
    label: str
    did: str


class OverviewProblems(BaseModel):
    """What the new Overview shows: what is wrong now, where, and what the agents did in their last run."""

    problems: list[Problem]
    hosts: list[HostState]
    agents: list[AgentResult]
    last_checked: datetime.datetime | None
    """When the last finished run ended."""
    last_run_seconds: int | None
