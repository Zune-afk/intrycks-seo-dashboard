"""Shared settings, the DataForSEO connection, saved results and small helpers."""

import hashlib
import json
import os
import re
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlunsplit

import requests
import streamlit as st

APP_DIR = Path(__file__).parent
# Tests point INTRYCKS_DATA_DIR at a temporary folder so they never touch real saved reports.
DATA_DIR = Path(os.environ.get("INTRYCKS_DATA_DIR") or APP_DIR)
SAVE_DIR = DATA_DIR / "saved_results"
LOCATION_DIR = DATA_DIR / "location_cache"

# Client demo mode: a client demo shortcut (desktop_app.py --demo) turns it on for a copy of one client's data. It
# can't be switched off from inside the dashboard: no balance, spending or Saved reports, Sandbox only, and nothing
# that costs credit is sent.
PRESENTER = os.environ.get("INTRYCKS_PRESENTER") == "1"
PAID_PARTS = ("task_post", "/live", "instant_pages", "content_parsing", "lighthouse", "page_screenshot")

LIVE_HOST = "api.dataforseo.com"
SANDBOX_HOST = "sandbox.dataforseo.com"

SANDBOX = "Sandbox"
LIVE = "Live"

COUNTRIES = {
    "United States": {"code": 2840, "iso": "us"},
    "Australia": {"code": 2036, "iso": "au"},
    "United Kingdom": {"code": 2826, "iso": "gb"},
    "Canada": {"code": 2124, "iso": "ca"},
    "New Zealand": {"code": 2554, "iso": "nz"},
}
LANGUAGES = {"English": "en", "Spanish": "es"}

SERP_FEATURE_NAMES = {
    "organic": "Organic results",
    "paid": "Ads",
    "local_pack": "Local pack",
    "map": "Map",
    "people_also_ask": "People also ask",
    "featured_snippet": "Featured snippet",
    "ai_overview": "AI overview",
    "knowledge_graph": "Knowledge panel",
    "images": "Images",
    "video": "Videos",
    "short_videos": "Short videos",
    "top_stories": "Top stories",
    "related_searches": "Related searches",
    "people_also_search": "People also search",
    "shopping": "Shopping",
    "popular_products": "Popular products",
    "discussions_and_forums": "Discussions and forums",
    "perspectives": "Perspectives",
    "twitter": "X posts",
    "faq": "FAQ",
    "carousel": "Carousel",
    "hotels_pack": "Hotels",
    "jobs": "Jobs",
    "answer_box": "Answer box",
}

GOOGLE_REDIRECT = re.compile(r"^[a-z]+:/+(www\.)?google\.[a-z.]+/goto\b", re.I)


def listing_domain(item):
    """The site a Google result belongs to. DataForSEO's replies can give a result's address as a Google redirect
    (google.com/goto?url=...) with google.com as its domain (seen from November 2026); the site is then only in the
    breadcrumb Google shows above the title, like "https:" + "/" * 2 + "gwhdental.com.au \u203a other-services".
    None when it isn't given (a map pack listing behind a redirect)."""
    if not GOOGLE_REDIRECT.match(str(item.get("url") or "")):
        return clean_domain(item.get("domain")) or None
    site = clean_domain(str(item.get("breadcrumb") or "").split("\u203a")[0].strip())
    if valid_domain(site):
        return site
    # Social pages show a follower count instead ("80+ followers"); their name starts with the platform
    platform = str(item.get("website_name") or "").split("\u00b7")[0].strip().lower()
    return PLATFORM_SITES.get(platform)


PLATFORM_SITES = {"facebook": "facebook.com", "instagram": "instagram.com", "linkedin": "linkedin.com",
                  "youtube": "youtube.com", "tiktok": "tiktok.com", "x": "x.com", "twitter": "x.com",
                  "pinterest": "pinterest.com", "reddit": "reddit.com", "yelp": "yelp.com"}


def fix_listings(items):
    """Copies of a results page's items with each one's real site as its domain (see listing_domain), nested
    items included."""
    out = []
    for item in items or []:
        if not isinstance(item, dict):  # related searches are plain text
            if item:
                out.append(item)
            continue
        item = {**item, "domain": listing_domain(item)}
        if isinstance(item.get("items"), list):
            item["items"] = fix_listings(item["items"])
        out.append(item)
    return out


