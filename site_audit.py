"""Site audit: an SEO health check of a whole domain, built from modules you choose.

Each module is one or two DataForSEO requests. Live requests are saved one by one, so running the
audit again (or adding a module later) only pays for what hasn't been fetched before.
"""

import html
import math
import re
from datetime import date, datetime

import altair as alt
import pandas as pd
import streamlit as st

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
    "backlinks": {"label": "Backlink profile", "group": "Links", "est": 0.024,
                  "help": "Domain rank, referring domains, link types, countries and spam score."},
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
                         [{"target": domain, "include_subdomains": True, "rank_scale": "one_hundred"}])}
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
        reqs = requests_for(mod, domain, m).values()
        if fresh or not all(core.load_saved(core.request_key(path, payload)) for path, payload in reqs):
            total += MODULES[mod]["est"]
    return total


def run_site_audit(domain, selected, m):
    # Checked once up front, so an audit never stops halfway for lack of credit.
    problem = core.short_of_funds(unfetched_estimate(domain, selected, m))
    if problem:
        st.session_state.error_sa = problem
        return None
    parts, errors, cost, hows = {}, {}, 0.0, set()
    with st.status(f"Auditing {domain}", expanded=True) as status:
        for mod in [x for x in MODULES if x in selected]:
            st.write(f"{MODULES[mod]['label']}...")
            parts[mod] = {}
            for sub, (path, payload) in requests_for(mod, domain, m).items():
                try:
                    rec, how = core.run_query(f"sa_{mod}", f"{MODULES[mod]['label']} for {domain}", path, payload)
                except core.DataForSEOError as err:
                    errors[mod] = str(err)
                    if err.auth_problem:
                        status.update(label="DataForSEO didn't accept your login", state="error")
                        st.session_state.error_sa = str(err)
                        return None
                    continue
                parts[mod][sub] = rec.get("result") or []
                hows.add(how)
                if how == "live":
                    cost += float(rec.get("cost") or 0)
        done = len([x for x in selected if x not in errors])
        status.update(label=f"Audit finished: {done} of {len(selected)} sections loaded",
                      state="complete" if not errors else "error", expanded=bool(errors))

    how = "sandbox" if not core.is_live() else ("live" if "live" in hows else "saved")
    today = date.today().isoformat()
    record = {
        "key": core.request_key("site_audit", {"domain": domain, "market": [m["country"], m["language"]], "day": today}),
        "module": "site_audit",
        "label": f"Site audit: {domain} ({m['country']})",
        "mode": "sandbox" if how == "sandbox" else "live",
        "created": datetime.now().isoformat(timespec="seconds"),
        "cost": round(cost, 6),
        "extra": {"domain": domain, "country": m["country"], "language": m["language"], "modules": list(selected)},
        "parts": parts,
        "errors": errors,
    }
    if how != "sandbox":
        core.save_record(record)
    if how == "live":
        core.queue_toast(f"Site audit done. Cost ${cost:.4f}, saved to your library.", ":material/check_circle:")
    elif how == "saved":
        core.queue_toast("Every section came from saved copies. No credit used.", ":material/bookmark:")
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


def brand_tokens(domain):
    label = core.clean_domain(domain).split(".")[0]
    pieces = [p for p in re.split(r"[-_]", label) if len(p) > 2]
    return label.replace("-", "").replace("_", ""), pieces


def is_branded(keyword, domain):
    joined, pieces = brand_tokens(domain)
    squashed = re.sub(r"[^a-z0-9]", "", (keyword or "").lower())
    if joined and joined in squashed:
        return True
    return bool(pieces) and len(pieces) > 1 and all(p in (keyword or "").lower() for p in pieces)


