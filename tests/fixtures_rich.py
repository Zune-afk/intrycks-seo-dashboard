"""Realistic-looking sample keywords for screenshot reviews."""
import random
from fixtures import ok
from fixtures2 import kwi

random.seed(7)
ROWS = [
    ("teeth whitening", 40500, 55, "commercial", ["transactional"]),
    ("teeth whitening near me", 9900, 30, "transactional", []),
    ("teeth whitening kit", 14800, 41, "transactional", ["commercial"]),
    ("teeth whitening strips", 12100, 38, "commercial", ["transactional"]),
    ("best teeth whitening kit", 6600, 47, "commercial", []),
    ("teeth whitening cost", 6600, 22, "commercial", ["informational"]),
    ("professional teeth whitening", 5400, 35, "commercial", []),
    ("how to whiten teeth at home", 4400, 18, "informational", []),
    ("teeth whitening pen", 3600, 26, "transactional", []),
    ("teeth whitening gel", 2900, 24, "transactional", []),
    ("does teeth whitening hurt", 1300, 12, "informational", []),
    ("teeth whitening for sensitive teeth", 2400, 21, "commercial", ["informational"]),
    ("laser teeth whitening", 2900, 33, "commercial", []),
    ("teeth whitening dentist", 1900, 29, "commercial", ["transactional"]),
    ("how long does teeth whitening last", 2400, 15, "informational", []),
    ("is teeth whitening safe", 1600, 19, "informational", []),
    ("teeth whitening before and after", 1900, 14, "informational", []),
    ("teeth whitening kit price", 880, 15, "transactional", ["commercial"]),
    ("zoom teeth whitening", 2400, 31, "navigational", ["commercial"]),
    ("crest teeth whitening strips", 8100, 40, "navigational", []),
    ("teeth whitening toothpaste", 4400, 44, "commercial", []),
    ("best teeth whitening strips", 3600, 46, "commercial", []),
    ("teeth whitening led light", 1300, 23, "transactional", []),
    ("cheap teeth whitening near me", 720, 17, "transactional", []),
    ("teeth whitening cost near me", 1000, 16, "commercial", ["transactional"]),
    ("what is the best teeth whitening", 1600, 39, "commercial", ["informational"]),
    ("can you whiten teeth with braces", 590, 9, "informational", []),
    ("teeth whitening trays", 1300, 27, "transactional", []),
    ("teeth whitening at dentist cost", 880, 13, "commercial", []),
    ("natural teeth whitening", 1900, 28, "informational", []),
    ("teeth whitening powder", 1000, 20, "transactional", []),
    ("teeth whitening strips sensitive", 590, 18, "commercial", []),
    ("in office teeth whitening", 720, 25, "commercial", []),
    ("teeth whitening kit with led light", 480, 22, "transactional", []),
    ("teeth whitening gel pen", 390, 11, "transactional", []),
    ("why are my teeth not white after whitening", 320, 8, "informational", []),
    ("teeth whitening for crowns", 260, 10, "informational", []),
    ("teeth whitening for veneers", 210, 7, "informational", []),
    ("blanqueamiento dental", 500, 20, "commercial", []),
    ("teeth whitening dentist near me", 1600, 24, "transactional", ["commercial"]),
]
FEATS = [["people_also_ask", "local_pack"], ["ai_overview", "people_also_ask"], ["shopping", "images"],
         ["featured_snippet", "people_also_ask"], ["video", "people_also_ask"], ["local_pack"], ["shopping"], []]
ITEMS = []
for k, v, kd, intent, foreign in ROWS:
    trend = [int(v * (0.75 + 0.5 * random.random())) for _ in range(12)]
    item = kwi(k, v, kd, intent, foreign, cpc=round(0.4 + 4 * random.random(), 2),
               comp=random.choice(["LOW", "MEDIUM", "HIGH"]), yearly=random.randint(-30, 45),
               serp=random.choice(FEATS), rd=random.randint(2, 90), other=(k == "blanqueamiento dental"))
    item["keyword_info"]["monthly_searches"] = [{"year": 2025 + (m > 3), "month": ((m + 8) % 12) + 1,
                                                 "search_volume": t} for m, t in enumerate(trend)]
    ITEMS.append(item)
SEED = ITEMS[0]
SUGGEST = ok([{"seed_keyword": "teeth whitening", "seed_keyword_data": SEED, "total_count": 2400,
               "items_count": len(ITEMS), "items": ITEMS}])
