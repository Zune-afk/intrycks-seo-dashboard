"""A simulated Google Maps search for Prospecting (tests/test_prospect.py works out the right answers from it by hand).

"dentist Austin, Texas" brings back 8 listings:
    1 Bright Smile Dental      brightsmile.com             kept
    2 Austin Family Dentistry  www.austinfamilydentistry.com  kept (www dropped)
    3 Lakeside Dental          yelp.com listing            left out: a directory
    4 Downtown Dental          m.facebook.com page         left out: a directory (a subdomain of facebook.com)
    5 Smile Studio             no website                  left out: no website
    6 Bright Smile Dental North  brightsmile.com           left out: a second branch of 1 (1 now has 2 branches)
    7 Oak Hill Dental          oakhilldental.com, no phone kept
    8 an ad (maps_paid_item)   adsdental.com               left out: not a Maps listing
"""
from fixtures import ok

CATEGORY = "dentist"
CALLS = []


def listing(title, domain, phone, rating=None, votes=None, kind="maps_search"):
    return {"type": kind, "title": title, "domain": domain, "phone": phone, "address": f"{title} St, Austin, TX",
            "category": "Dentist", "rating": {"value": rating, "votes_count": votes} if rating else None}


ITEMS = [listing("Bright Smile Dental", "brightsmile.com", "+1 512-555-0101", 4.8, 210),
         listing("Austin Family Dentistry", "www.austinfamilydentistry.com", "+1 512-555-0102", 4.6, 95),
         listing("Lakeside Dental", "yelp.com", "+1 512-555-0103"),
         listing("Downtown Dental", "m.facebook.com", "+1 512-555-0104"),
         listing("Smile Studio", None, "+1 512-555-0105"),
         listing("Bright Smile Dental North", "brightsmile.com", "+1 512-555-0106"),
         listing("Oak Hill Dental", "oakhilldental.com", None, 4.9, 12),
         listing("Ads Dental", "adsdental.com", "+1 512-555-0108", kind="maps_paid_item")]


def maps(task):
    CALLS.append(task)
    return ok([{"keyword": task["keyword"], "items": ITEMS}], cost=0.002)


# Step 2: monthly organic traffic DataForSEO knows for each site (oakhilldental.com: no data). The bulk request costs
# $0.012 plus $0.00012 for each site it returns.
TRAFFIC = {"brightsmile.com": 4200, "austinfamilydentistry.com": 950, "d4.com": 1000, "d5.com": 12000,
           "d6.com": 300, "d7.com": 2500, "d8.com": 1500}
TRAFFIC_CALLS = []


def traffic(task):
    TRAFFIC_CALLS.append(task)
    items = [{"se_type": "google", "target": t, "metrics": {"organic": {"etv": TRAFFIC[t], "count": 40},
                                                            "paid": {"etv": 0, "count": 0}}}
             for t in task["targets"] if t in TRAFFIC]
    return ok([{"items_count": len(items), "items": items}], cost=round(0.012 + 0.00012 * len(items), 6))
