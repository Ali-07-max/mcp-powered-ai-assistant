import asyncio
from types import SimpleNamespace
from typing import Any

import pytest

from enterprise_mcp_assistant.llm.agent import MCPToolCallingAgent
from enterprise_mcp_assistant.llm.errors import ProviderRateLimitError
from enterprise_mcp_assistant.llm.router import FallbackModelProvider
from enterprise_mcp_assistant.llm.schemas import (
    ModelTurn,
    ToolCall,
    ToolResultsRequest,
)


class FakeProvider:
    """Simulate an LLM provider returning predefined turns."""

    name = "fake"

    def __init__(self, turns: list[ModelTurn]) -> None:
        self.turns = list(turns)
        self.generate_requests = []
        self.result_requests: list[ToolResultsRequest] = []

    async def generate(self, request: Any) -> ModelTurn:
        self.generate_requests.append(request)
        return self.turns.pop(0)

    async def submit_tool_results(
        self,
        request: ToolResultsRequest,
    ) -> ModelTurn:
        self.result_requests.append(request)
        return self.turns.pop(0)


class FakeMCPManager:
    """Simulate a connected MCP manager."""

    def __init__(self, connected: bool = True) -> None:
        self.is_connected = connected
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def tool_definitions(self) -> list[dict[str, Any]]:
        return [
            {
                "name": "postgres__get_sales_summary",
                "description": "Get sales summary.",
                "input_schema": {"type": "object"},
            },
            {
                "name": "crm__search_customers",
                "description": "Search customers.",
                "input_schema": {"type": "object"},
            },
        ]

    async def call_tool(
        self,
        qualified_name: str,
        arguments: dict[str, Any],
    ) -> Any:
        self.calls.append((qualified_name, arguments))

        return SimpleNamespace(
            structured_content={"executed": qualified_name},
            content=[],
            is_error=False,
        )


def make_turn(
    *tool_calls: ToolCall,
    text: str | None = None,
    step: int = 1,
) -> ModelTurn:
    return ModelTurn(
        provider="fake",
        text=text,
        tool_calls=tuple(tool_calls),
        provider_state={"step": step},
    )


def make_tool_call(
    name: str = "postgres__get_sales_summary",
    call_id: str = "call-1",
) -> ToolCall:
    return ToolCall(
        call_id=call_id,
        name=name,
        arguments={
            "start_date": "2026-11-01",
            "end_date": "2026-12-01",
        },
    )


def make_agent(
    provider: FakeProvider,
    manager: FakeMCPManager,
    *,
    allowed_tools: set[str] | None = None,
    max_tool_rounds: int = 5,
) -> MCPToolCallingAgent:
    return MCPToolCallingAgent(
        provider=provider,
        mcp_manager=manager,
        allowed_tools=(
            allowed_tools
            if allowed_tools is not None
            else {"postgres__get_sales_summary"}
        ),
        max_tool_rounds=max_tool_rounds,
        system_instruction="Test assistant.",
    )


def test_successful_tool_execution() -> None:
    async def scenario() -> None:
        provider = FakeProvider(
            [
                make_turn(make_tool_call()),
                make_turn(text="November revenue was 54,550.", step=2),
            ]
        )
        manager = FakeMCPManager()
        agent = make_agent(provider, manager)

        result = await agent.run("Analyze November sales.")

        assert result.final_turn.text == "November revenue was 54,550."
        assert result.tool_rounds == 1
        assert result.executed_tools == ("postgres__get_sales_summary",)
        assert len(manager.calls) == 1

        returned_result = provider.result_requests[0].tool_results[0]
        assert returned_result.result == {"executed": "postgres__get_sales_summary"}
        assert returned_result.is_error is False

    asyncio.run(scenario())


def test_multiple_tools_in_one_turn() -> None:
    async def scenario() -> None:
        provider = FakeProvider(
            [
                make_turn(
                    make_tool_call(call_id="call-1"),
                    make_tool_call(
                        name="crm__search_customers",
                        call_id="call-2",
                    ),
                ),
                make_turn(text="Analysis completed.", step=2),
            ]
        )
        manager = FakeMCPManager()

        agent = make_agent(
            provider,
            manager,
            allowed_tools={
                "postgres__get_sales_summary",
                "crm__search_customers",
            },
        )

        result = await agent.run("Analyze sales and customers.")

        assert result.final_turn.text == "Analysis completed."
        assert result.tool_rounds == 1
        assert len(manager.calls) == 2
        assert len(provider.result_requests[0].tool_results) == 2

    asyncio.run(scenario())


