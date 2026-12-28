# Lesson 4.3, long form: Kenji's corpus at the size where position effects are documented.
#
# Anthropic's long-context guidance addresses inputs of 20k+ tokens. The ten findings in
# report_corpus.py make a ~1.5k-token input, too small to test "lost in the middle". This module
# surrounds the same ten findings with 180 low-relevance findings of the kind real search agents
# bring back (other GCC markets, adjacent categories, channels, vendor news), so the BEFORE input
# runs past 20k tokens with the second market size (F2, AED 3.4bn) in the middle of it.
#
# Everything is deterministic (a seeded generator) and FICTIONAL, like the base corpus. No
# generated finding sizes the UAE smart-home device market or uses the figures 2.9 or 3.4, so the
# live check can tell whether F1 and F2 themselves reached the answer.
import random

from report_corpus import FINDINGS, _src

SEED = 4300
N_EXTRA = 180

_COUNTRIES = ["Saudi Arabia", "Qatar", "Kuwait", "Oman", "Bahrain", "Egypt", "Jordan", "Morocco"]
_CATEGORIES = ["smart lighting", "video doorbells", "security cameras", "smart thermostats",
               "robot vacuums", "smart plugs", "voice assistants", "smart locks", "air purifiers",
               "connected kitchen appliances", "smart blinds", "leak sensors"]
_PUBLISHERS = ["Peninsula Market Watch", "Levant Retail Monitor", "North Africa Tech Review",
               "Gulf Channel Partners", "Desert Analytics", "Crescent Consumer Panel",
               "Harbour Street Research", "Oasis Electronics Digest", "Souk Data Labs",
               "Coastline Insights", "Najd Retail Quarterly", "Red Sea Trade Bulletin"]
_VENDOR_NEWS = ["opened a regional warehouse", "cut prices on its entry range",
                "signed a distribution deal with a hypermarket chain", "launched an Arabic voice skill",
                "recalled a batch of chargers", "added instalment payments at checkout",
                "extended its warranty to three years", "started same-day delivery in two cities"]
_FORBIDDEN = ("2.9", "3.4")


def _value(rng, lo, hi, step=0.1):
    while True:
        v = round(rng.uniform(lo, hi) / step) * step
        text = f"{v:.1f}"
        if not any(text.startswith(f) or text.endswith(f) for f in _FORBIDDEN):
            return float(text)


def _extra(rng, i, agent):
    kind = rng.choice(["size", "share", "price", "survey", "news"] if agent != "news" else ["news"])
    pub = rng.choice(_PUBLISHERS)
    date = f"2026-{rng.randint(1, 9):02d}-{rng.randint(1, 28):02d}"
    cat, country = rng.choice(_CATEGORIES), rng.choice(_COUNTRIES)
    fid = f"X{i:03d}"
    base = {"id": fid, "agent": agent, "relevance": round(rng.uniform(0.15, 0.5), 2),
            "source": _src(pub, date, url=f"https://example.test/{pub.lower().replace(' ', '-')}/{fid.lower()}")}
    if kind == "size":
        v = _value(rng, 0.2, 9.5)
        claim = f"{country}'s {cat} market was worth USD {v:.1f}bn in 2025."
        return {**base, "subtopic": "adjacent_markets", "content_type": "financial",
                "metric": f"{country} {cat} revenue", "period": "2025", "value": v, "unit": "USD bn",
                "claim": claim, "methodology": rng.choice(["Retailer survey", "Import-data model", "Desk research"]),
                "evidence": f"We estimate {cat} sales in {country} at USD {v:.1f} billion for 2025."}
    if kind == "share":
        v = _value(rng, 5, 60, 1)
        claim = f"Online channels took {v:.0f}% of {cat} sales in {country} in 2025."
        return {**base, "subtopic": "channels", "content_type": "financial",
                "metric": f"{country} {cat} online share", "period": "2025", "value": v, "unit": "%",
                "claim": claim, "methodology": "Retail audit",
                "evidence": f"E-commerce accounted for {v:.0f} percent of {cat} unit sales."}
    if kind == "price":
        v = _value(rng, 40, 900, 1)
        claim = f"The average selling price of {cat} in {country} was USD {v:.0f} in 2025."
        return {**base, "subtopic": "pricing", "content_type": "financial",
                "metric": f"{country} {cat} average price", "period": "2025", "value": v, "unit": "USD",
                "claim": claim, "methodology": "Shelf-price tracking",
                "evidence": f"Tracked shelf prices averaged USD {v:.0f} across the year."}
    if kind == "survey":
        v = _value(rng, 10, 80, 1)
        claim = f"{v:.0f}% of surveyed {country} households plan to buy {cat} within a year."
        return {**base, "subtopic": "intent", "content_type": "financial",
                "metric": f"{country} {cat} purchase intent", "period": "2026", "value": v, "unit": "%",
                "claim": claim, "methodology": "Online panel",
                "evidence": f"Purchase intent for {cat} reached {v:.0f} percent of respondents."}
    vendor = rng.choice(["Brightnest", "Hublo", "Sakan Home", "Qubit Living", "Noor Devices", "Falaj Tech"])
    news = rng.choice(_VENDOR_NEWS)
    return {**base, "subtopic": "vendor_news", "content_type": "news",
            "claim": f"{vendor} {news} in {country}.", "methodology": "News report",
            "evidence": f"The company said it {news} to serve customers in {country}."}


def long_findings(seed=SEED, n_extra=N_EXTRA):
    """The ten base findings inside 180 generated ones, in the order the BEFORE reports arrive.

    Reports arrive document analysis first (F1, AED 2.9bn, near the start), then web search with
    F2 (AED 3.4bn) placed half way through its report, which is the middle of the whole input,
    then news. Within each agent the base findings keep their relative order.
    """
    rng = random.Random(seed)
    base = {f["id"]: f for f in FINDINGS}
    n_doc, n_web_before, n_web_after = (n_extra * k // 180 for k in (40, 50, 40))   # 40/50/40/50 at 180
    n_news = n_extra - n_doc - n_web_before - n_web_after
    i = iter(range(1, n_extra + 1))
    doc = [base["F1"], base["F3"], base["F5"]] + [_extra(rng, next(i), "document_analysis") for _ in range(n_doc)] \
        + [base["T1"], base["T2"]]
    web = [_extra(rng, next(i), "web_search") for _ in range(n_web_before)] + [base["F2"], base["F4"], base["F6"]] \
        + [_extra(rng, next(i), "web_search") for _ in range(n_web_after)]
    news = [base["N1"], base["N2"]] + [_extra(rng, next(i), "news") for _ in range(n_news)]
    return doc + web + news
