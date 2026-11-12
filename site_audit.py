"""Site audit: an SEO health check of a whole domain, built from modules you choose.

Each module is one or two DataForSEO requests. Live requests are saved one by one, so running the
audit again (or adding a module later) only pays for what hasn't been fetched before, unless Fetch fresh data is on.
"""

import html
import json
import math
import re
from datetime import date, datetime

import altair as alt
import pandas as pd
import streamlit as st

import clients as cl
import competitor_engine as ce
import competitor_report
import core
import keyword_engine as ke
import renderers
import ui


def months_ago(n):
    today = date.today()
    year, month = today.year, today.month - n
    while month <= 0:
        month += 12
        year -= 1
    return date(year, month, 1).isoformat()


MODULES = {
    "overview": {"label": "Visibility snapshot", "group": "Search visibility", "est": 0.012, "required": True,
                 "help": "Estimated traffic, ranking keywords, where they rank and recent movement."},
    # DataForSEO charges Labs' history endpoint ten times the usual rate: $0.12 a request plus $0.0012 a month
    # (13 months: $0.1356, as the saved audits show)
    "history": {"label": "Traffic history", "group": "Search visibility", "est": 0.136,
                "help": "Twelve months of estimated traffic and ranking keywords."},
    "pages": {"label": "Top pages", "group": "Search visibility", "est": 0.015,
              "help": "The pages that earn the most estimated organic traffic."},
    "keywords": {"label": "Top keywords", "group": "Search visibility", "est": 0.024,
                 "help": "The 100 keywords sending the most traffic, with intent and the ranking page."},
    "competitors": {"label": "Competitors", "group": "Search visibility", "est": 0.016,
                    "help": "The sites that really compete with this one: shared keywords weighed against each "
                            "site's size, with giant sites and directories left out."},
    "backlinks": {"label": "Backlink profile", "group": "Links", "est": 0.048,
                  "help": "Domain rank, referring domains (and how many are left once spam is taken out), link "
                          "types, countries and spam score."},
    "refdomains": {"label": "Top linking sites and anchors", "group": "Links", "est": 0.05,
                   "help": "The strongest referring domains and the most used anchor text."},
    "linkgrowth": {"label": "Link growth", "group": "Links", "est": 0.025,
                   "help": "New and lost referring domains, month by month, over a year."},
    # Whois overview: $0.12 a request plus $0.0012 for the one domain ($0.1212, as saved); technologies: listed at
    # $0.01 or $0.012 plus $0.0012, the higher one counted
    "tech": {"label": "Technology and domain facts", "group": "Site facts", "est": 0.135,
             "help": "CMS, analytics and tools found on the site, plus registration and expiry dates."},
}
PRESETS = {
    "Quick check": ["overview", "history", "pages", "keywords"],
    "Standard": ["overview", "history", "pages", "keywords", "competitors", "backlinks"],
    "Full audit": list(MODULES),
}
SIGNAL_STYLE = {
    "Risk": (ui.BAD, ui.BAD_SOFT),
    "Watch": (ui.WARN, ui.WARN_SOFT),
    "Opportunity": (ui.ACCENT_HOVER, ui.ACCENT_SOFT),
    "Strength": (ui.GOOD, ui.GOOD_SOFT),
    "Note": (ui.INK_3, ui.FILL),
}


# Modules with more than one request, priced request by request, so a module that's partly saved only counts the
# part still to fetch
PART_EST = {"backlinks": {"main": 0.024, "clean": 0.024}, "refdomains": {"domains": 0.025, "anchors": 0.025},
            "tech": {"tech": 0.0132, "whois": 0.1218}}
SPAM_SCORE = 30  # DataForSEO's spam score from which a linking domain counts as spam (0 to 100)


def estimate(selected):
    return sum(MODULES[m]["est"] for m in selected if m in MODULES)


def requests_for(module, domain, m):
    loc = {"location_code": m["loc_code"], "language_code": m["lang_code"]}
    labs = "/v3/dataforseo_labs/google"
    if module == "overview":
        return {"main": (f"{labs}/domain_rank_overview/live", [{"target": domain, **loc}])}
    if module == "history":
        return {"main": (f"{labs}/historical_rank_overview/live",
                         [{"target": domain, **loc, "date_from": months_ago(12)}])}
    if module == "pages":
        return {"main": (f"{labs}/relevant_pages/live",
                         [{"target": domain, **loc, "limit": 25, "order_by": ["metrics.organic.etv,desc"]}])}
    if module == "keywords":
        return {"main": (f"{labs}/ranked_keywords/live",
                         [{"target": domain, **loc, "limit": 100, "item_types": ["organic"],
                           "order_by": ["ranked_serp_element.serp_item.etv,desc"]}])}
    if module == "competitors":
        return {"main": (f"{labs}/competitors_domain/live",
                         [ce.overlap_task(domain, loc["location_code"], loc["language_code"], limit=30)])}
    if module == "backlinks":
        return {"main": ("/v3/backlinks/summary/live",
                         [{"target": domain, "include_subdomains": True, "rank_scale": "one_hundred"}]),
                # How many linking domains are left once spam is taken out: its total_count, for one row
                "clean": ("/v3/backlinks/referring_domains/live",
                          [{"target": domain, "limit": 1, "rank_scale": "one_hundred",
                            "filters": [["backlinks_spam_score", "<", SPAM_SCORE]]}])}
    if module == "refdomains":
        return {
            "domains": ("/v3/backlinks/referring_domains/live",
                        [{"target": domain, "limit": 20, "order_by": ["rank,desc"], "rank_scale": "one_hundred",
                          "exclude_internal_backlinks": True}]),
            "anchors": ("/v3/backlinks/anchors/live",
                        [{"target": domain, "limit": 20, "order_by": ["referring_domains,desc"]}]),
        }
    if module == "linkgrowth":
        return {"main": ("/v3/backlinks/history/live",
                         [{"target": domain, "date_from": months_ago(12), "rank_scale": "one_hundred"}])}
    if module == "tech":
        return {
            "tech": ("/v3/domain_analytics/technologies/domain_technologies/live", [{"target": domain}]),
            "whois": ("/v3/domain_analytics/whois/overview/live",
                      [{"filters": [["domain", "=", domain]], "limit": 1}]),
        }
    return {}


def unfetched_estimate(domain, selected, m):
    """What a Live audit would still cost: sections already saved are free unless Fetch fresh data is on."""
    fresh = st.session_state.get("fresh")
    total = 0.0
    for mod in selected:
        for sub, (path, payload) in requests_for(mod, domain, m).items():
            if fresh or not core.load_saved(core.request_key(path, payload)):
                total += PART_EST.get(mod, {}).get(sub, MODULES[mod]["est"])
    return total


def saved_sections(domain, selected, m):
    """The modules whose every request is already saved, so they reopen for free (unless Fetch fresh data is on)."""
    if st.session_state.get("fresh"):
        return []
    return [mod for mod in selected
            if all(core.load_saved(core.request_key(path, payload)) for path, payload in requests_for(mod, domain, m).values())]


