from typing import Protocol

from enterprise_mcp_assistant.llm.schemas import (
    ModelRequest,
    ModelTurn,
    ToolResultsRequest,
)


class ModelProvider(Protocol):
    """Common interface implemented by every LLM provider."""

    name: str

    async def generate(self, request: ModelRequest) -> ModelTurn:
        """Generate a model response or request tool execution."""
        ...

    async def submit_tool_results(
        self,
        request: ToolResultsRequest,
    ) -> ModelTurn:
        """Continue a conversation after application-side tool execution."""
        ...
