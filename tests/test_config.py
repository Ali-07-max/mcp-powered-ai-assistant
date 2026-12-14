import pytest
from pydantic import ValidationError

from enterprise_mcp_assistant.core.config import Settings


def test_default_settings() -> None:
    settings = Settings(_env_file=None)

    assert settings.app_name == "Enterprise MCP-Powered AI Assistant"
    assert settings.app_version == "0.1.0"
    assert settings.environment == "development"
    assert settings.debug is True
    assert settings.gemini_api_key is None
    assert settings.openai_api_key is None


def test_settings_load_from_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ENVIRONMENT", "testing")
    monkeypatch.setenv("DEBUG", "false")
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")

    settings = Settings(_env_file=None)

    assert settings.environment == "testing"
    assert settings.debug is False
    assert settings.gemini_api_key is not None
    assert settings.gemini_api_key.get_secret_value() == "test-gemini-key"


def test_invalid_environment_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment="invalid")


def test_default_gemini_timeout() -> None:
    settings = Settings(_env_file=None)

    assert settings.gemini_timeout_ms == 90_000


def test_gemini_timeout_loads_from_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_TIMEOUT_MS", "45000")

    settings = Settings(_env_file=None)

    assert settings.gemini_timeout_ms == 45_000