def matching_audit(domain, selected, m, fetched):
    """The saved audit made from exactly these section copies, so reopening it shows that audit (its date and cost)
    instead of saving a new one over it."""
    for r in core.list_saved():  # newest first
        extra = r.get("extra") or {}
        if (r.get("module") == "site_audit" and extra.get("domain") == domain and extra.get("country") == m["country"]
                and extra.get("language") == m["language"] and sorted(extra.get("modules") or []) == sorted(selected)
                and r.get("fetched") == fetched):
            return r
    return None


def run_site_audit(domain, selected, m, job=None):
    """Fetch the chosen sections and put the audit together. job: this run's progress, kept in the session, so a
    page rerun part way through carries on without paying again for the sections it already fetched."""
    if not core.valid_domain(domain):
        st.session_state.error_sa = core.DOMAIN_HINT
        return None
    job = {} if job is None else job
    already = job.setdefault("done", {})  # request key: fetched (and paid for) earlier in this run
    if not job.get("checked"):
        # Checked once up front, so an audit never stops halfway for lack of credit.
        problem = core.short_of_funds(unfetched_estimate(domain, selected, m))
        if problem:
            st.session_state.error_sa = problem
            return None
        job["checked"] = True
    parts, errors, cost, hows, fetched = {}, {}, 0.0, set(), {}
    with st.status(f"Auditing {domain}: {len(selected)} sections", expanded=True) as status:
        for mod in [x for x in MODULES if x in selected]:
            st.write(f"{MODULES[mod]['label']}...")
            parts[mod] = {}
            for sub, (path, payload) in requests_for(mod, domain, m).items():
                key = core.request_key(path, payload)
                rec = core.load_saved(key) if key in already else None
                if rec:
                    how = "live"
                else:
                    try:
                        rec, how = core.run_query(f"sa_{mod}", f"{MODULES[mod]['label']} for {domain}", path, payload)
                    except core.DataForSEOError as err:
                        errors[mod] = str(err)
                        if err.auth_problem:
                            status.update(label="DataForSEO didn't accept your login", state="error")
                            st.session_state.error_sa = str(err)
                            return None
                        continue
                    if how == "live":
                        already[key] = True
                parts[mod][sub] = rec.get("result") or []
                fetched.setdefault(mod, {})[sub] = rec.get("created")  # a saved copy keeps the day it was fetched
                hows.add(how)
                if how == "live":
                    cost += float(rec.get("cost") or 0)
        done = len([x for x in selected if x not in errors])
        status.update(label=f"Audit finished: {done} of {len(selected)} sections loaded",
                      state="complete" if not errors else "error", expanded=bool(errors))

    if errors and not any(parts.values()):
        st.session_state.error_sa = f"None of the sections loaded, so nothing was saved. {next(iter(errors.values()))}"
        return None
    how = "sandbox" if not core.is_live() else ("live" if "live" in hows else "saved")
    now = datetime.now().isoformat(timespec="seconds")
    record = {
        # each run its own entry in the library, so running a domain again doesn't replace the earlier audit
        "key": core.request_key("site_audit", {"domain": domain, "market": [m["country"], m["language"]],
                                               "at": datetime.now().isoformat()}),
        "module": "site_audit",
        "label": f"Site audit: {domain} ({m['country']})",
        "mode": "sandbox" if how == "sandbox" else "live",
        "created": now,
        "cost": round(cost, 6),
        "extra": {"domain": domain, "country": m["country"], "language": m["language"], "modules": list(selected)},
        "parts": parts,
        "errors": errors,
        "fetched": fetched,
    }
    if how == "saved":
        # Nothing new was fetched: show the saved audit as it was, with the day its data was fetched
        core.queue_toast("Every section came from saved copies. No credit used.", ":material/bookmark:")
        earlier = matching_audit(domain, selected, m, fetched)
        if earlier:
            return earlier, "saved"
        record["created"] = max(t for subs in fetched.values() for t in subs.values() if t)
        return record, "saved"
    if how == "live":
        core.save_record(record)
        core.queue_toast(f"Site audit done. Cost ${cost:.4f}, saved to your library.", ":material/check_circle:")
    return record, how


# ---------------------------------------------------------------------------
# Reading the parts
# ---------------------------------------------------------------------------

def part(record, mod, sub="main"):
    return ((record.get("parts") or {}).get(mod) or {}).get(sub)


def first(result_list):
    return result_list[0] if result_list and result_list[0] else {}


def organic_now(record):
    items = [i for i in (first(part(record, "overview")).get("items") or []) if i]
    return ((items[0].get("metrics") or {}).get("organic") or {}) if items else {}


def history_frame(record):
    rows = []
    for item in first(part(record, "history")).get("items") or []:
        if not item:
            continue
        org = (item.get("metrics") or {}).get("organic") or {}
        rows.append({"Month": date(int(item.get("year") or 2000), int(item.get("month") or 1), 1),
                     "Traffic": org.get("etv") or 0, "Keywords": org.get("count") or 0,
                     "Top 10": (org.get("pos_1") or 0) + (org.get("pos_2_3") or 0) + (org.get("pos_4_10") or 0)})
    df = pd.DataFrame(rows)
    return df.sort_values("Month") if not df.empty else df


def pages_frame(record, domain):
    rows = []
    for item in first(part(record, "pages")).get("items") or []:
        if not item:
            continue
        org = (item.get("metrics") or {}).get("organic") or {}
        rows.append({
            "Page": core.url_for(item.get("page_address") or domain),
            "Visits": round(org.get("etv") or 0),
            "Keywords": org.get("count") or 0,
            "Top 3": (org.get("pos_1") or 0) + (org.get("pos_2_3") or 0),
            "Top 10": (org.get("pos_1") or 0) + (org.get("pos_2_3") or 0) + (org.get("pos_4_10") or 0),
        })
    df = pd.DataFrame(rows)
    if not df.empty:
        total = max(float(df["Visits"].sum()), 1.0)
        df["Share"] = df["Visits"] / total * 100
    return df


# ---------------------------------------------------------------------------
# Brand terms: which searches are for the client by name
# ---------------------------------------------------------------------------

BRAND_FILE = core.DATA_DIR / "brand_terms.json"  # terms edited by hand, by domain (not in Git)
LEGAL_WORDS = {"inc", "llc", "ltd", "pty", "co", "corp", "limited", "company"}


def words(text):
    return [w for w in re.split(r"[^a-z0-9]+", (text or "").lower()) if w]


def squash(text):
    return "".join(words(text))


def domain_stem(domain):
    return squash(core.clean_domain(domain).split(".")[0])


# Separators in page titles: a bar, an en or em dash, a colon, a bullet, a middle dot or a hyphen, between spaces
TITLE_SPLIT = r"\s+[" + re.escape("|:-" + chr(0x2013) + chr(0x2014) + chr(0x2022) + chr(0xB7)) + r"]\s+|\s*\|\s*"


def title_brand(title, domain):
    """The brand in a page title such as "Grass-Finished Beef, Lamb | KC Farm Stand": the part that matches the
    domain name. None when no part does."""
    stem = domain_stem(domain)
    for chunk in re.split(TITLE_SPLIT, title or ""):
        flat = squash(chunk)
        if len(flat) >= 3 and stem and (flat in stem or stem in flat):
            return chunk.strip()
    return None


