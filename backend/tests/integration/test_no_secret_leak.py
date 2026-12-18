import json
from unittest.mock import AsyncMock

import pytest
from httpx import AsyncClient

SECRET_MARKER = "sUpErSeCrEt-do-not-leak-9f3a"


@pytest.mark.asyncio
async def test_secret_never_appears_in_any_api_response(client: AsyncClient) -> None:
    credential = (
        await client.post(
            "/api/credentials",
            json={
                "label": "pve1-token",
                "credential_type": "api_token",
                "secret": {"token": SECRET_MARKER},
            },
        )
    ).json()

    await client.post(
        "/api/integrations",
        json={
            "integration_type": "proxmox",
            "name": "pve1",
            "config": {"host": "192.168.1.10"},
            "credential_id": credential["id"],
        },
    )

    endpoints = [
        "/api/credentials",
        "/api/integrations",
        "/api/integrations/types",
    ]

    for endpoint in endpoints:
        response = await client.get(endpoint)
        assert response.status_code == 200
        body = response.text
        assert SECRET_MARKER not in body, f"secret leaked via {endpoint}"
        assert "ciphertext" not in body.lower(), f"ciphertext field leaked via {endpoint}"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "integration_type,host_field",
    [
        ("adguard_home", {"host": "192.168.1.20", "port": 3000}),
        ("homebridge", {"host": "192.168.1.21", "port": 8581}),
        ("omada", {"host": "192.168.1.22", "port": 8043}),
    ],
)
async def test_basic_auth_credential_never_appears_in_any_api_response(
    client: AsyncClient, integration_type: str, host_field: dict[str, object]
) -> None:
    """Regression coverage for the three new vendor plugins added alongside
    adguard_home/homebridge/omada: their credential_schema is username+password
    (BASIC_AUTH), which must never surface via any read endpoint."""
    marker = f"{SECRET_MARKER}-{integration_type}"
    credential = (
        await client.post(
            "/api/credentials",
            json={
                "label": f"{integration_type}-creds",
                "credential_type": "basic_auth",
                "secret": {"username": "banana", "password": marker},
            },
        )
    ).json()

    await client.post(
        "/api/integrations",
        json={
            "integration_type": integration_type,
            "name": integration_type,
            "config": host_field,
            "credential_id": credential["id"],
        },
    )

    endpoints = [
        "/api/credentials",
        "/api/integrations",
        "/api/integrations/types",
    ]

    for endpoint in endpoints:
        response = await client.get(endpoint)
        assert response.status_code == 200
        body = response.text
        assert marker not in body, f"secret leaked via {endpoint}"
        assert "ciphertext" not in body.lower(), f"ciphertext field leaked via {endpoint}"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "integration_type,credential_type,secret_field,secret",
    [
        ("generic_ssh", "ssh_key", "private_key", {"username": "banana"}),
        ("proxmox", "api_token", "token_secret", {"token_id": "banana@pve!wallet"}),
        ("adguard_home", "basic_auth", "password", {"username": "admin"}),
        ("homebridge", "basic_auth", "password", {"username": "admin"}),
        ("omada", "basic_auth", "password", {"username": "admin"}),
        ("windows_winrm", "basic_auth", "password", {"username": "admin"}),
    ],
)
async def test_wallet_credential_never_appears_in_any_api_response(
    client: AsyncClient,
    integration_type: str,
    credential_type: str,
    secret_field: str,
    secret: dict[str, str],
) -> None:
    """Regression coverage for the credential wallet (internal notes): an Integration saved with a
    credential but no host - still must never leak that credential via any read endpoint."""
    marker = f"{SECRET_MARKER}-wallet-{integration_type}"
    credential = (
        await client.post(
            "/api/credentials",
            json={
                "label": f"{integration_type}-wallet",
                "credential_type": credential_type,
                "secret": {**secret, secret_field: marker},
            },
        )
    ).json()

    response = await client.post(
        "/api/integrations",
        json={
            "integration_type": integration_type,
            "name": f"{integration_type}-wallet",
            "config": {},
            "credential_id": credential["id"],
        },
    )
    assert response.status_code == 201, response.text

    endpoints = [
        "/api/credentials",
        "/api/integrations",
        "/api/integrations/types",
    ]
    for endpoint in endpoints:
        get_response = await client.get(endpoint)
        assert get_response.status_code == 200
        body = get_response.text
        assert marker not in body, f"secret leaked via {endpoint}"
        assert "ciphertext" not in body.lower(), f"ciphertext field leaked via {endpoint}"


