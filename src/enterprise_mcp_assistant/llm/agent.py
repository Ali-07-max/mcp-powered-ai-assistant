from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from enterprise_mcp_assistant.llm.base import ModelProvider
from enterprise_mcp_assistant.llm.schemas import (
    ModelRequest,
    ModelTurn,
    ToolResult,
    ToolResultsRequest,
)
from enterprise_mcp_assistant.mcp.manager import MCPClientManager


@dataclass(frozen=True, slots=True)
class ToolExecutionRecord:
    """Diagnostic record for one MCP tool execution."""

    round_number: int
    tool_name: str
    arguments: dict[str, Any]
    success: bool
    error: str | None = None


@dataclass(frozen=True, slots=True)
class AgentRunResult:
    """Final response and execution metadata from an agent run."""

    final_turn: ModelTurn
    tool_rounds: int
    executed_tools: tuple[str, ...]
    execution_records: tuple[ToolExecutionRecord, ...] = ()


class AgentExecutionError(RuntimeError):
    """Agent execution failure with retained diagnostics."""

    def __init__(
        self,
        message: str,
        tool_rounds: int,
        execution_records: list[ToolExecutionRecord],
    ) -> None:
        super().__init__(message)
        self.tool_rounds = tool_rounds
        self.execution_records = tuple(execution_records)


class MCPToolCallingAgent:
    """Orchestrate controlled LLM tool calls through MCP."""

    def __init__(
        self,
        provider: ModelProvider,
        mcp_manager: MCPClientManager,
        allowed_tools: set[str],
        max_tool_rounds: int = 5,
        system_instruction: str | None = None,
    ) -> None:
        if not allowed_tools:
            raise ValueError("At least one tool must be explicitly allowed.")

        if max_tool_rounds < 1:
            raise ValueError("max_tool_rounds must be at least 1.")

        self._provider = provider
        self._mcp_manager = mcp_manager
        self._allowed_tools = frozenset(allowed_tools)
        self._max_tool_rounds = max_tool_rounds
        self._system_instruction = system_instruction

    @staticmethod
    def _extract_result(result: Any) -> Any:
        """Extract a structured or text result from an MCP response."""
        if result.structured_content is not None:
            return result.structured_content

        text_items = [item.text for item in result.content if hasattr(item, "text")]

        return "\n".join(text_items)

    def _get_available_tools(self) -> list[dict[str, Any]]:
        """Return only explicitly approved, discovered tools."""
        definitions = self._mcp_manager.tool_definitions()
        discovered = {tool["name"] for tool in definitions}

        missing = self._allowed_tools - discovered

        if missing:
            raise ValueError(f"Approved tools were not discovered: {sorted(missing)}")

        return [tool for tool in definitions if tool["name"] in self._allowed_tools]

    async def run(self, prompt: str) -> AgentRunResult:
        """Execute a complete LLM and MCP tool-calling cycle."""
        if not self._mcp_manager.is_connected:
            raise RuntimeError("MCP manager must be connected before running.")

        if not prompt.strip():
            raise ValueError("Prompt cannot be empty.")

        available_tools = self._get_available_tools()

        turn = await self._provider.generate(
            ModelRequest(
                prompt=prompt,
                tools=available_tools,
                system_instruction=self._system_instruction,
            )
        )

        tool_rounds = 0
        executed_tools: list[str] = []
        execution_records: list[ToolExecutionRecord] = []

        while turn.tool_calls:
            if tool_rounds >= self._max_tool_rounds:
                raise AgentExecutionError(
                    "Maximum tool-calling rounds exceeded.",
                    tool_rounds,
                    execution_records,
                )

            tool_rounds += 1
            tool_results: list[ToolResult] = []

            # Preflight every call before executing any of them.
            for call in turn.tool_calls:
                if call.name not in self._allowed_tools:
                    raise PermissionError(
                        f"Tool execution is not permitted: {call.name}"
                    )

                if not isinstance(call.arguments, Mapping):
                    raise TypeError(f"Arguments for {call.name} must be an object.")

            for call in turn.tool_calls:
                arguments = dict(call.arguments)

                print(
                    f"[Agent] Round {tool_rounds}: Calling {call.name} with {arguments}"
                )

                try:
                    mcp_result = await self._mcp_manager.call_tool(
                        call.name,
                        arguments,
                    )

                    payload = self._extract_result(mcp_result)
                    is_error = mcp_result.is_error

                    record = ToolExecutionRecord(
                        round_number=tool_rounds,
                        tool_name=call.name,
                        arguments=arguments,
                        success=not is_error,
                        error=str(payload) if is_error else None,
                    )

                except Exception as exc:
                    execution_records.append(
                        ToolExecutionRecord(
                            round_number=tool_rounds,
                            tool_name=call.name,
                            arguments=arguments,
                            success=False,
                            error=f"{type(exc).__name__}: {exc}",
                        )
                    )
                    raise

                execution_records.append(record)
                executed_tools.append(call.name)

                print(
                    f"[Agent] {call.name}: {'SUCCESS' if record.success else 'FAILED'}"
                )

                tool_results.append(
                    ToolResult(
                        call_id=call.call_id,
                        name=call.name,
                        result=payload,
                        is_error=is_error,
                    )
                )

            turn = await self._provider.submit_tool_results(
                ToolResultsRequest(
                    provider_state=turn.provider_state,
                    tool_results=tool_results,
                    tools=available_tools,
                    system_instruction=self._system_instruction,
                )
            )

        return AgentRunResult(
            final_turn=turn,
            tool_rounds=tool_rounds,
            executed_tools=tuple(executed_tools),
            execution_records=tuple(execution_records),
        )
