import re
from pathlib import Path
from typing import Any, ClassVar

from google.oauth2 import service_account
from googleapiclient.discovery import build

from enterprise_mcp_assistant.core.config import Settings, get_settings


class GoogleSheetsRepository:
    """Read-only access to explicitly configured Google spreadsheets."""

    SCOPES: ClassVar[list[str]] = [
        "https://www.googleapis.com/auth/spreadsheets.readonly"
    ]

    MAX_ROWS = 500
    MAX_COLUMNS = 50
    MAX_CELLS = 10_000

    CELL_RANGE_PATTERN = re.compile(
        r"^\$?([A-Za-z]{1,3})\$?([1-9]\d*):"
        r"\$?([A-Za-z]{1,3})\$?([1-9]\d*)$"
    )

    def __init__(
        self,
        settings: Settings | None = None,
        service: Any | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._service = service

    @property
    def spreadsheet_ids(self) -> list[str]:
        """Return configured spreadsheet IDs without duplicates."""
        configured = self.settings.google_sheets_spreadsheet_ids

        return list(
            dict.fromkeys(
                item.strip() for item in configured.split(",") if item.strip()
            )
        )

    def _get_service(self) -> Any:
        """Create the authenticated Google Sheets API client lazily."""
        if self._service is not None:
            return self._service

        credential_path: Path | None = self.settings.google_service_account_file

        if credential_path is None:
            raise RuntimeError("GOOGLE_SERVICE_ACCOUNT_FILE is not configured.")

        if not credential_path.is_file():
            raise FileNotFoundError(
                f"Google service account file not found: {credential_path}"
            )

        credentials = service_account.Credentials.from_service_account_file(
            str(credential_path),
            scopes=self.SCOPES,
        )

        self._service = build(
            "sheets",
            "v4",
            credentials=credentials,
            cache_discovery=False,
        )

        return self._service

    def _validate_spreadsheet(self, spreadsheet_id: str) -> None:
        if spreadsheet_id not in self.spreadsheet_ids:
            raise PermissionError("Spreadsheet is not in the configured allowlist.")

    @staticmethod
    def _column_number(column: str) -> int:
        result = 0

        for character in column.upper():
            result = result * 26 + ord(character) - ord("A") + 1

        return result

    def _validate_range(self, range_name: str) -> None:
        """Require an explicit, bounded A1 cell range."""
        if not range_name or len(range_name) > 200:
            raise ValueError("Invalid spreadsheet range.")

        cell_range = range_name.rsplit("!", maxsplit=1)[-1]
        match = self.CELL_RANGE_PATTERN.fullmatch(cell_range)

        if match is None:
            raise ValueError(
                "Range must use bounded A1 notation, such as 'Sheet1!A1:D20'."
            )

        start_column, start_row, end_column, end_row = match.groups()

        start_col = self._column_number(start_column)
        end_col = self._column_number(end_column)

        rows = int(end_row) - int(start_row) + 1
        columns = end_col - start_col + 1

        if rows <= 0 or columns <= 0:
            raise ValueError("Range end must follow its start.")

        if (
            rows > self.MAX_ROWS
            or columns > self.MAX_COLUMNS
            or rows * columns > self.MAX_CELLS
        ):
            raise ValueError(
                f"Requested range exceeds the limit of {self.MAX_CELLS} cells."
            )

    def list_spreadsheets(self) -> list[dict[str, str]]:
        """List spreadsheet IDs explicitly configured by the application."""
        return [
            {"spreadsheet_id": spreadsheet_id}
            for spreadsheet_id in self.spreadsheet_ids
        ]

    def get_spreadsheet_metadata(
        self,
        spreadsheet_id: str,
    ) -> dict[str, Any]:
        """Retrieve spreadsheet title and worksheet metadata."""
        self._validate_spreadsheet(spreadsheet_id)

        response = (
            self._get_service()
            .spreadsheets()
            .get(
                spreadsheetId=spreadsheet_id,
                fields=(
                    "spreadsheetId,"
                    "properties(title,locale,timeZone),"
                    "sheets(properties(sheetId,title,index,"
                    "gridProperties(rowCount,columnCount)))"
                ),
            )
            .execute()
        )

        return {
            "spreadsheet_id": response["spreadsheetId"],
            "properties": response.get("properties", {}),
            "sheets": [
                sheet.get("properties", {}) for sheet in response.get("sheets", [])
            ],
        }

    def read_sheet_range(
        self,
        spreadsheet_id: str,
        range_name: str,
    ) -> dict[str, Any]:
        """Read a bounded cell range from an allowlisted spreadsheet."""
        self._validate_spreadsheet(spreadsheet_id)
        self._validate_range(range_name)

        response = (
            self._get_service()
            .spreadsheets()
            .values()
            .get(
                spreadsheetId=spreadsheet_id,
                range=range_name,
                majorDimension="ROWS",
                valueRenderOption="FORMATTED_VALUE",
            )
            .execute()
        )

        values = response.get("values", [])
        cell_count = sum(len(row) for row in values)

        if cell_count > self.MAX_CELLS:
            raise ValueError("Google Sheets response exceeds the cell limit.")

        return {
            "spreadsheet_id": spreadsheet_id,
            "range": response.get("range", range_name),
            "major_dimension": response.get("majorDimension", "ROWS"),
            "values": values,
        }
