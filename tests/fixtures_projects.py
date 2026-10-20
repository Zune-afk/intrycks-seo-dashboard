"""Simulated bulk replies for the Projects page: domain rank, referring domains and competitors' traffic.

clientdental.com's own traffic and keywords come from the shared domain overview in tests/fixtures.py (etv 1234.5,
189 keywords, traffic value 5678.9). Domains not listed here aren't in the replies, as with a site DataForSEO
doesn't know.
"""
from fixtures import ok

# domain: rank out of 100
RANKS = {"clientdental.com": 31, "brightsmiles.com": 44, "parkdental.com": 27}
# domain: (referring domains, referring main domains)
REFDOMAINS = {"clientdental.com": (150, 132), "brightsmiles.com": (410, 380), "parkdental.com": (95, 90)}
# domain: (organic etv, organic keywords)
TRAFFIC = {"brightsmiles.com": (2310.6, 880), "parkdental.com": (640.2, 210)}


def ranks(targets):
    items = [{"target": t, "rank": RANKS[t]} for t in targets if t in RANKS]
    return ok([{"items_count": len(items), "items": items}], cost=0.024 + 0.000036 * len(items))


def refdomains(targets):
    items = [{"target": t, "referring_domains": REFDOMAINS[t][0], "referring_main_domains": REFDOMAINS[t][1]}
             for t in targets if t in REFDOMAINS]
    return ok([{"items_count": len(items), "items": items}], cost=0.024 + 0.000036 * len(items))


def traffic(targets):
    items = [{"se_type": "google", "target": t, "metrics": {"organic": {"etv": TRAFFIC[t][0], "count": TRAFFIC[t][1]},
                                                            "paid": {"etv": 0, "count": 0}}}
             for t in targets if t in TRAFFIC]
    return ok([{"items_count": len(items), "items": items}], cost=0.012 + 0.00012 * len(items))
