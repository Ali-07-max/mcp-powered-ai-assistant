from unittest.mock import AsyncMock

import pytest

from enterprise_mcp_assistant.llm.errors import (
    ProviderAuthenticationError,
    ProviderRateLimitError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from enterprise_mcp_assistant.llm.router import FallbackModelProvider
from enterprise_mcp_assistant.llm.schemas import (
    ModelRequest,
    ModelTurn,
    ToolCall,
    ToolResult,
    ToolResultsRequest,
)


class FakeProvider:
    def __init__(self, name: str) -> None:
        self.name = name
        self.generate = AsyncMock()
        self.submit_tool_results = AsyncMock()


def make_turn(provider: str, text: str = "Success") -> ModelTurn:
    return ModelTurn(
        provider=provider,
        text=text,
        tool_calls=(),
        provider_state={"history": []},
    )


@pytest.mark.anyio
async def test_falls_back_after_rate_limit() -> None:
    gemini = FakeProvider("gemini")
    openai = FakeProvider("openai")

    gemini.generate.side_effect = ProviderRateLimitError(
        "Quota exceeded",
        provider="gemini",
        status_code=429,
    )
    openai.generate.return_value = make_turn("openai")

    router = FallbackModelProvider([gemini, openai])

    result = await router.generate(ModelRequest(prompt="Hello"))

    assert result.provider == "openai"
    assert result.text == "Success"
    gemini.generate.assert_awaited_once()
    openai.generate.assert_awaited_once()


@pytest.mark.anyio
async def test_falls_back_through_multiple_providers() -> None:
    gemini = FakeProvider("gemini")
    openai = FakeProvider("openai")
    ollama = FakeProvider("ollama")

    gemini.generate.side_effect = ProviderTimeoutError(
        "Gemini timed out",
        provider="gemini",
    )
    openai.generate.side_effect = ProviderUnavailableError(
        "OpenAI unavailable",
        provider="openai",
    )
    ollama.generate.return_value = make_turn("ollama")

    router = FallbackModelProvider([gemini, openai, ollama])

    result = await router.generate(ModelRequest(prompt="Hello"))

    assert result.provider == "ollama"
    assert result.text == "Success"

    gemini.generate.assert_awaited_once()
    openai.generate.assert_awaited_once()
    ollama.generate.assert_awaited_once()


@pytest.mark.anyio
async def test_authentication_error_does_not_trigger_fallback() -> None:
    gemini = FakeProvider("gemini")
    openai = FakeProvider("openai")

    gemini.generate.side_effect = ProviderAuthenticationError(
        "Invalid API key",
        provider="gemini",
        status_code=401,
    )

    router = FallbackModelProvider([gemini, openai])

    with pytest.raises(ProviderAuthenticationError):
        await router.generate(ModelRequest(prompt="Hello"))

    gemini.generate.assert_awaited_once()
    openai.generate.assert_not_awaited()


@pytest.mark.anyio
async def test_raises_last_error_when_all_providers_fail() -> None:
    gemini = FakeProvider("gemini")
    openai = FakeProvider("openai")

    gemini.generate.side_effect = ProviderRateLimitError(
        "Gemini quota exceeded",
        provider="gemini",
    )
    openai.generate.side_effect = ProviderTimeoutError(
        "OpenAI timed out",
        provider="openai",
    )

    router = FallbackModelProvider([gemini, openai])

    with pytest.raises(ProviderTimeoutError) as exc_info:
        await router.generate(ModelRequest(prompt="Hello"))

    assert exc_info.value.provider == "openai"


@pytest.mark.anyio
async def test_tool_results_return_to_original_provider() -> None:
    gemini = FakeProvider("gemini")
    openai = FakeProvider("openai")

    gemini_turn = ModelTurn(
        provider="gemini",
        text=None,
        tool_calls=(
            ToolCall(
                call_id="call-1",
                name="postgres__get_sales_summary",
                arguments={"start_date": "2026-11-01"},
            ),
        ),
        provider_state={"history": ["original conversation"]},
    )

    gemini.generate.return_value = gemini_turn

    gemini.submit_tool_results.return_value = make_turn(
        "gemini",
        "Sales report complete.",
    )

    router = FallbackModelProvider([gemini, openai])

    first_turn = await router.generate(ModelRequest(prompt="Prepare a report"))

    assert first_turn.provider == "gemini"
    assert first_turn.tool_calls

    result = await router.submit_tool_results(
        ToolResultsRequest(
            provider_state=first_turn.provider_state,
            tool_results=[
                ToolResult(
                    call_id="call-1",
                    name="postgres__get_sales_summary",
                    result={"revenue": 54550},
                )
            ],
        )
    )

    assert result.provider == "gemini"
    assert result.text == "Sales report complete."

    gemini.submit_tool_results.assert_awaited_once()
    openai.submit_tool_results.assert_not_awaited()


def test_rejects_empty_provider_list() -> None:
    with pytest.raises(ValueError, match="At least one model provider"):
        FallbackModelProvider([])


def test_rejects_duplicate_provider_names() -> None:
    first = FakeProvider("gemini")
    second = FakeProvider("gemini")

    with pytest.raises(ValueError, match="unique"):
        FallbackModelProvider([first, second])
