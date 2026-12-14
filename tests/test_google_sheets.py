from unittest.mock import MagicMock

import pytest

from enterprise_mcp_assistant.core.config import Settings
from enterprise_mcp_assistant.integrations.google_sheets.repository import (
    GoogleSheetsRepository,
)
from enterprise_mcp_assistant.integrations.google_sheets.server import (
    create_google_sheets_mcp_server,
)


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        google_sheets_spreadsheet_ids="sheet-123, sheet-456, sheet-123",
    )


@pytest.fixture
def mock_service() -> MagicMock:
    service = MagicMock()

    service.spreadsheets.return_value.get.return_value.execute.return_value = {
        "spreadsheetId": "sheet-123",
        "properties": {
            "title": "Enterprise Test Sales",
            "locale": "en_US",
        },
        "sheets": [
            {
                "properties": {
                    "sheetId": 0,
                    "title": "Sales",
                    "index": 0,
                }
            }
        ],
    }

    service.spreadsheets.return_value.values.return_value.get.return_value.execute.return_value = {
        "range": "Sales!A1:B2",
        "majorDimension": "ROWS",
        "values": [
            ["Customer", "Revenue"],
            ["Aster Retail", "12500.00"],
        ],
    }

    return service


def test_list_spreadsheets_uses_allowlist(
    settings: Settings,
) -> None:
    repository = GoogleSheetsRepository(settings)

    result = repository.list_spreadsheets()

    assert result == [
        {"spreadsheet_id": "sheet-123"},
        {"spreadsheet_id": "sheet-456"},
    ]


def test_metadata_uses_google_api(
    settings: Settings,
    mock_service: MagicMock,
) -> None:
    repository = GoogleSheetsRepository(
        settings,
        service=mock_service,
    )

    result = repository.get_spreadsheet_metadata("sheet-123")

    assert result["properties"]["title"] == "Enterprise Test Sales"
    assert result["sheets"][0]["title"] == "Sales"

    mock_service.spreadsheets.return_value.get.assert_called_once()


def test_metadata_rejects_non_allowlisted_spreadsheet(
    settings: Settings,
    mock_service: MagicMock,
) -> None:
    repository = GoogleSheetsRepository(
        settings,
        service=mock_service,
    )

    with pytest.raises(PermissionError):
        repository.get_spreadsheet_metadata("unauthorized-sheet")

    mock_service.spreadsheets.return_value.get.assert_not_called()


def test_read_sheet_range(
    settings: Settings,
    mock_service: MagicMock,
) -> None:
    repository = GoogleSheetsRepository(
        settings,
        service=mock_service,
    )

    result = repository.read_sheet_range(
        "sheet-123",
        "Sales!A1:B2",
    )

    assert result["values"][1] == ["Aster Retail", "12500.00"]

    mock_service.spreadsheets.return_value.values.return_value.get.assert_called_once()


def test_unbounded_range_is_rejected(
    settings: Settings,
    mock_service: MagicMock,
) -> None:
    repository = GoogleSheetsRepository(
        settings,
        service=mock_service,
    )

    with pytest.raises(ValueError):
        repository.read_sheet_range("sheet-123", "Sales!A:B")

    mock_service.spreadsheets.return_value.values.return_value.get.assert_not_called()


def test_oversized_range_is_rejected(
    settings: Settings,
    mock_service: MagicMock,
) -> None:
    repository = GoogleSheetsRepository(
        settings,
        service=mock_service,
    )

    with pytest.raises(ValueError, match="exceeds"):
        repository.read_sheet_range(
            "sheet-123",
            "Sales!A1:Z1000",
        )


def test_google_sheets_mcp_tool_discovery(
    settings: Settings,
    mock_service: MagicMock,
) -> None:
    import asyncio

    from mcp import Client

    async def run() -> None:
        repository = GoogleSheetsRepository(
            settings,
            service=mock_service,
        )

        server = create_google_sheets_mcp_server(repository)

        async with Client(server) as client:
            result = await client.list_tools()

            assert {tool.name for tool in result.tools} == {
                "list_spreadsheets",
                "get_spreadsheet_metadata",
                "read_sheet_range",
            }

            sheet_result = await client.call_tool(
                "read_sheet_range",
                {
                    "spreadsheet_id": "sheet-123",
                    "range_name": "Sales!A1:B2",
                },
            )

            assert not sheet_result.is_error

    asyncio.run(run())
