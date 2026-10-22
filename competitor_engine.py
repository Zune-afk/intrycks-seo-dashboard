"""Finding a client's real competitors in Google.

A site isn't a competitor just because it shares a few keywords with the client, and a giant site shares keywords
with everyone. So candidates are ranked by how closely their keywords line up with the client's, and the rest are
listed apart with the reason, never hidden.

Where to look (scope)
  - Local: Google's first page in the client's city for the services it offers. Each keyword is one search on
    DataForSEO's queue, collected like a rank check. For a Projects client, its latest rank check already holds
    these results, so its local competitors cost nothing extra.
  - Country: DataForSEO Labs' database for one country.
  - Worldwide: the same in each of the dashboard's markets (the US, Australia, the UK, Canada and New Zealand),
    added up. Labs needs a country for competitor searches, so worldwide means these markets together.

What to compare, for Country and Worldwide (basis)
  - The client's keywords (Labs competitors_domain): sites ranking for the keywords the client already ranks for.
    Best for established sites.
  - Keywords you choose (Labs serp_competitors): sites ranking for a list of services or topics. Best for new sites,
    SaaS and content sites, and sites that rank for only a few keywords so far.

Scores
  - Match, for the client's keywords: shared / sqrt(client's keywords x their keywords). It is the geometric mean
    of the two shares (how much of the client's list they rank for, and how much of their list is the client's),
    known as the cosine or Ochiai coefficient. Ahrefs sorts competitors by a similar share and Serpstat weighs both
    shares; a site with millions of keywords scores near zero however many it shares.
  - Visibility, for chosen keywords and local searches: DataForSEO's visibility index (position 1 scores 1, down to
    0.1 at position 10; positions 11 to 20 score 0.05; lower scores nothing), averaged over the searches as a
    percentage. 100% means first for every search.

Left out, with the reason
  - Directories, review sites, social networks, marketplaces, reference and news sites, job boards, search engines
    and government or education sites (PLATFORMS). BrightLocal's advice for local work: directories are places to be
    listed, not competitors.
  - Giant sites: 100,000 keywords or more, of which fewer than 1 in 10,000 are the client's.
  - Few shared keywords: under 3, or under 2% of the client's keywords.
  - Not in the top 20 for any shared keyword, when DataForSEO says where they rank.
  - For chosen keywords and local searches: showing up (top 20 or map pack) in fewer than 2 of the searches, or
    fewer than 1 in 10. Sites never on the first two pages aren't listed at all.
"""

import math

import core
import rank_tracker as rt

SCOPES = ["Local", "Country", "Worldwide"]
BASES = {"client": "The client's keywords", "topics": "Keywords you choose"}
LABS = "/v3/dataforseo_labs/google"
PATH_OVERLAP = f"{LABS}/competitors_domain/live"
PATH_TOPICS = f"{LABS}/serp_competitors/live"
POOL = 100            # candidates fetched for one country
WORLD_POOL = 50       # candidates fetched per country when worldwide
TOPIC_POOL = 100      # domains fetched for chosen keywords
MAX_TOPICS = 200      # serp_competitors takes up to 200 keywords
MAX_LOCAL = 20        # local searches in one run
LOCAL_DEPTH = 10      # local searches read Google's first page
GIANT_KEYWORDS = 100_000
GIANT_SHARE = 0.0001  # fewer than 1 in 10,000 of their keywords are the client's
MIN_SHARED = 3
MIN_SHARE_OF_CLIENT = 0.02
MIN_SEARCHES = 2
MIN_SHARE_OF_SEARCHES = 0.1
THIN = 20             # a client ranking for fewer keywords than this: shared keywords say little

