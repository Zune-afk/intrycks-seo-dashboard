"""Simulated Google Business Profile data for the Business Profile audit: the profile, its newest reviews and posts.

Dates are relative to now, so "3 days ago" stays 3 days ago whenever the tests run.
"""
from datetime import datetime, timedelta, timezone

import fixtures_lg as FL
from fixtures import ok

HTTPS = "https:" + "/" * 2


def ago(days):
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S +00:00")


def open_hours(start, end):
    return [{"open": {"hour": start, "minute": 0}, "close": {"hour": end, "minute": 0}}]


PROFILE = {
    "type": "google_business_info", "title": "Client Dental",
    "description": "Family and cosmetic dentistry in St Louis Park, with same-day emergency visits.",  # under 250
    "category": "Dentist", "additional_categories": None, "category_ids": ["dentist"],
    "cid": FL.CLIENT["cid"], "feature_id": "0x52b3aa:0x3ed5ad0b4b9b5c4e", "place_id": FL.CLIENT["place_id"],
    "address": FL.CLIENT["address"], "phone": "+1 952-555-0100", "url": HTTPS + "clientdental.com/",
    "domain": "clientdental.com", "logo": None, "main_image": HTTPS + "example.com/main.jpg", "total_photos": 6,
    "latitude": 44.9483, "longitude": -93.348, "is_claimed": True,
    "attributes": {"available_attributes": {"accessibility": ["has_wheelchair_accessible_entrance"],
                                            "offerings": ["has_emergency_services"]}},
    "place_topics": {"cleaning": 41, "staff": 37, "emergency": 12},
    "rating": {"rating_type": "Max5", "value": 4.8, "votes_count": 512, "rating_max": 5},
    "rating_distribution": {"1": 9, "2": 4, "3": 11, "4": 38, "5": 450},
    "work_time": {"work_hours": {"current_status": "open", "timetable": {
        "monday": open_hours(8, 17), "tuesday": open_hours(8, 17), "wednesday": open_hours(8, 17),
        "thursday": open_hours(8, 19), "friday": open_hours(8, 15), "saturday": None, "sunday": None}}},
}
INFO = ok([{"keyword": f"cid:{FL.CLIENT['cid']}", "check_url": HTTPS + "www.google.com/maps?cid=" + FL.CLIENT["cid"],
            "items_count": 1, "items": [PROFILE]}], cost=0.0054)

# The newest 10 reviews: (days ago, stars, days until the owner replied, or None for no reply)
REVIEW_PLAN = [(3, 5, 1), (10, 5, 2), (20, 1, None), (35, 4, 9), (50, 5, None), (70, 2, None), (95, 5, None),
               (120, 3, None), (150, 5, None), (200, 5, None)]


def review(n, days, stars, reply):
    item = {"type": "google_reviews_search", "rank_group": n + 1, "review_text": f"Review number {n + 1}.",
            "timestamp": ago(days), "time_ago": f"{days} days ago",
            "rating": {"rating_type": "Max5", "value": stars, "votes_count": None, "rating_max": 5},
            "profile_name": f"Reviewer {n + 1}", "local_guide": n % 3 == 0,
            "review_url": HTTPS + f"www.google.com/maps/reviews/client-dental-review-{n + 1}",
            "owner_answer": None, "owner_timestamp": None}
    if reply is not None:
        item.update({"owner_answer": "Thank you for visiting us!", "owner_timestamp": ago(days - reply)})
    return item


REVIEWS = [review(n, *plan) for n, plan in enumerate(REVIEW_PLAN)]
REVIEWS_POST = {"status_code": 20000, "cost": 0.0075, "tasks": [
    {"id": "gbp-reviews-1", "status_code": 20100, "status_message": "Task Created.", "cost": 0.0075, "result": None}]}
REVIEWS_PENDING = {"status_code": 20000, "cost": 0, "tasks": [
    {"id": "gbp-reviews-1", "status_code": 40602, "status_message": "Task In Queue.", "result": None}]}
REVIEWS_GET = ok([{"type": "google_reviews", "title": "Client Dental", "cid": FL.CLIENT["cid"], "reviews_count": 512,
                   "rating": PROFILE["rating"], "items_count": len(REVIEWS), "items": REVIEWS}], cost=0)

POSTS = [{"type": "google_business_post", "rank_group": n + 1, "post_text": text, "timestamp": ago(days),
          "url": HTTPS + f"posts.gle/client-dental-{n + 1}", "links": None}
         for n, (days, text) in enumerate([(45, "Free whitening with every new patient exam this month."),
                                           (80, "We're now open late on Thursdays.")])]
POSTS_POST = {"status_code": 20000, "cost": 0.0045, "tasks": [
    {"id": "gbp-posts-1", "status_code": 20100, "status_message": "Task Created.", "cost": 0.0045, "result": None}]}
POSTS_GET = ok([{"cid": FL.CLIENT["cid"], "items_count": len(POSTS), "items": POSTS}], cost=0)