def web_listings(items):
    """(position, item) for each featured snippet and organic result on a results page, in page order, numbered the
    way Google counts its web listings. Since January 2020 Google counts a featured snippet as one of the page's
    listings and doesn't repeat that page below it, so the snippet is position 1 and the organic results after it
    move down one, as in Search Console. DataForSEO numbers organic results without the snippet (rank_group)."""
    out, snippets, organic = [], 0, 0
    for item in items or []:
        kind = (item or {}).get("type")
        if kind == "featured_snippet":
            snippets += 1
            position = (out[-1][0] if out else 0) + 1
        elif kind == "organic":
            organic += 1
            position = (item.get("rank_group") or organic) + snippets
        else:
            continue
        out.append((position, item))
    return out


POSITION_BUCKETS = [
    ("1", "pos_1"), ("2-3", "pos_2_3"), ("4-10", "pos_4_10"), ("11-20", "pos_11_20"),
    ("21-30", "pos_21_30"), ("31-40", "pos_31_40"), ("41-50", "pos_41_50"), ("51-60", "pos_51_60"),
    ("61-70", "pos_61_70"), ("71-80", "pos_71_80"), ("81-90", "pos_81_90"), ("91-100", "pos_91_100"),
]


# ---------------------------------------------------------------------------
# Market (country and language) shared by every page
# ---------------------------------------------------------------------------

def market():
    country = st.session_state.get("country") or "United States"
    language = st.session_state.get("language") or "English"
    if country not in COUNTRIES:
        country = "United States"
    if language not in LANGUAGES:
        language = "English"
    return {
        "country": country,
        "language": language,
        "loc_code": COUNTRIES[country]["code"],
        "lang_code": LANGUAGES[language],
        "iso": COUNTRIES[country]["iso"],
    }


def is_live():
    return not PRESENTER and st.session_state.get("mode") == LIVE


def show_costs():
    """False in a client demo: what searches cost stays off screen."""
    return not PRESENTER


def demo_guard(path, host):
    """In a client demo, nothing that costs credit reaches DataForSEO, whatever the screen asked for. Collecting
    finished results and free lookups still work."""
    if PRESENTER and host == LIVE_HOST and any(part in path for part in PAID_PARTS):
        raise DataForSEOError("This is a client demo, so searches that use credit are switched off. "
                              "Searches here use free sample data.")


# ---------------------------------------------------------------------------
# DataForSEO connection
# ---------------------------------------------------------------------------

class DataForSEOError(Exception):
    def __init__(self, message, auth_problem=False, code=None):
        super().__init__(message)
        self.auth_problem = auth_problem
        self.code = code


# DataForSEO's own temporary faults (5xxxx) aren't charged, so every request gets one more try after this
# many seconds. Timeouts aren't retried: DataForSEO may already have run, and charged, the request.
RETRY_WAIT = 2


def is_temporary(code):
    return isinstance(code, int) and 50000 <= code < 60000


def retry_once(send):
    """Run a request, and run it once more if DataForSEO reports a temporary fault on their side."""
    try:
        return send()
    except DataForSEOError as err:
        if not is_temporary(err.code):
            raise
    time.sleep(RETRY_WAIT)
    return send()


AUTH_MESSAGE = (
    "DataForSEO didn't accept your login. Open the .streamlit folder, check secrets.toml, "
    "and make sure you pasted the API login and API password from the API Access page. "
    "The API password is different from the password you sign in with."
)


def api_url(host, path):
    return urlunsplit(("https", host, path, "", ""))


def get_credentials():
    try:
        login = str(st.secrets["dataforseo"]["login"]).strip()
        password = str(st.secrets["dataforseo"]["password"]).strip()
    except Exception:
        return None
    if not login or not password or login.startswith("paste ") or password.startswith("paste "):
        return None
    return login, password


def explain_error(code, message):
    message = message or "No details were given."
    if code == 40100:
        return AUTH_MESSAGE
    if code == 40101:
        return ("Google returned an error for this search, even after DataForSEO retried it. "
                "Wait a few minutes and try again.")
    if code == 40102:
        return "Google returned no results for this search."
    if code == 40103:
        return "DataForSEO couldn't finish this task. Try again in a minute."
    if is_temporary(code):
        return (f"DataForSEO had a temporary problem on their side (error {code}: {message}), and it happened again "
                "when the dashboard tried a second time. Requests that fail this way aren't charged. "
                "Wait a minute and try again.")
    if code in (40200, 40210):
        return ("Your DataForSEO balance is too low for this request. Switch to Sandbox to keep testing "
                f"for free, or add funds in your DataForSEO account. (DataForSEO said: {message})")
    if code == 40202:
        return "DataForSEO is limiting how fast requests can be sent. Wait a minute and try again."
    if code in (40204, 40205):
        return f"This part of DataForSEO isn't active on your account yet. DataForSEO said: {message}"
    if code == 40501:
        return f"DataForSEO didn't accept one of the settings. DataForSEO said: {message}"
    return f"DataForSEO returned an error ({code}). DataForSEO said: {message}"