# Sites that rank for nearly everything but sell nothing in competition with the client. Subdomains count too
# (m.yelp.com is yelp.com). DataForSEO's own exclude_top_domains list (17 sites) is sent with every search as well.
PLATFORMS = {
    "Directory or review site": (
        "yelp.com", "yelp.ca", "yelp.co.uk", "yelp.com.au", "yelp.co.nz", "yellowpages.com", "yellowpages.ca",
        "yellowpages.com.au", "yell.com", "yellow.co.nz", "mapquest.com", "bbb.org", "angi.com", "angieslist.com",
        "homeadvisor.com", "thumbtack.com", "houzz.com", "houzz.com.au", "houzz.co.uk", "porch.com", "bark.com",
        "manta.com", "superpages.com", "citysearch.com", "chamberofcommerce.com", "merchantcircle.com",
        "dexknows.com", "local.com", "hotfrog.com", "hotfrog.com.au", "hotfrog.ca", "hotfrog.co.uk", "brownbook.net",
        "foursquare.com", "tripadvisor.com", "tripadvisor.ca", "tripadvisor.co.uk", "tripadvisor.com.au",
        "tripadvisor.co.nz", "trustpilot.com", "expertise.com", "threebestrated.com", "threebestrated.ca",
        "threebestrated.com.au", "upcity.com", "clutch.co", "goodfirms.co", "designrush.com", "sortlist.com",
        "alignable.com", "birdeye.com", "nextdoor.com", "ezlocal.com", "cylex.us.com", "cylex.ca", "cylex.co.uk",
        "cylex.com.au", "showmelocal.com", "n49.com", "homestars.com", "411.ca", "canpages.ca", "truelocal.com.au",
        "localsearch.com.au", "oneflare.com.au", "hipages.com.au", "serviceseeking.com.au", "wordofmouth.com.au",
        "startlocal.com.au", "checkatrade.com", "trustatrader.com", "mybuilder.com", "ratedpeople.com",
        "freeindex.co.uk", "thomsonlocal.com", "192.com", "scoot.co.uk", "finda.co.nz", "nocowboys.co.nz",
        "builderscrack.co.nz", "healthgrades.com", "zocdoc.com", "vitals.com", "ratemds.com", "doctor.com",
        "opencare.com", "sharecare.com", "healthengine.com.au", "hotdoc.com.au", "whitecoat.com.au",
        "g2.com", "capterra.com", "getapp.com", "softwareadvice.com", "trustradius.com", "producthunt.com",
        "alternativeto.net", "sourceforge.net", "saasworthy.com", "crozdesk.com", "gartner.com"),
    "Social network or forum": (
        "facebook.com", "instagram.com", "linkedin.com", "twitter.com", "x.com", "tiktok.com", "pinterest.com",
        "reddit.com", "quora.com", "youtube.com", "medium.com", "tumblr.com", "threads.net", "snapchat.com",
        "vimeo.com", "linktr.ee", "stackexchange.com", "stackoverflow.com"),
    "Marketplace or booking site": (
        "amazon.com", "amazon.ca", "amazon.co.uk", "amazon.com.au", "ebay.com", "ebay.ca", "ebay.co.uk",
        "ebay.com.au", "etsy.com", "walmart.com", "target.com", "homedepot.com", "lowes.com", "bestbuy.com",
        "costco.com", "wayfair.com", "alibaba.com", "aliexpress.com", "temu.com", "craigslist.org", "gumtree.com",
        "gumtree.com.au", "kijiji.ca", "trademe.co.nz", "groupon.com", "instacart.com", "doordash.com",
        "ubereats.com", "grubhub.com", "seamless.com", "menulog.com.au", "skipthedishes.com", "opentable.com",
        "booking.com", "expedia.com", "airbnb.com", "vrbo.com", "hotels.com", "fiverr.com", "upwork.com",
        "booksy.com", "vagaro.com", "fresha.com", "zillow.com", "realtor.com", "redfin.com", "trulia.com",
        "apartments.com", "realestate.com.au", "domain.com.au", "rightmove.co.uk", "zoopla.co.uk", "cars.com",
        "carfax.com", "cargurus.com", "autotrader.com", "kbb.com", "edmunds.com", "carsales.com.au"),
    "Reference or news site": (
        "wikipedia.org", "wikihow.com", "britannica.com", "merriam-webster.com", "dictionary.com",
        "dictionary.cambridge.org", "collinsdictionary.com", "thesaurus.com", "nytimes.com", "forbes.com", "cnn.com",
        "bbc.co.uk", "bbc.com", "theguardian.com", "usatoday.com", "huffpost.com", "businessinsider.com",
        "investopedia.com", "nerdwallet.com", "healthline.com", "webmd.com", "mayoclinic.org", "clevelandclinic.org",
        "medicalnewstoday.com", "verywellhealth.com", "hopkinsmedicine.org", "goodhousekeeping.com",
        "tastingtable.com", "allrecipes.com", "foodnetwork.com", "thespruce.com", "bobvila.com", "bhg.com",
        "apartmenttherapy.com", "news.com.au", "abc.net.au", "smh.com.au", "cbc.ca", "stuff.co.nz", "nzherald.co.nz",
        "wordpress.com", "blogspot.com", "slideshare.net"),
    "Jobs site": (
        "indeed.com", "indeed.ca", "indeed.co.uk", "au.indeed.com", "glassdoor.com", "ziprecruiter.com",
        "monster.com", "simplyhired.com", "careerbuilder.com", "seek.com.au", "seek.co.nz", "jobbank.gc.ca"),
    "Search engine or app store": (
        "google.com", "google.ca", "google.co.uk", "google.com.au", "google.co.nz", "bing.com", "yahoo.com",
        "duckduckgo.com", "apps.apple.com", "maps.apple.com", "waze.com"),
}
PUBLIC_ENDINGS = (".gov", ".gov.au", ".gov.uk", ".gc.ca", ".govt.nz", ".mil", ".edu", ".edu.au", ".ac.uk", ".ac.nz",
                  ".edu.ca")


