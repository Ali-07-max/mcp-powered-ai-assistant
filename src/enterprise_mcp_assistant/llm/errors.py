class ProviderError(RuntimeError):
    """Base exception for LLM provider failures."""

    def __init__(
        self,
        message: str,
        *,
        provider: str,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.provider = provider
        self.status_code = status_code


class ProviderRateLimitError(ProviderError):
    """Provider rejected a request because of rate limits or quota."""


class ProviderAuthenticationError(ProviderError):
    """Provider rejected authentication credentials."""


class ProviderUnavailableError(ProviderError):
    """Provider is temporarily unavailable."""


class ProviderTimeoutError(ProviderError):
    """Provider request exceeded its timeout."""


class ProviderConfigurationError(ProviderError):
    """Provider is missing valid configuration."""