def suggested_brand_terms(record, keywords=()):
    """Brand terms worked out from what's known about the site: the brand part of its title, the client's name on
    the Projects page, the domain name, and short forms searched for, like "kc farm" for kcfarmstand.com. A name of
    three words or more also gives its first two words ("kc farm" from KC Farm Stand)."""
    domain = (record.get("extra") or {}).get("domain", "")
    stem = domain_stem(domain)
    names = [title_brand(first(part(record, "tech", "tech")).get("title"), domain)]
    names += [c["name"] for c in cl.load().values() if core.domain_matches(c["domain"], domain)]
    terms = []
    for name in [n for n in names if n]:
        name_words = [w for w in words(name) if w not in LEGAL_WORDS]
        terms.append(" ".join(name_words))
        if len(name_words) >= 3 and name_words[0] != "the" and len("".join(name_words[:2])) >= 5:
            terms.append(" ".join(name_words[:2]))
    terms.append(stem)
    # A search that is the start of the domain name, at least half of it (kcfarm, kc farm, k c farms)
    for kw in keywords:
        kw_words = words(kw)
        if kw_words and kw_words[-1].endswith("s") and not stem.startswith("".join(kw_words)):  # a plural: kc farms
            kw_words = kw_words[:-1] + [kw_words[-1][:-1]]
        flat = "".join(kw_words)
        if flat != stem and len(flat) >= max(5, math.ceil(len(stem) / 2)) and stem.startswith(flat):
            terms.append(" ".join(w for w in kw_words if w))
    out = []
    for term in terms:  # leave out any term another one already covers, however it's spaced
        if term and not is_branded(term, out):
            out.append(term)
    return out