def platform_kind(domain):
    """The kind of site, when it's a directory, social network, marketplace and so on. None for anything else."""
    domain = core.clean_domain(domain)
    if not domain:
        return None
    for kind, sites in PLATFORMS.items():
        if any(core.domain_matches(domain, site) for site in sites):
            return kind
    if domain.endswith(PUBLIC_ENDINGS):
        return "Government or education site"
    return None


def plural(n, word, words=None):
    return f"{core.fmt_int(n)} {word if n == 1 else (words or word + 's')}"


# ---------------------------------------------------------------------------
# Requests
# ---------------------------------------------------------------------------

def overlap_task(target, location_code, language_code, limit=POOL):
    """One country's search for sites sharing the client's keywords. Organic results only: DataForSEO's default is
    organic and paid, which lets Google Ads into the counts."""
    return {"target": core.clean_domain(target), "location_code": location_code, "language_code": language_code,
            "limit": limit, "exclude_top_domains": True, "item_types": ["organic"]}


def topics_task(keywords, location_code, language_code, limit=TOPIC_POOL):
    return {"keywords": list(keywords)[:MAX_TOPICS], "location_code": location_code, "language_code": language_code,
            "item_types": ["organic"], "limit": limit}


def world_tasks(make, first):
    """One task per market the dashboard covers, for a worldwide search, in English. make: overlap_task (first is
    the client's domain) or topics_task (first is the keywords)."""
    return [make(first, c["code"], "en", WORLD_POOL) for c in core.COUNTRIES.values()]


def estimate(scope, basis, n_keywords=0, queue="Standard"):
    """What a search costs on Live, before it's sent."""
    if scope == "Local":
        return rt.estimate(n_keywords, LOCAL_DEPTH, queue)
    if scope == "Worldwide":
        return core.labs_estimate(WORLD_POOL) * len(core.COUNTRIES)
    return core.labs_estimate(TOPIC_POOL if basis == "topics" else POOL)


