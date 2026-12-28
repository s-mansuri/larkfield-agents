"""Shared fixtures. CLAUDE.md lists these so generated tests reuse them instead of inventing new ones."""

from decimal import Decimal

import pytest


@pytest.fixture
def legacy_rows():
    """Three legacy CRM rows: one duplicate email in a different case, one with null phone/date."""
    return [
        {"email": "Mariam.Haddad@example.com", "phone": "050 123 4567", "created_at": "05/03/2026 09:00"},
        {"email": "mariam.haddad@example.com ", "phone": "+971 55 765 4321", "created_at": "15/05/2026 14:30"},
        {"email": "d.okafor@example.com", "phone": None, "created_at": None},
    ]


@pytest.fixture
def subtotal():
    return Decimal("200.00")
