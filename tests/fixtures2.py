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


def split(item, volume, monthly):
    """A keyword as DataForSEO sends it with include_clickstream_data: its own share of Google's grouped volume,
    with 12 months of it."""
    return {**item, "keyword_info_normalized_with_clickstream": {
        "search_volume": volume, "is_normalized": True,
        "monthly_searches": [{"year": 2025 + int((m + 8) / 12), "month": (m + 8) % 12 + 1, "search_volume": v}
                             for m, v in enumerate(monthly)]}}


# Split volumes, from a real Live search for "interior painting" in the United States (20 Oct 2026): Google Ads gave
# "interior painting", "painting interior" and their other variants the group's 90,500 each; split, the main
# keyword keeps 39,950 and "painting interior" has 49. Months run September 2025 to August 2026.
SPLIT_ITEMS = [
    split(kwi("interior painting near me", 110000, 30, "transactional", serp=["local_pack"]), 6384,
          [4555, 5114, 2716, 4022, 6344, 5639, 6269, 5254, 4778, 4779, 5104, 5253]),
    split(kwi("interior painting", 90500, 35, "commercial"), 39950,
          [17219, 12529, 48803, 11709, 11635, 7052, 44785, 64079, 97871, 10736, 13081, 11963]),
    split(kwi("painting interior", 90500, 35, "commercial"), 49,
          [941, 770, 2526, 640, 762, 462, 2935, 3936, 6012, 587, 15, 15]),
    split(kwi("interior painting contract", 12100, 20, "commercial"), 220, [220] * 12),
]
SPLIT_SUGGEST = ok([{"seed_keyword": "interior painting", "seed_keyword_data": SPLIT_ITEMS[1], "total_count": 1200,
                     "items_count": len(SPLIT_ITEMS), "items": SPLIT_ITEMS}], cost=0.0252)
RELATED2 = ok([{"seed_keyword": "teeth whitening", "seed_keyword_data": SEED, "total_count": 300,
                "items": [{"keyword_data": i, "depth": 1} for i in ITEMS]}])
IDEAS2 = ok([{"total_count": 5000, "items": ITEMS}])