def load_brand_terms():
    try:
        return json.loads(BRAND_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_brand_terms(domain, terms):
    """Keep the terms typed for a domain; an empty list goes back to the suggested ones."""
    saved = load_brand_terms()
    clean = [t for t in (" ".join(words(x)) for x in terms) if t]
    if clean:
        saved[core.clean_domain(domain)] = clean
    else:
        saved.pop(core.clean_domain(domain), None)
    BRAND_FILE.parent.mkdir(parents=True, exist_ok=True)
    BRAND_FILE.write_text(json.dumps(saved, indent=1), encoding="utf-8")


def brand_terms(record):
    """(terms, typed): the terms typed for this domain if there are any, otherwise the suggested ones."""
    domain = core.clean_domain((record.get("extra") or {}).get("domain", ""))
    typed = load_brand_terms().get(domain)
    if typed:
        return typed, True
    keywords = [((i or {}).get("keyword_data") or {}).get("keyword")
                for i in first(part(record, "keywords")).get("items") or []]
    return suggested_brand_terms(record, [k for k in keywords if k]), False


def has_term(keyword, term):
    """True when the keyword holds the term as whole words, written with or without spaces (kc farm, kcfarm and
    k c farm all hold "kc farm"), plural allowed (kc farms). "kc farmers market" doesn't."""
    kw_words, flat = words(keyword), squash(term)
    if not kw_words or not flat:
        return False
    joined, starts, ends, pos = "".join(kw_words), set(), set(), 0
    for w in kw_words:
        starts.add(pos)
        pos += len(w)
        ends.add(pos)
    at = joined.find(flat)
    while at != -1:
        end = at + len(flat)
        if at in starts and (end in ends or (joined[end:end + 1] == "s" and end + 1 in ends)):
            return True
        at = joined.find(flat, at + 1)
    return False


def is_branded(keyword, terms):
    return any(has_term(keyword, t) for t in terms)


def keywords_frame(record, domain, terms=None):
    terms = brand_terms(record)[0] if terms is None else terms
    rows = []
    for item in first(part(record, "keywords")).get("items") or []:
        if not item:
            continue
        row = ke.keyword_row({"keyword_data": item.get("keyword_data") or {}})
        serp = (item.get("ranked_serp_element") or {}).get("serp_item") or {}
        row["Position"] = serp.get("rank_group")
        row["_etv"] = float(serp.get("etv") or 0)  # unrounded, for shares: small sites have many visits under 1
        row["Est. traffic"] = round(row["_etv"])
        row["Ranking URL"] = serp.get("url")
        row["Branded"] = is_branded(row["Keyword"], terms)
        rows.append(row)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# What stands out: plain statements of what the data shows (no fixes prescribed)
# ---------------------------------------------------------------------------

def compute_signals(record):
    extra = record.get("extra") or {}
    domain = extra.get("domain", "")
    country = extra.get("country", "this market")
    out = []

    def add(kind, title, detail=""):
        out.append({"kind": kind, "title": title, "detail": detail})

    org = organic_now(record)
    if part(record, "overview") is not None:
        count = org.get("count") or 0
        if not count:
            add("Risk", f"No ranking keywords found in {country}",
                "DataForSEO has no organic rankings for this domain in this market.")
        else:
            top10 = sum(org.get(k) or 0 for k in ("pos_1", "pos_2_3", "pos_4_10"))
            share = top10 / count * 100
            if share >= 50:
                add("Strength", f"{share:.0f}% of ranking keywords are on page one",
                    f"{core.fmt_int(top10)} of {core.fmt_int(count)} keywords rank in the top 10.")
            elif share < 20:
                add("Watch", f"Only {share:.0f}% of ranking keywords are on page one",
                    f"{core.fmt_int(top10)} of {core.fmt_int(count)} keywords rank in the top 10.")
            striking = (org.get("pos_4_10") or 0) + (org.get("pos_11_20") or 0)
            if striking:
                add("Opportunity", f"{core.fmt_int(striking)} keywords rank in positions 4 to 20",
                    f"{core.fmt_int(org.get('pos_4_10'))} in positions 4 to 10 and "
                    f"{core.fmt_int(org.get('pos_11_20'))} in positions 11 to 20.")
            new, lost = org.get("is_new") or 0, org.get("is_lost") or 0
            if lost > new and lost >= 3:
                add("Watch", f"More keywords lost ({core.fmt_int(lost)}) than gained ({core.fmt_int(new)})",
                    "Based on DataForSEO's most recent update.")
            elif new > max(lost, 1) * 1.5 and new >= 3:
                add("Strength", f"More keywords gained ({core.fmt_int(new)}) than lost ({core.fmt_int(lost)})",
                    "Based on DataForSEO's most recent update.")

    hist = history_frame(record)
    then = first_with(hist, "Traffic")
    if then is not None and then["Month"] < hist.iloc[-1]["Month"]:
        now = hist.iloc[-1]
        change = (now["Traffic"] - then["Traffic"]) / then["Traffic"] * 100
        span = f"since {then['Month']:%b %Y}"
        if then["Traffic"] < SMALL_TRAFFIC:  # a percentage of a handful of visits says little
            if now["Traffic"] != then["Traffic"]:
                add("Note", f"Estimated organic traffic went from {visits_text(then['Traffic'])} to "
                            f"{visits_text(now['Traffic'])} visits a month {span}",
                    "Too few visits at the start for a percentage to mean much."
                    + (" From DataForSEO's traffic history." if history_note(record) else ""))
        else:
            if change >= 10:
                add("Strength", f"Estimated organic traffic is up {change:.0f}% {span}",
                    f"From {core.fmt_compact(then['Traffic'])} to {core.fmt_compact(now['Traffic'])} visits a month"
                    + (" in DataForSEO's traffic history." if history_note(record) else "."))
            elif change <= -10:
                add("Watch", f"Estimated organic traffic is down {abs(change):.0f}% {span}",
                    f"From {core.fmt_compact(then['Traffic'])} to {core.fmt_compact(now['Traffic'])} visits a month"
                    + (" in DataForSEO's traffic history." if history_note(record) else "."))
            else:
                add("Note", f"Estimated organic traffic is roughly flat {span}",
                    f"{change:+.0f}% change over the period.")

    pages = pages_frame(record, domain)
    if not pages.empty and pages["Visits"].sum() > 0:
        top = pages.iloc[0]
        if top["Share"] >= 50:
            add("Watch", f"One page earns {top['Share']:.0f}% of estimated traffic",
                f"{top['Page']} brings in {core.fmt_int(top['Visits'])} of the top pages' visits.")

    terms = brand_terms(record)[0]
    kw = keywords_frame(record, domain, terms)
    if not kw.empty and kw["_etv"].sum() > 0:
        branded_share = kw.loc[kw["Branded"], "_etv"].sum() / kw["_etv"].sum() * 100
        matched = f"Brand terms: {', '.join(terms)}."
        if branded_share >= 60:
            add("Watch", f"{branded_share:.0f}% of keyword traffic comes from branded searches",
                f"Most visits come from people already searching for the brand name. {matched}")
        elif branded_share <= 20:
            add("Note", f"{100 - branded_share:.0f}% of keyword traffic comes from non-branded searches",
                f"Most visits come from people who weren't searching for the brand by name. {matched}")
        buyer = kw[kw["_intent"].isin(["commercial", "transactional"])]["_etv"].sum()
        add("Note", f"{buyer / kw['_etv'].sum() * 100:.0f}% of keyword traffic has commercial or transactional intent",
            "Measured across the top 100 keywords by traffic.")

    if part(record, "competitors") is not None:
        rivals = ce.overlap({"result": part(record, "competitors") or [], "extra": {"target": domain}})["kept"]
        if rivals:
            add("Note", f"Closest competitor: {rivals[0]['domain']}",
                f"Shares {core.fmt_int(rivals[0]['shared'])} ranking keywords with {domain}, the closest match once "
                "giant sites and directories are left out.")

    bl = first(part(record, "backlinks"))
    links = link_health(record)
    if bl:
        rds = bl.get("referring_domains") or 0
        clean = links["clean"]
        if clean is not None and clean < 10 <= rds:
            add("Watch", f"Only {core.fmt_int(clean)} referring domains once spam is left out",
                f"{core.fmt_int(rds)} in all, most of them with a spam score of {SPAM_SCORE} or more.")
        elif rds < 10:
            add("Watch", f"Only {core.fmt_int(rds)} referring domains",
                "Few separate websites link to this domain.")
        if links["spam"] >= SPAM_SCORE:
            add("Risk", f"Backlink spam score is {links['spam']:.0f} out of 100",
                "A high share of links comes from sources DataForSEO rates as spammy."
                + (f" {core.fmt_int(clean)} of {core.fmt_int(links['main'])} linking domains score under {SPAM_SCORE}."
                   if clean is not None and links["main"] else ""))
        broken = bl.get("broken_backlinks") or 0
        if broken:
            add("Watch", f"{core.fmt_int(broken)} backlinks point to pages that return errors",
                f"Spread across {core.fmt_int(bl.get('broken_pages'))} broken pages on this domain.")
        nofollow = bl.get("referring_domains_nofollow") or 0
        if rds and nofollow / rds >= 0.5:
            add("Note", f"{nofollow / rds * 100:.0f}% of referring domains link with nofollow only")
    if links["anchor"]:
        text, share, used, total = links["anchor"]
        add("Risk", f"One anchor text is on {share:.0f}% of linking domains",
            f"“{text}” links from {core.fmt_int(used)} of {core.fmt_int(total)} linking domains. The same "
            "wording across that many sites is the pattern of a link network.")

    growth = growth_frame(record)
    if not growth.empty:
        new, lost = growth["New"].sum(), growth["Lost"].sum()
        start = first_with(growth.assign(Any=growth["New"] + growth["Lost"] + growth["Referring domains"]), "Any")
        span = f"since {start['Month']:%b %Y}" if start is not None else f"since {growth.iloc[0]['Month']:%b %Y}"
        if lost > new:
            add("Watch", f"Lost more linking domains ({core.fmt_int(lost)}) than gained ({core.fmt_int(new)}) {span}")
        elif new > lost and links["spammy"]:
            add("Risk", f"Gained {core.fmt_int(new)} linking domains {span}, with signs of a link network",
                "; ".join(links["why"]) + ".")
        elif new > lost:
            add("Strength", f"Gained more linking domains ({core.fmt_int(new)}) than lost ({core.fmt_int(lost)}) {span}")

    whois = whois_item(record)
    if whois:
        expires = parse_dt(whois.get("expiration_datetime"))
        if expires:
            days = (expires.date() - date.today()).days
            if days < 0:
                add("Risk", "The domain registration shows as expired",
                    f"Expiry date on record: {expires:%d %b %Y}.")
            elif days <= 60:
                add("Risk", f"The domain registration expires in {days} days", f"On {expires:%d %b %Y}.")
    return out


def parse_dt(value):
    """DataForSEO dates look like 2026-11-20 00:00:00 +00:00. Returns a plain (timezone-free) datetime."""
    if not value:
        return None
    text = str(value).strip()
    for chunk, fmt in ((text[:19], "%Y-%m-%d %H:%M:%S"), (text[:10], "%Y-%m-%d")):
        try:
            return datetime.strptime(chunk, fmt)
        except ValueError:
            continue
    return None


def growth_frame(record):
    rows = []
    for item in first(part(record, "linkgrowth")).get("items") or []:
        if not item:
            continue
        when = parse_dt(item.get("date"))
        rows.append({"Month": when.date() if when else None, "New": item.get("new_referring_domains") or 0,
                     "Lost": item.get("lost_referring_domains") or 0,
                     "Referring domains": item.get("referring_domains") or 0})
    df = pd.DataFrame(rows)
    return df.dropna(subset=["Month"]).sort_values("Month") if not df.empty else df


def whois_item(record):
    items = first(part(record, "tech", "whois")).get("items") or []
    return items[0] if items and items[0] else {}


SMALL_TRAFFIC = 10      # below this many visits (or keywords) a month, changes are given as numbers, not percentages
DOMINANT_ANCHOR = 0.5   # one anchor text on half the linking domains or more


def visits_text(value):
    """Visits as shown: one decimal under 10 (0.3, not 0), rounded and shortened above (19, 1.2K)."""
    return f"{value:.1f}".rstrip("0").rstrip(".") if value < 10 else core.fmt_compact(value)


def first_with(df, col):
    """The first row (by month) where `col` is above 0: where the data really starts. None when it never is."""
    if df is None or df.empty or col not in df:
        return None
    rows = df[df[col] > 0]
    return rows.iloc[0] if not rows.empty else None


def change_text(hist, col):
    """A KPI's change over the history, from the first month with data, named by that month (the history can be
    shorter than a year for a new site). A small start gives the change in numbers, not a percentage."""
    base = first_with(hist, col)
    if base is None or base["Month"] >= hist.iloc[-1]["Month"]:
        return None
    now, span = hist.iloc[-1][col], f"since {base['Month']:%b %Y}"
    if base[col] < SMALL_TRAFFIC:
        return f"{now - base[col]:+,.0f} {span}"
    return f"{(now - base[col]) / base[col] * 100:+.0f}% {span}"


def own_anchor(text, record):
    """Anchor text that's just the site's address or name, which naturally covers many links."""
    domain = (record.get("extra") or {}).get("domain", "")
    flat = squash(text)
    if not flat or text.strip().lower().startswith(("http", "www.")) or flat in {domain_stem(domain), squash(domain)}:
        return True
    return is_branded(text, brand_terms(record)[0]) and len(words(text)) <= 4


def link_health(record):
    """What the backlink data says about spam. spam: DataForSEO's spam score; clean: linking domains with a spam
    score under SPAM_SCORE (None when not fetched); main: all linking (main) domains; anchor: (text, share %, used,
    total) when one anchor that isn't the site's own name or address is on half the linking domains or more;
    spammy: any of these signs; why: the signs in words."""
    bl = first(part(record, "backlinks"))
    clean = first(part(record, "backlinks", "clean")).get("total_count")
    spam = bl.get("backlinks_spam_score") or 0
    main = bl.get("referring_main_domains") or bl.get("referring_domains") or 0
    anchor = None
    anchors = [a for a in first(part(record, "refdomains", "anchors")).get("items") or [] if a]
    total = first(part(record, "refdomains", "domains")).get("total_count") or main  # same day as the anchors
    if anchors and total:
        top = max(anchors, key=lambda a: a.get("referring_domains") or 0)
        used = min(top.get("referring_domains") or 0, total)
        text = (top.get("anchor") or "").strip()
        if used >= 10 and used / total >= DOMINANT_ANCHOR and not own_anchor(text, record):
            anchor = (text, used / total * 100, used, total)
    why = []
    if spam >= SPAM_SCORE:
        why.append(f"backlink spam score {spam:.0f} out of 100")
    if clean is not None and main and clean / main < 0.5:
        why.append(f"only {core.fmt_int(clean)} of {core.fmt_int(main)} linking domains score under {SPAM_SCORE}")
    if anchor:
        why.append(f"one anchor text on {anchor[1]:.0f}% of linking domains")
    if why:
        why[0] = why[0][0].upper() + why[0][1:]
    return {"spam": spam, "clean": clean, "main": main, "anchor": anchor, "spammy": bool(why), "why": why}


COUNTRY_NAMES = {"US": "United States", "AU": "Australia", "GB": "United Kingdom", "UK": "United Kingdom",
                 "CA": "Canada", "NZ": "New Zealand", "IE": "Ireland", "IN": "India"}
LANGUAGE_NAMES = {"en": "English", "es": "Spanish", "fr": "French", "de": "German", "it": "Italian", "pt": "Portuguese",
                  "nl": "Dutch", "zh": "Chinese", "ja": "Japanese", "ar": "Arabic", "hi": "Hindi"}


def tech_groups(technologies):
    """DataForSEO's technologies as {group: {tool: [categories]}}, each tool once: HighLevel comes back under
    Marketing (twice) and Business tools, and shows once, in the first group, with every category on hover."""
    out, seen = {}, {}
    for group, cats in (technologies or {}).items():
        for cat, names in (cats or {}).items():
            for name in names or []:
                label = cat.replace("_", " ")
                if name in seen:
                    if label not in seen[name]:
                        seen[name].append(label)
                    continue
                seen[name] = [label]
                out.setdefault(group.replace("_", " ").title(), {})[name] = seen[name]
    return out


def age_text(day, today=None):
    """How long ago a day was, in plain words: 8 months ago, 2 years ago."""
    today = today or date.today()
    months = (today.year - day.year) * 12 + today.month - day.month - (today.day < day.day)
    if months < 1:
        return "less than a month ago"
    if months < 24:
        return f"{months} month{'s' if months != 1 else ''} ago"
    return f"{int(months / 12)} years ago"


def share_text(part_count, whole):
    """A share as a percentage that never rounds to 100% or 0% unless it is: 2,048 of 2,051 is 99.9%, not 100%."""
    if part_count >= whole:
        return "100%"
    if part_count <= 0:
        return "0%"
    value = part_count / whole * 100
    if 1 <= value <= 99:
        return f"{value:.0f}%"
    text = f"{value:.1f}%"
    return text if text not in ("100.0%", "0.0%") else (">99.9%" if value > 50 else "<0.1%")


def guessed_fetches(record):
    """For Live audits saved before each section's fetch time was kept: the newest saved copy of each section made
    no later than the audit, found by its label ("Backlink profile for kcfarmstand.com")."""
    domain, made = (record.get("extra") or {}).get("domain", ""), record.get("created") or ""
    saved = [r for r in core.list_saved(include_internal=True) if str(r.get("module", "")).startswith("sa_")]
    out = {}
    for mod in record.get("parts") or {}:
        label = f"{MODULES.get(mod, {}).get('label', mod)} for {domain}"
        times = [r.get("created") or "" for r in saved if r.get("label") == label and (r.get("created") or "") <= made]
        if times:
            out[mod] = {"main": max(times)}
    return out


def fetch_days(record):
    """{module: the earliest day its data was fetched}."""
    out = {}
    fetched = record.get("fetched")
    if fetched is None and record.get("mode") == "live":
        fetched = guessed_fetches(record)
    for mod, subs in (fetched or {}).items():
        days = sorted((c or "")[:10] for c in (subs or {}).values() if c)
        if days:
            out[mod] = days[0]
    return out


def older_sections(record):
    """Sections reused from saved copies fetched before the audit's day: [(label, day)]."""
    day = (record.get("created") or "")[:10]
    return [(MODULES.get(mod, {}).get("label", mod), d) for mod, d in fetch_days(record).items() if d < day]


def short_day(iso_day):
    try:
        return date.fromisoformat(iso_day).strftime("%d %b").lstrip("0")
    except ValueError:
        return iso_day


# ---------------------------------------------------------------------------
# Views
# ---------------------------------------------------------------------------

def signal_html(sig):
    color, bg = SIGNAL_STYLE.get(sig["kind"], SIGNAL_STYLE["Note"])
    detail = f'<div class="sig-detail">{html.escape(sig["detail"])}</div>' if sig.get("detail") else ""
    return (f'<div class="sig"><span class="sig-tag" style="color:{color};background:{bg}">{sig["kind"]}</span>'
            f'<div><div class="sig-title">{html.escape(sig["title"])}</div>{detail}</div></div>')


def not_included(mod):
    if core.is_live() and st.session_state.get("fresh"):
        cost = ("Fetch fresh data is on, so every ticked section is fetched and charged again. Turn it off to "
                "reuse the sections already fetched and pay only for the new one.")
    else:
        cost = "Sections already fetched are reused, so you only pay for the new one."
    st.info(f"{MODULES[mod]['label']} wasn't part of this audit. Tick it and run the audit again. {cost}",
            icon=":material/info:")


def render_site_audit(record, ctx, how=None):
    extra = record.get("extra") or {}
    domain = extra.get("domain", "")
    selected = extra.get("modules") or []
    errors = record.get("errors") or {}
    org = organic_now(record)
    hist = history_frame(record)
    bl = first(part(record, "backlinks"))

    def change(col):
        return change_text(hist, col) if len(hist) >= 2 else None

    links = link_health(record)
    import pdf_report, pdf_site_audit  # here, not at the top: they import this module
    pdf_report.download_button(lambda: pdf_site_audit.build(record), pdf_site_audit.file_name(record),
                               key=f"pdf-{ctx}-{record['key']}")
    with st.container(key=f"kpis-sa-{ctx}"):
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Est. monthly organic traffic", core.fmt_compact(org.get("etv")), delta=change("Traffic"),
                  help="Estimated visits a month from Google organic results in this market."
                       + (" The change is from the traffic history." if len(hist) >= 2 else "")
                       + (" " + history_note(record) if history_note(record) and len(hist) >= 2 else ""))
        k2.metric("Ranking keywords", core.fmt_int(org.get("count")), delta=change("Keywords"))
        top10 = sum(org.get(k) or 0 for k in ("pos_1", "pos_2_3", "pos_4_10"))
        k3.metric("Keywords in top 10", core.fmt_int(top10),
                  help=f"{core.fmt_int((org.get('pos_1') or 0) + (org.get('pos_2_3') or 0))} of them in the top 3")
        if bl:
            k4.metric("Referring domains", core.fmt_int(bl.get("referring_domains")),
                      delta=None if links["clean"] is None else f"{core.fmt_int(links['clean'])} without spam",
                      delta_color="off", delta_arrow="off",
                      help=f"Domain rank {core.fmt_int(bl.get('rank'))} out of 100."
                           + ("" if links["clean"] is None else
                              f" Without spam: linking domains with a spam score under {SPAM_SCORE} out of 100."))
        else:
            k4.metric("Traffic value per month", core.fmt_money(org.get("estimated_paid_traffic_cost")),
                      help="What this organic traffic would cost as Google Ads clicks")

    for mod, msg in errors.items():
        st.warning(f"{MODULES.get(mod, {}).get('label', mod)} couldn't load. {msg}", icon=":material/warning:")
    older = older_sections(record)
    if older:
        st.caption("Reused from saved copies: " + ", ".join(f"{label} ({short_day(d)})" for label, d in older)
                   + ". Their numbers are as they were then, so they can differ from sections fetched today. Turn on "
                     "Fetch fresh data in the sidebar and run the audit again to bring them up to date.")

    signals = compute_signals(record)
    signals_card = ui.card(f"sa-signals-{ctx}")
    signals_card.__enter__()
    ui.card_title("What stands out", "Plain statements of what the data shows, most important first")
    if signals:
        order = {"Risk": 0, "Watch": 1, "Opportunity": 2, "Strength": 3, "Note": 4}
        signals = sorted(signals, key=lambda s: order.get(s["kind"], 9))
        left, right = st.columns(2, gap="large")
        half = math.ceil(len(signals) / 2)
        left.markdown("".join(signal_html(s) for s in signals[:half]), unsafe_allow_html=True)
        right.markdown("".join(signal_html(s) for s in signals[half:]), unsafe_allow_html=True)
    else:
        st.caption("Nothing notable in the sections included.")
    skipped = [MODULES[m]["label"] for m in MODULES if m not in selected]
    if skipped:
        st.caption("Not included in this audit: " + ", ".join(skipped) + ".")
    sig_df = pd.DataFrame([{"Type": s["kind"], "Finding": s["title"], "Detail": s["detail"]} for s in signals])
    if not sig_df.empty:
        ui.download(sig_df, record, ctx, f"site-audit-summary-{domain}", label="Download this summary")
    signals_card.__exit__(None, None, None)

    tabs_card = ui.card(f"sa-tabs-{ctx}")
    tabs_card.__enter__()
    tabs = st.tabs(["Traffic", "Keywords", "Pages", "Competitors", "Backlinks", "Technology"])
    with tabs[0]:
        traffic_tab(record, ctx, org, hist)
    with tabs[1]:
        keywords_tab(record, ctx, domain) if "keywords" in selected else not_included("keywords")
    with tabs[2]:
        pages_tab(record, ctx, domain) if "pages" in selected else not_included("pages")
    with tabs[3]:
        competitors_tab(record, ctx, domain) if "competitors" in selected else not_included("competitors")
    with tabs[4]:
        if any(m in selected for m in ("backlinks", "refdomains", "linkgrowth")):
            backlinks_tab(record, ctx, selected)
        else:
            not_included("backlinks")
    with tabs[5]:
        tech_tab(record, ctx) if "tech" in selected else not_included("tech")
    tabs_card.__exit__(None, None, None)


