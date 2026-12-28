"""Legacy CRM -> new customer store.

One-off import of the legacy CRM customer export into the new customer store. Each legacy row is
{"email": str, "phone": str | None, "created_at": str | None}, for example
{"email": "a@example.com", "phone": "050 123 4567", "created_at": "05/03/2026 09:00"}.

Output rows have the same three keys:
  phone       normalised to international format
  created_at  converted to ISO 8601
  email       one output row per customer email

Run once per export; the output is handed to the customer store's bulk loader as a list
of dicts.
tests/test_migrate_customers.py holds the expected behaviour.
"""

from datetime import datetime


def normalise_phone(raw):
    digits = raw.replace(" ", "").replace("-", "")
    if digits.startswith("+"):
        return digits
    return "+971" + digits


def to_iso(raw):
    return datetime.strptime(raw, "%m/%d/%Y %H:%M").isoformat()


def migrate(rows):
    seen = {}
    for row in rows:
        email = row["email"].strip()
        if email in seen:
            continue
        seen[email] = {
            "email": email,
            "phone": normalise_phone(row["phone"]),
            "created_at": to_iso(row["created_at"]),
        }
    return list(seen.values())
