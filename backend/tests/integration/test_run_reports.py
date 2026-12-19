"""Findings and per-network run reports: record_finding, the report built from it, the Markdown download."""

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.db.session import get_databases
from app.domain.enums import AlertState, EntityType
from app.domain.models import AiRun, AiRunStep, AlertStateRow, HostFinding, utcnow
from app.llm.agent_tools import AgentToolError, dispatch
from app.reports.run_report import collect_scopes, run_digest, save_run_reports


async def _network(client: AsyncClient, name: str, cidr: str) -> int:
    return (await client.post("/api/networks", json={"name": name, "cidr": cidr})).json()["id"]


async def _device(client: AsyncClient, name: str, ip: str, network_id: int | None) -> None:
    await client.post(
        "/api/devices",
        json={"display_name": name, "device_type": "linux", "primary_ip": ip, "network_id": network_id},
    )


async def _run(databases, targets: list[str]) -> int:
    async with databases.app_session_factory() as session:
        run = AiRun(targets=targets, settings_snapshot={})
        session.add(run)
        await session.commit()
        return run.id


async def _logged_in(databases, run_id: int, ip: str) -> None:
    async with databases.app_session_factory() as session:
        step = AiRunStep(run_id=run_id, idx=0, kind="tool", name="ssh_readonly")
        step.request, step.response = {"host": ip, "command": "uptime"}, {"stdout": "up"}
        session.add(step)
        await session.commit()


async def _finding(databases, run_id: int, ip: str, kind: str, title: str, severity: str = "info") -> None:
    await _logged_in(databases, run_id, ip)
    await dispatch(
        databases,
        "record_finding",
        {"ip": ip, "kind": kind, "title": title, "severity": severity, "detail": f"{title} detail"},
        agent_name="bellaco",
        run_id=run_id,
    )


@pytest.mark.asyncio
async def test_record_finding_validates_and_updates_in_place(client: AsyncClient) -> None:
    databases = get_databases()
    await _device(client, "web1", "10.0.0.5", await _network(client, "Lab", "10.0.0.0/24"))
    run_id = await _run(databases, [])
    await _finding(databases, run_id, "10.0.0.5", "patch", "14 pending updates", "medium")
    await _finding(databases, run_id, "10.0.0.5", "patch", "14 pending updates", "high")

    async with databases.app_session_factory() as session:
        rows = list(await session.scalars(select(HostFinding)))
    assert len(rows) == 1 and rows[0].severity == "high" and rows[0].device_id is not None

    with pytest.raises(AgentToolError):
        await dispatch(databases, "record_finding", {"ip": "10.0.0.5", "kind": "nonsense", "title": "x"})
    dry = await dispatch(
        databases, "record_finding", {"ip": "10.0.0.5", "kind": "os", "title": "x"}, dry_run=True
    )
    assert dry["dry_run"] is True


@pytest.mark.asyncio
async def test_each_network_gets_a_report_and_several_get_a_roll_up(client: AsyncClient) -> None:
    databases = get_databases()
    lab = await _network(client, "Lab", "10.0.0.0/24")
    dmz = await _network(client, "DMZ", "10.0.1.0/24")
    await _device(client, "web1", "10.0.0.5", lab)
    await _device(client, "db1", "10.0.0.6", lab)
    await _device(client, "proxy", "10.0.1.5", dmz)
    run_id = await _run(databases, [])
    await _finding(databases, run_id, "10.0.0.5", "os", "Debian 12.5")
    await _finding(databases, run_id, "10.0.0.5", "patch", "3 pending security updates", "medium")
    await _finding(databases, run_id, "10.0.1.5", "vulnerability", "SSH allows root login", "critical")

    scopes = await collect_scopes(databases, run_id)
    ids = await save_run_reports(databases, run_id, scopes, "Fix the proxy first.", ["Agent error: boom"])
    assert len(ids) == 3

    reports = {r["scope"]: r for r in (await client.get("/api/reports")).json()}
    assert set(reports) == {"Lab", "DMZ", "All networks"}
    lab_md = (await client.get(f"/api/reports/{reports['Lab']['id']}")).json()["content"]
    assert "Debian 12.5" in lab_md and "3 pending security updates" in lab_md
    assert "SSH allows root login" not in lab_md and "proxy" not in lab_md
    assert "db1" in lab_md.split("Not assessed")[1], "a host nobody assessed is named, not omitted"
    assert "Fix the proxy first." not in lab_md, "the narrative belongs to the roll-up when there are several"
    assert "Agent error: boom" in lab_md
    all_md = (await client.get(f"/api/reports/{reports['All networks']['id']}")).json()["content"]
    assert "Fix the proxy first." in all_md and "SSH allows root login" in all_md
    assert "Debian 12.5" not in all_md.split("Critical and high findings")[1]
    assert "| DMZ | 1 | 0 | 0 | 0 | 1 | critical |" in all_md
    assert "| Lab | 2 | 0 | 0 | 0 | 2 | medium |" in all_md


