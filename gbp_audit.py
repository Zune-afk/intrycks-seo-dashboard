"""Google Business Profile audit: a client's Maps listing checked for gaps, its newest reviews and latest posts,
and the competitors Google Maps shows for its main keyword where it is.

House rules (Intrycks): findings identify, they don't prescribe. The profile score starts at 100 and each finding
deducts by severity: Critical 15, High 8, Medium 3, Low 1. Category grades use the same rule.

Cost on Live: the profile, one Google Maps search, and the reviews and posts on the Priority queue (results in
about a minute). Collecting the reviews and posts afterwards is free. The name, address and phone check (nap_check.py)
adds one Google search and a few page reads.
"""

import math
import re
import statistics
import uuid
from datetime import datetime, timezone
from urllib.parse import urlunsplit

import streamlit as st

import core
import localgrid as lg
import nap_check as nap
import tech_audit as ta

PATH_INFO = "/v3/business_data/google/my_business_info/live"
PATH_REVIEWS_POST = "/v3/business_data/google/reviews/task_post"
PATH_REVIEWS_GET = "/v3/business_data/google/reviews/task_get/{id}"
PATH_POSTS_POST = "/v3/business_data/google/my_business_updates/task_post"
PATH_POSTS_GET = "/v3/business_data/google/my_business_updates/task_get/{id}"

# Prices (DataForSEO pricing pages, October 2026). The profile's Live price is the one DataForSEO's docs show.
INFO_PRICE = 0.0054       # one profile, Live
REVIEWS_PER_10 = 0.0015   # reviews, Priority queue, per 10
POSTS_TASK = 0.003        # posts, Priority queue, per task...
POSTS_PER_10 = 0.0015     # ...plus per 10 posts
POSTS_DEPTH = 10
REVIEW_DEPTHS = [20, 50, 100]
COMPETITORS = 5
CATEGORY_RIVALS = 4    # the top competitors whose categories are compared
MENTION_SHARE = 0.1    # under 1 in 10 reviews naming the city or the service is flagged
MAP_ZOOM = 13
PENDING = (40601, 40602)
CATEGORIES = ["Profile basics", "Reviews", "Photos and posts", "Local competition", "Name, address and phone"]
# Words left out when the main keyword is turned into the service reviewers might name
NOT_SERVICE = {"near", "me", "in", "best", "top", "the", "a", "an", "of", "for", "and", "my", "nearby", "local",
               "open", "now", "cheap", "affordable"}
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def estimate(depth, check_nap=True):
    return (INFO_PRICE + lg.LOOKUP_PRICE + REVIEWS_PER_10 * math.ceil(depth / 10)
            + POSTS_TASK + POSTS_PER_10 * math.ceil(POSTS_DEPTH / 10) + (nap.ESTIMATE if check_nap else 0))


def maps_url(cid):
    return urlunsplit(("https", "www.google.com", "/maps", f"cid={cid}", "")) if cid else None


def host_for(record):
    return record.get("host") or (core.LIVE_HOST if record.get("mode") == "live" else core.SANDBOX_HOST)


def target_of(business):
    """How DataForSEO is told which listing: its Google id when known, otherwise its name."""
    if business.get("cid"):
        return f"cid:{business['cid']}"
    if business.get("place_id"):
        return f"place_id:{business['place_id']}"
    return business.get("name") or ""


def _charge(cost):
    if core.is_live() and cost:
        st.session_state.spent = st.session_state.get("spent", 0.0) + cost
        st.session_state.pop("balance", None)


# ---------------------------------------------------------------------------
# Running an audit
# ---------------------------------------------------------------------------

