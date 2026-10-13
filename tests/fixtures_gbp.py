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
    "address": FL.CLIENT["address"], "phone": "+1 952-555-0100",
    "address_info": {"borough": None, "address": "4930 Excelsior Blvd", "city": "St Louis Park", "zip": "55416",
                     "region": "Minnesota", "country_code": "US"}, "url": HTTPS + "clientdental.com/",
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

# The newest 10 reviews: (days ago, stars, days until the owner replied or None for no reply, text).
# Two name the city (1 and 10, as "St Louis Park" and "Saint Louis Park"), three name the service (dentist in 1 and 5,
# dentists in 10), and number 7 has stars only.
REVIEW_PLAN = [(3, 5, 1, "Best dentist in St Louis Park. Dr. Lee was gentle and quick."),
               (10, 5, 2, "Friendly staff and a spotless office."),
               (20, 1, None, "Waited an hour past my appointment time."),
               (35, 4, 9, "Good cleaning, a bit pricey."),
               (50, 5, None, "Our family dentist for years. The kids love coming here."),
               (70, 2, None, "A billing mix-up took weeks to sort out."),
               (95, 5, None, ""),
               (120, 3, None, "Fine, nothing special."),
               (150, 5, None, "Squeezed me in the same day for a cracked tooth."),
               (200, 5, None, "Great dentists, easy parking off Excelsior Boulevard in Saint Louis Park.")]


def review(n, days, stars, reply, text):
    item = {"type": "google_reviews_search", "rank_group": n + 1, "review_text": text or None,
            "timestamp": ago(days), "time_ago": f"{days} days ago",
            "rating": {"rating_type": "Max5", "value": stars, "votes_count": None, "rating_max": 5},
            "profile_name": f"Reviewer {n + 1}", "local_guide": n % 3 == 0,
            "review_url": HTTPS + f"www.google.com/maps/reviews/client-dental-review-{n + 1}",
            "owner_answer": None, "owner_timestamp": None}
    if reply is not None:
        item.update({"owner_answer": "Thank you for visiting us!", "owner_timestamp": ago(days - reply)})
    return item


REVIEWS =[review(n, *plan) for n, plan in enumerate(REVIEW_PLAN)]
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


# ---- Name, address and phone: one Google search, then the website and the listings it found, read page by page
NAP_QUERY = "Client Dental St Louis Park"
SITE = HTTPS + "clientdental.com/"
CONTACT = HTTPS + "clientdental.com/contact-us"
YELP = HTTPS + "m.yelp.com/biz/client-dental-st-louis-park"
FACEBOOK = HTTPS + "www.facebook.com/clientdentalmn"
YP = HTTPS + "www.yellowpages.com/st-louis-park-mn/mip/client-dental-1234"
HEALTHGRADES = HTTPS + "www.healthgrades.com/dental/client-dental-st-louis-park"
BBB = HTTPS + "www.bbb.org/us/mn/st-louis-park/profile/dentist/client-dental-0704"
MAPQUEST = HTTPS + "www.mapquest.com/us/minnesota/client-dental-123"
ZOCDOC = HTTPS + "www.zocdoc.com/practice/client-dental-555"


def found_on(title, domain, url, source):
    return {"type": "find_results_on_element", "title": title, "domain": domain, "url": url, "source": source}


def organic(n, title, domain, url):
    return {"type": "organic", "rank_group": n, "title": title, "domain": domain, "url": url}