def call_api(path, payload=None, host=LIVE_HOST, method="POST", timeout=120):
    """Send one request and return {"result": [...], "cost": float}. Temporary DataForSEO faults get one retry."""
    return retry_once(lambda: _call_api_once(path, payload, host, method, timeout))


def call_api_batch(path, payload=None, host=LIVE_HOST, method="POST"):
    """Like call_api, but returns every task (for batched task_post calls and tasks_ready). Task errors are left
    for the caller to read from each task's status_code."""
    return retry_once(lambda: _call_api_batch_once(path, payload, host, method))


def _call_api_once(path, payload, host, method, timeout):
    demo_guard(path, host)
    creds = get_credentials()
    if creds is None:
        raise DataForSEOError(AUTH_MESSAGE, auth_problem=True)
    url = api_url(host, path)
    try:
        if method == "GET":
            resp = requests.get(url, auth=creds, timeout=timeout)
        else:
            resp = requests.post(url, auth=creds, json=payload, timeout=timeout)
    except requests.exceptions.Timeout:
        raise DataForSEOError("DataForSEO took too long to answer. Try again, or ask for fewer rows.", code="timeout")
    except requests.exceptions.RequestException:
        raise DataForSEOError("Couldn't reach DataForSEO. Check your internet connection and try again.")

    if resp.status_code == 401:
        raise DataForSEOError(AUTH_MESSAGE, auth_problem=True)
    try:
        body = resp.json()
    except ValueError:
        raise DataForSEOError(f"DataForSEO sent a reply this dashboard couldn't read (HTTP {resp.status_code}).")

    top_code = body.get("status_code")
    if top_code != 20000:
        raise DataForSEOError(explain_error(top_code, body.get("status_message")),
                              auth_problem=top_code == 40100, code=top_code)
    if host == LIVE_HOST:
        log_spend(body.get("cost"), path)  # a task that failed can still be charged
    tasks = body.get("tasks") or []
    if not tasks:
        raise DataForSEOError("DataForSEO answered, but the reply had no data in it.")
    task = tasks[0]
    if task.get("status_code") == 40102:
        return {"result": [], "cost": float(body.get("cost") or task.get("cost") or 0), "task_id": task.get("id")}
    if task.get("status_code") not in (20000, 20100):
        raise DataForSEOError(explain_error(task.get("status_code"), task.get("status_message")),
                              code=task.get("status_code"))
    cost = body.get("cost")
    if cost is None:
        cost = task.get("cost")
    return {"result": task.get("result") or [], "cost": float(cost or 0), "task_id": task.get("id")}


def _call_api_batch_once(path, payload, host, method):
    demo_guard(path, host)
    creds = get_credentials()
    if creds is None:
        raise DataForSEOError(AUTH_MESSAGE, auth_problem=True)
    url = api_url(host, path)
    try:
        if method == "GET":
            resp = requests.get(url, auth=creds, timeout=120)
        else:
            resp = requests.post(url, auth=creds, json=payload, timeout=120)
    except requests.exceptions.Timeout:
        raise DataForSEOError("DataForSEO took too long to answer. Try again in a moment.", code="timeout")
    except requests.exceptions.RequestException:
        raise DataForSEOError("Couldn't reach DataForSEO. Check your internet connection and try again.")
    if resp.status_code == 401:
        raise DataForSEOError(AUTH_MESSAGE, auth_problem=True)
    try:
        body = resp.json()
    except ValueError:
        raise DataForSEOError(f"DataForSEO sent a reply this dashboard couldn't read (HTTP {resp.status_code}).")
    top_code = body.get("status_code")
    if top_code != 20000:
        raise DataForSEOError(explain_error(top_code, body.get("status_message")),
                              auth_problem=top_code == 40100, code=top_code)
    if host == LIVE_HOST:
        log_spend(body.get("cost"), path)
    return {"tasks": body.get("tasks") or [], "cost": float(body.get("cost") or 0)}