def start_audit(business, keyword, depth, m, check_nap=True):
    """Fetch the profile and the competitor search now, queue the reviews and posts, and check the name, address and
    phone on the website and directory listings. Returns the record."""
    live = core.is_live()
    host = core.LIVE_HOST if live else core.SANDBOX_HOST
    core.require_funds(estimate(depth, check_nap))
    loc = {"location_code": m["loc_code"], "language_code": m["lang_code"]}
    target = target_of(business)
    out = core.call_api(PATH_INFO, [{"keyword": target, **loc}], host=host)
    cost = float(out["cost"] or 0)
    found = (out["result"][0] or {}).get("items") if out["result"] else None
    profile = next((i for i in found or [] if i), None)
    if not profile:
        _charge(cost)
        raise core.DataForSEOError("Google returned no Business Profile for this listing. Check the business, or add "
                                   "it again from its Google Maps link.")
    notes, tasks = [], {}
    keyword = (keyword or "").strip() or (profile.get("category") or business.get("category") or "").strip()
    lat = profile.get("latitude") if profile.get("latitude") is not None else business.get("lat")
    lng = profile.get("longitude") if profile.get("longitude") is not None else business.get("lng")
    maps = None
    if keyword and lat is not None and lng is not None:
        try:
            out = core.call_api(lg.PATH_LIVE, [{
                "keyword": keyword, "location_coordinate": f"{round(float(lat), 7)},{round(float(lng), 7)},{MAP_ZOOM}z",
                "language_code": m["lang_code"], "depth": 20, "search_places": False}], host=host)
            cost += float(out["cost"] or 0)
            res = out["result"][0] if out["result"] else {}
            maps = [i for i in (res or {}).get("items") or [] if i and i.get("type") == "maps_search"]
        except core.DataForSEOError as err:
            notes.append(f"The competitor search couldn't run: {err}")
    else:
        notes.append("No main keyword or map position, so competitors weren't compared.")
    ident = ({"cid": business["cid"]} if business.get("cid") else
             {"place_id": business["place_id"]} if business.get("place_id") else {"keyword": target})
    for name, path, task in (
            ("reviews", PATH_REVIEWS_POST, {**ident, **loc, "depth": int(depth), "sort_by": "newest", "priority": 2}),
            ("posts", PATH_POSTS_POST, {"keyword": target, **loc, "depth": POSTS_DEPTH, "priority": 2})):
        try:
            out = core.call_api(path, [task], host=host)
            cost += float(out["cost"] or 0)
            tasks[name] = out["task_id"]
        except core.DataForSEOError as err:
            notes.append(f"The {name} couldn't be requested: {err}")
    nap_part = None
    if check_nap and profile.get("title"):
        nap_part, spent, nap_notes = nap.run(profile, m, host)
        cost += spent
        notes += nap_notes
    name = profile.get("title") or business.get("name") or "Business"
    record = {
        "key": f"gbp-{uuid.uuid4().hex[:12]}", "module": "gbp", "label": f"Business Profile audit: {name}",
        "mode": "live" if live else "sandbox", "host": host,
        "created": datetime.now().isoformat(timespec="seconds"), "cost": round(cost, 6),
        "status": "collecting" if tasks else "finished",
        "extra": {"business": business, "keyword": keyword, "depth": int(depth), "country": m["country"],
                  "language": m["language"], "estimate": estimate(depth, check_nap), "nap": bool(check_nap)},
        "parts": {"profile": profile, "maps": maps, "reviews": None, "posts": None, "nap": nap_part},
        "tasks": tasks, "notes": notes,
    }
    _charge(cost)
    if live:
        core.save_record(record)
    return record


def poll(record):
    """Collect the reviews and posts once DataForSEO has them. Free: only setting the tasks costs money."""
    for name, task_id in (record.get("tasks") or {}).items():
        if record["parts"].get(name) is not None:
            continue
        path = (PATH_REVIEWS_GET if name == "reviews" else PATH_POSTS_GET).format(id=task_id)
        try:
            out = core.call_api_batch(path, host=host_for(record), method="GET")
        except core.DataForSEOError:
            continue
        task = out["tasks"][0] if out["tasks"] else {}
        code = task.get("status_code")
        if code in PENDING:
            continue
        res = ((task.get("result") or [None])[0] or {}) if code == 20000 else {}
        part = {"items": [i for i in res.get("items") or [] if i], "count": res.get("reviews_count")}
        if code not in (20000, 40102):
            part["error"] = task.get("status_message")
            record["notes"].append(f"The {name} couldn't be collected: {task.get('status_message')}")
        record["parts"][name] = part
    if all(record["parts"].get(name) is not None for name in record.get("tasks") or {}):
        record["status"] = "finished"
        record["finished"] = datetime.now().isoformat(timespec="seconds")
    if record.get("mode") == "live":
        core.save_record(record)
    return record