def history_note(record):
    """For audits run after DataForSEO's switch to a new traffic estimate: its traffic history keeps the earlier
    estimate, so the history and the traffic figure at the top use different estimates. Empty before the switch."""
    if core.etv_model(record.get("created") or "") != "new":
        return ""
    return ("DataForSEO's traffic history keeps its earlier way of estimating traffic, while the traffic figure at the "
            f"top uses its new estimate (from {core.ETV_SWITCH.day} {core.ETV_SWITCH.strftime('%B %Y')}), so the two "
            "can differ.")


def traffic_tab(record, ctx, org, hist):
    if not org:
        ui.empty_state("No visibility data", "DataForSEO has no ranking data for this domain in this market.")
        return
    if not hist.empty:
        left, right = st.columns(2, gap="large")
        with left:
            st.markdown("**Estimated organic traffic**")
            chart = alt.Chart(hist).mark_area(line={"color": ui.ACCENT, "strokeWidth": 2}, color=ui.area_fill()).encode(
                x=alt.X("Month:T", title=None, axis=alt.Axis(format="%b '%y", tickCount="month")),
                y=alt.Y("Traffic:Q", title="Visits a month"),
                tooltip=[alt.Tooltip("Month:T", format="%b %Y"), alt.Tooltip("Traffic:Q", format=",.0f")])
            ui.altair(chart.properties(height=240), f"{ctx}-{record['key']}-hist-t")
            if history_note(record):
                st.caption(history_note(record))
        with right:
            st.markdown("**Ranking keywords**")
            long = hist.melt(id_vars="Month", value_vars=["Keywords", "Top 10"], var_name="Series", value_name="Count")
            chart = alt.Chart(long).mark_line(point=True).encode(
                x=alt.X("Month:T", title=None, axis=alt.Axis(format="%b '%y", tickCount="month")),
                y=alt.Y("Count:Q", title="Keywords"),
                color=alt.Color("Series:N", scale=alt.Scale(domain=["Keywords", "Top 10"],
                                                            range=ui.CHART[:2]),
                                legend=alt.Legend(orient="top", title=None)),
                tooltip=[alt.Tooltip("Month:T", format="%b %Y"), "Series", alt.Tooltip("Count:Q", format=",.0f")])
            ui.altair(chart.properties(height=240), f"{ctx}-{record['key']}-hist-k")
    else:
        st.caption("Traffic history wasn't part of this audit.")
    renderers.render_overview({"key": record["key"] + "-ov", "result": part(record, "overview") or []},
                              f"{ctx}-ov", show_kpis=False)


