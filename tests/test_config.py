"""Server configuration that has no safe default."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from memcp.config import Config


def test_the_backend_must_be_chosen(monkeypatch: pytest.MonkeyPatch):
    """Without a default, a missing MEMCP_BACKEND fails and names itself."""
    monkeypatch.delenv("MEMCP_BACKEND", raising=False)
    with pytest.raises(ValidationError) as excinfo:
        Config.model_validate({"MEMCP_HOST": "127.0.0.1"})
    errors = {(e["type"], e["loc"]) for e in excinfo.value.errors()}
    assert ("missing", ("MEMCP_BACKEND",)) in errors


TOKEN = "0123456789abcdef" * 4


@pytest.mark.parametrize("variable", ["MEMCP_AUTH_TOKENS", "MEMCP_AUTH_SEATS"])
@pytest.mark.parametrize("host", [None, "127.0.0.1", "0.0.0.0"], ids=["no host", "lo", "any"])
@pytest.mark.parametrize("value", ["tok:alice", f"{TOKEN}:alice"], ids=["short", "64 hex"])
def test_a_variable_the_keys_file_replaced_is_refused_without_quoting_it(
    variable: str, host: str | None, value: str
):
    """With no field set after the token variable, pydantic's input repr would end on it."""
    settings = {"MEMCP_BACKEND": "in_memory", variable: value}
    if host is not None:
        settings["MEMCP_HOST"] = host
    with pytest.raises(ValidationError) as excinfo:
        Config.model_validate(settings)
    message = str(excinfo.value)
    assert f"{variable} is set" in message
    assert "MEMCP_KEYS_FILE" in message
    assert value.split(":")[0][-8:] not in message


def test_a_config_error_does_not_quote_the_mem0_api_key():
    with pytest.raises(ValidationError) as excinfo:
        Config.model_validate({"MEMCP_BACKEND": "mem0", "mem0_api_key": TOKEN})
    assert "MEM0_API_BASE is required" in str(excinfo.value)
    assert TOKEN[-8:] not in str(excinfo.value)


def test_a_replaced_variable_left_empty_counts_as_unset():
    config = Config.model_validate(
        {
            "MEMCP_BACKEND": "in_memory",
            "MEMCP_HOST": "127.0.0.1",
            "MEMCP_AUTH_TOKENS": "",
            "MEMCP_AUTH_SEATS": "",
        }
    )
    assert config.memcp_keys_file is None


def test_an_empty_keys_file_setting_counts_as_unset():
    config = Config.model_validate(
        {"MEMCP_BACKEND": "in_memory", "MEMCP_HOST": "127.0.0.1", "MEMCP_KEYS_FILE": ""}
    )
    assert config.memcp_keys_file is None


@pytest.fixture(autouse=True)
def _clear_cognee_settings(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("COGNEE_API_BASE", raising=False)
    monkeypatch.delenv("COGNEE_API_KEY", raising=False)


def test_cognee_config_accepts_base_url_and_key():
    config = Config.model_validate(
        {
            "MEMCP_BACKEND": "cognee",
            "COGNEE_API_BASE": "https://cognee.test/cognee-api",
            "COGNEE_API_KEY": TOKEN,
            "MEMCP_HOST": "127.0.0.1",
        }
    )
    assert config.memcp_backend == "cognee"
    assert config.cognee_api_base == "https://cognee.test/cognee-api"
    assert config.cognee_api_key == TOKEN


@pytest.mark.parametrize("backend", ["in_memory", "sqlite"])
def test_other_backends_need_no_cognee_settings(backend: str):
    config = Config.model_validate({"MEMCP_BACKEND": backend, "MEMCP_HOST": "127.0.0.1"})
    assert config.memcp_backend == backend


def test_mem0_needs_no_cognee_settings():
    config = Config.model_validate(
        {
            "MEMCP_BACKEND": "mem0",
            "MEM0_API_BASE": "http://mem0.test",
            "MEM0_API_KEY": TOKEN,
            "MEMCP_HOST": "127.0.0.1",
        }
    )
    assert config.memcp_backend == "mem0"


def test_cognee_requires_its_base_url():
    with pytest.raises(ValidationError) as excinfo:
        Config.model_validate(
            {"MEMCP_BACKEND": "cognee", "COGNEE_API_KEY": TOKEN, "MEMCP_HOST": "127.0.0.1"}
        )
    assert "COGNEE_API_BASE is required" in str(excinfo.value)


def test_cognee_requires_its_api_key():
    with pytest.raises(ValidationError) as excinfo:
        Config.model_validate(
            {
                "MEMCP_BACKEND": "cognee",
                "COGNEE_API_BASE": "https://cognee.test/cognee-api",
                "MEMCP_HOST": "127.0.0.1",
            }
        )
    assert "COGNEE_API_KEY is required" in str(excinfo.value)


def test_a_config_error_does_not_quote_the_cognee_api_key():
    with pytest.raises(ValidationError) as excinfo:
        Config.model_validate(
            {"MEMCP_BACKEND": "cognee", "COGNEE_API_KEY": TOKEN, "MEMCP_HOST": "127.0.0.1"}
        )
    assert "COGNEE_API_BASE is required" in str(excinfo.value)
    assert TOKEN[-8:] not in str(excinfo.value)


@pytest.mark.parametrize(
    ("variable", "settings"),
    [
        (
            "COGNEE_API_BASE",
            {
                "MEMCP_BACKEND": "cognee",
                "COGNEE_API_BASE": "",
                "COGNEE_API_KEY": TOKEN,
                "MEMCP_HOST": "127.0.0.1",
            },
        ),
        (
            "COGNEE_API_KEY",
            {
                "MEMCP_BACKEND": "cognee",
                "COGNEE_API_BASE": "https://cognee.test/cognee-api",
                "COGNEE_API_KEY": "",
                "MEMCP_HOST": "127.0.0.1",
            },
        ),
    ],
)
def test_an_empty_cognee_setting_counts_as_missing(variable: str, settings: dict[str, str]):
    with pytest.raises(ValidationError) as excinfo:
        Config.model_validate(settings)
    assert f"{variable} is required" in str(excinfo.value)
