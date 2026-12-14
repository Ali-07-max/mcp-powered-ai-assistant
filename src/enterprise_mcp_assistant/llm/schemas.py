from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class ToolCall:
    """A tool execution requested by an LLM."""

    call_id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True, slots=True)
class ToolResult:
    """Result returned after an application-controlled tool execution."""

    call_id: str
    name: str
    result: Any
    is_error: bool = False


@dataclass(frozen=True, slots=True)
class ModelRequest:
    """Provider-neutral model request."""

    prompt: str
    tools: list[dict[str, Any]] = field(default_factory=list)
    system_instruction: str | None = None
    provider_state: dict[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class ToolResultsRequest:
    """Submit executed tool results to continue a model interaction."""

    provider_state: dict[str, Any]
    tool_results: list[ToolResult]
    tools: list[dict[str, Any]] = field(default_factory=list)
    system_instruction: str | None = None


@dataclass(frozen=True, slots=True)
class ModelTurn:
    """Normalized response from an LLM provider."""

    provider: str
    text: str | None
    tool_calls: tuple[ToolCall, ...]
    provider_state: dict[str, Any]