def keywords_frame(record, domain):
    rows = []
    for item in first(part(record, "keywords")).get("items") or []:
        if not item:
            continue
        row = ke.keyword_row({"keyword_data": item.get("keyword_data") or {}})
        serp = (item.get("ranked_serp_element") or {}).get("serp_item") or {}
        row["Position"] = serp.get("rank_group")
        row["Est. traffic"] = round(serp.get("etv") or 0)
        row["Ranking URL"] = serp.get("url")
        row["Branded"] = is_branded(row["Keyword"], domain)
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
    if len(hist) >= 2:
        then, now = hist.iloc[0], hist.iloc[-1]
        if then["Traffic"] > 0:
            change = (now["Traffic"] - then["Traffic"]) / then["Traffic"] * 100
            span = f"since {then['Month']:%b %Y}"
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

    kw = keywords_frame(record, domain)
    if not kw.empty and kw["Est. traffic"].sum() > 0:
        branded_share = kw.loc[kw["Branded"], "Est. traffic"].sum() / kw["Est. traffic"].sum() * 100
        if branded_share >= 60:
            add("Watch", f"{branded_share:.0f}% of keyword traffic comes from branded searches",
                "Most visits come from people already searching for the brand name.")
        elif branded_share <= 20:
            add("Note", f"{100 - branded_share:.0f}% of keyword traffic comes from non-branded searches",
                "Most visits come from people who weren't searching for the brand by name.")
        buyer = kw[kw["_intent"].isin(["commercial", "transactional"])]["Est. traffic"].sum()
        add("Note", f"{buyer / kw['Est. traffic'].sum() * 100:.0f}% of keyword traffic has commercial or transactional intent",
            "Measured across the top 100 keywords by traffic.")

    if part(record, "competitors") is not None:
        rivals = ce.overlap({"result": part(record, "competitors") or [], "extra": {"target": domain}})["kept"]
        if rivals:
            add("Note", f"Closest competitor: {rivals[0]['domain']}",
                f"Shares {core.fmt_int(rivals[0]['shared'])} ranking keywords with {domain}, the closest match once "
                "giant sites and directories are left out.")

    bl = first(part(record, "backlinks"))
    if bl:
        rds = bl.get("referring_domains") or 0
        if rds < 10:
            add("Watch", f"Only {core.fmt_int(rds)} referring domains",
                "Few separate websites link to this domain.")
        spam = bl.get("backlinks_spam_score") or 0
        if spam >= 30:
            add("Risk", f"Backlink spam score is {spam:.0f} out of 100",
                "A high share of links comes from sources DataForSEO rates as spammy.")
        broken = bl.get("broken_backlinks") or 0
        if broken:
            add("Watch", f"{core.fmt_int(broken)} backlinks point to pages that return errors",
                f"Spread across {core.fmt_int(bl.get('broken_pages'))} broken pages on this domain.")
        nofollow = bl.get("referring_domains_nofollow") or 0
        if rds and nofollow / rds >= 0.5:
            add("Note", f"{nofollow / rds * 100:.0f}% of referring domains link with nofollow only")

    growth = growth_frame(record)
    if not growth.empty:
        new, lost = growth["New"].sum(), growth["Lost"].sum()
        if lost > new:
            add("Watch", f"Lost more linking domains ({core.fmt_int(lost)}) than gained ({core.fmt_int(new)}) in 12 months")
        elif new > lost:
            add("Strength", f"Gained more linking domains ({core.fmt_int(new)}) than lost ({core.fmt_int(lost)}) in 12 months")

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


# ---------------------------------------------------------------------------
# Views
# ---------------------------------------------------------------------------

def signal_html(sig):
    color, bg = SIGNAL_STYLE.get(sig["kind"], SIGNAL_STYLE["Note"])
    detail = f'<div class="sig-detail">{html.escape(sig["detail"])}</div>' if sig.get("detail") else ""
    return (f'<div class="sig"><span class="sig-tag" style="color:{color};background:{bg}">{sig["kind"]}</span>'
            f'<div><div class="sig-title">{html.escape(sig["title"])}</div>{detail}</div></div>')


def not_included(mod):
    st.info(f"{MODULES[mod]['label']} wasn't part of this audit. Tick it and run the audit again. "
            "Sections already fetched are reused, so you only pay for the new one.", icon=":material/info:")


def render_site_audit(record, ctx, how=None):
    extra = record.get("extra") or {}
    domain = extra.get("domain", "")
    selected = extra.get("modules") or []
    errors = record.get("errors") or {}
    org = organic_now(record)
    hist = history_frame(record)
    bl = first(part(record, "backlinks"))

    def change(col):
        if len(hist) >= 2 and hist.iloc[0][col]:
            return f"{(hist.iloc[-1][col] - hist.iloc[0][col]) / hist.iloc[0][col] * 100:+.0f}% in 12 months"
        return None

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
                      help=f"Domain rank {core.fmt_int(bl.get('rank'))} out of 100")
        else:
            k4.metric("Traffic value per month", core.fmt_money(org.get("estimated_paid_traffic_cost")),
                      help="What this organic traffic would cost as Google Ads clicks")

    for mod, msg in errors.items():
        st.warning(f"{MODULES.get(mod, {}).get('label', mod)} couldn't load. {msg}", icon=":material/warning:")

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


