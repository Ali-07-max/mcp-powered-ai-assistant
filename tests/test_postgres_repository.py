import os
from datetime import date

import pytest

from enterprise_mcp_assistant.integrations.postgres.repository import (
    PostgresSalesRepository,
)

RUN_POSTGRES_TESTS = os.getenv("RUN_POSTGRES_INTEGRATION_TESTS") == "1"

NOVEMBER_START = date(2026, 11, 1)
DECEMBER_START = date(2026, 12, 1)


@pytest.fixture
def repository() -> PostgresSalesRepository:
    return PostgresSalesRepository()


@pytest.mark.skipif(
    not RUN_POSTGRES_TESTS,
    reason="PostgreSQL integration tests are not enabled.",
)
def test_postgres_connection_is_read_only(
    repository: PostgresSalesRepository,
) -> None:
    with repository.connection() as connection:
        result = connection.execute("SHOW transaction_read_only").fetchone()

    assert result is not None
    assert result["transaction_read_only"] == "on"


@pytest.mark.skipif(
    not RUN_POSTGRES_TESTS,
    reason="PostgreSQL integration tests are not enabled.",
)
def test_list_sales_datasets(
    repository: PostgresSalesRepository,
) -> None:
    datasets = repository.list_sales_datasets()

    assert {item["name"] for item in datasets} == {
        "customers",
        "sales",
    }


@pytest.mark.skipif(
    not RUN_POSTGRES_TESTS,
    reason="PostgreSQL integration tests are not enabled.",
)
def test_november_sales_summary(
    repository: PostgresSalesRepository,
) -> None:
    summary = repository.get_sales_summary(
        NOVEMBER_START,
        DECEMBER_START,
    )

    assert summary["total_transactions"] == 6
    assert summary["completed_transactions"] == 5
    assert summary["completed_revenue"] == "54550.00"
    assert summary["pending_transactions"] == 1
    assert summary["cancelled_transactions"] == 0


@pytest.mark.skipif(
    not RUN_POSTGRES_TESTS,
    reason="PostgreSQL integration tests are not enabled.",
)
def test_sales_by_date_range(
    repository: PostgresSalesRepository,
) -> None:
    sales = repository.get_sales_by_date_range(
        NOVEMBER_START,
        DECEMBER_START,
    )

    assert len(sales) == 6
    assert sales[0]["sale_id"] == 1
    assert sales[-1]["sale_id"] == 6


@pytest.mark.skipif(
    not RUN_POSTGRES_TESTS,
    reason="PostgreSQL integration tests are not enabled.",
)
def test_sales_by_region(
    repository: PostgresSalesRepository,
) -> None:
    regions = repository.get_sales_by_region(
        NOVEMBER_START,
        DECEMBER_START,
    )

    revenue_by_region = {item["region"]: item["completed_revenue"] for item in regions}

    assert revenue_by_region == {
        "East": "15750.00",
        "North": "18700.00",
        "South": "8900.00",
        "West": "11200.00",
    }


def test_invalid_date_range_is_rejected(
    repository: PostgresSalesRepository,
) -> None:
    with pytest.raises(ValueError, match="start_date"):
        repository.get_sales_summary(
            DECEMBER_START,
            NOVEMBER_START,
        )


def test_invalid_page_size_is_rejected(
    repository: PostgresSalesRepository,
) -> None:
    with pytest.raises(ValueError, match="limit"):
        repository.get_sales_by_date_range(
            NOVEMBER_START,
            DECEMBER_START,
            limit=0,
        )