@pytest.mark.asyncio
async def test_explicit_targets_limit_the_report_to_those_hosts(client: AsyncClient) -> None:
    databases = get_databases()
    lab = await _network(client, "Lab", "10.0.0.0/24")
    await _device(client, "web1", "10.0.0.5", lab)
    await _device(client, "db1", "10.0.0.6", lab)
    run_id = await _run(databases, ["10.0.0.5"])

    (scope,) = await collect_scopes(databases, run_id)
    assert [d["name"] for d in scope.snapshot["devices"]] == ["web1"]


@pytest.mark.asyncio
async def test_a_second_run_report_shows_what_changed(client: AsyncClient) -> None:
    databases = get_databases()
    lab = await _network(client, "Lab", "10.0.0.0/24")
    await _device(client, "web1", "10.0.0.5", lab)
    first = await _run(databases, [])
    await save_run_reports(databases, first, await collect_scopes(databases, first), None, [])

    second = await _run(databases, [])
    await _finding(databases, second, "10.0.0.5", "vulnerability", "Telnet open", "high")
    ids = await save_run_reports(databases, second, await collect_scopes(databases, second), None, [])

    report = (await client.get(f"/api/reports/{ids[0]}")).json()
    assert report["title"] == "AI Network Findings Report: Lab"
    content = report["content"]
    assert content.startswith("1 problem, 1 urgent, 1 of 1 hosts have data.\n")
    assert "No earlier report" not in content
    assert "New high finding on web1: Telnet open" in content


@pytest.mark.asyncio
async def test_markdown_and_pdf_downloads(client: AsyncClient) -> None:
    databases = get_databases()
    lab = await _network(client, "Lab", "10.0.0.0/24")
    await _device(client, "web1", "10.0.0.5", lab)
    run_id = await _run(databases, [])
    await _finding(databases, run_id, "10.0.0.5", "os", "Debian 12.5")
    (report_id,) = await save_run_reports(
        databases, run_id, await collect_scopes(databases, run_id), None, []
    )

    markdown = await client.get(f"/api/reports/{report_id}/markdown")
    assert markdown.status_code == 200 and markdown.headers["content-type"].startswith("text/markdown")
    today = utcnow()
    line = f"Run #{run_id}, {today.day} {today:%B %Y}, "
    assert markdown.text.startswith(f"# AI Network Findings Report: Lab\n\n{line}")
    assert " UTC, 0 problems, 1 of 1 hosts have data.\n" in markdown.text and "Debian 12.5" in markdown.text
    assert (await client.get(f"/api/reports/{report_id}/pdf")).content.startswith(b"%PDF")


@pytest.mark.asyncio
async def test_snapshot_report_includes_os_and_findings(client: AsyncClient) -> None:
    databases = get_databases()
    await _device(client, "web1", "10.0.0.5", await _network(client, "Lab", "10.0.0.0/24"))
    run_id = await _run(databases, [])
    await _finding(databases, run_id, "10.0.0.5", "os", "Debian 12.5")
    await _finding(databases, run_id, "10.0.0.5", "incident", "Unknown SSH key", "high")

    content = (await client.post("/api/reports/snapshot")).json()["content"]
    assert "Debian 12.5" in content and "Unknown SSH key" in content


@pytest.mark.asyncio
async def test_a_narratives_own_headings_stay_below_the_reports_sections(client: AsyncClient) -> None:
    databases = get_databases()
    await _device(client, "web1", "10.0.0.5", await _network(client, "Lab", "10.0.0.0/24"))
    run_id = await _run(databases, [])
    (report_id,) = await save_run_reports(
        databases, run_id, await collect_scopes(databases, run_id), "# Title\n## Summary\ntext", []
    )

    content = (await client.get(f"/api/reports/{report_id}")).json()["content"]
    assert "### Title" in content and "### Summary" in content and "\n# Title" not in content


