import pytest
from httpx import AsyncClient

from app.alerting.engine import AlertEngine
from app.alerting.notifier import LogNotifier
from app.db.session import get_databases
from app.domain.enums import AlertState, CandidateType, EntityType, HealthStatus
from app.domain.models import (
    AiMessage,
    AiRun,
    AiRunStep,
    AlertStateRow,
    Device,
    DiscoveredCandidate,
    HostFinding,
    utcnow,
)


@pytest.mark.asyncio
async def test_overview_reflects_actual_status_counts(client: AsyncClient) -> None:
    up_device = (
        await client.post("/api/devices", json={"display_name": "up1", "device_type": "linux"})
    ).json()
    await client.post("/api/devices", json={"display_name": "down1", "device_type": "linux"})

    databases = get_databases()
    async with databases.app_session_factory() as session:
        device = await session.get(Device, up_device["id"])
        device.status = HealthStatus.UP
        await session.commit()

    await client.post(
        "/api/alerts/rules",
        json={
            "name": "device-down",
            "condition_type": "device_down",
            "parameters": {"staleness_seconds": 0, "for_duration_seconds": 0},
        },
    )
    engine = AlertEngine(databases, LogNotifier(databases))
    await engine.evaluate_entity(EntityType.DEVICE, up_device["id"])
    await engine.evaluate_entity(EntityType.DEVICE, up_device["id"])

    response = await client.get("/api/overview")
    assert response.status_code == 200
    summary = response.json()

    assert summary["devices"]["up"] == 1
    assert summary["devices"]["unknown"] == 1
    assert len(summary["firing_alerts"]) == 1
    assert any(e["category"] == "alert" for e in summary["recent_events"])


@pytest.mark.asyncio
async def test_health_trend_has_24_hourly_buckets_with_the_share_of_successful_checks(
    client: AsyncClient,
) -> None:
    import datetime

    from app.db.session import get_databases
    from app.domain.enums import EntityType
    from app.domain.metrics_models import CheckResult
    from app.domain.models import utcnow

    now = utcnow()
    async with get_databases().metrics_session_factory() as session:
        for success in (True, True, True, False):  # 3 of 4 device checks succeeded this hour
            session.add(CheckResult(entity_type=EntityType.DEVICE, entity_id=1, ts=now, success=success))
        old = now - datetime.timedelta(hours=30)  # outside the window
        session.add(CheckResult(entity_type=EntityType.SERVICE, entity_id=1, ts=old, success=False))
        await session.commit()

    buckets = (await client.get("/api/overview/health-trend")).json()["buckets"]
    assert len(buckets) == 24
    assert buckets[-1]["devices"] == 0.75 and buckets[-1]["services"] is None
    assert all(b["devices"] is None for b in buckets[:-1])
    assert all(b["services"] is None for b in buckets)


@pytest.mark.asyncio
async def test_overview_lists_what_waits_for_a_human(client: AsyncClient) -> None:
    for rule in (await client.get("/api/alerts/rules")).json():
        await client.delete(f"/api/alerts/rules/{rule['id']}")
    quiet = (await client.get("/api/overview")).json()["attention"]
    assert quiet == {"services_to_review": 0, "approvals": 0, "failed_run_id": None, "alerts_missing": True}

    async with get_databases().app_session_factory() as session:
        failed = AiRun(status="error", settings_snapshot={})
        session.add_all(
            [
                failed,
                DiscoveredCandidate(
                    candidate_type=CandidateType.SERVICE,
                    discovered_via="tcp_probe",
                    raw_attributes={"ip": "10.0.0.5", "port": 80},
                    fingerprint="service:10.0.0.5:80",
                ),
            ]
        )
        await session.flush()
        session.add(AiMessage(run_id=failed.id, topic="t", sender="a", correlation_id="c", status="held"))
        await session.commit()
        failed_id = failed.id
    await client.post(
        "/api/alerts/rules", json={"name": "down", "condition_type": "device_down", "parameters": {}}
    )
    busy = (await client.get("/api/overview")).json()["attention"]
    assert busy == {
        "services_to_review": 1, "approvals": 1, "failed_run_id": failed_id, "alerts_missing": False,
    }  # fmt: skip

    async with get_databases().app_session_factory() as session:
        session.add(AiRun(status="done", settings_snapshot={}))
        await session.commit()
    assert (await client.get("/api/overview")).json()["attention"]["failed_run_id"] is None


async def _host(client: AsyncClient, name: str, ip: str) -> int:
    payload = {"display_name": name, "device_type": "linux", "primary_ip": ip}
    return (await client.post("/api/devices", json=payload)).json()["id"]


