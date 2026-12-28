"""Expected behaviour of the legacy CRM import: phone and date formats, edge cases and a performance
budget. These define the contract; change the migration, not these tests, when they disagree."""

import time

import pytest

from larkfield_shop.migrate_customers import migrate, normalise_phone, to_iso


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("050 123 4567", "+971501234567"),      # local mobile: drop the trunk 0
        ("0501234567", "+971501234567"),
        ("+971 50 123 4567", "+971501234567"),  # already international: strip spaces only
        ("00971501234567", "+971501234567"),    # 00 is the international prefix
        ("971501234567", "+971501234567"),      # country code without +
        ("04-123 4567", "+97141234567"),        # Dubai landline
        ("+44 20 7946 0958", "+442079460958"),  # foreign number: keep its own country code
    ],
)
def test_phone_to_e164(raw, expected):
    assert normalise_phone(raw) == expected


@pytest.mark.parametrize("raw", [None, "", "   "])
def test_missing_phone_becomes_none(raw):
    assert normalise_phone(raw) is None


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("05/03/2026 09:00", "2026-03-05T05:00:00Z"),  # DD/MM, Dubai local (UTC+4) -> UTC
        ("15/05/2026 14:30", "2026-05-15T10:30:00Z"),
        ("01/01/2026 02:00", "2025-12-31T22:00:00Z"),  # crosses the year boundary in UTC
    ],
)
def test_created_at_to_utc_iso(raw, expected):
    assert to_iso(raw) == expected


def test_missing_created_at_becomes_none():
    assert to_iso(None) is None


def test_dedupe_keeps_most_recent_row_and_folds_email_case(legacy_rows):
    out = {c["email"]: c for c in migrate(legacy_rows)}
    assert set(out) == {"mariam.haddad@example.com", "d.okafor@example.com"}
    assert out["mariam.haddad@example.com"]["phone"] == "+971557654321"
    assert out["mariam.haddad@example.com"]["created_at"] == "2026-05-15T10:30:00Z"


def test_row_with_null_phone_and_date_is_kept(legacy_rows):
    out = {c["email"]: c for c in migrate(legacy_rows)}
    assert out["d.okafor@example.com"] == {
        "email": "d.okafor@example.com", "phone": None, "created_at": None,
    }


def test_ten_thousand_rows_under_one_second():
    rows = [
        {"email": f"user{i % 7000}@example.com", "phone": "050 123 4567",
         "created_at": f"{(i % 28) + 1:02d}/05/2026 10:00"}
        for i in range(10_000)
    ]
    start = time.perf_counter()
    out = migrate(rows)
    assert time.perf_counter() - start < 1.0
    assert len(out) == 7000
