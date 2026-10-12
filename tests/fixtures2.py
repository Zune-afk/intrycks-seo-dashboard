from fixtures import ok

def kwi(k, v, kd, intent, foreign=(), cpc=2.0, comp="MEDIUM", yearly=10, serp=None, rd=20, other=False, serp_loaded=True):
    return {"se_type": "google", "keyword": k,
            "keyword_info": {"search_volume": v, "cpc": cpc, "competition_level": comp,
                             "search_volume_trend": {"yearly": yearly},
                             "monthly_searches": [{"year": 2026, "month": m, "search_volume": v} for m in range(1, 10)]},
            "keyword_properties": {"keyword_difficulty": kd, "words_count": len(k.split()), "is_another_language": other},
            "search_intent_info": {"main_intent": intent, "foreign_intent": list(foreign)},
            "serp_info": ({"serp_item_types": serp or []} if serp_loaded else None),
            "avg_backlinks_info": {"referring_domains": rd}}

ITEMS = [
    kwi("teeth whitening", 40500, 55, "commercial", ["transactional"], cpc=3.5, comp="HIGH", yearly=12, serp=["people_also_ask", "local_pack"], rd=80),
    kwi("teeth whitening near me", 9900, 30, "transactional", [], cpc=4.1, comp="HIGH", yearly=25, serp=["local_pack"], rd=10),
    kwi("how to whiten teeth at home", 2900, 18, "informational", [], cpc=0.4, comp="LOW", yearly=-5, serp=["people_also_ask", "video"], rd=15),
    kwi("does teeth whitening hurt", 1300, 12, "informational", ["commercial"], cpc=0.9, comp="LOW", yearly=3, serp=["featured_snippet"], rd=5),
    kwi("teeth whitening cost", 6600, 22, "commercial", [], cpc=2.8, comp="MEDIUM", yearly=-8, serp=["ai_overview"], rd=12),
    kwi("teeth whitening kit price", 880, 15, "transactional", ["commercial"], cpc=1.9, comp="MEDIUM", yearly=40, serp=[], rd=3),
    kwi("blanqueamiento dental", 500, 20, "commercial", [], cpc=1.0, comp="LOW", yearly=0, serp=[], rd=4, other=True),
    kwi("crest whitening strips", 12100, 40, "navigational", [], cpc=1.2, comp="HIGH", yearly=1, serp=["shopping"], rd=60),
]
SEED = kwi("teeth whitening", 40500, 55, "commercial", ["transactional"], cpc=3.5, comp="HIGH", yearly=12, serp=["people_also_ask"], rd=80)
SUGGEST = ok([{"seed_keyword": "teeth whitening", "seed_keyword_data": SEED, "total_count": 2400, "items_count": len(ITEMS), "items": ITEMS}])
RELATED2 = ok([{"seed_keyword": "teeth whitening", "seed_keyword_data": SEED, "total_count": 300,
                "items": [{"keyword_data": i, "depth": 1} for i in ITEMS]}])
IDEAS2 = ok([{"total_count": 5000, "items": ITEMS}])
