"""Simulated Google Maps results for the local rank grid."""
import math, random
from fixtures import ok

HTTPS = "https:" + "/" * 2
CLIENT = {"title": "Client Dental", "cid": "4527791366812345678", "place_id": "ChIJclientdental", "domain": "clientdental.com",
          "latitude": 44.9483, "longitude": -93.3480, "address": "4930 Excelsior Blvd, St Louis Park, MN 55416",
          "category": "Dentist", "rating": {"value": 4.8, "votes_count": 312}}
NAMES = [("Lakeside Family Dentistry", 4.9, 540), ("Park Dental Excelsior", 4.6, 410), ("Bright Smiles MN", 4.7, 288),
         ("Westwood Dental Care", 4.5, 190), ("Minnehaha Dental", 4.8, 620), ("Uptown Smile Studio", 4.4, 133),
         ("Edina Dental Group", 4.9, 905), ("Twin Cities Dental Arts", 4.3, 77), ("Hopkins Family Dental", 4.6, 251),
         ("Calhoun Dentistry", 4.7, 318), ("Metro Dental Center", 4.2, 64), ("Golden Valley Dental", 4.5, 172)]
COMPETITORS = [{"title": n, "cid": str(9000000000000000 + i * 7919), "place_id": f"ChIJcomp{i}", "domain": n.lower().replace(" ", "") + ".com",
                "latitude": 44.9483 + math.sin(i) * 0.04, "longitude": -93.3480 + math.cos(i) * 0.06,
                "address": f"{100 + i * 37} Main St, Minneapolis, MN", "category": "Dentist", "rating": {"value": r, "votes_count": v}}
               for i, (n, r, v) in enumerate(NAMES)]

def item(b, rank):
    return {"type": "maps_search", "rank_group": rank, "rank_absolute": rank, "title": b["title"], "domain": b["domain"],
            "cid": b["cid"], "place_id": b["place_id"], "latitude": b["latitude"], "longitude": b["longitude"],
            "address": b["address"], "category": b["category"], "rating": {"rating_type": "Max5", **b["rating"]}, "is_claimed": True}

def point_result(lat, lng, keyword):
    d_km = math.hypot((lat - CLIENT["latitude"]) * 110.574, (lng - CLIENT["longitude"]) * 111.320 * math.cos(math.radians(lat)))
    rnd = random.Random(f"{round(lat, 5)}{round(lng, 5)}{keyword}")
    client_rank = 1 + int(d_km * 1.15 + rnd.uniform(-0.6, 1.4))
    order = COMPETITORS[:]
    rnd.shuffle(order)
    order.sort(key=lambda b: math.hypot(lat - b["latitude"], lng - b["longitude"]) * rnd.uniform(0.6, 1.4))
    items, rank = [], 1
    for b in order:
        if rank == client_rank:
            items.append(item(CLIENT, rank)); rank += 1
        if rank > 20: break
        items.append(item(b, rank)); rank += 1
    while rank <= 20:
        if rank == client_rank:
            items.append(item(CLIENT, rank))
        else:
            items.append(item({**COMPETITORS[rank % 12], "title": f"Dental Office {rank}", "cid": str(8000 + rank), "place_id": f"x{rank}"}, rank))
        rank += 1
    return ok([{"keyword": keyword, "type": "maps", "item_types": ["maps_search"], "items_count": len(items), "items": items}], cost=0)

def lookup(keyword):
    cands = [item(CLIENT, 1), item(COMPETITORS[1], 2), item(COMPETITORS[6], 3)]
    return ok([{"keyword": keyword, "items": cands}], cost=0.002)
