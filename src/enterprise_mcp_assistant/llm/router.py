from collections.abc import Sequence

from enterprise_mcp_assistant.llm.base import ModelProvider
from enterprise_mcp_assistant.llm.errors import (
    ProviderRateLimitError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from enterprise_mcp_assistant.llm.schemas import (
    ModelRequest,
    ModelTurn,
    ToolResultsRequest,
)


class FallbackModelProvider:
    """Route new model requests through an ordered provider chain."""

    _PROVIDER_KEY = "__router_provider__"
    _STATE_KEY = "__router_state__"

    _FALLBACK_ERRORS = (
        ProviderRateLimitError,
        ProviderTimeoutError,
        ProviderUnavailableError,
    )

    def __init__(self, providers: Sequence[ModelProvider]) -> None:
        if not providers:
            raise ValueError("At least one model provider is required.")

        names = [provider.name for provider in providers]

        if len(names) != len(set(names)):
            raise ValueError("Provider names must be unique.")

        self._providers = tuple(providers)
        self._providers_by_name = {provider.name: provider for provider in providers}

    @property
    def provider_names(self) -> tuple[str, ...]:
        """Return the configured provider names in fallback order."""
        return tuple(provider.name for provider in self._providers)

    async def generate(self, request: ModelRequest) -> ModelTurn:
        """Try providers in order until one successfully generates a turn."""
        last_error: Exception | None = None

        for index, provider in enumerate(self._providers):
            try:
                turn = await provider.generate(request)

                return ModelTurn(
                    provider=provider.name,
                    text=turn.text,
                    tool_calls=turn.tool_calls,
                    provider_state={
                        self._PROVIDER_KEY: provider.name,
                        self._STATE_KEY: turn.provider_state,
                    },
                )

            except self._FALLBACK_ERRORS as exc:
                last_error = exc

                if index < len(self._providers) - 1:
                    print(
                        f"[LLM Router] {provider.name} failed: {exc}. "
                        "Trying next provider."
                    )

        if last_error is not None:
            raise last_error

        raise RuntimeError("No provider generated a response.")

    async def submit_tool_results(
        self,
        request: ToolResultsRequest,
    ) -> ModelTurn:
        """Continue the interaction using the provider that started it."""
        provider_name = request.provider_state.get(self._PROVIDER_KEY)

        if not isinstance(provider_name, str):
            raise TypeError("Provider identity must be a string.")

        provider = self._providers_by_name.get(provider_name)

        if provider is None:
            raise ValueError(
                f"Conversation provider is not configured: {provider_name}"
            )

        provider_state = request.provider_state.get(self._STATE_KEY)

        if not isinstance(provider_state, dict):
            raise TypeError(
                "Provider-specific conversation state must be a dictionary."
            )

        provider_request = ToolResultsRequest(
            provider_state=provider_state,
            tool_results=request.tool_results,
            tools=request.tools,
            system_instruction=request.system_instruction,
        )

        turn = await provider.submit_tool_results(provider_request)

        return ModelTurn(
            provider=provider.name,
            text=turn.text,
            tool_calls=turn.tool_calls,
            provider_state={
                self._PROVIDER_KEY: provider.name,
                self._STATE_KEY: turn.provider_state,
            },
        )