# DataForSEO's new estimated traffic (ETV) becomes the default for every account on 1 November 2026: it allows for
# AI Overviews, featured snippets, ads and search intent, so the same site's traffic and traffic value change on that
# day without anything real changing. Endpoints returning past months keep the earlier estimate.
# Source: dataforseo.com/update/new-etv-calculation-in-dataforseo-labs-api
ETV_SWITCH = date(2026, 11, 1)


def etv_model(when):
    """Which estimate numbers fetched then use: "new" on or after the switch, "earlier" before it. when: a date, or
    ISO text."""
    if isinstance(when, str):
        try:
            when = date.fromisoformat(when[:10])
        except ValueError:
            return None
    if isinstance(when, datetime):
        when = when.date()
    return None if when is None else ("new" if when >= ETV_SWITCH else "earlier")


# Prices for the cost estimates, checked against DataForSEO's pricing pages (October 2026).
LABS_TASK = 0.012        # DataForSEO Labs: per request...
LABS_ITEM = 0.00012      # ...plus per keyword or domain returned
SERP_LIVE_PAGE = 0.002   # Google results in Live mode, per 10 results


def labs_estimate(rows):
    return LABS_TASK + LABS_ITEM * rows


def money(value):
    return f"${value:,.2f}" if value >= 0.01 else f"${value:.4f}"


def funds_problem(estimate, balance, live):
    """Why a request can't run on this balance, or None. An unknown balance never blocks."""
    if not live or not estimate or balance is None or estimate <= balance:
        return None
    # The amount left isn't shown: the dashboard shows each person what they used, not the account's balance
    return (f"This would cost about ${estimate:.4f}, which is more than the credit left on the DataForSEO account. "
            "Add funds at app.dataforseo.com, or switch to Sandbox to keep working for free.")


def short_of_funds(estimate):
    """Check a Live request's estimated cost against the balance shown in the sidebar."""
    return funds_problem(estimate, st.session_state.get("balance"), is_live())


def require_funds(estimate):
    problem = short_of_funds(estimate)
    if problem:
        raise DataForSEOError(problem, code="balance")


def get_balance(force=False):
    if force or "balance" not in st.session_state:
        out = call_api("/v3/appendix/user_data", host=LIVE_HOST, method="GET")
        result = out["result"][0] if out["result"] else {}
        st.session_state.balance = (result.get("money") or {}).get("balance")
    return st.session_state.balance


# ---------------------------------------------------------------------------
# Saved results: every live search is saved so reopening it costs nothing
# ---------------------------------------------------------------------------

def request_key(path, payload):
    raw = json.dumps({"path": path, "payload": payload}, sort_keys=True)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def load_saved(key):
    file = SAVE_DIR / f"{key}.json"
    if file.exists():
        try:
            return json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
    return None


def save_record(record):
    SAVE_DIR.mkdir(exist_ok=True)
    (SAVE_DIR / f"{record['key']}.json").write_text(json.dumps(record), encoding="utf-8")


INTERNAL_PREFIXES = ("sa_", "ta_", "lg_", "sc_")


# Saved records already read, by file name: (modified time, size, record). Daily rank checks add a file per client
# per day, so pages re-read only the files that changed. Code that changes a record saves it, which changes the file.
_SAVED_CACHE = {}


def list_saved(include_internal=False):
    if not SAVE_DIR.exists():
        return []
    records, seen = [], set()
    for entry in os.scandir(SAVE_DIR):
        if not entry.name.endswith(".json"):
            continue
        seen.add(entry.name)
        try:
            stat = entry.stat()
            cached = _SAVED_CACHE.get(entry.name)
            if cached and cached[:2] == (stat.st_mtime_ns, stat.st_size):
                record = cached[2]
            else:
                record = json.loads(Path(entry.path).read_text(encoding="utf-8"))
                _SAVED_CACHE[entry.name] = (stat.st_mtime_ns, stat.st_size, record)
        except (OSError, ValueError):
            continue
        if not include_internal and str(record.get("module", "")).startswith(INTERNAL_PREFIXES):
            continue
        records.append(record)
    for name in [n for n in _SAVED_CACHE if n not in seen]:
        del _SAVED_CACHE[name]
    return sorted(records, key=lambda r: r.get("created", ""), reverse=True)