# ---------------------------------------------------------------------------
# The client's keywords: sites that share them
# ---------------------------------------------------------------------------

def top20(block):
    """Keywords in the top 20, from a block of position counts."""
    return sum(int((block or {}).get(k) or 0) for k in ("pos_1", "pos_2_3", "pos_4_10", "pos_11_20"))


def organic(item, field):
    return ((item.get(field) or {}).get("organic")) or {}


def why_left_out(row, client_keywords):
    """The reason a candidate isn't counted as a competitor, or None when it is one."""
    kind = platform_kind(row["domain"])
    if kind:
        return kind
    shared, theirs = row["shared"], row["theirs"]
    if theirs >= GIANT_KEYWORDS and shared < theirs * GIANT_SHARE:
        return (f"Giant site: {core.fmt_compact(theirs)} keywords, and only 1 in "
                f"{core.fmt_int(round(theirs / max(shared, 1)))} is one of the client's")
    least = max(MIN_SHARED, math.ceil(MIN_SHARE_OF_CLIENT * client_keywords))
    if shared < least:
        return f"Only {plural(shared, 'shared keyword')} ({row['share_of_client']:.0f}% of the client's)"
    if row["top20_known"] and row["top20"] == 0:
        return "Not in the top 20 for any shared keyword"
    return None


def overlap(record):
    """Candidates from a search on the client's keywords: one country, or several added up (worldwide).
    Returns {"target", "client_keywords", "estimated", "markets", "kept", "left"}. kept is sorted by Match, best
    first; every row in left has its reason. estimated: the client's own count wasn't in a reply, so the largest
    shared count stands in for it (it can only be higher)."""
    results = [r for r in record.get("result") or [] if r]
    extra = record.get("extra") or {}
    target = core.clean_domain(extra.get("target") or (results[0].get("target") if results else ""))
    client, estimated, rows = 0, False, {}
    for res in results:
        items = [i for i in res.get("items") or [] if i and i.get("domain")]
        own = next((i for i in items if core.domain_matches(i["domain"], target)), None)
        if own:
            client += int(organic(own, "full_domain_metrics").get("count") or own.get("intersections") or 0)
        elif items:
            client += max(int(i.get("intersections") or 0) for i in items)
            estimated = True
        for item in items:
            if item is own or core.domain_matches(item["domain"], target):
                continue
            domain = core.clean_domain(item["domain"])
            full = organic(item, "full_domain_metrics")
            theirs = organic(item, "competitor_metrics")
            row = rows.setdefault(domain, {"domain": domain, "shared": 0, "theirs": 0, "traffic": 0.0, "top20": 0,
                                           "top20_known": False, "positions": []})
            shared = int(item.get("intersections") or 0)
            row["shared"] += shared
            row["theirs"] += max(int(full.get("count") or 0), shared)
            row["traffic"] += float(full.get("etv") or 0)
            if theirs:
                row["top20"] += top20(theirs)
                row["top20_known"] = True
            if isinstance(item.get("avg_position"), (int, float)):
                row["positions"].append((item["avg_position"], shared))
    kept, left = [], []
    for row in rows.values():
        shared, theirs = row["shared"], row["theirs"]
        row["match"] = 100 * shared / math.sqrt(client * theirs) if client and theirs else 0.0
        row["share_of_client"] = 100 * shared / client if client else 0.0
        weight = sum(n for _, n in row["positions"])
        row["avg_position"] = sum(p * n for p, n in row["positions"]) / weight if weight else None
        row["why"] = why_left_out(row, client)
        (left if row["why"] else kept).append(row)
    kept.sort(key=lambda r: (-r["match"], -r["shared"], r["domain"]))
    left.sort(key=lambda r: (-r["shared"], r["domain"]))
    return {"target": target, "client_keywords": client, "estimated": estimated, "markets": len(results),
            "kept": kept, "left": left}


