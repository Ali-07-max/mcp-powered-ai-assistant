import asyncio
from collections.abc import Mapping
from typing import Any

from google import genai
from google.genai import errors as genai_errors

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


class GeminiProvider:
    """Gemini implementation of the provider-neutral LLM interface."""

    name = "gemini"

    def __init__(
        self,
        settings: Settings | None = None,
        client: Any | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.model = self.settings.gemini_model

        if client is not None:
            self._client = client
        else:
            api_key = self.settings.gemini_api_key

            if api_key is None:
                raise ProviderConfigurationError(
                    "GEMINI_API_KEY is not configured.",
                    provider="gemini",
                )

            self._client = genai.Client(
                api_key=api_key.get_secret_value(),
                http_options=genai.types.HttpOptions(
                    timeout=self.settings.gemini_timeout_ms,
                    retry_options=genai.types.HttpRetryOptions(
                        attempts=1,
                    ),
                ),
            )

    @staticmethod
    def _map_api_error(exc: Exception) -> ProviderError:
        """Translate Gemini API errors into provider-neutral exceptions."""
        if isinstance(exc, genai_errors.APIError):
            code = exc.code
            message = str(exc)

            if code == 429:
                return ProviderRateLimitError(
                    message,
                    provider="gemini",
                    status_code=code,
                )

            if code in (401, 403):
                return ProviderAuthenticationError(
                    message,
                    provider="gemini",
                    status_code=code,
                )

            if code in (408, 504):
                return ProviderTimeoutError(
                    message,
                    provider="gemini",
                    status_code=code,
                )

            if code >= 500:
                return ProviderUnavailableError(
                    message,
                    provider="gemini",
                    status_code=code,
                )

            return ProviderError(
                message,
                provider="gemini",
                status_code=code,
            )

        return ProviderError(
            str(exc),
            provider="gemini",
        )

    @staticmethod
    def _clean_schema(value: Any) -> Any:
        """Remove descriptive JSON Schema metadata not needed by Gemini."""
        if isinstance(value, list):
            return [GeminiProvider._clean_schema(item) for item in value]

        if not isinstance(value, dict):
            return value

        ignored = {
            "title",
            "default",
            "examples",
            "example",
            "$schema",
        }

        return {
            key: GeminiProvider._clean_schema(item)
            for key, item in value.items()
            if key not in ignored
        }

    @classmethod
    def _convert_tools(
        cls,
        tools: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Convert MCP registry definitions into Gemini function tools."""
        converted = []

        for tool in tools:
            name = tool.get("name")
            if not isinstance(name, str) or not name:
                raise ValueError("Every tool must have a non-empty name.")

            schema = tool.get("input_schema") or {
                "type": "object",
                "properties": {},
            }

            converted.append(
                {
                    "type": "function",
                    "name": name,
                    "description": tool.get("description", ""),
                    "parameters": cls._clean_schema(schema),
                }
            )

        return converted

    @staticmethod
    def _dump_step(step: Any) -> dict[str, Any]:
        """Convert an SDK step to JSON-compatible local conversation state."""
        if isinstance(step, dict):
            return step

        if hasattr(step, "model_dump"):
            return step.model_dump(
                mode="json",
                exclude_none=True,
            )

        if hasattr(step, "__dict__"):
            return dict(vars(step))

        raise TypeError(f"Unsupported Gemini interaction step: {type(step).__name__}")

    @staticmethod
    def _normalize_interaction(
        interaction: Any,
        history: list[dict[str, Any]],
    ) -> ModelTurn:
        """Normalize Gemini's interaction response."""
        tool_calls: list[ToolCall] = []

        for step in getattr(interaction, "steps", None) or []:
            if getattr(step, "type", None) != "function_call":
                continue

            call_id = getattr(step, "id", None)
            name = getattr(step, "name", None)
            arguments = getattr(step, "arguments", None)

            if not call_id or not name:
                raise ValueError(
                    "Gemini returned a function call without an ID or name."
                )

            if not isinstance(arguments, Mapping):
                raise TypeError(f"Invalid arguments returned for tool {name}.")

            tool_calls.append(
                ToolCall(
                    call_id=call_id,
                    name=name,
                    arguments=dict(arguments),
                )
            )

        response_steps = [
            GeminiProvider._dump_step(step)
            for step in (getattr(interaction, "steps", None) or [])
        ]

        return ModelTurn(
            provider=GeminiProvider.name,
            text=getattr(interaction, "output_text", None),
            tool_calls=tuple(tool_calls),
            provider_state={
                "history": history + response_steps,
            },
        )

    async def _create_interaction(
        self,
        history: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        system_instruction: str | None,
    ) -> ModelTurn:
        """Call Gemini without blocking the application's event loop."""
        arguments: dict[str, Any] = {
            "model": self.model,
            "input": history,
            "store": False,
        }

        if tools:
            arguments["tools"] = self._convert_tools(tools)

        if system_instruction:
            arguments["system_instruction"] = system_instruction

        try:
            interaction = await asyncio.to_thread(
                self._client.interactions.create,
                **arguments,
            )
        except genai_errors.APIError as exc:
            raise self._map_api_error(exc) from exc

        return self._normalize_interaction(interaction, history)

    async def generate(self, request: ModelRequest) -> ModelTurn:
        """Start a new turn or continue existing local conversation state."""
        if request.provider_state is None:
            history: list[dict[str, Any]] = []
        else:
            history = list(request.provider_state.get("history", []))

        history.append(
            {
                "type": "user_input",
                "content": [
                    {
                        "type": "text",
                        "text": request.prompt,
                    }
                ],
            }
        )

        return await self._create_interaction(
            history,
            request.tools,
            request.system_instruction,
        )

    async def submit_tool_results(
        self,
        request: ToolResultsRequest,
    ) -> ModelTurn:
        """Send application-executed tool results back to Gemini."""
        history = list(request.provider_state.get("history", []))

        for result in request.tool_results:
            payload = {"error": result.result} if result.is_error else result.result

            history.append(
                {
                    "type": "function_result",
                    "call_id": result.call_id,
                    "name": result.name,
                    "result": payload,
                }
            )

        return await self._create_interaction(
            history,
            request.tools,
            request.system_instruction,
        )
