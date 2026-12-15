import json

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.alerting.engine import get_alert_engine
from app.db.session import get_databases
from app.discovery.local_networks import local_networks
from app.domain.enums import AlertState, EntityType, ServiceType
from app.domain.models import AlertStateRow, Service


def _runner(links: list[dict], default: str = "eth0"):  # noqa: ANN202
    async def run(args: list[str]) -> tuple[int, str, str]:
        return 0, json.dumps([{"dev": default}] if "route" in args else links), ""

    return run


def _link(name: str, ip: str, prefixlen: int) -> dict:
    return {"ifname": name, "addr_info": [{"local": ip, "prefixlen": prefixlen}]}


@pytest.mark.asyncio
async def test_local_networks_puts_the_default_route_first_and_skips_bridges() -> None:
    links = [
        _link("wlan0", "10.1.0.7", 24),
        _link("docker0", "172.17.0.1", 16),
        _link("eth0", "10.0.0.5", 24),
        _link("wg0", "10.9.0.1", 32),
        _link("ppp0", "8.8.8.8", 24),
    ]
    assert await local_networks(_runner(links)) == [("eth0", "10.0.0.0/24"), ("wlan0", "10.1.0.0/24")]


@pytest.mark.asyncio
async def test_local_networks_narrows_a_subnet_too_large_to_scan() -> None:
    assert await local_networks(_runner([_link("eth0", "10.0.5.9", 16)])) == [("eth0", "10.0.5.0/24")]


@pytest.mark.asyncio
async def test_suggestions_endpoint_is_not_taken_for_a_network_id(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fake() -> list[tuple[str, str]]:
        return [("eth0", "10.0.0.0/24")]

    monkeypatch.setattr("app.api.routes.networks.local_networks", fake)
    response = await client.get("/api/networks/suggestions")
    assert response.json() == [{"interface": "eth0", "cidr": "10.0.0.0/24"}]


@pytest.mark.asyncio
async def test_wizard_offer_is_dismissible_and_returns_after_a_full_reset(client: AsyncClient) -> None:
    url = "/api/system/discovery-settings"
    assert (await client.get(url)).json()["setup_dismissed"] is False
    assert (await client.put(url, json={"setup_dismissed": True})).json()["setup_dismissed"] is True
    assert (await client.post("/api/system/reset", json={"confirm": "RESET"})).status_code == 200
    assert (await client.get(url)).json()["setup_dismissed"] is False


@pytest.mark.asyncio
async def test_service_down_ignores_services_that_are_not_monitored(client: AsyncClient) -> None:
    """Scan-discovered services are never checked until accepted, so they must not count as down."""
    rule = {"name": "Service down", "condition_type": "service_down"}
    assert (await client.post("/api/alerts/rules", json=rule)).status_code == 201
    databases = get_databases()
    async with databases.app_session_factory() as session:
        found = Service(name="found", service_type=ServiceType.TCP, config={}, managed=False)
        monitored = Service(name="monitored", service_type=ServiceType.TCP, config={}, managed=True)
        session.add_all([found, monitored])
        await session.commit()
        found_id, monitored_id = found.id, monitored.id

    await get_alert_engine().run_staleness_sweep()

    async with databases.app_session_factory() as session:
        rows = await session.scalars(
            select(AlertStateRow).where(AlertStateRow.entity_type == EntityType.SERVICE)
        )
        states = {row.entity_id: row.state for row in rows}
    assert states == {found_id: AlertState.OK, monitored_id: AlertState.PENDING}