def keywords_tab(record, ctx, domain):
    kw = keywords_frame(record, domain)
    if kw.empty:
        ui.empty_state("No ranking keywords", "DataForSEO has no ranking keywords for this domain in this market.")
        return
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
    st.caption(f"{len(view)} of {len(kw)} top keywords shown. {branded_n} contain the brand name "
               f"(matched on \"{brand_tokens(domain)[0]}\").")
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
    if bl:
        rds = bl.get("referring_domains") or 0
        dofollow = (rds - (bl.get("referring_domains_nofollow") or 0)) / rds * 100 if rds else None
        with st.container(key=f"kpis-bl-{ctx}"):
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Domain rank", core.fmt_int(bl.get("rank")), help="DataForSEO's authority score, 0 to 100")
            c2.metric("Referring domains", core.fmt_int(rds),
                      help=f"{core.fmt_int(bl.get('referring_main_domains'))} unique main domains, "
                           f"{core.fmt_int(bl.get('referring_ips'))} IP addresses")
            c3.metric("Backlinks", core.fmt_compact(bl.get("backlinks")),
                      help=f"{core.fmt_int(bl.get('broken_backlinks'))} point to broken pages")
            c4.metric("Followed linking domains", "n/a" if dofollow is None else f"{dofollow:.0f}%",
                      help=f"Spam score {core.fmt_int(bl.get('backlinks_spam_score'))} out of 100")
    elif "backlinks" not in selected:
        st.caption("Backlink profile wasn't part of this audit.")

    growth = growth_frame(record)
    if not growth.empty:
        st.markdown("**Linking domains gained and lost each month**")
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
        doms = first(part(record, "refdomains", "domains")).get("items") or []
        anchors = first(part(record, "refdomains", "anchors")).get("items") or []
        left, right = st.columns(2, gap="large")
        with left:
            st.markdown("**Strongest linking sites**")
            df = pd.DataFrame([{"Domain": i.get("domain"), "Rank": i.get("rank"), "Backlinks": i.get("backlinks"),
                                "Spam score": i.get("backlinks_spam_score"),
                                "First seen": str(i.get("first_seen") or "")[:10]} for i in doms if i])
            if not df.empty:
                st.dataframe(df, hide_index=True, width="stretch", key=f"{ctx}-{record['key']}-rd",
                             column_config={"Rank": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%d")})
                ui.download(df, record, f"{ctx}-rd", "referring-domains")
        with right:
            st.markdown("**Most used anchor text**")
            df = pd.DataFrame([{"Anchor": i.get("anchor") or "(empty)", "Linking domains": i.get("referring_domains"),
                                "Backlinks": i.get("backlinks")} for i in anchors if i])
            if not df.empty:
                st.dataframe(df, hide_index=True, width="stretch", key=f"{ctx}-{record['key']}-anchors")
                ui.download(df, record, f"{ctx}-anchors", "anchors")


def tech_tab(record, ctx):
    tech = first(part(record, "tech", "tech"))
    whois = whois_item(record)
    left, right = st.columns([3, 2], gap="large")
    with left:
        st.markdown("**Technology found on the site**")
        groups = tech.get("technologies") or {}
        if not groups:
            st.caption("DataForSEO found no technology data for this domain.")
        for group, cats in groups.items():
            if not cats:
                continue
            chips = []
            for cat, names in (cats or {}).items():
                for name in names or []:
                    chips.append(f'<span class="tag saved" title="{html.escape(cat.replace("_", " "))}">{html.escape(name)}</span>')
            if chips:
                st.markdown(f'<div class="status-line"><b style="min-width:150px">{html.escape(group.replace("_", " ").title())}</b>'
                            f'{"".join(chips)}</div>', unsafe_allow_html=True)
    with right:
        st.markdown("**Domain facts**")
        created = parse_dt(whois.get("created_datetime"))
        expires = parse_dt(whois.get("expiration_datetime"))
        facts = [
            ("Site title", tech.get("title")),
            ("Meta description", tech.get("description")),
            ("Country and language", " / ".join(x for x in [tech.get("country_iso_code"), tech.get("language_code")] if x)),
            ("Registrar", whois.get("registrar")),
            ("Registered", f"{created:%d %b %Y} ({int((date.today() - created.date()).days / 365.25)} years ago)" if created else None),
            ("Expires", f"{expires:%d %b %Y} (in {(expires.date() - date.today()).days} days)" if expires else None),
        ]
        rows = "".join(f"<tr><td style='color:{ui.MUTED};padding:5px 16px 5px 0;vertical-align:top'>{k}</td>"
                       f"<td style='padding:4px 0'>{html.escape(str(v))}</td></tr>" for k, v in facts if v)
        st.markdown(f"<table style='font-size:0.92rem'>{rows}</table>" if rows else "No domain facts found.",
                    unsafe_allow_html=True)