@pytest.mark.asyncio
async def test_network_credential_binding_never_leaks_secret(client: AsyncClient) -> None:
    """Regression coverage for the auto-login credential bindings added to
    Networks (internal notes "Auto-login on discovery"): credential_id is
    stored as an opaque reference, same as Integration.credential_id, and
    must never surface via any read endpoint."""
    marker = f"{SECRET_MARKER}-sshkey"
    credential = (
        await client.post(
            "/api/credentials",
            json={
                "label": "homelab-ssh",
                "credential_type": "ssh_key",
                "secret": {"username": "banana", "private_key": marker},
            },
        )
    ).json()
    network = (await client.post("/api/networks", json={"name": "LAN", "cidr": "192.168.1.0/24"})).json()

    await client.post(
        f"/api/networks/{network['id']}/credentials",
        json={"credential_id": credential["id"], "priority": 0},
    )

    endpoints = [
        "/api/credentials",
        f"/api/networks/{network['id']}/credentials",
    ]
    for endpoint in endpoints:
        response = await client.get(endpoint)
        assert response.status_code == 200
        body = response.text
        assert marker not in body, f"secret leaked via {endpoint}"
        assert "ciphertext" not in body.lower(), f"ciphertext field leaked via {endpoint}"


@pytest.mark.asyncio
async def test_assistant_openrouter_key_never_appears_in_any_api_response(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    marker = f"{SECRET_MARKER}-openrouter"
    credential = (
        await client.post(
            "/api/credentials",
            json={"label": "openrouter-key", "credential_type": "api_token", "secret": {"token": marker}},
        )
    ).json()

    response = await client.put(
        "/api/assistant/config",
        json={"provider": "openrouter", "credential_id": credential["id"]},
    )
    assert response.status_code == 200

    async def fake_call_chat_completions(**kwargs: object) -> dict:
        # The real key must have been passed as a header, never echoed back
        # into anything we persist or return.
        return {"choices": [{"message": {"content": "hi"}}]}

    monkeypatch.setattr("app.llm.service.call_chat_completions", fake_call_chat_completions)
    chat_response = await client.post("/api/assistant/chat", json={"message": "hello"})
    assert chat_response.status_code == 200

    endpoints = [
        "/api/credentials",
        "/api/assistant/config",
        "/api/assistant/messages",
    ]
    for endpoint in endpoints:
        response = await client.get(endpoint)
        assert response.status_code == 200
        body = response.text
        assert marker not in body, f"secret leaked via {endpoint}"
        assert "ciphertext" not in body.lower(), f"ciphertext field leaked via {endpoint}"
    assert marker not in chat_response.text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "integration_type,config,secret",
    [
        (
            "windows_winrm",
            {"device_id": 1, "host": "10.77.0.50"},
            {"username": "u", "password": SECRET_MARKER},
        ),
        ("virustotal", {}, {"api_key": "cd" * 32}),
    ],
)
async def test_windows_and_virustotal_secrets_never_appear_in_any_api_response(
    client: AsyncClient,
    integration_type: str,
    config: dict[str, object],
    secret: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # windows_winrm's validate_config() now makes a real connection attempt when host is set (see
    # internal notes); this test is about secret leakage, not live connectivity, so the connection
    # itself is stubbed out.
    if integration_type == "windows_winrm":
        from app.integrations.windows_winrm.plugin import WindowsWinrmPlugin

        monkeypatch.setattr(WindowsWinrmPlugin, "probe_credential", AsyncMock(return_value=True))
    if integration_type == "virustotal":
        # validate_config() now makes a real call to VirusTotal to verify the key; same reasoning as
        # windows_winrm above - this test is about secret leakage, not live connectivity.
        from app.integrations.virustotal.plugin import VirusTotalPlugin

        monkeypatch.setattr(VirusTotalPlugin, "verify_api_key", AsyncMock(return_value=True))

    credential = (
        await client.post(
            "/api/credentials",
            json={"label": integration_type, "credential_type": "basic_auth", "secret": secret},
        )
    ).json()
    created = await client.post(
        "/api/integrations",
        json={
            "integration_type": integration_type,
            "name": integration_type,
            "config": config,
            "credential_id": credential["id"],
        },
    )
    assert created.status_code == 201, created.text
    marker = next(iter(secret.values())) if integration_type == "virustotal" else SECRET_MARKER

    for endpoint in (
        "/api/credentials",
        "/api/integrations",
        "/api/integrations/types",
        "/api/system/internet-access",
    ):
        response = await client.get(endpoint)
        assert response.status_code == 200
        assert marker not in response.text, f"secret leaked via {endpoint}"


@pytest.mark.asyncio
async def test_agent_credential_pool_never_leaks_a_secret(client: AsyncClient) -> None:
    credential = (
        await client.post(
            "/api/credentials",
            json={
                "label": "pool-key",
                "credential_type": "ssh_password",
                "secret": {"username": "banana", "password": SECRET_MARKER},
                "in_agent_pool": True,
            },
        )
    ).json()
    assert credential["in_agent_pool"] is True
    assert SECRET_MARKER not in str(credential)

    agent = (await client.get("/api/ai-mode/agents")).json()[0]
    body = {**agent, "credential_scope": "selected", "credential_scope_ids": [credential["id"]]}
    updated = await client.put(f"/api/ai-mode/agents/{agent['id']}", json=body)
    assert updated.status_code == 200

    for endpoint in ("/api/credentials", "/api/ai-mode/agents", "/api/ai-mode/settings"):
        response = await client.get(endpoint)
        assert response.status_code == 200
        assert SECRET_MARKER not in response.text, endpoint


@pytest.mark.asyncio
async def test_credential_pool_flag_and_safeguards_round_trip(client: AsyncClient) -> None:
    created = (
        await client.post(
            "/api/credentials",
            json={"label": "k", "credential_type": "api_token", "secret": {"token": "x"}},
        )
    ).json()
    assert created["in_agent_pool"] is False

    patched = await client.patch(f"/api/credentials/{created['id']}", json={"in_agent_pool": True})
    assert patched.json()["in_agent_pool"] is True

    settings = (await client.get("/api/ai-mode/settings")).json()
    assert settings["cred_allow_unlisted_hosts"] is False
    relaxed = await client.put("/api/ai-mode/settings", json={"cred_no_attempt_limit": True})
    assert relaxed.json()["cred_no_attempt_limit"] is True

    events = (await client.get("/api/events", params={"limit": 50})).json()
    items = events["items"] if isinstance(events, dict) else events
    assert any(e["category"] == "ai_safeguard" and "relaxed" in e["message"] for e in items)


@pytest.mark.asyncio
async def test_the_chat_god_tool_never_leaks_the_login_it_uses(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The chat's god_shell decrypts an SSH login. Here the host does not answer, so the call fails after
    # the decrypt: neither the reply, the stored messages nor the events may carry the password.
    from app.db.session import get_databases
    from app.domain.bootstrap import ensure_default_site
    from app.domain.enums import DeviceType
    from app.domain.models import Device, Integration

    credential = (
        await client.post(
            "/api/credentials",
            json={
                "label": "lab-ssh",
                "credential_type": "ssh_password",
                "secret": {"username": "root", "password": SECRET_MARKER},
            },
        )
    ).json()
    async with get_databases().app_session_factory() as session:
        site = await ensure_default_site(session)
        device = Device(
            site_id=site.id, display_name="lab", primary_ip="127.0.0.1", device_type=DeviceType.LINUX
        )
        session.add(device)
        await session.flush()
        config = {"host": "127.0.0.1", "port": 1, "host_key": "ssh-ed25519 AAAA", "timeout_seconds": 1}
        integration = Integration(
            integration_type="generic_ssh",
            name="lab",
            config={**config, "device_id": device.id},
            credential_id=credential["id"],
        )
        session.add(integration)
        await session.commit()
        integration_id = integration.id
    await client.put("/api/assistant/config", json={"god_shell": True})
    arguments = json.dumps({"integration_id": integration_id, "command": "id"})
    call = {"id": "1", "function": {"name": "god_shell", "arguments": arguments}}
    replies = [
        {"choices": [{"message": {"content": None, "tool_calls": [call]}}]},
        {"choices": [{"message": {"content": "done"}}]},
    ]
    monkeypatch.setattr("app.llm.service.call_chat_completions", AsyncMock(side_effect=replies))

    response = await client.post("/api/assistant/chat", json={"message": "run id on lab"})

    assert response.status_code == 200 and "error" in response.json()["reply"]["tool_calls"][0]["result"]
    for endpoint in ("/api/assistant/messages", "/api/events"):
        assert SECRET_MARKER not in (await client.get(endpoint)).text, endpoint
    assert SECRET_MARKER not in response.text
