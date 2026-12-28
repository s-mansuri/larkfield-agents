"""Legacy CRM -> new customer store.

One-off import of the legacy CRM customer export into the new customer store.
Not implemented yet.
Each legacy row: {"email": str, "phone": str | None, "created_at": str | None}, e.g. "05/03/2026 09:00".
"""


def normalise_phone(raw):
    raise NotImplementedError


def to_iso(raw):
    raise NotImplementedError


def migrate(rows):
    raise NotImplementedError
