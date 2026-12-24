"""Tests for the /health endpoint."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
import respx
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient

from memcp.backends.cognee import CogneeBackend
from memcp.config import Config
from memcp.http.app import create_app
from tests.keys import write_keys_file

COGNEE_TEST_BASE = "https://cognee.test/cognee-api"
COGNEE_DATASETS_URL = f"{COGNEE_TEST_BASE}/api/v1/datasets"
COGNEE_TEST_KEY = "not-a-real-cognee-credential"


def _cognee_config(**overrides: str) -> Config:
    settings = {
        "MEMCP_BACKEND": "cognee",
        "cognee_api_base": COGNEE_TEST_BASE,
        "cognee_api_key": COGNEE_TEST_KEY,
        "MEMCP_HOST": "127.0.0.1",
    }
    settings.update(overrides)
    return Config.model_validate(settings)


async def test_create_app_builds_cognee_backend_without_contacting_cognee():
    with respx.mock(assert_all_called=False) as routes:
        _app, backend = create_app(_cognee_config())
        assert isinstance(backend, CogneeBackend)
        assert routes.calls == []
        assert backend._client._base_url == COGNEE_TEST_BASE
        assert backend._client._http.headers["X-Api-Key"] == COGNEE_TEST_KEY
    await backend.close()


async def test_health_endpoint_unhealthy_for_cognee():
    app, backend = create_app(_cognee_config())
    assert isinstance(backend, CogneeBackend)
    with respx.mock(assert_all_called=False) as routes:
        routes.get(COGNEE_DATASETS_URL).mock(return_value=httpx.Response(401, text="denied"))
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/health")
    assert resp.status_code == 503
    data = resp.json()
    assert data["status"] == "unhealthy"
    assert data["backend"] == "cognee"
    assert isinstance(data["latency_ms"], (int, float))
    await backend.close()


async def test_health_endpoint_healthy_for_cognee():
    app, backend = create_app(_cognee_config())
    with respx.mock(assert_all_called=False) as routes:
        route = routes.get(COGNEE_DATASETS_URL)
        route.mock(return_value=httpx.Response(200, json=[]))
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/health")
    assert route.called
    assert route.calls.last.request.headers["X-Api-Key"] == COGNEE_TEST_KEY
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "healthy"
    assert data["backend"] == "cognee"
    assert isinstance(data["latency_ms"], (int, float))
    await backend.close()


async def test_cognee_backend_closes_on_app_shutdown():
    app, backend = create_app(_cognee_config())
    assert isinstance(backend, CogneeBackend)
    async with LifespanManager(app):
        assert not backend._client._http.is_closed
    assert backend._client._http.is_closed


async def test_create_app_validates_cognee_granted_spaces(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    validated: list[str] = []
    original = CogneeBackend.validate_partition

    def record(self: CogneeBackend, partition: str) -> None:
        validated.append(partition)
        original(self, partition)

    monkeypatch.setattr(CogneeBackend, "validate_partition", record)
    keys = write_keys_file(tmp_path / "keys.toml", ("laptop", "test-token", "team", "writer"))
    _app, backend = create_app(_cognee_config(MEMCP_KEYS_FILE=str(keys)))
    assert validated == ["team"]
    await backend.close()


def test_create_app_refuses_cognee_granted_space_the_adapter_rejects(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    def refuse(self: CogneeBackend, partition: str) -> None:
        if partition == "refused-here":
            raise ValueError("refused for this test")

    monkeypatch.setattr(CogneeBackend, "validate_partition", refuse)
    keys = write_keys_file(
        tmp_path / "keys.toml", ("laptop", "test-token", "refused-here", "writer")
    )
    with pytest.raises(ValueError, match="space 'refused-here'"):
        create_app(_cognee_config(MEMCP_KEYS_FILE=str(keys)))


async def test_health_endpoint_unhealthy():
    mem0_config = Config(
        MEMCP_BACKEND="mem0",
        mem0_api_base="http://localhost:9999",
        mem0_api_key="fake",
        MEMCP_HOST="127.0.0.1",
    )
    app, backend = create_app(mem0_config)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get("/health")
    assert resp.status_code == 503
    data = resp.json()
    assert data["status"] == "unhealthy"
    assert data["backend"] == "mem0"
    assert isinstance(data["latency_ms"], (int, float))
    await backend.close()


async def test_health_endpoint_healthy(config: Config):
    """Test 200/healthy path with in_memory backend."""
    app, backend = create_app(config)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "healthy"
    assert data["backend"] == "in_memory"
    assert data["latency_ms"] == 0.0
    await backend.close()
