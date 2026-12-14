from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central application configuration."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "Enterprise MCP-Powered AI Assistant"
    app_version: str = "0.1.0"
    # Google Sheets integration
    google_service_account_file: Path | None = None
    gemini_timeout_ms: int = Field(default=90_000, gt=0)
    openai_timeout_ms: int = Field(default=90_000, gt=0)
    google_sheets_spreadsheet_ids: str = ""
    slack_bot_token: SecretStr | None = None
    environment: Literal["development", "testing", "production"] = "development"
    debug: bool = True

    database_path: Path = Path("data/assistant.db")

    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.8-flash"
    openai_model: str = "gpt-4.1-mini"
    openai_api_key: SecretStr | None = None

    ollama_base_url: str = "http://127.0.0.1:11434"

    # Enterprise sales database
    sales_db_host: str = "127.0.0.1"
    sales_db_port: int = 5433
    sales_db_name: str = "enterprise_sales"
    sales_db_user: str = "sales_reader"

    sales_db_password: SecretStr | None = Field(
        default=None,
        validation_alias="SALES_READER_PASSWORD",
    )


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
