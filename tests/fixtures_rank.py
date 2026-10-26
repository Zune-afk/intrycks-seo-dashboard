"""Simulated Google results for the rank tracker: where clientdental.com ranks for 5 keywords, in two checks.

Every other result at position N is rivalN.com, so competing domains can be counted by hand.
"""
from fixtures import ok

HTTPS = "https:" + "/" * 2
DOMAIN = "clientdental.com"
# keyword: (position in check 1, position in check 2). None: not in the top 20.
PLAN = {"dentist st louis park": (5, 3), "emergency dentist": (12, 9), "teeth whitening": (None, 18),
        "dental implants": (7, None), "invisalign": (2, 1)}
# (keyword, check) where the client holds the featured snippet. As on Google, its page then isn't repeated in the
# organic results below, which are rival1 to rival20; the snippet counts as position 1 and they become 2 to 21.
SNIPPET = {("invisalign", 2)}
FEATURES = {"dentist st louis park": ["local_pack"], "emergency dentist": ["local_pack", "people_also_ask"],
            "teeth whitening": ["ai_overview"]}
IN_LOCAL_PACK = {"dentist st louis park"}


def slug(text):
    return text.replace(" ", "-")


def serp(keyword, check):
    check = min(check, 2)
    snippet = (keyword, check) in SNIPPET
    pos = None if snippet else PLAN.get(keyword, (None, None))[check - 1]  # a keyword not in PLAN isn't in the top 20
    items = []
    if "local_pack" in FEATURES.get(keyword, []):
        mine = keyword in IN_LOCAL_PACK
        items.append({"type": "local_pack", "rank_group": 1, "title": "Client Dental" if mine else "Smile Co",
                      "domain": ("www." + DOMAIN) if mine else "smileco.com"})
    if snippet:
        items.append({"type": "featured_snippet", "rank_group": 1, "rank_absolute": len(items) + 1,
                      "domain": "www." + DOMAIN, "url": HTTPS + f"www.{DOMAIN}/{slug(keyword)}/",
                      "title": f"{keyword.title()} | {DOMAIN}", "description": "The answer, from the client's page."})
    for rank in range(1, 21):
        site = ("www." + DOMAIN) if rank == pos else f"rival{rank}.com"
        items.append({"type": "organic", "rank_group": rank, "rank_absolute": len(items) + 1, "domain": site,
                      "url": HTTPS + f"{site}/{slug(keyword)}/", "title": f"{keyword.title()} | {site}"})
    types = ["organic"] + FEATURES.get(keyword, []) + (["featured_snippet"] if snippet else [])
    return ok([{"keyword": keyword, "item_types": types, "items_count": len(items), "items": items}], cost=0)
