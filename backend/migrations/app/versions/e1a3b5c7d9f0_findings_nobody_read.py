"""findings: remove OS, update and health findings for hosts nobody had logged in to

Agents may not record these without a login since 1.8.5, but the ones made up before stayed in every report
("No pending updates", on a host nobody opened). What Banana read itself stays, and so does anything whose
run can no longer be checked because its steps or its integration are gone.

Revision ID: e1a3b5c7d9f0
Revises: d0f2a4b6c8e9
Create Date: 2026-12-19

"""

import json
from typing import Any

import sqlalchemy as sa
from alembic import op

revision = "e1a3b5c7d9f0"
down_revision = "d0f2a4b6c8e9"
branch_labels = None
depends_on = None


def _json(value: str | None) -> Any:
    return json.loads(value) if value else None


def upgrade() -> None:
    connection = op.get_bind()
    addresses = {}
    for row in connection.execute(
        sa.text(
            "SELECT i.id, i.config, d.primary_ip FROM integrations i "
            "LEFT JOIN devices d ON d.id = json_extract(i.config, '$.device_id')"
        )
    ):
        addresses[str(row.id)] = {(_json(row.config) or {}).get("host"), row.primary_ip}

    runs = {row.run_id for row in connection.execute(sa.text("SELECT DISTINCT run_id FROM ai_run_steps"))}
    read: set[tuple[int, str | None]] = set()
    for step in connection.execute(
        sa.text(
            "SELECT run_id, request, response FROM ai_run_steps WHERE kind = 'tool' AND name IN "
            "('host_facts', 'ssh_readonly', 'winrm_readonly', 'proxmox_get', 'god_shell')"
        )
    ):
        request, response = _json(step.request) or {}, _json(step.response)
        if not isinstance(request, dict) or not isinstance(response, dict) or "error" in response:
            continue
        read |= {(step.run_id, request.get("ip")), (step.run_id, request.get("host"))}
        integration = request.get("integration_id")
        if integration is not None and str(integration) not in addresses:
            runs.discard(step.run_id)
        read |= {(step.run_id, ip) for ip in addresses.get(str(integration), ())}

    findings = connection.execute(
        sa.text(
            "SELECT id, run_id, ip FROM host_findings "
            "WHERE source != 'banana' AND kind IN ('os', 'patch', 'performance')"
        )
    ).all()
    for finding in findings:
        if finding.run_id in runs and (finding.run_id, finding.ip) not in read:
            connection.execute(sa.text("DELETE FROM host_findings WHERE id = :id").bindparams(id=finding.id))


def downgrade() -> None:
    pass
