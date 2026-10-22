"""Simulated competitor searches for farm.com, a small farm shop, modelled on a real one (kcfarmstand.com).

The client's keywords (Labs competitors_domain), United States: farm.com ranks for 90 keywords.
  site            shared   their keywords   their top 20 on shared   expected
  cairnfarm.com       26            4,000                       12   kept: match 26 / sqrt(90 x 4,000) = 4.333%
  meatfarm.com        27            4,800                       16   kept: 27 / sqrt(90 x 4,800) = 4.108%
  grassbeef.com       23           40,000                        1   kept: 23 / sqrt(90 x 40,000) = 1.212%
  bigrecipes.com      30        2,000,000                       16   giant: 30 is under 1 in 10,000 of 2,000,000 (200)
  beefclub.com        25            4,500                        0   never in the top 20 for a shared keyword
  mapquest.com        23       24,000,000                       13   directory (listed in PLATFORMS)
  city.gov             5            3,000                        2   government site
  tinyblog.com         2               50                        2   too few: under 3 shared (2% of 90 is 1.8)
Australia: farm.com ranks for 10; meatfarm.com shares 5 of its 200 (top 20: 3), newfarm.com.au 4 of 100 (top 20: 2).
Worldwide (the five markets added up; the other three have no data): the client 100 keywords,
  meatfarm.com 32 / sqrt(100 x 5,000) = 4.525%, cairnfarm.com 26 / sqrt(100 x 4,000) = 4.111%,
  newfarm.com.au 4 / sqrt(100 x 100) = 4.000% (3 needed: 2% of 100 is 2), grassbeef.com 23 / sqrt(100 x 40,000) = 1.150%.

Keywords you choose (Labs serp_competitors), 4 keywords. Visibility per position: 1 for first down to 0.1 for tenth,
0.05 for 11 to 20, nothing lower; averaged over the 4.
  client.com      dentist near me 3, emergency dentist 12      (0.8 + 0.05) / 4 = 21.25%, top 10: 1, top 20: 2
  rivaldental.com 1, 2 and teeth whitening 5                   (1 + 0.9 + 0.6) / 4 = 62.5%, average 2.7, best 1
  smiles.com      teeth whitening 1, dental implants 15 and 30 (1 + 0.05) / 4 = 26.25%
  yelp.com        2, 1 and dental implants 4                   directory
  oneoff.com      dental implants 9                            in the top 20 for 1 of 4 (2 needed)
"""
from fixtures import ok

CLIENT = "farm.com"
TARGETS = (CLIENT, "clientdental.com")  # sites these replies are given for; the client's own row takes its name
TOPICS = ["dentist near me", "emergency dentist", "teeth whitening", "dental implants"]


def counts(count, top20, etv=100.0):
    """Position counts with `top20` keywords in the top 20 (as 11 to 20) and the rest at 31 to 40."""
    return {"organic": {"pos_1": 0, "pos_2_3": 0, "pos_4_10": 0, "pos_11_20": top20, "pos_21_30": 0,
                        "pos_31_40": count - top20, "etv": etv, "count": count}}


def item(domain, shared, theirs, top20, etv=100.0):
    return {"se_type": "google", "domain": domain, "avg_position": 20.0, "sum_position": 20 * shared,
            "intersections": shared, "full_domain_metrics": counts(theirs, 0, etv), "metrics": counts(shared, 0),
            "competitor_metrics": counts(shared, top20)}


US = [item(CLIENT, 90, 90, 5, 18.0), item("bigrecipes.com", 30, 2_000_000, 16, 3_000_000.0),
      item("meatfarm.com", 27, 4_800, 16, 5_000.0), item("cairnfarm.com", 26, 4_000, 12, 10_000.0),
      item("beefclub.com", 25, 4_500, 0, 6_600.0), item("mapquest.com", 23, 24_000_000, 13, 80_000_000.0),
      item("www.grassbeef.com", 23, 40_000, 1, 49_000.0), item("city.gov", 5, 3_000, 2),
      item("tinyblog.com", 2, 50, 2)]
AU = [item(CLIENT, 10, 10, 2), item("meatfarm.com", 5, 200, 3), item("newfarm.com.au", 4, 100, 2)]


def overlap(task):
    items = {2840: US, 2036: AU}.get(task["location_code"], [])
    items = [{**i, "domain": task["target"]} if i["domain"] == CLIENT else i for i in items]
    return ok([{"se_type": "google", "target": task["target"], "location_code": task["location_code"],
                "language_code": "en", "total_count": len(items), "items_count": len(items), "items": items}],
              cost=0.012 + 0.00012 * len(items))


def topics(task):
    positions = {"www.client.com": {"dentist near me": [3], "emergency dentist": [12]},
                 "rivaldental.com": {"dentist near me": [1], "emergency dentist": [2], "teeth whitening": [5]},
                 "smiles.com": {"teeth whitening": [1], "dental implants": [15, 30]},
                 "yelp.com": {"dentist near me": [2], "emergency dentist": [1], "dental implants": [4]},
                 "oneoff.com": {"dental implants": [9]}}
    items = [{"se_type": "google", "domain": d, "keywords_count": len(p), "keywords_positions": p, "etv": 50.0}
             for d, p in positions.items()]
    return ok([{"se_type": "google", "seed_keywords": TOPICS, "location_code": task["location_code"],
                "language_code": "en", "total_count": len(items), "items_count": len(items), "items": items}],
              cost=0.012 + 0.00012 * len(items))
