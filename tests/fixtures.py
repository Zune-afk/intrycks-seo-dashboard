def ok(result, cost=0.0123):
    return {"status_code": 20000, "status_message": "Ok.", "cost": cost,
            "tasks": [{"status_code": 20000, "status_message": "Ok.", "cost": cost, "result": result}]}

def kw(k, v, kd, intent="commercial"):
    return {"se_type": "google", "keyword": k,
            "keyword_info": {"search_volume": v, "cpc": 3.21, "competition_level": "HIGH",
                             "search_volume_trend": {"monthly": 5, "quarterly": 10, "yearly": -12},
                             "monthly_searches": [{"year": 2026, "month": m, "search_volume": v + m * 10} for m in range(9, 0, -1)]
                                                 + [{"year": 2025, "month": m, "search_volume": v} for m in (12, 11, 10)]},
            "keyword_properties": {"keyword_difficulty": kd},
            "search_intent_info": {"main_intent": intent}}

KW_IDEAS = ok([{"total_count": 1200, "items_count": 3, "items": [kw("teeth whitening", 40500, 55), kw("teeth whitening near me", 9900, 30, "transactional"), kw("how to whiten teeth", 2900, 20, "informational")]}])
RELATED = ok([{"total_count": 80, "items": [{"keyword_data": kw("dental implants", 60500, 70), "depth": 0, "related_keywords": []},
                                             {"keyword_data": kw("implant cost", 12100, 40), "depth": 1}]}])
SERP = ok([{"keyword": "emergency dentist", "se_results_count": 123000000,
            "item_types": ["local_pack", "featured_snippet", "organic", "people_also_ask", "related_searches", "ai_overview"],
            "items": [
                {"type": "local_pack", "rank_group": 1, "title": "Smile Co", "domain": "smileco.com", "rating": {"value": 4.8, "votes_count": 210}},
                # Another site holds the featured snippet: it's position 1, so www.client.com (organic #1) is position 2
                {"type": "featured_snippet", "rank_group": 1, "domain": "healthinfo.org", "title": "When to see an emergency dentist",
                 "url": "https:" + "/" * 2 + "healthinfo.org/emergency-dentist", "description": "See a dentist the same day if..."},
                {"type": "organic", "rank_group": 1, "domain": "www.client.com", "title": "Emergency Dentist <24/7>", "url": "https:" + "/" * 2 + "www.client.com/emergency", "breadcrumb": "client.com > emergency", "description": "Same day & walk-in."},
                {"type": "organic", "rank_group": 2, "domain": "other.com", "title": "Other", "url": "javascript:alert(1)", "description": "x"},
                {"type": "organic", "rank_group": 3, "domain": "other.com", "title": "Other 2", "url": "https:" + "/" * 2 + "other.com/b", "description": "y"},
                {"type": "people_also_ask", "rank_group": 1, "items": [{"type": "people_also_ask_element", "title": "Is a toothache an emergency?"}]},
                {"type": "related_searches", "rank_group": 1, "items": ["dentist open now", "24 hour dentist"]},
            ]}], cost=0.002)
def metrics(c):
    return {"organic": {"pos_1": 5, "pos_2_3": 12, "pos_4_10": 40, "pos_11_20": 60, "pos_21_30": 30, "pos_31_40": 20,
                        "pos_41_50": 10, "pos_51_60": 5, "pos_61_70": 3, "pos_71_80": 2, "pos_81_90": 1, "pos_91_100": 1,
                        "etv": 1234.5, "count": c, "estimated_paid_traffic_cost": 5678.9, "is_new": 3, "is_up": 7, "is_down": 2, "is_lost": 1}}
COMP = ok([{"target": "client.com", "total_count": 3, "items": [
    {"domain": "client.com", "avg_position": 10, "sum_position": 100, "intersections": 500, "full_domain_metrics": metrics(500), "metrics": metrics(500)},
    {"domain": "rival.com", "avg_position": 8.333, "sum_position": 100, "intersections": 210, "full_domain_metrics": metrics(900), "metrics": metrics(210)},
    {"domain": "rival2.com", "avg_position": 14.1, "sum_position": 100, "intersections": 90, "full_domain_metrics": metrics(300), "metrics": metrics(90)}]}])
GAP = ok([{"target1": "rival.com", "target2": "client.com", "total_count": 400, "items": [
    {"keyword_data": kw("dentist open saturday", 1300, 25), "first_domain_serp_element": {"type": "organic", "rank_group": 4, "url": "https:" + "/" * 2 + "rival.com/sat", "etv": 88.2}, "second_domain_serp_element": None},
    # Only a Google ad: comes back in copies saved before gaps were limited to organic results, and is left out
    {"keyword_data": kw("dentist coupons", 880, 30), "first_domain_serp_element": {"type": "paid", "rank_group": 1, "url": "https:" + "/" * 2 + "rival.com/offer", "etv": 40.0}, "second_domain_serp_element": None}]}])
OVERVIEW = ok([{"target": "client.com", "items": [{"se_type": "google", "location_code": 2840, "language_code": "en", "metrics": metrics(189)}]}])
OVERVIEW_EMPTY = ok([{"target": "nothing.com", "items": []}])
RANKED = ok([{"target": "client.com", "total_count": 189, "items": [
    {"keyword_data": kw("emergency dentist", 8100, 45), "ranked_serp_element": {"serp_item": {"type": "organic", "rank_group": 1, "url": "https:" + "/" * 2 + "client.com/e", "etv": 300.4}}}]}])
BACKLINKS = ok([{"target": "client.com", "rank": 34, "backlinks": 4567, "referring_domains": 210, "referring_main_domains": 190, "broken_backlinks": 12, "backlinks_spam_score": 4}], cost=0.024)
USER = ok([{"login": "x", "money": {"total": 1, "balance": 0.9512}}], cost=0)
LOCS = ok([{"location_code": 1022762, "location_name": "Saint Louis Park,Minnesota,United States", "location_code_parent": 21155, "country_iso_code": "US", "location_type": "City"},
           {"location_code": 21155, "location_name": "Minnesota,United States", "location_type": "State"}], cost=0)
