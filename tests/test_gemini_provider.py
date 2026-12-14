import asyncio
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from google.genai import errors as genai_errors

from enterprise_mcp_assistant.core.config import Settings
from enterprise_mcp_assistant.llm.errors import (
    ProviderAuthenticationError,
    ProviderError,
    ProviderRateLimitError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from enterprise_mcp_assistant.llm.providers.gemini import GeminiProvider
from enterprise_mcp_assistant.llm.schemas import (
    ModelRequest,
    ToolResult,
    ToolResultsRequest,
)


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        gemini_api_key="test-api-key",
        gemini_model="gemini-3.8-flash",
    )


def fake_interaction(
    output_text=None,
    steps=None,
):
    return SimpleNamespace(
        output_text=output_text,
        steps=steps or [],
    )


def test_gemini_requires_api_key() -> None:
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        GeminiProvider(settings=Settings(_env_file=None))


def test_tool_schema_conversion(settings: Settings) -> None:
    provider = GeminiProvider(settings=settings, client=MagicMock())

    result = provider._convert_tools(
        [
            {
                "name": "demo__add_numbers",
                "description": "Add two numbers.",
                "input_schema": {
                    "type": "object",
                    "title": "Arguments",
                    "properties": {"a": {"type": "number", "title": "A"}},
                    "required": ["a"],
                },
            }
        ]
    )

    assert result[0]["parameters"] == {
        "type": "object",
        "properties": {"a": {"type": "number"}},
        "required": ["a"],
    }


def test_generate_normalizes_text_response(
    settings: Settings,
) -> None:
    async def run() -> None:
        client = MagicMock()
        client.interactions.create.return_value = fake_interaction(
            output_text="GEMINI_PROVIDER_OK",
            steps=[{"type": "model_output", "text": "GEMINI_PROVIDER_OK"}],
        )

        provider = GeminiProvider(settings=settings, client=client)

        turn = await provider.generate(ModelRequest(prompt="Say hello."))

        assert turn.provider == "gemini"
        assert turn.text == "GEMINI_PROVIDER_OK"
        assert turn.tool_calls == ()
        assert len(turn.provider_state["history"]) == 2

        arguments = client.interactions.create.call_args.kwargs
        assert arguments["store"] is False
        assert arguments["model"] == "gemini-3.8-flash"

    asyncio.run(run())


def test_generate_normalizes_function_call(
    settings: Settings,
) -> None:
    async def run() -> None:
        client = MagicMock()
        client.interactions.create.return_value = fake_interaction(
            steps=[
                SimpleNamespace(
                    type="function_call",
                    id="call-123",
                    name="postgres__get_sales_summary",
                    arguments={
                        "start_date": "2026-11-01",
                        "end_date": "2026-12-01",
                    },
                )
            ]
        )

        provider = GeminiProvider(settings=settings, client=client)

        turn = await provider.generate(
            ModelRequest(
                prompt="Analyze November sales.",
                tools=[
                    {
                        "name": "postgres__get_sales_summary",
                        "description": "Get sales metrics.",
                        "input_schema": {
                            "type": "object",
                            "properties": {
                                "start_date": {"type": "string"},
                                "end_date": {"type": "string"},
                            },
                            "required": ["start_date", "end_date"],
                        },
                    }
                ],
            )
        )

        assert len(turn.tool_calls) == 1

        call = turn.tool_calls[0]
        assert call.call_id == "call-123"
        assert call.name == "postgres__get_sales_summary"
        assert call.arguments["start_date"] == "2026-11-01"

        arguments = client.interactions.create.call_args.kwargs
        assert arguments["store"] is False
        assert arguments["tools"][0]["name"] == ("postgres__get_sales_summary")

    asyncio.run(run())