STATE_FILE = DATA_DIR / "app_state.json"  # the sidebar's switches, kept between visits and restarts (not in Git)


def load_app_state():
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_app_state(**changes):
    state = {**load_app_state(), **changes}
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state), encoding="utf-8")


def remember_switches():
    """Keep the Data source and Fetch fresh data switches, so a reload or a restart opens the way they were left."""
    save_app_state(mode=st.session_state.get("mode"), fresh=bool(st.session_state.get("fresh")))


SPEND_FILE = DATA_DIR / "spend_log.jsonl"  # every Live charge as DataForSEO reported it, one line each (not in Git)
_SPEND_LOCK = threading.Lock()


def log_spend(cost, what):
    """Add a Live charge to the spending log the moment DataForSEO reports it. Saved results can be replaced when a
    search is run again, so they can't be the record of what was spent. A crawl's refund is a negative charge."""
    cost = float(cost or 0)
    if not cost:
        return
    now = datetime.now().isoformat(timespec="seconds")
    with _SPEND_LOCK:
        SPEND_FILE.parent.mkdir(parents=True, exist_ok=True)
        lines = [] if SPEND_FILE.exists() else [json.dumps({"started": now})]
        lines.append(json.dumps({"time": now, "cost": round(cost, 6), "what": what}))
        with open(SPEND_FILE, "a", encoding="utf-8") as log:
            log.write("".join(line + "\n" for line in lines))


def spend_entries():
    try:
        text = SPEND_FILE.read_text(encoding="utf-8")
    except OSError:
        return []
    out = []
    for line in text.splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def ledger_started(entries=None):
    """When the spending log began (None before the first Live charge was logged)."""
    entries = spend_entries() if entries is None else entries
    return next((e["started"] for e in entries if e.get("started")), None)


# What a charge was for, by the start of its DataForSEO address (first match wins), or by the saved record's module
SPEND_KINDS = [("/v3/serp/google/maps", "Google Maps"), ("/v3/serp/google/local_finder", "Google Maps"),
               ("/v3/serp/", "Google results"), ("/v3/business_data/", "Business profiles"),
               ("/v3/on_page/", "Site crawls"), ("/v3/backlinks/", "Backlinks"),
               ("/v3/dataforseo_labs/", "Keyword and domain data"), ("/v3/keywords_data/", "Keyword and domain data"),
               ("/v3/domain_analytics/", "Technology lookups")]
MODULE_KINDS = {"technical": "Site crawls", "localgrid": "Google Maps", "gbp": "Business profiles",
                "rank_check": "Google results", "comp_local": "Google results", "client_refresh": "Projects refresh",
                "prospects": "Prospecting"}


def spend_kind(path=None, module=None):
    for start, kind in SPEND_KINDS:
        if str(path or "").startswith(start):
            return kind
    return MODULE_KINDS.get(module, "Other")


def spend_rows(records=None, entries=None):
    """Every Live charge as (day, what it was for, cost): the spending log, and before the log began, the saved
    records (a site audit through its sections, each saved on its own; a crawl at what it was charged once
    finished, as DataForSEO refunds pages that weren't crawled)."""
    entries = spend_entries() if entries is None else entries
    records = list_saved(include_internal=True) if records is None else records
    started = ledger_started(entries)
    rows = [((e.get("time") or "")[:10], spend_kind(e.get("what")), float(e.get("cost") or 0))
            for e in entries if e.get("time")]
    rows += [((r.get("created") or "")[:10], spend_kind(r.get("path"), r.get("module")), float(r.get("cost") or 0))
             for r in records
             if r.get("mode") == "live" and r.get("module") != "site_audit"
             and (started is None or (r.get("created") or "") < started)]
    return rows


def spent_on(day=None, records=None, entries=None):
    """Live credit spent on a day (today by default), on this computer."""
    day = (day or datetime.now().date()).isoformat()
    return round(sum(cost for d, _, cost in spend_rows(records, entries) if d == day), 6)


