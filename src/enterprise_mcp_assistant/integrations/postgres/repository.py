from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from typing import Any

import psycopg
from psycopg.rows import dict_row

from enterprise_mcp_assistant.core.config import Settings, get_settings


class PostgresSalesRepository:
    """Read-only repository for enterprise sales data."""

    MAX_PAGE_SIZE = 500

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    @contextmanager
    def connection(self) -> Iterator[psycopg.Connection]:
        """Open a read-only PostgreSQL connection."""
        password = self.settings.sales_db_password

        if password is None:
            raise RuntimeError("SALES_READER_PASSWORD is not configured.")

        with psycopg.connect(
            host=self.settings.sales_db_host,
            port=self.settings.sales_db_port,
            dbname=self.settings.sales_db_name,
            user=self.settings.sales_db_user,
            password=password.get_secret_value(),
            connect_timeout=5,
            application_name="enterprise-mcp-sales-reader",
            options="-c default_transaction_read_only=on",
            row_factory=dict_row,
        ) as connection:
            yield connection

    @staticmethod
    def _validate_date_range(start_date: date, end_date: date) -> None:
        """Validate an inclusive-start, exclusive-end date range."""
        if start_date >= end_date:
            raise ValueError("start_date must be earlier than end_date.")

    @classmethod
    def _validate_limit(cls, limit: int) -> None:
        if not 1 <= limit <= cls.MAX_PAGE_SIZE:
            raise ValueError(f"limit must be between 1 and {cls.MAX_PAGE_SIZE}.")

    def list_sales_datasets(self) -> list[dict[str, str]]:
        """List the available business datasets."""
        descriptions = {
            "customers": "Customer records, regions and industries.",
            "sales": "Sales transactions, dates, amounts and statuses.",
        }

        with self.connection() as connection:
            rows = connection.execute(
                """
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = 'public'
                  AND table_type = 'BASE TABLE'
                  AND table_name IN ('customers', 'sales')
                ORDER BY table_name
                """
            ).fetchall()

        return [
            {
                "name": row["table_name"],
                "description": descriptions[row["table_name"]],
            }
            for row in rows
        ]

    def get_sales_summary(
        self,
        start_date: date,
        end_date: date,
    ) -> dict[str, Any]:
        """
        Calculate sales metrics.

        start_date is inclusive; end_date is exclusive.
        Revenue includes completed transactions only.
        """
        self._validate_date_range(start_date, end_date)

        with self.connection() as connection:
            row = connection.execute(
                """
                SELECT
                    COUNT(*) AS total_transactions,
                    COUNT(*) FILTER (
                        WHERE status = 'completed'
                    ) AS completed_transactions,
                    COALESCE(
                        SUM(amount) FILTER (
                            WHERE status = 'completed'
                        ), 0
                    ) AS completed_revenue,
                    COUNT(*) FILTER (
                        WHERE status = 'pending'
                    ) AS pending_transactions,
                    COUNT(*) FILTER (
                        WHERE status = 'cancelled'
                    ) AS cancelled_transactions
                FROM sales
                WHERE sale_date >= %s
                  AND sale_date < %s
                """,
                (start_date, end_date),
            ).fetchone()

        assert row is not None

        return {
            "start_date": start_date.isoformat(),
            "end_date_exclusive": end_date.isoformat(),
            "total_transactions": row["total_transactions"],
            "completed_transactions": row["completed_transactions"],
            "completed_revenue": format(row["completed_revenue"], ".2f"),
            "pending_transactions": row["pending_transactions"],
            "cancelled_transactions": row["cancelled_transactions"],
        }

    def get_sales_by_date_range(
        self,
        start_date: date,
        end_date: date,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Retrieve transactions for a date range."""
        self._validate_date_range(start_date, end_date)
        self._validate_limit(limit)

        with self.connection() as connection:
            rows = connection.execute(
                """
                SELECT
                    s.sale_id,
                    c.customer_name,
                    c.region,
                    s.sale_date,
                    s.amount,
                    s.status
                FROM sales AS s
                JOIN customers AS c
                  ON c.customer_id = s.customer_id
                WHERE s.sale_date >= %s
                  AND s.sale_date < %s
                ORDER BY s.sale_date, s.sale_id
                LIMIT %s
                """,
                (start_date, end_date, limit),
            ).fetchall()

        return [
            {
                "sale_id": row["sale_id"],
                "customer_name": row["customer_name"],
                "region": row["region"],
                "sale_date": row["sale_date"].isoformat(),
                "amount": format(row["amount"], ".2f"),
                "status": row["status"],
            }
            for row in rows
        ]

    def get_sales_by_region(
        self,
        start_date: date,
        end_date: date,
    ) -> list[dict[str, Any]]:
        """Aggregate sales metrics by customer region."""
        self._validate_date_range(start_date, end_date)

        with self.connection() as connection:
            rows = connection.execute(
                """
                SELECT
                    c.region,
                    COUNT(*) AS total_transactions,
                    COUNT(*) FILTER (
                        WHERE s.status = 'completed'
                    ) AS completed_transactions,
                    COALESCE(
                        SUM(s.amount) FILTER (
                            WHERE s.status = 'completed'
                        ), 0
                    ) AS completed_revenue,
                    COUNT(*) FILTER (
                        WHERE s.status = 'pending'
                    ) AS pending_transactions
                FROM sales AS s
                JOIN customers AS c
                  ON c.customer_id = s.customer_id
                WHERE s.sale_date >= %s
                  AND s.sale_date < %s
                GROUP BY c.region
                ORDER BY c.region
                """,
                (start_date, end_date),
            ).fetchall()

        return [
            {
                "region": row["region"],
                "total_transactions": row["total_transactions"],
                "completed_transactions": row["completed_transactions"],
                "completed_revenue": format(row["completed_revenue"], ".2f"),
                "pending_transactions": row["pending_transactions"],
            }
            for row in rows
        ]