def save_terms(domain, key):
    save_brand_terms(domain, (st.session_state.get(key) or "").split(","))


def reset_terms(record, key):
    save_brand_terms((record.get("extra") or {}).get("domain", ""), [])
    st.session_state[key] = ", ".join(brand_terms(record)[0])


def keywords_tab(record, ctx, domain):
    terms, typed = brand_terms(record)
    kw = keywords_frame(record, domain, terms)
    if kw.empty:
        ui.empty_state("No ranking keywords", "DataForSEO has no ranking keywords for this domain in this market.")
        return
    key = f"sa-terms-{ctx}-{record['key']}"
    with st.container(horizontal=True, vertical_alignment="bottom"):
        st.text_input("Brand terms", value=", ".join(terms), key=key, on_change=save_terms, args=(domain, key),
                      help="Searches holding any of these, with or without spaces (kc farm, kcfarm, k c farms), count "
                           "as branded. Separate them with commas. Suggested from the site's title, the client's name "
                           "and short forms people search for; your changes are kept for this domain.")
        if typed:
            st.button("Back to suggested", key=f"{key}-reset", on_click=reset_terms, args=(record, key),
                      icon=":material/restart_alt:", width="content")
    f1, f2 = st.columns([2, 2], vertical_alignment="center")
    brand = f1.segmented_control("Show", ["All", "Non-branded", "Branded"], default="All", required=True,
                                 key=f"sa-brand-{ctx}-{record['key']}")
    striking = f2.toggle("Only positions 4 to 20", key=f"sa-strike-{ctx}-{record['key']}",
                         help="Keywords close to page one or the top three")
    view = kw
    if brand == "Branded":
        view = view[view["Branded"]]
    elif brand == "Non-branded":
        view = view[~view["Branded"]]
    if striking:
        view = view[view["Position"].between(4, 20)]
    branded_n = int(kw["Branded"].sum())
    share = kw.loc[kw["Branded"], "_etv"].sum() / kw["_etv"].sum() * 100 if kw["_etv"].sum() else 0
    st.caption(f"{len(view)} of {len(kw)} top keywords shown. {branded_n} are branded, bringing {share:.0f}% of "
               "their estimated traffic.")
    if view.empty:
        st.info("No keywords match these settings.")
        return
    table = renderers.keyword_table(view, record, f"{ctx}-kw", "top-keywords",
                                    extra_columns=["Position", "Est. traffic", "Ranking URL"],
                                    extra_config={
                                        "Position": st.column_config.NumberColumn("Pos.", format="%d", width="small"),
                                        "Est. traffic": st.column_config.NumberColumn("Visits", format="localized", width="small"),
                                        "Ranking URL": st.column_config.LinkColumn("Ranking page", width="medium"),
                                    }, height=ui.table_height(len(view), 460))
    ui.download(table, record, f"{ctx}-kw", f"top-keywords-{domain}")
    left, right = st.columns(2, gap="large")
    with left:
        renderers.intent_chart(view, key=f"{ctx}-{record['key']}-kwintent")
    with right:
        bands = pd.cut(view["Position"], bins=[0, 3, 10, 20, 50, 100], labels=["1-3", "4-10", "11-20", "21-50", "51-100"])
        counts = bands.value_counts().reindex(["1-3", "4-10", "11-20", "21-50", "51-100"], fill_value=0).reset_index()
        counts.columns = ["Position", "Keywords"]
        chart = alt.Chart(counts).mark_bar(color=ui.ACCENT, cornerRadiusEnd=4, size=24).encode(
            x=alt.X("Position:N", sort=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y("Keywords:Q", axis=renderers.WHOLE_NUMBERS), tooltip=["Position", "Keywords"])
        ui.altair(chart.properties(title="Where these keywords rank", height=alt.Step(40)), f"{ctx}-{record['key']}-kwbands")


def pages_tab(record, ctx, domain):
    pages = pages_frame(record, domain)
    if pages.empty:
        ui.empty_state("No ranking pages", "DataForSEO has no ranking pages for this domain in this market.")
        return
    st.caption(f"The {len(pages)} pages earning the most estimated organic traffic. Share is of these pages' combined traffic.")
    st.dataframe(pages[["Page", "Visits", "Share", "Keywords", "Top 3", "Top 10"]], hide_index=True, width="stretch",
                 key=f"{ctx}-{record['key']}-pages",
                 column_config={
                     "Page": st.column_config.LinkColumn(width="large"),
                     "Visits": st.column_config.NumberColumn("Est. visits", format="localized"),
                     "Share": st.column_config.ProgressColumn("Share of traffic", min_value=0, max_value=100, format="%.0f%%"),
                     "Keywords": st.column_config.NumberColumn(format="localized"),
                 }, height=ui.table_height(len(pages), 520))
    ui.download(pages, record, f"{ctx}-pages", f"top-pages-{domain}")


def competitors_tab(record, ctx, domain):
    extra = record.get("extra") or {}
    wrapper = {"key": record["key"] + "-comp", "module": "competitors", "result": part(record, "competitors") or [],
               "extra": {"target": domain, "scope": "Country", "country": extra.get("country")},
               "label": f"competitors-{domain}"}
    competitor_report.render(wrapper, f"{ctx}-comp")
    if st.button("Open full competitor and keyword gap analysis", key=f"{ctx}-{record['key']}-tocomp",
                 icon=":material/compare_arrows:"):
        st.session_state.comp_target = domain
        st.switch_page("views/competitors.py")


def distribution_chart(data, title, key, top=8):
    if not data:
        return
    df = pd.DataFrame([{"Name": str(k) or "(none)", "Links": v or 0} for k, v in data.items()])
    df = df[df["Links"] > 0].sort_values("Links", ascending=False).head(top)
    if df.empty:
        return
    chart = alt.Chart(df).mark_bar(color=ui.ACCENT, cornerRadiusEnd=4, size=14).encode(
        y=alt.Y("Name:N", sort="-x", title=None, axis=alt.Axis(labelLimit=160)), x=alt.X("Links:Q", title=None),
        tooltip=["Name", alt.Tooltip("Links:Q", format=",")])
    ui.altair(chart.properties(title=title, height=alt.Step(24)), key)


def backlinks_tab(record, ctx, selected):
    bl = first(part(record, "backlinks"))
    links = link_health(record)
    if bl:
        rds = bl.get("referring_domains") or 0
        nofollow = bl.get("referring_domains_nofollow") or 0
        with st.container(key=f"kpis-bl-{ctx}"):
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Domain rank", core.fmt_int(bl.get("rank")), help="DataForSEO's authority score, 0 to 100")
            c2.metric("Referring domains", core.fmt_int(rds),
                      delta=None if links["clean"] is None else f"{core.fmt_int(links['clean'])} without spam",
                      delta_color="off", delta_arrow="off",
                      help=f"{core.fmt_int(bl.get('referring_main_domains'))} unique main domains, "
                           f"{core.fmt_int(bl.get('referring_ips'))} IP addresses."
                           + ("" if links["clean"] is None else
                              f" Without spam: main domains with a spam score under {SPAM_SCORE} out of 100."))
            c3.metric("Backlinks", core.fmt_compact(bl.get("backlinks")),
                      help=f"{core.fmt_int(bl.get('broken_backlinks'))} point to broken pages")
            c4.metric("Followed linking domains", "n/a" if not rds else share_text(rds - nofollow, rds),
                      help=f"{core.fmt_int(rds - nofollow)} of {core.fmt_int(rds)} link without nofollow. Spam score "
                           f"{core.fmt_int(bl.get('backlinks_spam_score'))} out of 100.")
    elif "backlinks" not in selected:
        st.caption("Backlink profile wasn't part of this audit.")
    days = fetch_days(record)
    if bl and "refdomains" in selected and days.get("backlinks") and days.get("refdomains") \
            and days["backlinks"] != days["refdomains"]:
        st.caption(f"The backlink summary above is from {short_day(days['backlinks'])} and the linking sites and "
                   f"anchors below from {short_day(days['refdomains'])}, so their counts can differ.")

    growth = growth_frame(record)
    if not growth.empty:
        start = first_with(growth.assign(Any=growth["New"] + growth["Lost"] + growth["Referring domains"]), "Any")
        st.markdown(f"**Linking domains gained and lost each month, since "
                    f"{(start if start is not None else growth.iloc[0])['Month']:%b %Y}**")
        growth = growth.assign(Label=[m.strftime("%b '%y") for m in growth["Month"]])
        long = pd.concat([
            pd.DataFrame({"Label": growth["Label"], "Change": "Gained", "Domains": growth["New"], "Shown": growth["New"]}),
            pd.DataFrame({"Label": growth["Label"], "Change": "Lost", "Domains": growth["Lost"], "Shown": -growth["Lost"]}),
        ])
        chart = alt.Chart(long).mark_bar(cornerRadiusEnd=3, size=14).encode(
            x=alt.X("Label:N", sort=list(growth["Label"]), title=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y("Shown:Q", title="Linking domains"),
            color=alt.Color("Change:N", scale=alt.Scale(domain=["Gained", "Lost"], range=[ui.GOOD_FILL, ui.BAD_FILL]),
                            legend=alt.Legend(orient="top", title=None)),
            tooltip=["Label", "Change", "Domains"])
        ui.altair(chart.properties(height=240), f"{ctx}-{record['key']}-growth")

    if bl:
        a, b, c = st.columns(3, gap="large")
        with a:
            distribution_chart(bl.get("referring_links_types"), "Link types", f"{ctx}-{record['key']}-ltypes")
        with b:
            distribution_chart(bl.get("referring_links_tld"), "Top linking TLDs", f"{ctx}-{record['key']}-tld")
        with c:
            distribution_chart(bl.get("referring_links_countries"), "Top linking countries", f"{ctx}-{record['key']}-ctry")
        a, b = st.columns(2, gap="large")
        with a:
            distribution_chart(bl.get("referring_links_attributes"), "Link attributes", f"{ctx}-{record['key']}-attrs")
        with b:
            distribution_chart(bl.get("referring_links_platform_types"), "Linking site types", f"{ctx}-{record['key']}-plat")

    if "refdomains" in selected:
        domains_part = first(part(record, "refdomains", "domains"))
        doms = domains_part.get("items") or []
        anchors = first(part(record, "refdomains", "anchors")).get("items") or []
        total = domains_part.get("total_count")
        # One below the other: side by side, the tables were too narrow and cut the Spam score column off
        st.markdown("**Strongest linking sites**")
        df = pd.DataFrame([{"Domain": i.get("domain"), "Rank": i.get("rank"), "Spam score": i.get("backlinks_spam_score"),
                            "Backlinks": i.get("backlinks"), "First seen": str(i.get("first_seen") or "")[:10]}
                           for i in doms if i])
        if not df.empty:
            st.dataframe(df, hide_index=True, width="stretch", key=f"{ctx}-{record['key']}-rd",
                         height=ui.table_height(len(df), 420),
                         column_config={
                             "Domain": st.column_config.TextColumn(width="large"),
                             "Rank": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%d",
                                                                     help="DataForSEO's rank of the linking site, 0 to 100"),
                             "Spam score": st.column_config.NumberColumn(
                                 format="%d", help=f"0 to 100. {SPAM_SCORE} or more counts as spam here"),
                             "Backlinks": st.column_config.NumberColumn(format="localized"),
                         })
            ui.download(df, record, f"{ctx}-rd", "referring-domains")
        st.markdown("**Most used anchor text**")
        df = pd.DataFrame([{"Anchor": i.get("anchor") or "(empty)", "Linking domains": i.get("referring_domains"),
                            "Share": min(100.0, (i.get("referring_domains") or 0) / total * 100) if total else None,
                            "Backlinks": i.get("backlinks")} for i in anchors if i])
        if not df.empty:
            st.caption((f"Of the {core.fmt_int(total)} linking domains on the same day. " if total else "")
                       + "A site can link with more than one anchor, so the rows don't add up to the total.")
            st.dataframe(df, hide_index=True, width="stretch", key=f"{ctx}-{record['key']}-anchors",
                         height=ui.table_height(len(df), 420),
                         column_config={"Anchor": st.column_config.TextColumn(width="large"),
                                        "Linking domains": st.column_config.NumberColumn(format="localized"),
                                        "Share": st.column_config.ProgressColumn(
                                            "Share of linking domains", min_value=0, max_value=100, format="%.0f%%"),
                                        "Backlinks": st.column_config.NumberColumn(format="localized")})
            ui.download(df, record, f"{ctx}-anchors", "anchors")


def tech_tab(record, ctx):
    tech = first(part(record, "tech", "tech"))
    whois = whois_item(record)
    left, right = st.columns([3, 2], gap="large")
    with left:
        st.markdown("**Technology found on the site**")
        groups = tech_groups(tech.get("technologies"))
        if not groups:
            st.caption("DataForSEO found no technology data for this domain.")
        for group, tools in groups.items():
            chips = "".join(f'<span class="tag saved" title="{html.escape(", ".join(cats))}">{html.escape(name)}</span>'
                            for name, cats in tools.items())
            st.markdown(f'<div class="status-line"><b style="min-width:150px">{html.escape(group)}</b>{chips}</div>',
                        unsafe_allow_html=True)
    with right:
        st.markdown("**Domain facts**")
        created = parse_dt(whois.get("created_datetime"))
        expires = parse_dt(whois.get("expiration_datetime"))
        facts = [
            ("Site title", tech.get("title")),
            ("Meta description", tech.get("description")),
            ("Country", COUNTRY_NAMES.get((tech.get("country_iso_code") or "").upper(), tech.get("country_iso_code"))),
            ("Language", LANGUAGE_NAMES.get((tech.get("language_code") or "").lower(),
                                            (tech.get("language_code") or "").upper() or None)),
            ("Registrar", whois.get("registrar")),
            ("Registered", f"{created:%d %b %Y} ({age_text(created.date())})" if created else None),
            ("Expires", f"{expires:%d %b %Y} (in {(expires.date() - date.today()).days} days)" if expires else None),
        ]
        rows = "".join(f"<tr><td style='color:{ui.MUTED};padding:5px 16px 5px 0;vertical-align:top'>{k}</td>"
                       f"<td style='padding:4px 0'>{html.escape(str(v))}</td></tr>" for k, v in facts if v)
        st.markdown(f"<table style='font-size:0.92rem'>{rows}</table>" if rows else "No domain facts found.",
                    unsafe_allow_html=True)