def _found(run_id: int, ip: str, title: str, severity: str, kind: str = "performance") -> HostFinding:
    return HostFinding(run_id=run_id, ip=ip, kind=kind, severity=severity, title=title, source="banana")


@pytest.mark.asyncio
async def test_problems_group_hosts_and_use_only_each_hosts_last_check(client: AsyncClient) -> None:
    for name, last in (("web", 1), ("web", 2), ("db", 3), ("good", 4), ("mystery", 5)):
        await _host(client, name, f"10.0.0.{last}")
    async with get_databases().app_session_factory() as session:
        for run_id in (1, 2, 3):
            session.add(AiRun(id=run_id, status="done", finished_at=utcnow(), settings_snapshot={}))
        session.add(AiRun(id=4, status="running", settings_snapshot={}))
        session.add(AiRun(id=5, status="error", targets=["10.0.0.1"], settings_snapshot={}))
        session.add_all(
            [
                _found(2, "10.0.0.4", "Disk / 95% full", "medium"),  # solved by the time of run 3
                _found(3, "10.0.0.1", "3 pending updates", "medium", "patch"),
                _found(3, "10.0.0.2", "41 pending updates", "medium", "patch"),
                _found(3, "10.0.0.3", "Disk / 98% full", "high"),
                _found(3, "10.0.0.3", "Reboot pending", "low"),
                _found(3, "10.0.0.3", "1 pending update", "low", "patch"),
                _found(3, "10.0.0.4", "Health OK", "info"),
                _found(4, "10.0.0.4", "High load", "medium"),  # that run has not finished
            ]
        )
        await session.commit()

    body = (await client.get("/api/overview/problems")).json()
    assert [(p["level"], p["title"]) for p in body["problems"]] == [
        ("urgent", "A disk is almost full"),
        ("soon", "3 hosts have updates waiting to be installed"),  # two of them share a name
        ("later", "A restart is needed"),
    ]
    disk = body["problems"][0]
    assert disk["why"] and disk["fix"] and disk["found_by"] == ["Banana"]
    assert disk["evidence"][0]["host"] == "db" and disk["evidence"][0]["run_id"] == 3
    states = {h["ip"]: (h["state"], h["label"]) for h in body["hosts"]}
    assert states["10.0.0.3"] == ("urgent", "Disk / 98% full and 2 more")
    assert states["10.0.0.4"] == ("ok", "No problems found")
    assert states["10.0.0.5"] == ("not_assessed", "Not assessed")


@pytest.mark.asyncio
async def test_problems_include_firing_alerts_and_what_each_agent_did(client: AsyncClient) -> None:
    device_id = await _host(client, "web1", "10.0.0.5")
    rule = {"name": "Gone", "condition_type": "device_down", "severity": "critical", "parameters": {}}
    rule_id = (await client.post("/api/alerts/rules", json=rule)).json()["id"]
    async with get_databases().app_session_factory() as session:
        session.add(
            AlertStateRow(
                alert_rule_id=rule_id,
                entity_type=EntityType.DEVICE,
                entity_id=device_id,
                state=AlertState.FIRING,
            )
        )
        session.add(AiRun(id=1, status="done", finished_at=utcnow(), settings_snapshot={}))
        steps = [
            ("discoverer", "scan_host", {"targets": ["10.0.0.5", "10.0.0.6"]}, {"hosts": []}),
            ("bellaco", "ssh_readonly", {"host": "10.0.0.5"}, {"stdout": "up"}),
            ("bellaco", "ssh_readonly", {"host": "10.0.0.6"}, {"error": "refused"}),
        ]
        for idx, (agent, name, request, response) in enumerate(steps):
            step = AiRunStep(run_id=1, idx=idx, kind="tool", name=name, agent=agent)
            step.request, step.response = request, response
            session.add(step)
        session.add(AiRunStep(run_id=1, idx=9, kind="llm", agent="reporter", request={}, response={}))
        await session.commit()

    body = (await client.get("/api/overview/problems")).json()
    (problem,) = body["problems"]
    assert problem["title"] == "A device does not answer" and problem["found_by"] == ["monitoring"]
    assert problem["evidence"][0]["proof"].startswith("web1 does not answer, since ")
    assert [a["did"] for a in body["agents"]] == [
        "Scanned 2 hosts",
        "Logged in to 1 host, found 0 problems",
        "Wrote no analysis",
    ]


@pytest.mark.asyncio
async def test_the_new_overview_is_the_default_and_can_be_switched_off(client: AsyncClient) -> None:
    url = "/api/system/discovery-settings"
    assert (await client.get(url)).json()["overview_beta"] is True
    assert (await client.put(url, json={"overview_beta": False})).json()["overview_beta"] is False
    empty = (await client.get("/api/overview/problems")).json()
    assert empty["problems"] == [] and empty["last_checked"] is None