# ---------------------------------------------------------------------------
# Reading the results
# ---------------------------------------------------------------------------

def parse_ts(value):
    """DataForSEO timestamps look like 2026-10-09 12:00:00 +00:00 (UTC). Returns a plain UTC datetime."""
    try:
        return datetime.strptime(str(value)[:19], "%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return None


def days_since(when):
    return None if when is None else (datetime.now(timezone.utc).replace(tzinfo=None) - when).days


def stars(item):
    return (item.get("rating") or {}).get("value")


def timetable(profile):
    hours = (profile.get("work_time") or {}).get("work_hours") or profile.get("work_hours") or {}
    return hours.get("timetable") or {}, hours.get("current_status")


def review_stats(record):
    part = record["parts"].get("reviews") or {}
    reviews = part.get("items") or []
    dated = [(r, parse_ts(r.get("timestamp"))) for r in reviews]
    replied = [r for r in reviews if r.get("owner_answer")]
    newest = max((when for _, when in dated if when), default=None)
    return {
        "collected": part.get("items") is not None and "error" not in part,
        "sampled": len(reviews),
        "replied": len(replied),
        "reply_rate": 100 * len(replied) / len(reviews) if reviews else None,
        "newest_days": days_since(newest),
        "last_90": len([1 for _, when in dated if when and days_since(when) <= 90]),
        "unanswered_negative": [r for r in reviews if stars(r) is not None and stars(r) <= 2 and not r.get("owner_answer")],
    }


def unique(names):
    """Names with repeats dropped, two names being the same when they compare the same (St and Saint, any case)."""
    seen, out = set(), []
    for name in names:
        key = nap.plain(name)
        if key and key not in seen:
            seen.add(key)
            out.append(name)
    return out


def mention_terms(record):
    """(places, services): the city and the service names to look for in review text, as they read."""
    profile = record["parts"]["profile"]
    info = profile.get("address_info") or {}
    places = unique(x for x in (info.get("city"), info.get("borough")) if x)
    keyword = f" {nap.plain(record['extra'].get('keyword'))} "
    for p in [nap.plain(x) for x in places + [info.get("region"), info.get("zip")] if x]:
        keyword = keyword.replace(f" {p} ", " ")
    words = [w for w in keyword.split() if w not in NOT_SERVICE]
    if words and len(words[-1]) == 2:  # a trailing state code, like the mn in "dentist st louis park mn"
        words.pop()
    cats = [profile.get("category")] + list(profile.get("additional_categories") or [])
    here = {nap.plain(p) for p in places}
    return places, [s for s in unique([" ".join(words)] + [c for c in cats if c]) if nap.plain(s) not in here]


def mentions(text, term):
    """Whole words, either singular or plural: dentist matches dentists, not dentistry; Saint matches St."""
    return bool(re.search(rf"\b{re.escape(nap.plain(term))}(s|es)?\b", nap.plain(text)))


def review_mentions(record):
    places, services = mention_terms(record)
    reviews = (record["parts"].get("reviews") or {}).get("items") or []
    texts = [(r.get("review_text") or "").strip() for r in reviews]
    found = [[t for t in places + services if mentions(x, t)] for x in texts]
    return {"places": places, "services": services, "written": len([x for x in texts if x]), "found": found,
            "place": len([f for f in found if set(f) & set(places)]),
            "service": len([f for f in found if set(f) & set(services)]),
            "terms": [(t, "Place" if t in places else "Service", len([f for f in found if t in f]))
                      for t in places + services]}


def post_stats(record):
    part = record["parts"].get("posts") or {}
    posts = part.get("items") or []
    dates = [parse_ts(p.get("timestamp")) for p in posts]
    latest = max((d for d in dates if d), default=None)
    return {"collected": part.get("items") is not None and "error" not in part, "count": len(posts),
            "latest_days": days_since(latest), "last_90": len([1 for d in dates if d and days_since(d) <= 90])}


def map_listings(record):
    """The Maps search split three ways, in map order: the client's position (or None), the competitors, and other
    listings with the client's website, like a dentist's own listing at the practice or another branch. Only the
    client's Google listing id makes a listing the client's; a shared website or name doesn't. Listings with the
    client's website aren't counted as competitors either."""
    business = record["extra"]["business"]
    profile = record["parts"]["profile"]
    me = {**business, "cid": profile.get("cid") or business.get("cid"), "place_id": profile.get("place_id") or business.get("place_id"),
          "domain": core.clean_domain(profile.get("domain") or "") or business.get("domain"), "name": profile.get("title") or business.get("name")}
    found = [(item, {**lg.business_from_item(item), "rank": item.get("rank_group")})
             for item in record["parts"].get("maps") or []]
    mine = lg.find_match([listing for _, listing in found], me)[0]
    position, rivals, related = (mine or {}).get("rank"), [], []
    for item, listing in found:
        if listing is mine:
            continue
        if lg.same_website(listing, me):
            related.append({"Position": listing["rank"], "Business": item.get("title"), "Website": listing["domain"],
                            "Maps": maps_url(listing["cid"])})
            continue
        hours, _ = timetable(item)
        rivals.append({"Position": item.get("rank_group"), "Business": item.get("title"), "Rating": listing["rating"],
                       "Reviews": listing["reviews"], "Photos": item.get("total_photos"),
                       "Categories": 1 + len(item.get("additional_categories") or []),
                       "Primary category": item.get("category"),
                       "Additional categories": [c for c in item.get("additional_categories") or [] if c],
                       "Claimed": item.get("is_claimed"),
                       "Website": listing["domain"], "Hours listed": any(hours.values()) if hours else False,
                       "Maps": maps_url(listing["cid"])})
    return {"position": position, "rivals": rivals[:COMPETITORS], "related": related}


def comparison(record):
    """(the client's map position or None, the top competitors) from the Maps search, in map order."""
    found = map_listings(record)
    return found["position"], found["rivals"]


def competitor_categories(record):
    """(rows, shared): the top competitors' categories, and the categories at least 2 of them list that this profile
    doesn't, as (category, how many) with the most used first."""
    profile = record["parts"]["profile"]
    have = {c.lower() for c in [profile.get("category")] + list(profile.get("additional_categories") or []) if c}
    rows = []
    for r in comparison(record)[1][:CATEGORY_RIVALS]:
        cats = [c for c in [r.get("Primary category")] + r["Additional categories"] if c]
        rows.append({"Position": r["Position"], "Business": r["Business"], "Primary category": r.get("Primary category"),
                     "Additional categories": r["Additional categories"],
                     "Not on this profile": list(dict.fromkeys(c for c in cats if c.lower() not in have))})
    counts = {}
    for row in rows:
        for c in row["Not on this profile"]:
            counts[c] = counts.get(c, 0) + 1
    return rows, sorted([(c, n) for c, n in counts.items() if n >= 2], key=lambda x: (-x[1], x[0]))


def street_line(profile):
    return (profile.get("address_info") or {}).get("address") or (profile.get("address") or "").split(",")[0]


def median_of(rows, field):
    values = [r[field] for r in rows if isinstance(r.get(field), (int, float))]
    return statistics.median(values) if values else None


# ---------------------------------------------------------------------------
# Findings
# ---------------------------------------------------------------------------

def build_findings(record):
    """(findings, passed). Each has id, title, category, severity, what, impact and affected [{URL, Evidence}]."""
    profile = record["parts"]["profile"]
    where = maps_url(profile.get("cid") or record["extra"]["business"].get("cid")) or profile.get("check_url") or ""
    keyword = record["extra"].get("keyword") or ""
    rs, ps = review_stats(record), post_stats(record)
    listed = map_listings(record)
    position, rivals = listed["position"], listed["rivals"]
    rating = (profile.get("rating") or {}).get("value")
    votes = (profile.get("rating") or {}).get("votes_count")
    photos = profile.get("total_photos")
    hours, status = timetable(profile)
    description = (profile.get("description") or "").strip()
    findings, passed = [], []

    def check(fid, title, category, severity, what, impact, failed, evidence="", affected=None):
        """failed: True, False, or None when the data needed isn't there (the check is then left out)."""
        if failed is None:
            return
        entry = {"id": fid, "title": title, "category": category, "severity": severity, "what": what, "impact": impact,
                 "affected": (affected or [{"URL": where, "Evidence": evidence}]) if failed else []}
        (findings if failed else passed).append(entry)

    # Profile basics
    closed = status in ("closed_forever", "temporarily_closed")
    check("closed", "Google shows the business as " + ("permanently" if status == "closed_forever" else "temporarily")
          + " closed" if closed else "Business shown as open", "Profile basics",
          "Critical" if status == "closed_forever" else "High",
          "Google marks the listing as closed.", "Searchers are told the business isn't open, and Maps shows it less.",
          closed if status else None, f"Status on Google: {str(status).replace('_', ' ')}")
    check("unclaimed", "The profile isn't claimed", "Profile basics", "Critical",
          "Nobody has verified ownership of this Business Profile.",
          "Anyone can suggest edits to it, and there's no owner to reply to reviews or publish posts.",
          (profile.get("is_claimed") is False) if profile.get("is_claimed") is not None else None, "Not claimed")
    check("no_website", "No website on the profile", "Profile basics", "High",
          "The profile has no website link.", "Searchers can't reach the site from Maps, and Google has less to tie the "
          "listing to.", not (profile.get("url") or profile.get("domain")), "No website listed")
    check("no_phone", "No phone number on the profile", "Profile basics", "High",
          "The profile has no phone number.", "Mobile searchers can't call straight from the listing.",
          not profile.get("phone"), "No phone listed")
    check("no_hours", "No opening hours on the profile", "Profile basics", "High",
          "The profile doesn't list opening hours.", "Searchers can't tell when the business is open, and Google can "
          "leave it out of searches like \"open now\".", not any(hours.values()) if isinstance(hours, dict) else True,
          "No hours listed")
    check("no_description", "No business description", "Profile basics", "Medium",
          "The profile has no description from the business.",
          "Searchers and Google get no summary of what the business does in its own words.", not description,
          "No description")
    check("short_description", "Short business description", "Profile basics", "Low",
          "The description is under 250 characters. Google allows up to 750.",
          "There's little room to describe services, areas served and what sets the business apart.",
          (0 < len(description) < 250) if description else None, f"{len(description)} characters")
    check("single_category", "Only one category", "Profile basics", "Medium",
          "The profile lists its primary category and no additional ones.",
          "Google can match the profile to fewer kinds of searches than a profile with related categories.",
          not profile.get("additional_categories"), f"Category: {profile.get('category') or 'none'}")
    check("no_logo", "No logo on the profile", "Profile basics", "Low",
          "The profile has no logo image.", "The listing shows a generic image where the brand would be.",
          not profile.get("logo"), "No logo")

    # Photos and posts
    rival_photos = median_of(rivals, "Photos")
    behind = rival_photos is not None and photos is not None and photos < rival_photos / 2
    check("few_photos", "Few photos", "Photos and posts", "Medium",
          "The profile has fewer than 10 photos, or fewer than half as many as nearby competitors.",
          "Listings with few photos give searchers less to go on when choosing between businesses.",
          (photos < 10 or behind) if photos is not None else None,
          f"{core.fmt_int(photos)} photos" + (f"; the competitors' median is {core.fmt_int(rival_photos)}" if rival_photos is not None else ""))
    check("no_posts", "No Google posts", "Photos and posts", "Medium",
          "Google shows no posts on the profile.", "The listing shows no recent news, offers or events.",
          (ps["count"] == 0) if ps["collected"] else None, "No posts found")
    check("stale_posts", "No post in the last 30 days", "Photos and posts", "Low",
          "The most recent Google post is more than 30 days old.", "The listing looks less active than it may be.",
          (ps["latest_days"] > 30) if ps["collected"] and ps["latest_days"] is not None else None,
          f"Latest post {ps['latest_days']} days ago")

    # Reviews
    check("no_reviews", "No Google reviews", "Reviews", "High",
          "The profile has no reviews.", "Searchers have nothing to judge the business by, and competitors with reviews "
          "stand out next to it.", (votes == 0) if votes is not None else None, "0 reviews")
    check("low_rating", "Rating below 4.0", "Reviews", "High",
          "The average rating is under 4 stars.", "Many searchers filter for or favour businesses rated 4 stars and up.",
          (rating < 4.0) if rating is not None and votes else None, f"{rating} stars from {core.fmt_int(votes)} reviews")
    rival_rating = median_of(rivals, "Rating")
    check("rating_below_competitors", "Rating behind nearby competitors", "Reviews", "Medium",
          "The rating is at least 0.3 stars below the competitors' median.",
          "Side by side in Maps, the competitors look better rated.",
          (rival_rating - rating >= 0.3) if rating is not None and rival_rating is not None else None,
          f"{rating} stars; the competitors' median is {rival_rating}")
    rival_votes = median_of(rivals, "Reviews")
    check("fewer_reviews", "Fewer reviews than nearby competitors", "Reviews", "Medium",
          "The profile has under half as many reviews as the competitors' median.",
          "Fewer reviews make the rating look less proven next to the competitors.",
          (votes < rival_votes / 2) if votes is not None and rival_votes else None,
          f"{core.fmt_int(votes)} reviews; the competitors' median is {core.fmt_int(rival_votes)}")
    negative = rs["unanswered_negative"]
    check("unanswered_negative", "1 and 2 star reviews without a reply", "Reviews", "High",
          "Some of the newest low-rated reviews have no reply from the business.",
          "Searchers reading them see the complaint and no response.",
          bool(negative) if rs["collected"] else None,
          affected=[{"URL": r.get("review_url") or where,
                     "Evidence": f"{stars(r):g} star{'s' if stars(r) != 1 else ''}, {(r.get('time_ago') or '').strip() or 'date unknown'}: "
                                 f"\"{(r.get('review_text') or '').strip()[:120]}\""} for r in negative])
    check("low_reply_rate", "Fewer than half of reviews have a reply", "Reviews", "Medium",
          "The business replied to under half of its newest reviews.",
          "Reviewers and searchers see little engagement from the business.",
          (rs["reply_rate"] < 50) if rs["collected"] and rs["sampled"] >= 5 else None,
          f"{rs['replied']} of the newest {rs['sampled']} reviews have a reply ({rs['reply_rate'] or 0:.0f}%)")
    check("no_recent_reviews", "No review in the last 90 days", "Reviews", "Medium",
          "The newest review is more than 90 days old.", "The profile looks less active, and its reviews less current.",
          (rs["newest_days"] > 90) if rs["collected"] and rs["newest_days"] is not None else None,
          f"Newest review {rs['newest_days']} days ago")
    rm = review_mentions(record)
    enough = rs["collected"] and rm["written"] >= 5
    snippet = ("Google can show a line from a review that matches the search under a listing, and searchers skimming "
               "reviews take these words in.")
    check("reviews_no_place", "Few reviews mention the city", "Reviews", "Low",
          "Under 1 in 10 of the newest reviews with text name the business's city.",
          snippet + " With the city rarely named, there's little of that for local searches.",
          (rm["place"] < MENTION_SHARE * rm["written"]) if enough and rm["places"] else None,
          f"{rm['place']} of {rm['written']} reviews with text mention {' or '.join(rm['places'])}")
    check("reviews_no_service", "Few reviews mention the service", "Reviews", "Low",
          "Under 1 in 10 of the newest reviews with text name the main keyword or one of the profile's categories.",
          snippet + " With the service rarely named, there's little of that for searches about it.",
          (rm["service"] < MENTION_SHARE * rm["written"]) if enough and rm["services"] else None,
          f"{rm['service']} of {rm['written']} reviews with text mention {' or '.join(rm['services'])}")

    # Local competition
    searched = record["parts"].get("maps") is not None and keyword
    outside = position is None or position > 3
    # A listing with the client's website above the client (a dentist's own listing) is named, since it's easily
    # taken for the client's on the map
    above = [r for r in listed["related"] if position is None or r["Position"] < position]
    also = "".join(f"; {r['Business']}, a separate listing with the same website, is at position {r['Position']}"
                   for r in above)
    check("map_position", (f'Top 3 on Google Maps for "{keyword}"' if not outside else
                           f'Not in the top 3 on Google Maps for "{keyword}"' if position else
                           f'Not in the top 20 on Google Maps for "{keyword}"'), "Local competition",
          "Medium" if position else "High",
          "At the business's own location, the listing doesn't show in the top 3 Maps results for its main keyword.",
          "Most clicks go to the top 3 listings, which also make up the map pack in Google search.",
          outside if searched else None, (f"Position {position}" if position else "Not in the top 20") + also)
    top = [r["Primary category"] for r in rivals[:3] if r.get("Primary category")]
    common = max(set(top), key=top.count) if top else None
    check("category_mismatch", "Primary category differs from the top results", "Local competition", "Low",
          "Most of the top 3 Maps results use a different primary category than this profile.",
          "Google may see this profile as a weaker match for the main keyword.",
          (common != profile.get("category")) if common and top.count(common) >= 2 else None,
          f"This profile: {profile.get('category')}; most of the top 3: {common}")
    cat_rows, shared = competitor_categories(record)
    check("missing_categories", "Categories the top competitors share aren't on this profile", "Local competition", "Low",
          f"At least 2 of the top {len(cat_rows)} competitors in Maps list a category this profile doesn't have.",
          "Categories are one of the main things Google goes by when deciding which searches a profile shows up for.",
          bool(shared) if searched and len(cat_rows) >= 2 else None,
          "; ".join(f"{c} ({n} of the top {len(cat_rows)})" for c, n in shared))

    # Name, address and phone
    pages = (record["parts"].get("nap") or {}).get("pages") or []
    site = [p for p in pages if p["kind"] == "Website" and p["read"]]
    street = street_line(profile)
    gaps = []
    if profile.get("phone") and not any(p.get("phone") == "Matches" for p in site):
        others = list(dict.fromkeys(x for p in site for x in p.get("phones") or []))
        gaps.append(("phone number", f"Phone {profile['phone']} not found"
                     + (f"; numbers on the site: {', '.join(others)}" if others else "")))
    if nap.street_of(profile) and not any(p.get("address") == "Matches" for p in site):
        seen = next((p["address_seen"] for p in site if p.get("address_seen")), "")
        gaps.append(("address", f"Address {street} not found" + (f"; the site shows: {seen}" if seen else "")))
    check("nap_website", "The website doesn't show the profile's " + (" or ".join(g[0] for g in gaps) or "phone number or address"),
          "Name, address and phone", "Medium",
          "The website's home and contact pages don't show the phone number or street address that's on the profile.",
          "Searchers who go from the listing to the site see different contact details, and the web carries mixed "
          "details for the business.", bool(gaps) if site else None,
          affected=[{"URL": site[0]["url"] if site else where, "Evidence": ". ".join(g[1] for g in gaps)}])
    listed = [p for p in pages if p["kind"] == "Listing" and p["read"]]
    differ = [p for p in listed if "Differs" in (p.get("phone"), p.get("address"))]

    def listing_evidence(p):
        out = []
        if p.get("phone") == "Differs":
            out.append(f"phone shown {', '.join(p['phones'])}; the profile has {profile.get('phone')}")
        if p.get("address") == "Differs":
            out.append(f"address shown \"{p['address_seen']}\"; the profile has {street}")
        return f"{p['source']}: " + ". ".join(out)

    check("nap_listings", "Directory listings show a different phone number or address", "Name, address and phone",
          "High", "Directory listings Google shows for the business list a phone number or street address that isn't "
          "the one on the profile.", "Searchers who find the business there may call an old number or go to the wrong "
          "place, and the web carries mixed details for the business.", bool(differ) if listed else None,
          affected=[{"URL": p["url"], "Evidence": listing_evidence(p)} for p in differ])

    findings.sort(key=lambda f: (ta.SEVERITY_ORDER.index(f["severity"]), -len(f["affected"])))
    return findings, passed


def category_scores(findings, passed):
    out = []
    for cat in CATEGORIES:
        in_cat = [f for f in findings if f["category"] == cat]
        if not in_cat and not any(p["category"] == cat for p in passed):
            continue
        value = ta.score(in_cat)
        out.append({"Category": cat, "Score": value, "Grade": ta.grade(value), "Findings": len(in_cat)})
    return out


def needs_confirmation(record):
    rs, ps = review_stats(record), post_stats(record)
    profile = record["parts"]["profile"]
    keyword = record["extra"].get("keyword")
    items = []
    if rs["collected"]:
        total = (record["parts"]["reviews"] or {}).get("count") or (profile.get("rating") or {}).get("votes_count")
        items.append(("Reviews checked", f"The newest {rs['sampled']} reviews of {core.fmt_int(total)}. Reply rate and "
                                          "unanswered low ratings are based on these."))
    if keyword:
        items.append(("One keyword, one spot", f'The map position is for "{keyword}" searched at the business\'s own '
                                                "location. The Local rank grid shows how it changes across the area. "
                                                "The business is found in the results by its Google listing id, so "
                                                "another listing with the same website, like a practitioner's own "
                                                "listing or another branch, isn't taken for it."))
    if ps["collected"] and ps["count"] == 0:
        items.append(("Posts", "Google showed no posts. Posts older than about six months may no longer show."))
    if rs["collected"]:
        rm = review_mentions(record)
        items.append(("Words in reviews", "Reviews were searched for "
                      + " and ".join(", ".join(f'"{w}"' for w in words) for words in (rm["places"], rm["services"]) if words)
                      + ", whole words, singular or plural. Other ways of naming the area or the service aren't counted."))
    nap_part = record["parts"].get("nap")
    if nap_part:
        pages = nap_part.get("pages") or []
        listed = [p for p in pages if p["kind"] == "Listing"]
        unread = [p for p in pages if not p["read"]]
        site = len(pages) - len(listed)
        items.append(("Name, address and phone", "Checked on " + (
                      "the website's home and contact pages" if site > 1 else "the website's home page" if site else
                      "no website pages (the profile has no website)") + f" and "
                      f"{len(listed)} directory listing{'s' if len(listed) != 1 else ''} Google showed for "
                      f"\"{nap_part['query']}\". Pages are read automatically, and a directory page can also show "
                      "other businesses' details, so open a flagged listing to confirm it."
                      + (f" {len(unread)} page{'s' if len(unread) != 1 else ''} couldn't be read; sites like "
                         "Facebook block automated reading." if unread else "")))
        if nap_part.get("searched") and not listed:
            items.append(("Directory listings", f"Google showed no directory listing with the business name in the "
                                                f"top {nap.SEARCH_DEPTH} results for \"{nap_part['query']}\"."))
    for note in record.get("notes") or []:
        items.append(("Data that didn't load", note))
    return items
