from datetime import date
from unittest import mock

from warranty import api


def test_create_claim_rejects_missing_fields():
    out = api.create_claim({"customer_id": "C-9912"}, date(2026, 1, 1), date(2026, 3, 1))
    assert out["status"] == 400


def test_get_claim_status_404_for_unknown_claim():
    with mock.patch.object(api, "get_claim", return_value=None):
        assert api.get_claim_status("C-9912", "nope")["status"] == 404
