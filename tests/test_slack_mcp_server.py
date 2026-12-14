import asyncio
from unittest.mock import MagicMock

import pytest
from mcp import Client

from enterprise_mcp_assistant.core.config import Settings
from enterprise_mcp_assistant.integrations.slack.repository import (
    SlackRepository,
)
from enterprise_mcp_assistant.integrations.slack.server import (
    create_slack_mcp_server,
)


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        slack_bot_token="xoxb-test-token",
    )


@pytest.fixture
def mock_client() -> MagicMock:
    client = MagicMock()

    client.conversations_list.return_value = {
        "channels": [
            {
                "id": "C001",
                "name": "sales",
                "is_member": True,
                "num_members": 5,
            }
        ],
        "response_metadata": {"next_cursor": ""},
    }

    client.conversations_history.return_value = {
        "messages": [
            {
                "ts": "1762000000.000001",
                "user": "U001",
                "text": "November sales report is ready.",
            },
            {
                "ts": "1762000001.000001",
                "user": "U002",
                "text": "Let's review the regional revenue.",
            },
        ]
    }

    return client


def test_list_channels(
    settings: Settings,
    mock_client: MagicMock,
) -> None:
    repository = SlackRepository(settings, mock_client)

    channels = repository.list_channels()

    assert channels == [
        {
            "channel_id": "C001",
            "name": "sales",
            "is_member": True,
            "num_members": 5,
        }
    ]


def test_list_channels_handles_pagination(
    settings: Settings,
    mock_client: MagicMock,
) -> None:
    mock_client.conversations_list.side_effect = [
        {
            "channels": [{"id": "C001", "name": "sales"}],
            "response_metadata": {"next_cursor": "next-page"},
        },
        {
            "channels": [{"id": "C002", "name": "support"}],
            "response_metadata": {"next_cursor": ""},
        },
    ]

    repository = SlackRepository(settings, mock_client)

    result = repository.list_channels()

    assert [channel["channel_id"] for channel in result] == [
        "C001",
        "C002",
    ]
    assert mock_client.conversations_list.call_count == 2


def test_get_channel_history(
    settings: Settings,
    mock_client: MagicMock,
) -> None:
    repository = SlackRepository(settings, mock_client)

    messages = repository.get_channel_history("C001", limit=10)

    assert len(messages) == 2
    assert messages[0]["text"] == "November sales report is ready."
    assert messages[0]["channel_id"] == "C001"

    mock_client.conversations_history.assert_called_once_with(
        channel="C001",
        limit=10,
    )


def test_search_messages(
    settings: Settings,
    mock_client: MagicMock,
) -> None:
    repository = SlackRepository(settings, mock_client)

    results = repository.search_messages(
        query="NOVEMBER SALES",
        channel_id="C001",
        limit=10,
    )

    assert len(results) == 1
    assert results[0]["text"] == "November sales report is ready."


def test_search_rejects_empty_query(
    settings: Settings,
    mock_client: MagicMock,
) -> None:
    repository = SlackRepository(settings, mock_client)

    with pytest.raises(ValueError, match="query"):
        repository.search_messages("", "C001")


def test_invalid_history_limit_is_rejected(
    settings: Settings,
    mock_client: MagicMock,
) -> None:
    repository = SlackRepository(settings, mock_client)

    with pytest.raises(ValueError, match="limit"):
        repository.get_channel_history("C001", limit=0)


def test_slack_server_tool_discovery(
    settings: Settings,
    mock_client: MagicMock,
) -> None:
    async def run() -> None:
        repository = SlackRepository(settings, mock_client)
        server = create_slack_mcp_server(repository)

        async with Client(server) as client:
            result = await client.list_tools()

            assert {tool.name for tool in result.tools} == {
                "list_channels",
                "search_messages",
                "get_channel_history",
            }

            channels = await client.call_tool("list_channels", {})

            assert not channels.is_error

    asyncio.run(run())
