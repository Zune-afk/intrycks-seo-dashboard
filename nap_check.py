"""Name, address and phone (NAP) consistency for the Business Profile audit: the client's website and the directory
listings Google shows for the business, each compared with what the Business Profile says.

Cost on Live: one Google search for the business name and city (top 20 results) and up to 8 pages read with
DataForSEO's content parser. Pages that block automated reading are listed as not read, not as differences.
"""

import re
from concurrent.futures import ThreadPoolExecutor

import core

PATH_PAGE = "/v3/on_page/content_parsing/live"
PATH_SEARCH = "/v3/serp/google/organic/live/advanced"
SEARCH_DEPTH = 20
PAGE_PRICE = 0.00015      # one page read (DataForSEO pricing page, October 2026)
MAX_LISTINGS = 6
MAX_PAGES = 2 + MAX_LISTINGS  # the website's home and contact pages, then the listings
WORKERS = 4
ESTIMATE = core.SERP_LIVE_PAGE * SEARCH_DEPTH / 10 + PAGE_PRICE * MAX_PAGES

# Directories and review sites that show a business's name, address and phone. Subdomains count (m.yelp.com).
DIRECTORIES = {
    "yelp.com": "Yelp", "yelp.ca": "Yelp", "yelp.co.uk": "Yelp", "yelp.com.au": "Yelp", "yelp.ie": "Yelp",
    "facebook.com": "Facebook", "yellowpages.com": "Yellow Pages", "yellowpages.ca": "Yellow Pages",
    "yellowpages.com.au": "Yellow Pages", "yell.com": "Yell", "bbb.org": "BBB", "mapquest.com": "MapQuest",
    "foursquare.com": "Foursquare", "manta.com": "Manta", "superpages.com": "Superpages", "angi.com": "Angi",
    "nextdoor.com": "Nextdoor", "healthgrades.com": "Healthgrades", "zocdoc.com": "Zocdoc", "vitals.com": "Vitals",
    "webmd.com": "WebMD", "ratemds.com": "RateMDs", "chamberofcommerce.com": "Chamber of Commerce",
    "hotfrog.com": "Hotfrog", "hotfrog.co.uk": "Hotfrog", "merchantcircle.com": "MerchantCircle",
    "brownbook.net": "Brownbook", "n49.com": "n49", "local.com": "Local.com", "ezlocal.com": "EZlocal",
    "showmelocal.com": "ShowMeLocal", "dexknows.com": "DexKnows", "citysquares.com": "CitySquares",
    "alignable.com": "Alignable", "cybo.com": "Cybo", "tripadvisor.com": "Tripadvisor", "tripadvisor.ca": "Tripadvisor",
    "tripadvisor.co.uk": "Tripadvisor", "houzz.com": "Houzz", "thumbtack.com": "Thumbtack",
    "homeadvisor.com": "HomeAdvisor", "porch.com": "Porch", "birdeye.com": "Birdeye", "trustpilot.com": "Trustpilot",
    "avvo.com": "Avvo", "justia.com": "Justia", "findlaw.com": "FindLaw", "lawyers.com": "Lawyers.com",
    "martindale.com": "Martindale", "opentable.com": "OpenTable", "zillow.com": "Zillow", "realtor.com": "Realtor.com",
    "411.ca": "411.ca", "truelocal.com.au": "True Local", "thomsonlocal.com": "Thomson Local",
    "freeindex.co.uk": "FreeIndex", "192.com": "192.com",
}

# Words shortened the same way on both sides, so "4930 Excelsior Boulevard" matches "4930 Excelsior Blvd".
SHORT = {"street": "st", "saint": "st", "avenue": "ave", "boulevard": "blvd", "road": "rd", "drive": "dr",
         "lane": "ln", "court": "ct", "place": "pl", "parkway": "pkwy", "highway": "hwy", "suite": "ste",
         "circle": "cir", "square": "sq", "terrace": "ter", "trail": "trl", "mount": "mt", "fort": "ft",
         "north": "n", "south": "s", "east": "e", "west": "w", "northeast": "ne", "northwest": "nw",
         "southeast": "se", "southwest": "sw"}
