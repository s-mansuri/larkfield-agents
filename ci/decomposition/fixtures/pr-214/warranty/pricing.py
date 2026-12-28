"""Repair quotes. Returns the quote in AED."""

BASE_LABOUR_AED = {"laptop": 180.0, "phone": 120.0, "tv": 250.0, "appliance": 200.0}
PART_COST_AED = {"screen": 420.0, "battery": 160.0, "board": 690.0}


def repair_quote(category: str, part: str) -> float:
    labour = BASE_LABOUR_AED.get(category, 200.0)
    return labour + PART_COST_AED.get(part, 0.0)
