"""Legacy CRM -> new customer store (reference AFTER for lessons 5.10 and 5.11).

Behaviour is pinned by storefront/tests/test_migrate_customers.py:
  phone       -> E.164; UAE numbers lose the trunk 0; 00 and bare 971 are international prefixes;
                 foreign numbers keep their own code; None / blank -> None
  created_at  -> legacy is DD/MM/YYYY HH:MM in Dubai local time (UTC+4, no DST) -> UTC 'Z' string;
                 None -> None
  dedupe      -> by lower-cased, stripped email, keeping the MOST RECENT created_at.
                 This depends on created_at being parsed correctly first, which is why the date
                 fix and the dedupe fix are one message in lesson 5.11 (interacting problems).
"""

from datetime import datetime, timedelta, timezone

DUBAI = timezone(timedelta(hours=4))  # Asia/Dubai has no daylight saving
_EPOCH = datetime.min.replace(tzinfo=timezone.utc)


def normalise_phone(raw: str | None) -> str | None:
    if raw is None:
        return None
    digits = "".join(ch for ch in raw if ch.isdigit() or ch == "+")
    if not digits:
        return None
    if digits.startswith("+"):
        return digits
    if digits.startswith("00"):
        return "+" + digits[2:]
    if digits.startswith("971"):
        return "+" + digits
    if digits.startswith("0"):
        return "+971" + digits[1:]
    return "+971" + digits


def _parse_legacy(raw: str | None) -> datetime | None:
    if raw is None or not raw.strip():
        return None
    local = datetime.strptime(raw.strip(), "%d/%m/%Y %H:%M").replace(tzinfo=DUBAI)
    return local.astimezone(timezone.utc)


def to_iso(raw: str | None) -> str | None:
    parsed = _parse_legacy(raw)
    return parsed.strftime("%Y-%m-%dT%H:%M:%SZ") if parsed else None


def migrate(rows: list[dict]) -> list[dict]:
    latest: dict[str, tuple[datetime, dict]] = {}
    for row in rows:
        email = row["email"].strip().lower()
        created = _parse_legacy(row.get("created_at"))
        record = {
            "email": email,
            "phone": normalise_phone(row.get("phone")),
            "created_at": created.strftime("%Y-%m-%dT%H:%M:%SZ") if created else None,
        }
        rank = created or _EPOCH
        if email not in latest or rank >= latest[email][0]:
            latest[email] = (rank, record)
    return [record for _, record in latest.values()]