@pytest.mark.asyncio
async def test_a_finished_run_says_in_one_sentence_how_it_went(client: AsyncClient) -> None:
    databases = get_databases()
    network = await _network(client, "lan", "10.0.0.0/24")
    for last in (1, 2, 3, 4):
        await _device(client, f"h{last}", f"10.0.0.{last}", network)
    h4 = next(d for d in (await client.get("/api/devices")).json() if d["display_name"] == "h4")
    web = {"name": "web", "service_type": "tcp", "device_id": h4["id"]}
    config = {"host": "10.0.0.4", "port": 1}
    service_id = (await client.post("/api/services", json={**web, "config": config})).json()["id"]
    run_id = await _run(databases, [])
    await _finding(databases, run_id, "10.0.0.1", "vulnerability", "old ssh", "high")
    await _finding(databases, run_id, "10.0.0.1", "os", "Debian")
    async with databases.app_session_factory() as session:
        calls = [
            ("ssh_readonly", {"host": "10.0.0.2"}, {"stdout": "ok"}),
            ("run_nmap", {"target": "10.0.0.3"}, {"error": "refused"}),
            ("run_nmap", {"target": "192.0.2.1"}, {"open": []}),
            ("http_inspect", {"service_id": service_id}, {"status": 200}),
            ("list_inspect_targets", {}, []),
        ]
        for idx, (name, request, response) in enumerate(calls):
            session.add(
                AiRunStep(run_id=run_id, idx=idx, kind="tool", name=name, request=request, response=response)
            )
        await session.commit()

    assert (await client.get(f"/api/ai-mode/runs/{run_id}")).json()["result"] is None  # still running
    report_ids = await save_run_reports(databases, run_id, await collect_scopes(databases, run_id), None, [])
    async with databases.app_session_factory() as session:
        run = await session.get(AiRun, run_id)
        run.status, run.stop_reason = "done", "time_limit"
        await session.commit()

    run = (await client.get("/api/ai-mode/runs")).json()[0]
    # The refused call and the unknown address are not devices that were checked.
    assert run["result"] == "Checked 3 devices, found 1 problem, stopped at the time limit."
    assert run["report_id"] == report_ids[-1]
    assert (await client.get("/api/ai-mode/status")).json()["last_run"]["result"] == run["result"]


@pytest.mark.asyncio
@pytest.mark.parametrize("networks", [1, 2])
async def test_a_run_and_its_report_count_the_same_problems(client: AsyncClient, networks: int) -> None:
    databases = get_databases()
    run_id = await _run(databases, [])
    for n in range(networks):
        network = await _network(client, f"lan{n}", f"10.0.{n}.0/24")
        for last in (1, 2):
            await _device(client, f"h{n}{last}", f"10.0.{n}.{last}", network)
            await _finding(databases, run_id, f"10.0.{n}.{last}", "vulnerability", "old ssh", "high")
    report_ids = await save_run_reports(databases, run_id, await collect_scopes(databases, run_id), None, [])
    async with databases.app_session_factory() as session:
        (await session.get(AiRun, run_id)).status = "done"
        await session.commit()

    content = (await client.get(f"/api/reports/{report_ids[-1]}")).json()["content"]
    run = (await client.get("/api/ai-mode/runs")).json()[0]
    assert content.startswith("1 problem, 1 urgent")  # one finding, on several hosts
    assert "found 1 problem" in run["result"]


@pytest.mark.asyncio
async def test_a_report_can_be_made_while_an_alert_is_active(client: AsyncClient) -> None:
    await _device(client, "backup", "10.0.0.1", await _network(client, "lan", "10.0.0.0/24"))
    device_id = (await client.get("/api/devices")).json()[0]["id"]
    rule = {"name": "Host gone", "condition_type": "device_down", "parameters": {}}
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
        await session.commit()

    report = await client.post("/api/reports/snapshot")
    assert report.status_code == 201
    assert "| Host gone | device backup | firing |" in report.json()["content"]


@pytest.mark.asyncio
async def test_os_patch_and_health_need_a_login_to_that_host_in_this_run(client: AsyncClient) -> None:
    databases = get_databases()
    await _device(client, "web1", "10.0.0.5", await _network(client, "Lab", "10.0.0.0/24"))
    run_id = await _run(databases, [])

    def health(ip: str) -> dict[str, str]:
        return {"ip": ip, "kind": "performance", "title": "Health OK"}

    async def record(arguments: dict[str, str]) -> dict:
        return await dispatch(databases, "record_finding", arguments, agent_name="bellaco", run_id=run_id)

    refused = await record(health("10.0.0.5"))
    assert refused["recorded"] is False and "Nobody logged in to 10.0.0.5" in refused["note"]
    outside = {"ip": "10.0.0.5", "kind": "vulnerability", "title": "Old nginx", "severity": "medium"}
    assert (await record(outside))["recorded"]

    async with databases.app_session_factory() as session:
        failed = AiRunStep(run_id=run_id, idx=0, kind="tool", name="ssh_readonly")
        failed.request, failed.response = {"host": "10.0.0.5"}, {"error": "no credential accepted"}
        session.add(failed)
        await session.commit()
    again = await record(health("10.0.0.5"))
    assert again["recorded"] is False

    await _logged_in(databases, run_id, "10.0.0.5")
    ok = await record(health("10.0.0.5"))
    assert ok["recorded"] is True


