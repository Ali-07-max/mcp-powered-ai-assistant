from enterprise_mcp_assistant.core.config import Settings
from enterprise_mcp_assistant.llm.base import ModelProvider
from enterprise_mcp_assistant.llm.providers.gemini import GeminiProvider
from enterprise_mcp_assistant.llm.providers.openai import OpenAIProvider
from enterprise_mcp_assistant.llm.router import FallbackModelProvider


def create_model_provider(settings: Settings) -> ModelProvider | None:
    """Build the configured provider chain, or return None if no keys exist."""
    providers: list[ModelProvider] = []

    # Keep Gemini first, followed by OpenAI, as defined in the project plan.
    if settings.gemini_api_key is not None:
        providers.append(GeminiProvider(settings=settings))

    if settings.openai_api_key is not None:
        providers.append(OpenAIProvider(settings=settings))

    if not providers:
        return None

    return FallbackModelProvider(providers)
