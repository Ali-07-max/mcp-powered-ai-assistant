from typing import Any

CUSTOMERS: list[dict[str, Any]] = [
    {
        "customer_id": 1,
        "customer_name": "Aster Retail",
        "region": "North",
        "industry": "Retail",
        "account_owner": "Maya Chen",
        "primary_contact": "Jordan Lee",
        "contact_email": "jordan.lee@example.com",
        "status": "active",
    },
    {
        "customer_id": 2,
        "customer_name": "BluePeak Logistics",
        "region": "South",
        "industry": "Logistics",
        "account_owner": "David Kim",
        "primary_contact": "Taylor Morgan",
        "contact_email": "taylor.morgan@example.com",
        "status": "active",
    },
    {
        "customer_id": 3,
        "customer_name": "Cedar Health",
        "region": "East",
        "industry": "Healthcare",
        "account_owner": "Sarah Ahmed",
        "primary_contact": "Alex Carter",
        "contact_email": "alex.carter@example.com",
        "status": "active",
    },
    {
        "customer_id": 4,
        "customer_name": "Delta Manufacturing",
        "region": "West",
        "industry": "Manufacturing",
        "account_owner": "James Wilson",
        "primary_contact": "Morgan Reed",
        "contact_email": "morgan.reed@example.com",
        "status": "active",
    },
    {
        "customer_id": 5,
        "customer_name": "Ember Foods",
        "region": "North",
        "industry": "Food",
        "account_owner": "Maya Chen",
        "primary_contact": "Riley Brooks",
        "contact_email": "riley.brooks@example.com",
        "status": "active",
    },
]

OPPORTUNITIES: list[dict[str, Any]] = [
    {
        "opportunity_id": "OPP-1001",
        "customer_id": 1,
        "customer_name": "Aster Retail",
        "title": "Retail Analytics Expansion",
        "amount": "42000.00",
        "stage": "proposal",
        "owner": "Maya Chen",
        "expected_close_date": "2027-01-15",
    },
    {
        "opportunity_id": "OPP-1002",
        "customer_id": 2,
        "customer_name": "BluePeak Logistics",
        "title": "Supply Chain Platform",
        "amount": "28000.00",
        "stage": "negotiation",
        "owner": "David Kim",
        "expected_close_date": "2027-02-10",
    },
    {
        "opportunity_id": "OPP-1003",
        "customer_id": 3,
        "customer_name": "Cedar Health",
        "title": "Healthcare Data Integration",
        "amount": "35000.00",
        "stage": "qualification",
        "owner": "Sarah Ahmed",
        "expected_close_date": "2027-03-20",
    },
    {
        "opportunity_id": "OPP-1004",
        "customer_id": 5,
        "customer_name": "Ember Foods",
        "title": "Enterprise Food Distribution",
        "amount": "19000.00",
        "stage": "closed_won",
        "owner": "Maya Chen",
        "expected_close_date": "2026-11-20",
    },
]

INTERACTIONS: list[dict[str, Any]] = [
    {
        "interaction_id": "INT-001",
        "customer_id": 1,
        "date": "2026-11-05",
        "channel": "email",
        "summary": "Customer requested an analytics expansion proposal.",
        "owner": "Maya Chen",
    },
    {
        "interaction_id": "INT-002",
        "customer_id": 1,
        "date": "2026-11-18",
        "channel": "meeting",
        "summary": "Reviewed analytics requirements and project scope.",
        "owner": "Maya Chen",
    },
    {
        "interaction_id": "INT-003",
        "customer_id": 2,
        "date": "2026-11-12",
        "channel": "call",
        "summary": "Discussed supply chain integration requirements.",
        "owner": "David Kim",
    },
    {
        "interaction_id": "INT-004",
        "customer_id": 3,
        "date": "2026-11-21",
        "channel": "email",
        "summary": "Sent technical integration documentation.",
        "owner": "Sarah Ahmed",
    },
]


class CRMRepository:
    """Vendor-neutral repository backed by local demonstration records."""

    MAX_PAGE_SIZE = 50

    @classmethod
    def _validate_limit(cls, limit: int) -> None:
        if not 1 <= limit <= cls.MAX_PAGE_SIZE:
            raise ValueError(f"limit must be between 1 and {cls.MAX_PAGE_SIZE}.")

    def search_customers(
        self,
        query: str,
        region: str | None = None,
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        """Search customers by name, industry, contact or account owner."""
        self._validate_limit(limit)

        normalized_query = query.strip().casefold()

        if not normalized_query:
            raise ValueError("Search query cannot be empty.")

        normalized_region = region.strip().casefold() if region else None

        results = []

        for customer in CUSTOMERS:
            searchable_text = " ".join(
                str(customer[field])
                for field in (
                    "customer_name",
                    "industry",
                    "primary_contact",
                    "account_owner",
                )
            ).casefold()

            if normalized_query not in searchable_text:
                continue

            if normalized_region and customer["region"].casefold() != normalized_region:
                continue

            results.append(dict(customer))

        return results[:limit]

    def get_customer_details(
        self,
        customer_id: int,
    ) -> dict[str, Any]:
        """Retrieve a customer's complete CRM profile."""
        for customer in CUSTOMERS:
            if customer["customer_id"] == customer_id:
                return dict(customer)

        raise ValueError(f"Customer not found: {customer_id}")

    def list_open_opportunities(
        self,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        """List opportunities that are not closed."""
        self._validate_limit(limit)

        closed_stages = {"closed_won", "closed_lost"}

        results = [
            dict(opportunity)
            for opportunity in OPPORTUNITIES
            if opportunity["stage"] not in closed_stages
        ]

        return results[:limit]

    def get_customer_interactions(
        self,
        customer_id: int,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        """Retrieve a customer's interaction history."""
        self._validate_limit(limit)

        self.get_customer_details(customer_id)

        results = [
            dict(interaction)
            for interaction in INTERACTIONS
            if interaction["customer_id"] == customer_id
        ]

        return sorted(
            results,
            key=lambda item: item["date"],
            reverse=True,
        )[:limit]
