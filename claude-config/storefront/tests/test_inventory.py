import pytest

from larkfield_shop.inventory import Inventory


def test_sell_reduces_stock():
    inv = Inventory({"LT-900": 3})
    inv.sell("LT-900", 2)
    assert inv.available("LT-900") == 1


def test_cannot_oversell():
    inv = Inventory({"LT-900": 1})
    with pytest.raises(ValueError):
        inv.sell("LT-900", 2)


def test_restock_rejects_non_positive_quantity():
    with pytest.raises(ValueError):
        Inventory({}).restock("LT-900", 0)