def test_submit_tool_results_continues_local_history(
    settings: Settings,
) -> None:
    async def run() -> None:
        client = MagicMock()
        client.interactions.create.return_value = fake_interaction(
            output_text="November revenue was 54,550.00.",
            steps=[
                {
                    "type": "model_output",
                    "text": "November revenue was 54,550.00.",
                }
            ],
        )

        provider = GeminiProvider(settings=settings, client=client)

        await provider.submit_tool_results(
            ToolResultsRequest(
                provider_state={"history": [{"type": "user_input"}]},
                tool_results=[
                    ToolResult(
                        call_id="call-123",
                        name="postgres__get_sales_summary",
                        result={"completed_revenue": "54550.00"},
                    )
                ],
                tools=[
                    {
                        "name": "postgres__get_sales_summary",
                        "description": "Get sales metrics.",
                        "input_schema": {
                            "type": "object",
                            "properties": {},
                        },
                    }
                ],
            )
        )

        arguments = client.interactions.create.call_args.kwargs

        assert arguments["store"] is False
        assert arguments["input"][-1] == {
            "type": "function_result",
            "call_id": "call-123",
            "name": "postgres__get_sales_summary",
            "result": {"completed_revenue": "54550.00"},
        }

    asyncio.run(run())


def test_tool_error_is_returned_to_gemini(
    settings: Settings,
) -> None:
    async def run() -> None:
        client = MagicMock()
        client.interactions.create.return_value = fake_interaction(
            output_text="The requested operation failed."
        )

        provider = GeminiProvider(settings=settings, client=client)

        await provider.submit_tool_results(
            ToolResultsRequest(
                provider_state={"history": []},
                tool_results=[
                    ToolResult(
                        call_id="call-error",
                        name="demo__unknown",
                        result="Tool not found",
                        is_error=True,
                    )
                ],
            )
        )

        function_result = client.interactions.create.call_args.kwargs["input"][0]

        assert function_result["result"] == {"error": "Tool not found"}

    asyncio.run(run())


def test_gemini_client_uses_configured_timeout(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict = {}

    def fake_client(**kwargs):
        captured.update(kwargs)
        return MagicMock()

    monkeypatch.setattr(
        "enterprise_mcp_assistant.llm.providers.gemini.genai.Client",
        fake_client,
    )

    settings.gemini_timeout_ms = 45_000

    GeminiProvider(settings=settings)

    assert captured["http_options"].timeout == 45_000


@pytest.mark.parametrize(
    ("status_code", "expected_exception"),
    [
        (429, ProviderRateLimitError),
        (401, ProviderAuthenticationError),
        (403, ProviderAuthenticationError),
        (408, ProviderTimeoutError),
        (504, ProviderTimeoutError),
        (500, ProviderUnavailableError),
        (503, ProviderUnavailableError),
        (400, ProviderError),
    ],
)
def test_gemini_api_error_mapping(
    status_code: int,
    expected_exception: type[ProviderError],
) -> None:
    api_error = genai_errors.APIError(
        status_code,
        {
            "error": {
                "message": "Simulated Gemini API failure",
                "status": "TEST_ERROR",
            }
        },
    )

    mapped = GeminiProvider._map_api_error(api_error)

    assert isinstance(mapped, expected_exception)
    assert mapped.provider == "gemini"
    assert mapped.status_code == status_code
    assert "Simulated Gemini API failure" in str(mapped)


def test_gemini_unknown_exception_mapping() -> None:
    original_error = ValueError("Unexpected provider failure")

    mapped = GeminiProvider._map_api_error(original_error)

    assert isinstance(mapped, ProviderError)
    assert mapped.provider == "gemini"
    assert mapped.status_code is None
    assert str(mapped) == "Unexpected provider failure"


@pytest.mark.anyio
async def test_create_interaction_maps_api_error() -> None:
    api_error = genai_errors.APIError(
        429,
        {
            "error": {
                "message": "Quota exceeded",
                "status": "RESOURCE_EXHAUSTED",
            }
        },
    )

    client = MagicMock()
    client.interactions.create.side_effect = api_error

    provider = GeminiProvider(
        settings=Settings(gemini_api_key="test-key"),
        client=client,
    )

    with pytest.raises(ProviderRateLimitError) as exc_info:
        await provider._create_interaction(
            history=[{"role": "user", "content": "test"}],
            tools=[],
            system_instruction=None,
        )

    assert exc_info.value.provider == "gemini"
    assert exc_info.value.status_code == 429