def usage(days=30, today=None, records=None, entries=None):
    """Live credit used on this computer over the last days (today included): the total, today, each day and what
    it was for. Each person's copy keeps its own spending log, so this is their own usage."""
    today = today or datetime.now().date()
    first = (today - timedelta(days=days - 1)).isoformat()
    rows = [r for r in spend_rows(records, entries) if first <= r[0] <= today.isoformat()]
    by_kind, by_day = {}, {}
    for day, kind, cost in rows:
        by_kind[kind] = by_kind.get(kind, 0) + cost
        by_day[day] = by_day.get(day, 0) + cost
    return {"total": round(sum(c for _, _, c in rows), 6), "today": round(by_day.get(today.isoformat(), 0), 6),
            "by_kind": {k: round(v, 6) for k, v in sorted(by_kind.items(), key=lambda kv: -kv[1]) if round(v, 6)},
            "by_day": {d: round(v, 6) for d, v in sorted(by_day.items())}, "first": first}


def url_for(domain_or_url, path="/"):
    """A full https address for a domain, without typing the scheme separator by hand."""
    value = (domain_or_url or "").strip()
    if value.lower().startswith(("http:", "https:")):
        return value
    return urlunsplit(("https", value.strip("/"), path, "", ""))


def fresh_enough(record, max_age_days=None):
    """True when a saved record may be reused: always, or when it's younger than max_age_days."""
    if not max_age_days:
        return True
    try:
        return datetime.now() - datetime.fromisoformat(record["created"]) < timedelta(days=max_age_days)
    except (KeyError, TypeError, ValueError):
        return False


def run_query(module, label, path, payload, estimate=None, max_age_days=None):
    """Run a request in the current mode. Returns (record, how): how is live, saved or sandbox.
    A Live request whose estimate is more than the balance is stopped before anything is spent. max_age_days: a
    saved copy older than this is fetched again (None: a saved copy is always reused)."""
    key = request_key(path, payload)
    base = {"key": key, "module": module, "label": label, "path": path, "payload": payload}
    if is_live():
        if not st.session_state.get("fresh"):
            saved = load_saved(key)
            if saved and fresh_enough(saved, max_age_days):
                return saved, "saved"
        require_funds(estimate)
        out = call_api(path, payload, host=LIVE_HOST)
        record = {**base, "mode": "live", "created": datetime.now().isoformat(timespec="seconds"),
                  "cost": out["cost"], "result": out["result"]}
        save_record(record)
        st.session_state.spent = st.session_state.get("spent", 0.0) + out["cost"]
        st.session_state.pop("balance", None)
        st.session_state.needs_rerun = True
        return record, "live"
    out = call_api(path, payload, host=SANDBOX_HOST)
    record = {**base, "mode": "sandbox", "created": datetime.now().isoformat(timespec="seconds"),
              "cost": 0.0, "result": out["result"]}
    return record, "sandbox"


def run_tasks(module, label, path, payload, estimate=None):
    """Like run_query, for several tasks that each need a request of their own (one per country, say). The replies
    are kept together in the record's result, in the order sent. A task that fails is noted in the record's
    problems and the rest still run; if every one fails, the first error is raised."""
    key = request_key(path, payload)
    base = {"key": key, "module": module, "label": label, "path": path, "payload": payload}
    live = is_live()
    if live and not st.session_state.get("fresh"):
        saved = load_saved(key)
        if saved:
            return saved, "saved"
    if live:
        require_funds(estimate)
    results, cost, problems, first_error = [], 0.0, [], None
    for task in payload:
        try:
            out = call_api(path, [task], host=LIVE_HOST if live else SANDBOX_HOST)
        except DataForSEOError as err:
            if err.auth_problem:
                raise
            first_error = first_error or err
            problems.append(str(err))
            continue
        results.extend(out["result"] or [])
        cost += out["cost"]
    if not results and first_error:
        raise first_error
    record = {**base, "mode": "live" if live else "sandbox", "created": datetime.now().isoformat(timespec="seconds"),
              "cost": round(cost, 6), "result": results, "problems": problems}
    if live:
        save_record(record)
        st.session_state.spent = st.session_state.get("spent", 0.0) + cost
        st.session_state.pop("balance", None)
        st.session_state.needs_rerun = True
    return record, "live" if live else "sandbox"