def test_unauthorized_tool_is_rejected() -> None:
    async def scenario() -> None:
        provider = FakeProvider(
            [
                make_turn(
                    make_tool_call(name="crm__search_customers"),
                ),
            ]
        )
        manager = FakeMCPManager()
        agent = make_agent(provider, manager)

        with pytest.raises(PermissionError):
            await agent.run("Search customers.")

        assert manager.calls == []

    asyncio.run(scenario())


def test_disconnected_manager_is_rejected() -> None:
    async def scenario() -> None:
        provider = FakeProvider([])
        manager = FakeMCPManager(connected=False)
        agent = make_agent(provider, manager)

        with pytest.raises(RuntimeError, match="must be connected"):
            await agent.run("Analyze sales.")

        assert provider.generate_requests == []

    asyncio.run(scenario())


def test_empty_prompt_is_rejected() -> None:
    async def scenario() -> None:
        provider = FakeProvider([])
        manager = FakeMCPManager()
        agent = make_agent(provider, manager)

        with pytest.raises(ValueError, match="Prompt cannot be empty"):
            await agent.run("   ")

    asyncio.run(scenario())


def test_maximum_tool_rounds_is_enforced() -> None:
    async def scenario() -> None:
        provider = FakeProvider(
            [
                make_turn(make_tool_call(), step=1),
                make_turn(make_tool_call(call_id="call-2"), step=2),
            ]
        )
        manager = FakeMCPManager()
        agent = make_agent(
            provider,
            manager,
            max_tool_rounds=1,
        )

        with pytest.raises(
            RuntimeError,
            match="Maximum tool-calling rounds exceeded",
        ):
            await agent.run("Analyze sales.")

        assert len(manager.calls) == 1

    asyncio.run(scenario())


def test_missing_approved_tool_is_rejected() -> None:
    async def scenario() -> None:
        provider = FakeProvider([])
        manager = FakeMCPManager()

        agent = make_agent(
            provider,
            manager,
            allowed_tools={"postgres__unknown_tool"},
        )

        with pytest.raises(
            ValueError,
            match="Approved tools were not discovered",
        ):
            await agent.run("Analyze sales.")

        assert provider.generate_requests == []

    asyncio.run(scenario())


def test_mcp_tool_error_is_returned_to_provider() -> None:
    async def scenario() -> None:
        provider = FakeProvider(
            [
                make_turn(make_tool_call()),
                make_turn(text="The database tool returned an error.", step=2),
            ]
        )
        manager = FakeMCPManager()

        async def failing_call(
            qualified_name: str,
            arguments: dict[str, Any],
        ) -> Any:
            manager.calls.append((qualified_name, arguments))
            return SimpleNamespace(
                structured_content={"error": "Database query failed."},
                content=[],
                is_error=True,
            )

        manager.call_tool = failing_call

        agent = make_agent(provider, manager)
        result = await agent.run("Analyze sales.")

        assert result.final_turn.text == ("The database tool returned an error.")

        returned_result = provider.result_requests[0].tool_results[0]
        assert returned_result.is_error is True
        assert returned_result.result == {"error": "Database query failed."}

    asyncio.run(scenario())


def test_agent_works_with_fallback_provider() -> None:
    async def scenario() -> None:
        gemini = FakeProvider([])
        openai = FakeProvider(
            [
                make_turn(make_tool_call()),
                make_turn(text="November revenue was 54,550.", step=2),
            ]
        )
        gemini.name = "gemini"
        openai.name = "openai"

        async def gemini_rate_limit(request: Any) -> ModelTurn:
            raise ProviderRateLimitError(
                "Gemini quota exceeded",
                provider="gemini",
                status_code=429,
            )

        gemini.generate = gemini_rate_limit

        router = FallbackModelProvider([gemini, openai])

        manager = FakeMCPManager()

        agent = make_agent(router, manager)

        result = await agent.run("Analyze November sales.")

        assert result.final_turn.text == "November revenue was 54,550."
        assert result.final_turn.provider == "openai"
        assert result.tool_rounds == 1
        assert len(manager.calls) == 1

        assert len(openai.result_requests) == 1
        assert gemini.turns == []

    asyncio.run(scenario())