NAP_ITEMS = [
    {"type": "find_results_on", "rank_group": 1, "items": [
        found_on("Client Dental - St Louis Park, MN - Yelp", "m.yelp.com", YELP, "Yelp"),
        found_on("Client Dental | St Louis Park MN | Facebook", "www.facebook.com", FACEBOOK, "Facebook"),
        found_on("TOP 10 BEST Dentists in St Louis Park, MN", "www.yelp.com", HTTPS + "www.yelp.com/search?q=dentists",
                 "Yelp")]},
    organic(1, "Client Dental | Dentist in St Louis Park", "clientdental.com", SITE),                  # its own site
    organic(2, "Client Dental 4930 Excelsior Blvd, Saint Louis Park, MN 55416 - YP.com", "www.yellowpages.com", YP),
    organic(3, "Client Dental opens a new wing", "www.stlouisparknews.com",
            HTTPS + "www.stlouisparknews.com/client-dental-wing"),                                     # not a directory
    organic(4, "Client Dental, St Louis Park, MN | Healthgrades", "www.healthgrades.com", HEALTHGRADES),
    organic(5, "Client Dental - Updated October 2026 - Yelp", "www.yelp.com",
            HTTPS + "www.yelp.com/biz/client-dental-st-louis-park"),                                   # Yelp again
    organic(6, "Client Dental | BBB Business Profile", "www.bbb.org", BBB),
    organic(7, "Client Dental, 4930 Excelsior Blvd, Saint Louis Park, MN", "www.mapquest.com", MAPQUEST),
    organic(8, "Client Dental - St Louis Park, MN | Zocdoc", "www.zocdoc.com", ZOCDOC),             # past the 6 read
    organic(9, "Dental offices in St Louis Park - Angi", "www.angi.com", HTTPS + "www.angi.com/companylist/dentists"),
]
NAP_SERP = ok([{"keyword": NAP_QUERY, "type": "organic", "items_count": len(NAP_ITEMS), "items": NAP_ITEMS}], cost=0.004)


def page(texts, phones=None, links=()):
    """A parsed page, shaped like DataForSEO's content parser output: the first text is the heading."""
    return {"header": {"primary_content": None, "secondary_content": [
                {"text": anchor, "url": url, "urls": [{"url": url, "anchor_text": anchor}]} for url, anchor in links] or None},
            "footer": {"primary_content": None, "secondary_content": [{"text": t, "url": None, "urls": None} for t in texts[1:]]},
            "main_topic": [{"h_title": texts[0], "main_title": texts[0], "level": 1, "primary_content": None,
                            "secondary_content": None, "table_content": None}],
            "secondary_topic": None, "ratings": None, "offers": None, "comments": None,
            "contacts": {"telephones": phones, "emails": None}}


PAGES = {
    SITE: page(["Client Dental | Family and cosmetic dentistry", "Client Dental",
                "4930 Excelsior Blvd, St Louis Park, MN 55416", "Mon to Thu 8:00 to 17:00"], phones=["+19525550100"],
               links=[(CONTACT, "Contact us"), (HTTPS + "clientdental.com/services", "Services"), ("tel:+19525550100", "Call")]),
    CONTACT: page(["Contact Client Dental", "Call us at (952) 555-0100", "4930 Excelsior Boulevard, Saint Louis Park, MN 55416"]),
    YELP: page(["Client Dental - St Louis Park, MN", "Client Dental", "4930 Excelsior Blvd St Louis Park, MN 55416",
                "(952) 555-0100"]),
    FACEBOOK: 403,                                                                              # blocks the reader
    YP: page(["Client Dental", "4930 Excelsior Blvd, St Louis Park, MN 55416", "(952) 555-0199"], phones=["(952) 555-0199"]),
    HEALTHGRADES: page(["Client Dental", "5000 Excelsior Blvd, St Louis Park, MN 55416", "Phone: 952.555.0100"]),
    # No address or phone of its own; the address shown is the regional BBB office, in another city
    BBB: page(["Client Dental | BBB Business Profile", "Accredited since 2019",
               "BBB of Minnesota and North Dakota, 220 S River Ridge Cir, Burnsville, MN 55337"]),
    MAPQUEST: page(["Client Dental", "4930 Excelsior Blvd, Saint Louis Park, MN 55416", "+1 952-555-0100"]),
}


def page_reply(url):
    """A blocked or missing page still comes back with the error page's own text, as real sites send one."""
    content = PAGES.get(url, 404)
    item = ({"type": "content_parsing_element", "status_code": content,
             "page_content": page(["Access denied", "Log in to continue. Call +1 650-555-0000 for help."])}
            if isinstance(content, int) else {"type": "content_parsing_element", "status_code": 200, "page_content": content})
    return ok([{"crawl_progress": "finished", "crawl_status": None, "items_count": 1, "items": [item]}], cost=0.00015)