@pytest.mark.asyncio
async def test_the_report_and_the_digest_name_each_host_once_per_problem(client: AsyncClient) -> None:
    databases = get_databases()
    lab = await _network(client, "Lab", "10.0.0.0/24")
    run_id = await _run(databases, [])
    for last in (5, 6):
        await _device(client, f"web{last}", f"10.0.0.{last}", lab)
        await _finding(databases, run_id, f"10.0.0.{last}", "patch", f"{last} pending updates", "medium")
    scopes = await collect_scopes(databases, run_id)
    digest = run_digest(scopes)
    line = "2 hosts have updates waiting to be installed"
    assert digest.count(line) == 1 and "web5 (10.0.0.5), web6 (10.0.0.6)" in digest

    stuck = "## Analysis\n## Worst\nUpdates on " + "10.0.0.5, 10.0.0.6, " * 40 + "10.0.0.5."
    (report_id,) = await save_run_reports(databases, run_id, scopes, stuck, [])
    content = (await client.get(f"/api/reports/{report_id}")).json()["content"]
    main = content.split("## Main problems")[1].split("## Analysis")[0]
    assert f"- **Soon**: **{line}.** Found on: web5 (10.0.0.5), web6 (10.0.0.6)." in main
    assert "To fix it:" in main
    assert content.count("Analysis") == 1, "the model's own heading repeats the section's"
    assert "### Worst\nUpdates on 10.0.0.5, 10.0.0.6." in content


async def _firing_service(client: AsyncClient, device: str, name: str) -> None:
    devices = (await client.get("/api/devices")).json()
    device_id = next(d["id"] for d in devices if d["display_name"] == device)
    body = {"name": name, "service_type": "tcp", "device_id": device_id, "config": {"host": "x", "port": 1}}
    service_id = (await client.post("/api/services", json=body)).json()["id"]
    rule = {"name": f"{name} down", "condition_type": "service_down", "parameters": {}}
    rule["severity"] = "critical"
    rule_id = (await client.post("/api/alerts/rules", json=rule)).json()["id"]
    async with get_databases().app_session_factory() as session:
        session.add(
            AlertStateRow(
                alert_rule_id=rule_id,
                entity_type=EntityType.SERVICE,
                entity_id=service_id,
                state=AlertState.FIRING,
            )
        )
        await session.commit()


@pytest.mark.asyncio
async def test_a_service_alert_is_in_its_own_networks_report_only(client: AsyncClient) -> None:
    databases = get_databases()
    await _device(client, "web1", "10.0.0.5", await _network(client, "Lab", "10.0.0.0/24"))
    await _device(client, "proxy", "10.0.1.5", await _network(client, "DMZ", "10.0.1.0/24"))
    await _firing_service(client, "web1", "shop")
    run_id = await _run(databases, [])
    scopes = await collect_scopes(databases, run_id)
    ids = await save_run_reports(databases, run_id, scopes, None, [])
    dmz, lab, everything = [(await client.get(f"/api/reports/{i}")).json()["content"] for i in ids]
    for content in (lab, everything):
        assert "- **Urgent**: **A service does not answer.** Found on: web1 (10.0.0.5)." in content
    assert "| shop down | service shop | firing |" in lab
    assert "does not answer" not in dmz and "shop" not in dmz
    assert "A service does not answer" in run_digest(scopes)
    snapshot = (await client.post("/api/reports/snapshot")).json()["content"]
    assert "urgent.\n\n## Main problems" in snapshot and "A service does not answer" in snapshot


@pytest.mark.asyncio
async def test_a_batch_is_not_compared_with_the_hosts_of_another_batch(client: AsyncClient) -> None:
    databases = get_databases()
    lab = await _network(client, "Lab", "10.0.0.0/24")
    for last in (5, 6, 7):
        await _device(client, f"web{last}", f"10.0.0.{last}", lab)

    async def report(*lasts: int) -> str:
        run_id = await _run(databases, [f"10.0.0.{n}" for n in lasts])
        if lasts == (5, 7):
            await _finding(databases, run_id, "10.0.0.5", "vulnerability", "Telnet open", "high")
        (i,) = await save_run_reports(databases, run_id, await collect_scopes(databases, run_id), None, [])
        content = (await client.get(f"/api/reports/{i}")).json()["content"]
        return content.split("## Changes since last report")[1].split("## Coverage")[0]

    assert "No earlier report" in await report(5)
    await report(6)
    changes = await report(5, 7)
    assert "New high finding on web5: Telnet open" in changes
    assert "First time in a report: web7" in changes
    assert "web6" not in changes and "removed" not in changes
    assert "First time in a report: web5" not in changes
