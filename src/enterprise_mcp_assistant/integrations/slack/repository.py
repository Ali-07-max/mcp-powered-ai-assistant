from typing import Any

from slack_sdk import WebClient

from enterprise_mcp_assistant.core.config import Settings, get_settings


class SlackRepository:
    """Read-only Slack repository using a bot token."""

    MAX_HISTORY_LIMIT = 100
    MAX_SEARCH_LIMIT = 50

    def __init__(
        self,
        settings: Settings | None = None,
        client: Any | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._client = client

    def _get_client(self) -> Any:
        """Create the Slack API client lazily."""
        if self._client is not None:
            return self._client

        token = self.settings.slack_bot_token

        if token is None:
            raise RuntimeError("SLACK_BOT_TOKEN is not configured.")

        self._client = WebClient(
            token=token.get_secret_value(),
            timeout=20,
        )

        return self._client

    @staticmethod
    def _validate_limit(limit: int, maximum: int) -> None:
        if not 1 <= limit <= maximum:
            raise ValueError(f"limit must be between 1 and {maximum}.")

    @staticmethod
    def _normalize_message(
        message: dict[str, Any],
        channel_id: str,
    ) -> dict[str, Any]:
        """Return only the message fields needed by the application."""
        return {
            "channel_id": channel_id,
            "timestamp": message.get("ts"),
            "user": message.get("user"),
            "text": message.get("text", ""),
            "thread_ts": message.get("thread_ts"),
            "reply_count": message.get("reply_count", 0),
        }

    def list_channels(self) -> list[dict[str, Any]]:
        """List accessible public Slack channels with pagination."""
        client = self._get_client()

        channels: list[dict[str, Any]] = []
        cursor: str | None = None

        while True:
            response = client.conversations_list(
                types="public_channel",
                exclude_archived=True,
                limit=200,
                cursor=cursor,
            )

            for channel in response.get("channels", []):
                channels.append(
                    {
                        "channel_id": channel["id"],
                        "name": channel["name"],
                        "is_member": channel.get("is_member", False),
                        "num_members": channel.get("num_members"),
                    }
                )

            metadata = response.get("response_metadata", {})
            cursor = metadata.get("next_cursor")

            if not cursor:
                break

            if len(channels) >= 2000:
                break

        return channels

    def get_channel_history(
        self,
        channel_id: str,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """Retrieve recent messages from a channel the bot can access."""
        self._validate_limit(limit, self.MAX_HISTORY_LIMIT)

        if not channel_id.strip():
            raise ValueError("channel_id cannot be empty.")

        response = self._get_client().conversations_history(
            channel=channel_id,
            limit=limit,
        )

        return [
            self._normalize_message(message, channel_id)
            for message in response.get("messages", [])
        ]

    def search_messages(
        self,
        query: str,
        channel_id: str,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        """
        Search recent messages within one accessible channel.

        The search scans at most the latest 100 messages returned by
        conversations.history. It is not a workspace-wide Slack search.
        """
        self._validate_limit(limit, self.MAX_SEARCH_LIMIT)

        normalized_query = query.strip().casefold()

        if not normalized_query:
            raise ValueError("Search query cannot be empty.")

        messages = self.get_channel_history(
            channel_id,
            limit=self.MAX_HISTORY_LIMIT,
        )

        matches = [
            message
            for message in messages
            if normalized_query in message["text"].casefold()
        ]

        return matches[:limit]
