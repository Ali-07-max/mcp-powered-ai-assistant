import json
from collections.abc import Mapping
from typing import Any

import openai
from openai import AsyncOpenAI

from enterprise_mcp_assistant.core.config import Settings, get_settings
from enterprise_mcp_assistant.llm.errors import (
    ProviderAuthenticationError,
    ProviderConfigurationError,
    ProviderError,
    ProviderRateLimitError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from enterprise_mcp_assistant.llm.schemas import (
    ModelRequest,
    ModelTurn,
    ToolCall,
    ToolResultsRequest,
)


class OpenAIProvider:
    """OpenAI Responses API implementation of the provider-neutral interface."""

    name = "openai"

    def __init__(
        self,
        settings: Settings | None = None,
        client: Any | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.model = self.settings.openai_model

        if client is not None:
            self._client = client
            return

        api_key = self.settings.openai_api_key
        if api_key is None:
            raise ProviderConfigurationError(
                "OPENAI_API_KEY is not configured.",
                provider=self.name,
            )

        self._client = AsyncOpenAI(
            api_key=api_key.get_secret_value(),
            timeout=self.settings.openai_timeout_ms / 1000,
            max_retries=0,
        )

    @staticmethod
    def _map_api_error(exc: Exception) -> ProviderError:
        """Translate OpenAI SDK exceptions into provider-neutral exceptions."""
        status_code = getattr(exc, "status_code", None)
        message = str(exc)

        if isinstance(exc, openai.RateLimitError):
            return ProviderRateLimitError(
                message,
                provider="openai",
                status_code=status_code or 429,
            )

        if isinstance(
            exc,
            (openai.AuthenticationError, openai.PermissionDeniedError),
        ):
            return ProviderAuthenticationError(
                message,
                provider="openai",
                status_code=status_code,
            )

        if isinstance(exc, openai.APITimeoutError):
            return ProviderTimeoutError(
                message,
                provider="openai",
                status_code=status_code,
            )

        if isinstance(exc, openai.APIConnectionError):
            return ProviderUnavailableError(
                message,
                provider="openai",
                status_code=status_code,
            )

        if isinstance(exc, openai.APIStatusError):
            if status_code in (408, 504):
                return ProviderTimeoutError(
                    message,
                    provider="openai",
                    status_code=status_code,
                )

            if status_code is not None and status_code >= 500:
                return ProviderUnavailableError(
                    message,
                    provider="openai",
                    status_code=status_code,
                )

        return ProviderError(
            message,
            provider="openai",
            status_code=status_code,
        )

    @staticmethod
    def _convert_tools(
        tools: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Convert MCP tool definitions into Responses API function tools."""
        converted = []

        for tool in tools:
            name = tool.get("name")
            if not isinstance(name, str) or not name:
                raise ValueError("Every tool must have a non-empty name.")

            schema = tool.get("input_schema") or {
                "type": "object",
                "properties": {},
            }

            if not isinstance(schema, Mapping):
                raise TypeError(f"Invalid input schema for tool {name}.")

            converted.append(
                {
                    "type": "function",
                    "name": name,
                    "description": tool.get("description") or "",
                    "parameters": dict(schema),
                }
            )

        return converted

    @staticmethod
    def _dump_item(item: Any) -> dict[str, Any]:
        """Serialize an SDK output item for local conversation history."""
        if isinstance(item, dict):
            return item

        if hasattr(item, "model_dump"):
            return item.model_dump(mode="json", exclude_none=True)

        if hasattr(item, "__dict__"):
            return dict(vars(item))

        raise TypeError(f"Unsupported OpenAI response item: {type(item).__name__}")

    @classmethod
    def _normalize_response(
        cls,
        response: Any,
        history: list[dict[str, Any]],
    ) -> ModelTurn:
        """Convert a Responses API result into the common ModelTurn schema."""
        output_items = list(getattr(response, "output", None) or [])
        tool_calls: list[ToolCall] = []

        for item in output_items:
            if getattr(item, "type", None) != "function_call":
                continue

            call_id = getattr(item, "call_id", None)
            name = getattr(item, "name", None)
            raw_arguments = getattr(item, "arguments", None)

            if not call_id or not name:
                raise ValueError(
                    "OpenAI returned a function call without an ID or name."
                )

            if isinstance(raw_arguments, str):
                try:
                    arguments = json.loads(raw_arguments)
                except json.JSONDecodeError as exc:
                    raise ValueError(
                        f"OpenAI returned invalid JSON for tool {name}."
                    ) from exc
            else:
                arguments = raw_arguments

            if not isinstance(arguments, Mapping):
                raise TypeError(f"Invalid arguments returned for tool {name}.")

            tool_calls.append(
                ToolCall(
                    call_id=call_id,
                    name=name,
                    arguments=dict(arguments),
                )
            )

        # Preserve every output item, including reasoning items, because
        # Responses API continuation may require the complete prior output.
        response_history = [cls._dump_item(item) for item in output_items]

        return ModelTurn(
            provider=cls.name,
            text=getattr(response, "output_text", None),
            tool_calls=tuple(tool_calls),
            provider_state={
                "history": history + response_history,
            },
        )

    async def _create_response(
        self,
        history: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        system_instruction: str | None,
    ) -> ModelTurn:
        """Call the OpenAI Responses API and normalize its response."""
        arguments: dict[str, Any] = {
            "model": self.model,
            "input": history,
            "store": False,
        }

        if tools:
            arguments["tools"] = self._convert_tools(tools)

        if system_instruction:
            arguments["instructions"] = system_instruction

        try:
            response = await self._client.responses.create(**arguments)
        except openai.APIError as exc:
            raise self._map_api_error(exc) from exc

        return self._normalize_response(response, history)

    async def generate(self, request: ModelRequest) -> ModelTurn:
        """Start a new interaction or continue local conversation history."""
        if request.provider_state is None:
            history: list[dict[str, Any]] = []
        else:
            history = list(request.provider_state.get("history", []))

        history.append(
            {
                "role": "user",
                "content": request.prompt,
            }
        )

        return await self._create_response(
            history,
            request.tools,
            request.system_instruction,
        )

    async def submit_tool_results(
        self,
        request: ToolResultsRequest,
    ) -> ModelTurn:
        """Send application-executed tool results back to OpenAI."""
        history = list(request.provider_state.get("history", []))

        for result in request.tool_results:
            payload = {"error": result.result} if result.is_error else result.result

            history.append(
                {
                    "type": "function_call_output",
                    "call_id": result.call_id,
                    "output": (
                        payload
                        if isinstance(payload, str)
                        else json.dumps(payload, ensure_ascii=False, default=str)
                    ),
                }
            )

        return await self._create_response(
            history,
            request.tools,
            request.system_instruction,
        )
