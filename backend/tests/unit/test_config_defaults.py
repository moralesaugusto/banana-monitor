"""Defaults a new installation relies on."""

import pytest

from app.config import Settings


def test_reachable_from_the_network_unless_told_otherwise(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BANANA_HOST", raising=False)
    assert Settings(_env_file=None).host == "0.0.0.0"
    monkeypatch.setenv("BANANA_HOST", "127.0.0.1")
    assert Settings(_env_file=None).host == "127.0.0.1"
