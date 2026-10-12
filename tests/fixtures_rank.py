"""Simulated Google results for the rank tracker: where clientdental.com ranks for 5 keywords, in two checks.

Every other result at position N is rivalN.com, so competing domains can be counted by hand.
"""
from fixtures import ok

HTTPS = "https:" + "/" * 2
DOMAIN = "clientdental.com"
# keyword: (position in check 1, position in check 2). None: not in the top 20.
PLAN = {"dentist st louis park": (5, 3), "emergency dentist": (12, 9), "teeth whitening": (None, 18),
        "dental implants": (7, None), "invisalign": (2, 2)}
FEATURES = {"dentist st louis park": ["local_pack"], "emergency dentist": ["local_pack", "people_also_ask"],
            "teeth whitening": ["ai_overview"]}
IN_LOCAL_PACK = {"dentist st louis park"}


def slug(text):
    return text.replace(" ", "-")


def serp(keyword, check):
    pos = PLAN[keyword][min(check, 2) - 1]
    items = []
    if "local_pack" in FEATURES.get(keyword, []):
        mine = keyword in IN_LOCAL_PACK
        items.append({"type": "local_pack", "rank_group": 1, "title": "Client Dental" if mine else "Smile Co",
                      "domain": ("www." + DOMAIN) if mine else "smileco.com"})
    for rank in range(1, 21):
        site = ("www." + DOMAIN) if rank == pos else f"rival{rank}.com"
        items.append({"type": "organic", "rank_group": rank, "rank_absolute": rank + len(items), "domain": site,
                      "url": HTTPS + f"{site}/{slug(keyword)}/", "title": f"{keyword.title()} | {site}"})
    return ok([{"keyword": keyword, "item_types": ["organic"] + FEATURES.get(keyword, []), "items_count": len(items),
                "items": items}], cost=0)