# ---------------------------------------------------------------------------
# Chosen keywords and local searches: who shows up in the results
# ---------------------------------------------------------------------------

def weight(position):
    """DataForSEO's visibility index for one position: 1 for first, down to 0.1 for tenth, 0.05 on page two."""
    if not position or position < 1:
        return 0.0
    if position <= 10:
        return (11 - position) / 10
    return 0.05 if position <= 20 else 0.0


def searches_from_topics(record):
    """One entry per (market, keyword) searched, from serp_competitors replies: {"keyword", "positions":
    {domain: best position}, "pack": []}."""
    out = []
    for res in [r for r in record.get("result") or [] if r]:
        keywords = [k for k in res.get("seed_keywords") or [] if k]
        per = {k: {} for k in keywords}
        for item in res.get("items") or []:
            domain = core.clean_domain((item or {}).get("domain"))
            for kw, positions in ((item or {}).get("keywords_positions") or {}).items():
                found = [p for p in positions or [] if isinstance(p, (int, float)) and p >= 1]
                if domain and found:
                    spot = per.setdefault(kw, {})
                    spot[domain] = min(found + ([spot[domain]] if domain in spot else []))
        # Labs doesn't say who's in the map pack, so pack is None (unknown), not empty
        out += [{"keyword": k, "market": res.get("location_code"), "positions": v, "pack": None} for k, v in per.items()]
    return out


def searches_from_check(check):
    """One entry per keyword of a rank check or local competitor search: the first page's web listings and the
    map pack. Keywords that failed are left out."""
    out = []
    for kw in (check.get("extra") or {}).get("keywords") or []:
        res = (check.get("results") or {}).get(kw)
        if not res or res.get("error"):
            continue
        positions = {}
        for item in res.get("top") or []:
            if item.get("domain") and item.get("position"):
                positions[item["domain"]] = min(item["position"], positions.get(item["domain"], item["position"]))
        client = (check.get("extra") or {}).get("domain")
        if res.get("position"):
            positions[core.clean_domain(client)] = res["position"]
        out.append({"keyword": kw, "market": None, "positions": positions, "pack": res.get("pack"),
                    "client_in_pack": bool(res.get("in_local_pack"))})
    return out


def visibility_rows(searches, target):
    """Who shows up across a set of searches. Returns {"target", "searches", "client", "kept", "left",
    "pack_only", "pack_known"}: rows sorted by visibility, best first, with the reason for any left out;
    pack_only lists map pack businesses without a website."""
    n = len(searches)
    rows, pack_only = {}, {}
    pack_known = any(s.get("pack") is not None for s in searches)

    def new_row(domain):
        return {"domain": domain, "visibility": 0.0, "top10": 0, "top20": 0, "pack": 0, "seen": 0, "positions": [],
                "keywords": []}

    client = new_row(target)
    for s in searches:
        here = {}  # domain: its row, for everyone in this search's top 20 or map pack
        for domain, pos in (s.get("positions") or {}).items():
            row = client if core.domain_matches(domain, target) else \
                rows.setdefault(core.clean_domain(domain), new_row(core.clean_domain(domain)))
            row["visibility"] += weight(pos)
            row["top10"] += pos <= 10
            row["top20"] += pos <= 20
            row["positions"].append(pos)
            if pos <= 20:
                here[row["domain"]] = row
                row["keywords"].append(s["keyword"])
        packed = set()
        for biz in s.get("pack") or []:
            domain = core.clean_domain(biz.get("domain"))
            if domain and not core.domain_matches(domain, target):
                if domain not in packed:
                    packed.add(domain)
                    row = rows.setdefault(domain, new_row(domain))
                    row["pack"] += 1
                    here[domain] = row
            elif not domain and biz.get("title"):
                pack_only[biz["title"]] = pack_only.get(biz["title"], 0) + 1
        if s.get("client_in_pack"):
            client["pack"] += 1
            here[target] = client
        for row in here.values():
            row["seen"] += 1
    least = max(MIN_SEARCHES, math.ceil(MIN_SHARE_OF_SEARCHES * n)) if n >= MIN_SEARCHES else 1
    kept, left = [], []
    for row in [client] + list(rows.values()):
        row["visibility"] = 100 * row["visibility"] / n if n else 0.0
        row["avg_position"] = sum(row["positions"]) / len(row["positions"]) if row["positions"] else None
        row["best"] = min(row["positions"]) if row["positions"] else None
    for row in rows.values():
        if not row["seen"]:
            continue  # never on the first two pages or in the map pack: not worth a line
        kind = platform_kind(row["domain"])
        if kind:
            row["why"] = kind
        elif row["seen"] < least:
            row["why"] = f"Shows up in only {row['seen']} of the {plural(n, 'search', 'searches')}"
        else:
            row["why"] = None
        (left if row["why"] else kept).append(row)
    kept.sort(key=lambda r: (-r["visibility"], -r["pack"], r["domain"]))
    left.sort(key=lambda r: (-r["visibility"], r["domain"]))
    return {"target": target, "searches": n, "client": client, "kept": kept, "left": left,
            "pack_only": sorted(pack_only.items(), key=lambda kv: (-kv[1], kv[0])), "pack_known": pack_known}