DIRECTIONS = {"n", "s", "e", "w", "ne", "nw", "se", "sw"}
STREET_TYPES = {"st", "ave", "blvd", "rd", "dr", "ln", "ct", "pl", "pkwy", "hwy", "way", "cir", "sq", "ter", "trl"}
LEGAL = {"inc", "llc", "ltd", "pllc", "pc", "corp", "co", "limited", "incorporated", "company"}
FILLER = {"the", "and", "of", "a", "an"}
PHONE = re.compile(r"\+?\(?\d[\d\s().-]{7,18}\d")


def plain(text):
    """Lower case words, punctuation dropped and common address words shortened, for comparing text."""
    words = re.sub(r"[\W_]+", " ", str(text or "").lower().replace("&", " and ")).split()
    return " ".join(SHORT.get(w, w) for w in words)


def directory_of(domain):
    host = core.clean_domain(domain or "")
    return next((name for d, name in DIRECTORIES.items() if host == d or host.endswith("." + d)), None)


def name_words(name):
    """The words that identify a business name: no legal endings or filler."""
    return {w for w in plain(name).split() if w not in LEGAL and w not in FILLER}


def name_shown(name, text):
    words = plain(name).split()
    while words and words[-1] in LEGAL:
        words.pop()
    return bool(words) and f" {' '.join(words)} " in f" {plain(text)} "


def phone_digits(value):
    return re.sub(r"\D", "", str(value or "")).lstrip("0")


def same_phone(a, b):
    """True when two numbers are the same line, written either way: +1 952-555-0100 and (952) 555-0100."""
    a, b = phone_digits(a), phone_digits(b)
    short, long = sorted((a, b), key=len)
    return len(short) >= 7 and long.endswith(short)


def street_of(profile):
    """(house number, first street word) from the profile's address, or None for a service-area business."""
    line = (profile.get("address_info") or {}).get("address") or (profile.get("address") or "").split(",")[0]
    line = re.split(r"#|\b(?:suite|ste|unit|apt|floor)\b", line, flags=re.I)[0]
    words = plain(line).split()
    number = next((w for w in words if w[0].isdigit()), None)
    names = [w for w in words if w != number and w not in DIRECTIONS and w not in STREET_TYPES and not w.isdigit()]
    return (number, names[0]) if number and names else None


def street_shown(street, text):
    """The house number within two words of the street name, either order: 4930 Excelsior, or Vesivärava tn 50."""
    number, word = (re.escape(x) for x in street)
    return bool(re.search(rf"\b{number}( \S+){{0,2}} {word}\b|\b{word}( \S+){{0,2}} {number}\b", plain(text)))


def address_seen(texts, profile):
    """The first piece of the page that reads like a street address in the business's city or postcode."""
    info = profile.get("address_info") or {}
    near = [plain(x) for x in (info.get("city"), info.get("zip")) if x]
    for text in texts:
        flat = plain(text)
        if any(f" {n} " in f" {flat} " for n in near) and re.search(
                r"\b\d{1,6}( \S+){1,4} (" + "|".join(sorted(STREET_TYPES)) + r")\b", flat):
            return " ".join(str(text).split())[:120]
    return ""


def page_facts(content):
    """Every piece of text, every link and every phone number on a parsed page."""
    texts, links = [], []

    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key in ("comments", "ratings", "offers", "contacts"):
                    continue
                if key in ("text", "h_title", "main_title") and isinstance(value, str):
                    texts.append(value)
                elif key == "url" and isinstance(value, str):
                    links.append((value, node.get("anchor_text") or node.get("text") or ""))
                else:
                    walk(value)
        elif isinstance(node, list):
            for value in node:
                if isinstance(value, str):
                    texts.append(value)
                else:
                    walk(value)

    walk(content)
    found = list(((content.get("contacts") or {}).get("telephones")) or [])
    found += [url[4:] for url, _ in links if url.lower().startswith("tel:")]
    for text in texts:
        found += [m.group(0).strip() for m in PHONE.finditer(text) if 9 <= len(phone_digits(m.group(0))) <= 15]
    phones = []
    for p in found:
        if phone_digits(p) and not any(same_phone(p, q) for q in phones):
            phones.append(" ".join(str(p).split()))
    return {"texts": texts, "links": links, "phones": phones}


def compare(profile, facts):
    """How one page's name, address and phone line up with the profile: Matches, Differs or Not found."""
    text = " ".join(facts["texts"])
    want = profile.get("phone")
    phone = None
    if want:
        phone = ("Matches" if any(same_phone(want, p) for p in facts["phones"]) else
                 "Differs" if facts["phones"] else "Not found")
    street, address, seen = street_of(profile), None, ""
    if street:
        if street_shown(street, text):
            address = "Matches"
        else:
            seen = address_seen(facts["texts"], profile)
            address = "Differs" if seen else "Not found"
    return {"name": name_shown(profile.get("title"), text), "phone": phone, "address": address,
            "phones": facts["phones"][:4], "address_seen": seen}


