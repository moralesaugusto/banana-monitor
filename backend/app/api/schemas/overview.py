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