# ---------------------------------------------------------------------------
# Reading any competitor record
# ---------------------------------------------------------------------------

def kind_of(record):
    """How a competitor record found its sites: "local" (searches in a city: a local competitor search or a rank
    check), "topics" (chosen keywords) or "overlap" (the client's keywords)."""
    module = record.get("module")
    if module in ("comp_local", "rank_check"):
        return "local"
    if module == "competitors_topics" or (record.get("extra") or {}).get("basis") == "topics":
        return "topics"
    return "overlap"


def analyse(record):
    """The rows for any kind of competitor record: overlap() for the client's keywords, visibility_rows() for
    searches."""
    extra = record.get("extra") or {}
    target = core.clean_domain(extra.get("target") or extra.get("domain"))
    kind = kind_of(record)
    if kind == "local":
        return visibility_rows(searches_from_check(record), target)
    if kind == "topics":
        return visibility_rows(searches_from_topics(record), target)
    return overlap(record)


def describe(record):
    """A plain sentence on what a competitor record looked at."""
    extra = record.get("extra") or {}
    scope = extra.get("scope") or ("Local" if kind_of(record) == "local" else "Country")
    target = extra.get("target") or extra.get("domain") or "the client"
    if kind_of(record) == "local":
        place = ((extra.get("settings") or {}).get("location") or {}).get("name") or (extra.get("settings") or {}).get("country")
        place = (place or "").split(",")[0] or "the client's area"
        n = len(extra.get("keywords") or [])
        return f"Who shows up on Google's first page in {place} for {plural(n, 'keyword')}."
    where = "the dashboard's five markets together" if scope == "Worldwide" else (extra.get("country") or "one country")
    if kind_of(record) == "topics":
        n = len(extra.get("keywords") or [])
        return f"Sites ranking in Google for {plural(n, 'chosen keyword')}, in {where}."
    return f"Sites ranking for the same Google keywords as {target}, in {where}."


def latest_saved(records, domain, scope, location_code=None):
    """The newest saved competitor search on the client's keywords for this domain and scope (Country: in this
    country), or None."""
    domain = core.clean_domain(domain)
    for r in records:  # newest first
        extra = r.get("extra") or {}
        if core.clean_domain(extra.get("target")) != domain or extra.get("basis", "client") != "client":
            continue
        if scope == "Worldwide" and r.get("module") == "competitors_world":
            return r
        if scope == "Country" and r.get("module") == "competitors":
            task = (r.get("payload") or [{}])[0] or {}
            if location_code is None or task.get("location_code") == location_code:
                return r
    return None