def execute(slot, module, label, path, payload, extra=None, estimate=None, runner=None):
    """Run a query and keep the result for a page slot. Returns True on success. runner: run_tasks for several
    tasks sent one by one (run_query by default)."""
    try:
        with st.spinner("Getting data from DataForSEO..."):
            record, how = (runner or run_query)(module, label, path, payload, estimate=estimate)
    except DataForSEOError as err:
        st.session_state[f"error_{slot}"] = str(err)
        st.session_state.pop(f"record_{slot}", None)
        return False
    st.session_state.pop(f"error_{slot}", None)
    if extra:
        record = {**record, "extra": {**(record.get("extra") or {}), **extra}}
        if how == "live":
            save_record(record)
    st.session_state[f"record_{slot}"] = record
    st.session_state[f"how_{slot}"] = how
    if how == "saved":
        queue_toast("Opened your saved copy. No credit used.", ":material/bookmark:")
    elif how == "live":
        queue_toast(f"Done. Cost ${record['cost']:.4f}, saved to your library.", ":material/check_circle:")
    return True


def queue_toast(text, icon=None):
    st.session_state.setdefault("toasts", []).append((text, icon))


def show_queued_toasts():
    for text, icon in st.session_state.pop("toasts", []):
        st.toast(text, icon=icon)


# ---------------------------------------------------------------------------
# Google locations (cities and regions): downloaded once per country, kept on this computer. Free.
# ---------------------------------------------------------------------------

def saved_locations(iso):
    try:
        return json.loads((LOCATION_DIR / f"{iso}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def download_locations(iso):
    out = call_api(f"/v3/serp/google/locations/{iso}", host=LIVE_HOST, method="GET")
    places = [{"name": r.get("location_name"), "code": r.get("location_code"), "type": r.get("location_type") or "Location"}
              for r in out["result"] if r and r.get("location_name")]
    LOCATION_DIR.mkdir(parents=True, exist_ok=True)
    (LOCATION_DIR / f"{iso}.json").write_text(json.dumps(places), encoding="utf-8")
    return places


def place_words(text):
    """A place name for matching: lower case, with St and St. read as Saint (Google lists St. Louis Park)."""
    text = " " + " ".join((text or "").lower().replace(",", ", ").split())
    return text.replace(" st. ", " saint ").replace(" st ", " saint ").strip()


def match_locations(places, query, limit=60):
    needle = place_words(query)
    return [p for p in places or [] if needle and needle in place_words(p["name"])][:limit]


def location_label(place):
    return f"{place['name'].replace(',', ', ')} ({place['type']})"


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

DOMAIN = re.compile(r"^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+([a-z]{2,63}|xn--[a-z0-9-]{2,59})$")


def valid_domain(value):
    """True for something shaped like a domain (yourclient.com, shop.client.co.uk), checked before any paid
    request: DataForSEO can charge for a request it then can't run ("not a domain" was charged $0.12)."""
    value = clean_domain(value)
    try:
        value = value.encode("idna").decode("ascii")  # domains in other alphabets, like münchen.de
    except UnicodeError:
        return False
    return bool(DOMAIN.match(value))


DOMAIN_HINT = "That doesn't look like a domain. Type one like yourclient.com, with no spaces."


def clean_domain(value):
    value = (value or "").strip().lower()
    value = re.sub(r"^[a-z]+:/+", "", value)
    value = value.split("/")[0].split("?")[0]
    if value.startswith("www."):
        value = value[4:]
    return value


def domain_matches(domain, target):
    domain = clean_domain(domain)
    target = clean_domain(target)
    return bool(target) and (domain == target or domain.endswith("." + target))


def format_date(iso_value):
    try:
        return datetime.fromisoformat(iso_value).strftime("%d %b %Y, %H:%M")
    except (TypeError, ValueError):
        return "an earlier date"


NA = "n/a"


def fmt_int(value):
    if value is None:
        return NA
    try:
        return f"{int(round(float(value))):,}"
    except (TypeError, ValueError):
        return NA


def fmt_compact(value):
    if value is None:
        return NA
    value = float(value)
    for limit, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(value) >= limit:
            text = f"{value / limit:.1f}".rstrip("0").rstrip(".")
            return f"{text}{suffix}"
    return f"{value:,.0f}"


def fmt_money(value):
    if value is None:
        return NA
    return f"${float(value):,.0f}"


def first_result(record):
    result = record.get("result") or []
    return result[0] if result and result[0] else {}


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", (text or "export").lower()).strip("-")[:60] or "export"


def csv_bytes(df):
    out = df.copy()
    for col in out.columns:
        if out[col].apply(lambda v: isinstance(v, list)).any():
            out[col] = out[col].apply(lambda v: ", ".join(str(x) for x in v) if isinstance(v, list) else v)
    return out.to_csv(index=False).encode("utf-8-sig")