def contact_page(home, links):
    """The website's contact page, from the links on its home page."""
    site = core.clean_domain(home)
    for url, anchor in links:
        if url.startswith("http") and core.clean_domain(url) == site and url.rstrip("/") != home.rstrip("/") and (
                "contact" in url.lower() or "contact" in str(anchor).lower()):
            return url
    return None


def find_listings(items, profile):
    """The business's own listings among the Google results: Google's "Find results on" box, and directory pages
    whose title carries the business name. One per site, the client's own website left out."""
    words = name_words(profile.get("title"))
    own = core.clean_domain(profile.get("domain") or profile.get("url") or "")
    out, sources = [], set()

    def add(url, title, source, domain=None):
        if not url or not words or not source or source in sources or core.domain_matches(domain or url, own):
            return
        if words <= set(plain(title).split()):
            sources.add(source)
            out.append({"url": url, "source": source})

    for item in core.fix_listings(items):  # the real site of each result, not Google's redirect
        if item.get("type") == "find_results_on":
            for el in item.get("items") or []:
                add(el.get("url"), el.get("title"), directory_of(el.get("domain")) or el.get("source") or el.get("domain"),
                    el.get("domain"))
        elif item.get("type") == "organic":
            add(item.get("url"), item.get("title"), directory_of(item.get("domain")), item.get("domain"))
    return out[:MAX_LISTINGS]


def read_page(url, host):
    """(facts, cost). facts["read"] is False, with why, when the page couldn't be read."""
    try:
        out = core.call_api(PATH_PAGE, [{"url": url}], host=host, timeout=60)
    except core.DataForSEOError as err:
        return {"read": False, "why": str(err)}, 0.0
    res = (out["result"] or [None])[0] or {}
    item = next((i for i in res.get("items") or [] if i), None) or {}
    code, content = item.get("status_code"), item.get("page_content")
    if not content or (isinstance(code, int) and code >= 400):
        return {"read": False, "why": f"The site answered with HTTP {code}" if code else "No readable content"}, \
            float(out["cost"] or 0)
    return {"read": True, **page_facts(content)}, float(out["cost"] or 0)


def run(profile, m, host):
    """Read the website and the directory listings, and compare each with the profile. Returns (part, cost, notes)."""
    city = (profile.get("address_info") or {}).get("city") or ""
    query = " ".join(x for x in (profile.get("title"), city) if x)
    home = profile.get("url")
    notes, cost, pages = [], 0.0, []

    def search():
        out = core.call_api(PATH_SEARCH, [{"keyword": query, "location_code": m["loc_code"],
                                           "language_code": m["lang_code"], "depth": SEARCH_DEPTH}], host=host)
        res = (out["result"] or [None])[0] or {}
        return [i for i in res.get("items") or [] if i], float(out["cost"] or 0)

    with ThreadPoolExecutor(WORKERS) as pool:
        first = pool.submit(read_page, home, host) if home else None
        found = pool.submit(search)
        listings, searched = [], True
        try:
            items, spent = found.result()
            cost += spent
            listings = find_listings(items, profile)
        except core.DataForSEOError as err:
            searched = False
            notes.append(f"The search for directory listings couldn't run: {err}")
        to_read = [("Listing", x["source"], x["url"]) for x in listings]
        if first:
            facts, spent = first.result()
            cost += spent
            pages.append(("Website", "Website", home, facts))
            extra = contact_page(home, facts.get("links") or []) if facts["read"] else None
            if extra:
                to_read.insert(0, ("Website", "Website", extra))
        reads = [pool.submit(read_page, url, host) for _, _, url in to_read]
        for (kind, source, url), job in zip(to_read, reads):
            facts, spent = job.result()
            cost += spent
            pages.append((kind, source, url, facts))
    rows = []
    for kind, source, url, facts in pages:
        row = {"kind": kind, "source": source, "url": url, "read": facts["read"], "why": facts.get("why", "")}
        if facts["read"]:
            row.update(compare(profile, facts))
        rows.append(row)
    return {"query": query, "searched": searched, "pages": rows}, cost, notes
