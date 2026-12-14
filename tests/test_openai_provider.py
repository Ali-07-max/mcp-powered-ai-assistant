import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from enterprise_mcp_assistant.core.config import Settings
from enterprise_mcp_assistant.llm.errors import ProviderConfigurationError
from enterprise_mcp_assistant.llm.providers.openai import OpenAIProvider
from enterprise_mcp_assistant.llm.schemas import (
    ModelRequest,
    ToolResult,
    ToolResultsRequest,
)


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        openai_api_key="test-api-key",
        openai_model="gpt-4.1-mini",
    )


def fake_response(output_text=None, output=None):
    return SimpleNamespace(
        output_text=output_text,
        output=output or [],
    )


def test_openai_requires_api_key() -> None:
    with pytest.raises(ProviderConfigurationError, match="OPENAI_API_KEY"):
        OpenAIProvider(settings=Settings(_env_file=None))


def test_tool_schema_conversion(settings: Settings) -> None:
    provider = OpenAIProvider(settings=settings, client=MagicMock())

    result = provider._convert_tools(
        [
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
        ]
    )

    assert result == [
        {
            "type": "function",
            "name": "postgres__get_sales_summary",
            "description": "Get sales metrics.",
            "parameters": {
                "type": "object",
                "properties": {
                    "start_date": {"type": "string"},
                    "end_date": {"type": "string"},
                },
                "required": ["start_date", "end_date"],
            },
        }
    ]


def test_generate_normalizes_text_response(settings: Settings) -> None:
    async def run() -> None:
        client = MagicMock()
        client.responses.create = AsyncMock(
            return_value=fake_response(
                output_text="OPENAI_PROVIDER_OK",
                output=[
                    {
                        "type": "message",
                        "role": "assistant",
                        "content": [
                            {
                                "type": "output_text",
                                "text": "OPENAI_PROVIDER_OK",
                            }
                        ],
                    }
                ],
            )
        )

        provider = OpenAIProvider(settings=settings, client=client)

        turn = await provider.generate(
            ModelRequest(
                prompt="Say hello.",
                system_instruction="Be concise.",
            )
        )

        assert turn.provider == "openai"
        assert turn.text == "OPENAI_PROVIDER_OK"
        assert turn.tool_calls == ()
        assert len(turn.provider_state["history"]) == 2

        arguments = client.responses.create.call_args.kwargs
        assert arguments["model"] == "gpt-4.1-mini"
        assert arguments["store"] is False
        assert arguments["instructions"] == "Be concise."
        assert arguments["input"][0] == {
            "role": "user",
            "content": "Say hello.",
        }

    asyncio.run(run())


def test_generate_normalizes_function_call(settings: Settings) -> None:
    async def run() -> None:
        function_call = SimpleNamespace(
            type="function_call",
            call_id="call-123",
            name="postgres__get_sales_summary",
            arguments=('{"start_date":"2026-11-01","end_date":"2026-12-01"}'),
        )

        client = MagicMock()
        client.responses.create = AsyncMock(
            return_value=fake_response(output=[function_call])
        )

        provider = OpenAIProvider(settings=settings, client=client)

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
        assert call.arguments == {
            "start_date": "2026-11-01",
            "end_date": "2026-12-01",
        }

        arguments = client.responses.create.call_args.kwargs
        assert arguments["tools"][0]["name"] == ("postgres__get_sales_summary")

        # The complete response output is retained for the next turn.
        assert turn.provider_state["history"][-1]["type"] == "function_call"

    asyncio.run(run())


def test_submit_tool_results_continues_local_history(
    settings: Settings,
) -> None:
    async def run() -> None:
        previous_function_call = {
            "type": "function_call",
            "call_id": "call-123",
            "name": "postgres__get_sales_summary",
            "arguments": "{}",
        }

        client = MagicMock()
        client.responses.create = AsyncMock(
            return_value=fake_response(
                output_text="November revenue was 54,550.00.",
                output=[
                    {
                        "type": "message",
                        "role": "assistant",
                        "content": [
                            {
                                "type": "output_text",
                                "text": "November revenue was 54,550.00.",
                            }
                        ],
                    }
                ],
            )
        )

        provider = OpenAIProvider(settings=settings, client=client)

        turn = await provider.submit_tool_results(
            ToolResultsRequest(
                provider_state={"history": [previous_function_call]},
                tool_results=[
                    ToolResult(
                        call_id="call-123",
                        name="postgres__get_sales_summary",
                        result={"completed_revenue": "54550.00"},
                    )
                ],
            )
        )

        arguments = client.responses.create.call_args.kwargs

        assert arguments["store"] is False
        assert arguments["input"][0] == previous_function_call
        assert arguments["input"][-1] == {
            "type": "function_call_output",
            "call_id": "call-123",
            "output": '{"completed_revenue": "54550.00"}',
        }
        assert turn.text == "November revenue was 54,550.00."

    asyncio.run(run())


def test_tool_error_is_returned_to_openai(settings: Settings) -> None:
    async def run() -> None:
        client = MagicMock()
        client.responses.create = AsyncMock(
            return_value=fake_response(output_text="The tool failed.")
        )

        provider = OpenAIProvider(settings=settings, client=client)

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

        function_output = client.responses.create.call_args.kwargs["input"][0]

        assert function_output["type"] == "function_call_output"
        assert function_output["output"] == '{"error": "Tool not found"}'

    asyncio.run(run())


def test_openai_client_uses_configured_timeout(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict = {}

    def fake_client(**kwargs):
        captured.update(kwargs)
        return MagicMock()

    monkeypatch.setattr(
        "enterprise_mcp_assistant.llm.providers.openai.AsyncOpenAI",
        fake_client,
    )

    settings.openai_timeout_ms = 45_000

    OpenAIProvider(settings=settings)

    assert captured["api_key"] == "test-api-key"
    assert captured["timeout"] == 45
    assert captured["max_retries"] == 0
