"""Screens for Search Console and GA4: the Google accounts in the sidebar, a client's Google data section in its
Settings tab, the Search Console and Analytics tabs, and the Google numbers on the client card."""

import html
from datetime import date

import altair as alt
import pandas as pd
import streamlit as st

import clients as cl
import core
import ga4
import google_auth as ga
import google_data as gd
import gsc
import rank_tracker as rt
import renderers
import ui

TOP = 50  # lines in each opportunities list


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def day_text(day):
    d = day if isinstance(day, date) else date.fromisoformat(str(day)[:10])
    return f"{d.day} {d.strftime('%b %Y')}"


def span_text(start, end):
    a = start if isinstance(start, date) else date.fromisoformat(str(start))
    b = end if isinstance(end, date) else date.fromisoformat(str(end))
    first = f"{a.day} {a.strftime('%b')}" + ("" if a.year == b.year else f" {a.year}")
    return f"{first} to {day_text(b)}"


def pct(value, digits=1):
    return core.NA if value is None else f"{value * 100:.{digits}f}%"


def position_text(value):
    return core.NA if value is None else f"{value:.1f}"


def change_text(now, before, kind="int"):
    """The change for a metric's delta: +12, -3.4%, +0.8 pts. None when there's nothing to compare."""
    if now is None or before is None:
        return None
    diff = now - before
    if kind == "int":
        return f"{diff:+,.0f}" if diff else None
    if kind == "rate":
        return f"{diff * 100:+.1f} pts" if round(diff * 1000) else None
    if kind == "position":
        return f"{diff:+.1f}" if round(diff, 1) else None
    if kind == "money":
        return f"{diff:+,.2f}" if round(diff, 2) else None
    return None


def accounts_note(conn):
    """"as someone@agency.com", shown when more than one account is signed in, never in a client demo."""
    if core.PRESENTER or len(ga.accounts()) < 2:
        return ""
    return f" as {conn.get('account')}"


def day_chart(df, field, title, key, number_format=",.0f"):
    """One number by day: a line with a soft wash under it, a tooltip on each day."""
    if df.empty or df[field].isna().all():
        return
    tips = [alt.Tooltip("Date:T", format="%d %b %Y"), alt.Tooltip(f"{field}:Q", title=title, format=number_format)]
    base = alt.Chart(df).encode(
        x=alt.X("Date:T", title=None, axis=alt.Axis(format="%d %b", labelAngle=0, tickCount=6)),
        y=alt.Y(f"{field}:Q", title=None,
                axis=alt.Axis(labelExpr="datum.value == 0 ? '0' : format(datum.value, '~s')")))
    chart = (base.mark_area(color=ui.area_fill()) + base.mark_line(color=ui.ACCENT, strokeWidth=2)
             + base.mark_point(opacity=0, size=220).encode(tooltip=tips)).properties(title=title, height=170)
    ui.altair(chart, key)


# ---------------------------------------------------------------------------
# Google accounts, in the sidebar
# ---------------------------------------------------------------------------

def take_client_file():
    upload = st.session_state.get("g_client_file")
    if upload is None:
        return
    try:
        ga.save_client_file(upload.getvalue())
        core.queue_toast("Sign-in file saved. Now press Sign in with Google.", ":material/check_circle:")
    except ValueError as err:
        core.queue_toast(str(err), ":material/error:")


def sign_out(email):
    ga.sign_out(email)
    st.session_state.pop("g_lists", None)
    core.queue_toast(f"{email} signed out here and at Google.", ":material/logout:")


def forget_client_file():
    ga.remove_client_file()
    core.queue_toast("Sign-in file removed.", ":material/delete:")


SETUP_STEPS = [
    ("Google Cloud", "Signed in with your agency Google account, open console.cloud.google.com and create a project "
                     "(top bar, project picker, New project)."),
    ("Switch on the APIs", "APIs and services, Library: enable Google Search Console API, Google Analytics Data API "
                           "and Google Analytics Admin API. All three are free."),
    ("Sign-in screen", "Google Auth Platform, Get started: name it Intrycks SEO. Audience Internal when every account "
                       "you'll use is an intrycks.com address; otherwise External, then Publish app under Audience."),
    ("Make the client", "Google Auth Platform, Clients, Create client, type Desktop app. Download the JSON file "
                        "straight away: Google shows the secret only once."),
    ("Add it here", "Choose that file below, then Sign in with Google. Sign in again for each other Google account "
                    "that holds clients."),
]


def sidebar_panel():
    """The Google accounts signed in on this computer, with sign-in and sign-out."""
    people = ga.accounts()
    st.markdown('<p class="side-label">Google</p>', unsafe_allow_html=True)
    note = ("Search Console and GA4: not connected yet." if not people else
            f"Search Console and GA4 through {len(people)} Google account{'s' if len(people) != 1 else ''}.")
    st.markdown(f'<p class="side-note">{html.escape(note)}</p>', unsafe_allow_html=True)
    with st.popover("Google accounts", icon=":material/account_circle:", type="tertiary", key="side_google"):
        st.markdown("**Google accounts**")
        st.caption("Read-only: the dashboard can see Search Console and GA4, never change them. Free, no "
                   "DataForSEO credit.")
        for email, info in people.items():
            a, b = st.columns([3, 1.3], vertical_alignment="center")
            missing = [name for name, ok in (("Search Console", info["search_console"]),
                                             ("GA4", info["analytics"])) if not ok]
            a.markdown(f"{html.escape(email)}" + (f"<br><small>Not allowed: {', '.join(missing)}. Sign in again and "
                                                  "tick every box.</small>" if missing else ""),
                       unsafe_allow_html=True)
            b.button("Sign out", key=f"g_out_{core.slug(email)}", on_click=sign_out, args=(email,), type="tertiary")
        if not ga.client_info():
            st.markdown("**First, the sign-in file from Google Cloud** (once, about 10 minutes):")
            st.markdown('<div class="steps">' + "".join(
                f'<div class="step"><b>{html.escape(a)}</b><span>{html.escape(b)}</span></div>' for a, b in SETUP_STEPS
            ) + "</div>", unsafe_allow_html=True)
            st.file_uploader("Sign-in file (JSON)", type=["json"], key="g_client_file", on_change=take_client_file)
            return
        if st.button("Sign in with Google", key="g_sign_in", icon=":material/login:", type="primary",
                     width="stretch"):
            with st.spinner("Waiting for you to sign in, in the browser tab that opened..."):
                try:
                    email = ga.sign_in()
                    st.session_state.pop("g_lists", None)
                    core.queue_toast(f"Signed in as {email}.", ":material/check_circle:")
                except ga.GoogleError as err:
                    core.queue_toast(str(err), ":material/error:")
            st.rerun()
        st.caption("A browser tab opens on Google's sign-in page. Choose the account that sees your clients' Search "
                   "Console and GA4, and allow both. Add another account the same way.")
        st.button("Remove the sign-in file", key="g_forget_file", on_click=forget_client_file, type="tertiary",
                  icon=":material/delete:")


# ---------------------------------------------------------------------------
# A client's Google data, in its Settings tab
# ---------------------------------------------------------------------------

def load_lists():
    out = {"sites": [], "properties": [], "problems": []}
    for email, info in ga.accounts().items():
        if info["search_console"]:
            try:
                out["sites"] += gsc.sites(email)
            except ga.GoogleError as err:
                out["problems"].append(f"Search Console for {email}: {err}")
        if info["analytics"]:
            try:
                out["properties"] += ga4.properties(email)
            except ga.GoogleError as err:
                out["problems"].append(f"GA4 for {email}: {err}")
    st.session_state.g_lists = out


def option_key(option, field):
    return f"{option['account']}|{option[field]}" if option else ""


def save_connection(client, ctx):
    lists = st.session_state.get("g_lists") or {}
    sites = {option_key(o, "site"): o for o in lists.get("sites") or []}
    props = {option_key(o, "property"): o for o in lists.get("properties") or []}
    site = sites.get(st.session_state.get(f"{ctx}-gsc") or "")
    prop = props.get(st.session_state.get(f"{ctx}-ga4") or "")
    google = {}
    if site:
        google["gsc"] = {"site": site["site"], "account": site["account"]}
    if prop:
        google["ga4"] = {"property": prop["property"], "name": prop["name"], "account": prop["account"]}
    updated = cl.update(client["id"], google=google or None)
    if not google:
        gd.forget(client["id"])
        core.queue_toast("Google data disconnected for this client.", ":material/link_off:")
        return
    st.session_state[f"g-fetch-{client['id']}"] = updated


def settings_section(client, ctx):
    st.markdown("**Google data**")
    st.caption("Search Console and GA4 for this client, shown in its Search Console and Analytics tabs and on its "
               "card. Free, read-only.")
    if not ga.accounts():
        st.info("Sign in to Google first: in the sidebar, Google accounts.", icon=":material/account_circle:")
        return
    lists = st.session_state.get("g_lists")
    if not lists:
        if st.button("Load my Search Console and GA4 properties", key=f"{ctx}-glists", icon=":material/sync:"):
            with st.spinner("Asking Google for the properties your accounts can see..."):
                load_lists()
            st.rerun()
        return
    for problem in lists["problems"]:
        st.warning(problem, icon=":material/error:")
    conn = gd.connection(client)
    many = len(ga.accounts()) > 1
    sites = {option_key(o, "site"): o for o in lists["sites"]}
    props = {option_key(o, "property"): o for o in lists["properties"]}
    have_site = option_key({**conn["gsc"]}, "site") if conn.get("gsc") else None
    have_prop = option_key({**conn["ga4"]}, "property") if conn.get("ga4") else None
    st.session_state.setdefault(f"{ctx}-gsc", have_site if have_site in sites else option_key(
        gsc.suggest(client["domain"], lists["sites"]), "site"))
    st.session_state.setdefault(f"{ctx}-ga4", have_prop if have_prop in props else option_key(
        ga4.suggest(client, lists["properties"]), "property"))
    a, b = st.columns(2)
    a.selectbox("Search Console property", [""] + list(sites), key=f"{ctx}-gsc",
                format_func=lambda k: "Not connected" if not k else gsc.label(sites[k]["site"])
                + (f", {sites[k]['account']}" if many else ""),
                help="A Domain property covers http, https, www and subdomains, so it's picked first when there is "
                     "one.")
    b.selectbox("GA4 property", [""] + list(props), key=f"{ctx}-ga4",
                format_func=lambda k: "Not connected" if not k else ga4.label(props[k])
                + (f", {props[k]['account']}" if many else ""))
    c, d = st.columns([1, 1.2], vertical_alignment="center")
    c.button("Save Google data", key=f"{ctx}-gsave", icon=":material/link:", on_click=save_connection,
             args=(client, ctx))
    d.button("Reload the lists", key=f"{ctx}-greload", type="tertiary", icon=":material/sync:",
             on_click=lambda: st.session_state.pop("g_lists", None))
    if not lists["sites"] and not lists["properties"]:
        st.caption("Your Google accounts can't see any Search Console or GA4 property yet.")
    st.caption("Not in the list? The client adds your Google account in Search Console (Settings, Users and "
               "permissions, Restricted is enough) and in GA4 (Admin, Property access management, Viewer). Then "
               "press Reload the lists.")


# ---------------------------------------------------------------------------
# Fetching when a client is opened
# ---------------------------------------------------------------------------

def ensure_fresh(client, days):
    """Fetch the client's Google data when it's from an earlier day or a property was just chosen."""
    just_saved = st.session_state.pop(f"g-fetch-{client['id']}", None)
    if just_saved:
        client = {**client, **just_saved}
    if not (just_saved or gd.due(client, days)):
        return
    with st.spinner("Getting the latest Search Console and GA4 numbers (free)..."):
        problems = gd.refresh(client, days, force=bool(just_saved))
    if just_saved:
        core.queue_toast("Google data connected." if not problems else "Saved, but: " + problems[0],
                         ":material/link:" if not problems else ":material/error:")


def refresh_now(client, days):
    problems = gd.refresh(client, days, force=True)
    core.queue_toast("Google data refreshed." if not problems else problems[0],
                     ":material/refresh:" if not problems else ":material/error:")


def not_connected(what, client):
    steps = [("Sign in", "In the sidebar, Google accounts: add the sign-in file once, then Sign in with Google."),
             ("Choose the property", f"This client's Settings tab, Google data: pick its {what} property and press "
                                     "Save Google data.")]
    if core.PRESENTER:
        st.caption(f"No {what} data for this client.")
        return
    ui.empty_state(f"Connect {what}", f"See {client['name']}'s own {what} numbers here, free.", steps,
                   icon="link")


def refresh_bar(kept, client, days, ctx, what):
    if core.PRESENTER:
        return
    with st.container(horizontal=True, vertical_alignment="center", key=f"{ctx}-{what}-bar"):
        when = kept.get("updated")
        st.caption(f"Updated {core.format_date(when)}." if when else "Not fetched yet.")
        st.button("Refresh", key=f"{ctx}-{what}-refresh", type="tertiary", icon=":material/refresh:",
                  on_click=refresh_now, args=(client, days))
    if kept.get("error"):
        st.warning(kept["error"], icon=":material/error:")


# ---------------------------------------------------------------------------
# The Search Console tab
# ---------------------------------------------------------------------------

def track(pid, keywords):
    """Add queries to the client's tracked keywords (up to the tracker's limit)."""
    have = (rt.load_projects().get(pid) or {}).get("keywords") or []
    new = [k for k in dict.fromkeys(keywords) if k.lower() not in {h.lower() for h in have}]
    room = max(rt.MAX_KEYWORDS - len(have), 0)
    rt.set_keywords(pid, have + new[:room], required=False)
    note = f"{len(new[:room])} added to the tracked keywords."
    if len(new) > room:
        note += f" {len(new) - room} left out: a client can track up to {rt.MAX_KEYWORDS}."
    core.queue_toast(note, ":material/playlist_add_check:")


def query_table(df, client, key):
    """The queries table, with tick boxes to check one in the SERP checker, add them to a keyword list or track
    them for this client."""
    config = {"Query": st.column_config.TextColumn(width="large"),
              "Clicks": st.column_config.NumberColumn(format="localized"),
              "Clicks change": st.column_config.NumberColumn("Change", format="%+d"),
              "Impressions": st.column_config.NumberColumn(format="localized"),
              "CTR": st.column_config.NumberColumn(format="percent"),
              "Position": st.column_config.NumberColumn(format="%.1f"),
              "Position change": st.column_config.NumberColumn(
                  "Moved", format="%+.1f", help="Places up (+) or down (-) since the period before")}
    event = st.dataframe(df, key=key, hide_index=True, width="stretch", column_config=config,
                         height=ui.table_height(len(df), 420), on_select="rerun", selection_mode="multi-row")
    picked = df.iloc[event.selection.rows if event and event.selection else []]
    record = {"key": f"gsc-{client['id']}", "mode": "live", "label": f"Search Console, {client['domain']}",
              "extra": {"client": client["domain"], "country": client.get("country"),
                        "language": client.get("language")}}
    renderers.keyword_actions(picked.rename(columns={"Query": "Keyword"}), record, key)
    if not picked.empty and not core.PRESENTER:
        st.button(f"Track {len(picked)} for {client['name']}", key=f"{key}-track", icon=":material/add_chart:",
                  on_click=track, args=(client["id"], list(picked["Query"])))


def numbers_row(items):
    cols = st.columns(len(items))
    for col, (label, value, delta, color) in zip(cols, items):
        col.metric(label, value, delta, delta_color=color)


def gsc_tab(client, days, ctx):
    conn = gd.connection(client).get("gsc")
    if not conn:
        not_connected("Search Console", client)
        return
    kept = gd.load(client["id"]).get("gsc") or {}
    with ui.card(f"{ctx}-gsc"):
        daily = kept.get("daily") or {}
        end = gsc.period_end(daily, kept.get("incomplete"))
        table = (kept.get("tables") or {}).get(str(days))
        if not end:
            ui.card_title("Search Console", gsc.label(conn["site"]))
            refresh_bar(kept, client, days, ctx, "gsc")
            if not kept.get("error"):
                st.caption("No Search Console data yet for this property.")
            return
        both = gsc.compare(daily, end, days)
        (start, stop), (pstart, pstop) = both["dates"]
        now, before = both["current"], both["previous"]
        ui.card_title("Search Console", f"{gsc.label(conn['site'])}{accounts_note(conn)}. Google web search, "
                                        f"{span_text(start, stop)} compared with {span_text(pstart, pstop)} "
                                        "(California time).")
        refresh_bar(kept, client, days, ctx, "gsc")
        numbers_row([("Clicks", core.fmt_int(now["clicks"]), change_text(now["clicks"], before["clicks"]), "normal"),
                     ("Impressions", core.fmt_int(now["impressions"]),
                      change_text(now["impressions"], before["impressions"]), "normal"),
                     ("CTR", pct(now["ctr"]), change_text(now["ctr"], before["ctr"], "rate"), "normal"),
                     ("Average position", position_text(now["position"]),
                      change_text(now["position"], before["position"], "position"), "inverse")])
        df = pd.DataFrame([{"Date": pd.Timestamp(k), "Clicks": v[0], "Impressions": v[1]}
                           for k, v in daily.items() if str(start) <= k <= str(stop)])
        a, b = st.columns(2, gap="large")
        with a:
            day_chart(df, "Clicks", "Clicks by day", f"{ctx}-gsc-clicks")
        with b:
            day_chart(df, "Impressions", "Impressions by day", f"{ctx}-gsc-shown")
        newer = [k for k in daily if k > str(stop)]
        if newer:
            st.caption(f"Google is still counting {span_text(newer[0], newer[-1])}, so those days aren't in the "
                       "numbers yet.")
        if not table:
            st.caption("The queries and pages for this period load with the next refresh.")
            return
        gsc_tables(client, kept, table, now, ctx)


def gsc_tables(client, kept, table, now, ctx):
    tabs = st.tabs(["Queries", "Pages", "Opportunities", "Brand", "Countries and devices"])
    base = f"{ctx}-gsc"
    with tabs[0]:
        rows = gsc.rows_table(table["queries"], table["queries_before"])
        if not rows:
            st.caption("No queries listed for this period.")
        else:
            clicks, _ = gsc.listed(table["queries"])
            hidden = max(now["clicks"] - clicks, 0)
            note = (f"{core.fmt_int(len(rows))} queries. Google lists searches made by enough people: "
                    f"{pct(gsc.ctr(hidden, now['clicks']), 0)} of the clicks came from searches it doesn't list.")
            if "queries" in table.get("limited", []):
                note += f" The first {core.fmt_int(gsc.ROWS)} queries are shown."
            st.caption(note)
            query_table(pd.DataFrame(rows), client, f"{base}-q")
            ui.download(pd.DataFrame(rows), {"key": f"gsc-{client['id']}"}, base, f"{client['domain']} queries")
    with tabs[1]:
        rows = gsc.rows_table(table["pages"], table["pages_before"], name="Page")
        if not rows:
            st.caption("No pages listed for this period.")
        else:
            st.caption("Counted per page, so the pages' impressions add up to more than the site's total: a search "
                       "showing two of the site's pages counts once for the site and once for each page.")
            pages = pd.DataFrame(rows)
            st.dataframe(pages, key=f"{base}-p", hide_index=True, width="stretch",
                         height=ui.table_height(len(pages), 420),
                         column_config={"Page": st.column_config.LinkColumn(width="large"),
                                        "Clicks change": st.column_config.NumberColumn("Change", format="%+d"),
                                        "CTR": st.column_config.NumberColumn(format="percent"),
                                        "Position": st.column_config.NumberColumn(format="%.1f"),
                                        "Position change": st.column_config.NumberColumn("Moved", format="%+.1f")})
            ui.download(pages, {"key": f"gsc-{client['id']}"}, base, f"{client['domain']} pages")
    with tabs[2]:
        opportunities(client, table, base)
    with tabs[3]:
        brand_tab(client, kept, table, base)
    with tabs[4]:
        a, b = st.columns(2, gap="large")
        with a:
            rows = [{"Country": gsc.country_name(r[0]), "Clicks": r[1], "Impressions": r[2],
                     "CTR": gsc.ctr(r[1], r[2]), "Position": r[3]} for r in table["countries"]]
            small_table(rows, f"{base}-countries")
        with b:
            rows = [{"Device": gsc.device_name(r[0]), "Clicks": r[1], "Impressions": r[2],
                     "CTR": gsc.ctr(r[1], r[2]), "Position": r[3]} for r in table["devices"]]
            small_table(rows, f"{base}-devices")


def small_table(rows, key, most=360):
    if not rows:
        st.caption("Nothing for this period.")
        return
    df = pd.DataFrame(rows)
    st.dataframe(df, key=key, hide_index=True, width="stretch", height=ui.table_height(len(df), most),
                 column_config={"CTR": st.column_config.NumberColumn(format="percent"),
                                "Usual CTR": st.column_config.NumberColumn(format="percent"),
                                "Share": st.column_config.NumberColumn(format="percent"),
                                "Share of clicks": st.column_config.NumberColumn(format="percent"),
                                "Engagement rate": st.column_config.NumberColumn(format="percent"),
                                "Position": st.column_config.NumberColumn(format="%.1f"),
                                "Position before": st.column_config.NumberColumn(format="%.1f"),
                                "Clicks change": st.column_config.NumberColumn("Change", format="%+d"),
                                "Sessions change": st.column_config.NumberColumn("Change", format="%+d"),
                                "Page": st.column_config.LinkColumn(width="large"),
                                "Clicks": st.column_config.NumberColumn(format="localized"),
                                "Impressions": st.column_config.NumberColumn(format="localized"),
                                "Sessions": st.column_config.NumberColumn(format="localized")})


def opportunities(client, table, base):
    lo, hi = gsc.STRIKING
    st.markdown("**Close to page one**")
    st.caption(f"Queries at positions {lo} to {hi} with at least {gsc.STRIKING_IMPRESSIONS} impressions, the most "
               "impressions first.")
    rows = [{"Query": r[0], "Position": r[3], "Impressions": r[2], "Clicks": r[1]}
            for r in gsc.striking(table["queries"])[:TOP]]
    small_table(rows, f"{base}-near")
    st.markdown("**CTR below the site's usual**")
    st.caption(f"Queries with {gsc.CTR_IMPRESSIONS}+ impressions whose CTR is under half the site's own usual CTR "
               f"at that position (the median of its queries with {gsc.CTR_SAMPLE_IMPRESSIONS}+ impressions there, "
               f"once there are {gsc.CTR_SAMPLE}).")
    small_table(gsc.ctr_gaps(table["queries"])[:TOP], f"{base}-ctr")
    st.markdown("**Falling**")
    st.caption(f"Queries and pages with {gsc.FALL_BEFORE}+ clicks in the period before that lost at least "
               f"{gsc.FALL_CLICKS} clicks and a fifth of them, the biggest drop first.")
    a, b = st.columns(2, gap="large")
    with a:
        small_table(gsc.falling(table["queries"], table["queries_before"])[:TOP], f"{base}-fallq")
    with b:
        small_table(gsc.falling(table["pages"], table["pages_before"], name="Page")[:TOP], f"{base}-fallp")
    st.markdown("**Several pages for one query**")
    st.caption(f"Queries with {gsc.SPLIT_IMPRESSIONS}+ impressions where two or more of the site's pages each take "
               f"at least {int(gsc.SPLIT_SHARE * 100)}% of the impressions.")
    small_table(gsc.split_queries(table["query_pages"])[:TOP * 2], f"{base}-split")


def brand_terms_for(client):
    import site_audit as sa  # here: it imports the screens
    typed = sa.load_brand_terms().get(core.clean_domain(client["domain"]))
    return typed or sa.suggested_brand_terms({"extra": {"domain": client["domain"]}})


def brand_rows(client, kept, table):
    """[(period, split)] for the current and previous period."""
    daily = kept.get("daily") or {}
    cur, prev = table["current"], table["previous"]
    google = table.get("branded") or {}
    terms = brand_terms_for(client)
    return [("This period", gsc.brand_split(gsc.totals(daily, *cur), table["queries"], terms,
                                            google.get("current"))),
            ("Period before", gsc.brand_split(gsc.totals(daily, *prev), table["queries_before"], terms,
                                              google.get("previous")))], terms


BRAND_PARTS = ["Brand", "Non-brand", "Not listed"]


def brand_tab(client, kept, table, base):
    splits, terms = brand_rows(client, kept, table)
    rows = []
    for period, s in splits:
        total = sum(s[p][0] for p in BRAND_PARTS)
        for part in BRAND_PARTS:
            rows.append({"Period": period, "Searches": part, "Clicks": s[part][0], "Impressions": s[part][1],
                         "Share of clicks": gsc.ctr(s[part][0], total)})
    df = pd.DataFrame(rows)
    chart = alt.Chart(df).mark_bar(size=22, stroke=ui.WHITE, strokeWidth=2, cornerRadius=3).encode(
        y=alt.Y("Period:N", title=None, sort=["This period", "Period before"]),
        x=alt.X("Clicks:Q", title="Clicks", stack="zero"),
        color=alt.Color("Searches:N", scale=alt.Scale(domain=BRAND_PARTS,
                                                      range=[ui.CHART[0], ui.CHART[1], ui.NEUTRAL_FILL]),
                        legend=alt.Legend(orient="top", title=None)),
        order=alt.Order("order:Q"),
        tooltip=["Period", "Searches", alt.Tooltip("Clicks:Q", format=",d"),
                 alt.Tooltip("Share of clicks:Q", format=".0%")],
    ).transform_calculate(order="indexof(['Brand', 'Non-brand', 'Not listed'], datum.Searches)").properties(height=180)
    ui.altair(chart, f"{base}-brand-chart")
    small_table(rows, f"{base}-brand")
    if splits[0][1]["source"] == "google":
        st.caption("Brand and non-brand as Google labels them in Search Console. Not listed: clicks Google doesn't "
                   "label.")
    else:
        st.caption("Brand searches are the queries holding a brand term: " + (", ".join(terms) or "none yet")
                   + ". Change the terms in a Site audit of this domain (Keywords tab). Not listed: rare searches "
                     "Google doesn't show, which can be either.")


# ---------------------------------------------------------------------------
# The Analytics (GA4) tab
# ---------------------------------------------------------------------------

def money_text(value, currency):
    return core.NA if value is None else f"{currency or ''} {value:,.2f}".strip()


def ga4_tab(client, days, ctx):
    conn = gd.connection(client).get("ga4")
    if not conn:
        not_connected("GA4", client)
        return
    data = gd.load(client["id"])
    kept = data.get("ga4") or {}
    with ui.card(f"{ctx}-ga4"):
        table = (kept.get("tables") or {}).get(str(days))
        spans = ga4.daily_periods(kept.get("daily"), days)
        name = conn.get("name") or conn["property"]
        if not table or not spans:
            ui.card_title("Analytics (GA4)", name)
            refresh_bar(kept, client, days, ctx, "ga4")
            if not kept.get("error"):
                st.caption("No GA4 data yet for this property.")
            return
        (start, stop), (pstart, pstop) = spans
        tz = kept.get("time_zone")
        ui.card_title("Analytics (GA4)", f"{name}{accounts_note(conn)}. Organic search (Google, Bing and other search "
                                         f"engines), {span_text(start, stop)} compared with "
                                         f"{span_text(pstart, pstop)}" + (f" ({tz} time)." if tz else "."))
        refresh_bar(kept, client, days, ctx, "ga4")
        h = ga4.headline(table)
        now, before = h["current"], h["previous"]
        items = [("Organic sessions", core.fmt_int(now["sessions"]), change_text(now["sessions"], before["sessions"]),
                  "normal"),
                 ("Organic users", core.fmt_int(now["users"]), change_text(now["users"], before["users"]), "normal"),
                 ("Engagement rate", pct(now["engagement"]),
                  change_text(now["engagement"], before["engagement"], "rate"), "normal"),
                 ("Key events", core.fmt_int(now["key_events"]),
                  change_text(now["key_events"], before["key_events"]), "normal"),
                 ("Share of all sessions", pct(now["share"], 0), change_text(now["share"], before["share"], "rate"),
                  "off")]
        if now["revenue"] or before["revenue"]:
            items.insert(4, ("Revenue", money_text(now["revenue"], kept.get("currency")),
                             change_text(now["revenue"], before["revenue"], "money"), "normal"))
        numbers_row(items)
        df = pd.DataFrame([{"Date": pd.Timestamp(k), "Sessions": v["o"][0]}
                           for k, v in kept["daily"].items() if str(start) <= k <= str(stop)])
        a, b = st.columns(2, gap="large")
        with a:
            day_chart(df, "Sessions", "Organic sessions by day", f"{ctx}-ga4-sessions")
        with b:
            channel_chart(table, f"{ctx}-ga4-channels")
        notes = ["Key events count from the day each event was marked as a key event in GA4."]
        if table.get("thresholded"):
            notes.append("GA4 may hold back small numbers in this property (thresholding), so some lines can be "
                         "missing.")
        if table.get("other"):
            notes.append("GA4 grouped some rare lines into \"(other)\".")
        st.caption(" ".join(notes))
        ga4_tables(client, data, table, ctx)


def channel_chart(table, key):
    rows = ga4.channel_rows(table)
    if not rows:
        return
    df = pd.DataFrame(rows)
    df["Organic"] = df["Channel"] == ga4.ORGANIC
    chart = alt.Chart(df).mark_bar(size=14, cornerRadiusTopRight=4, cornerRadiusBottomRight=4).encode(
        y=alt.Y("Channel:N", title=None, sort="-x"),
        x=alt.X("Sessions:Q", title=None, axis=alt.Axis(labelExpr="format(datum.value, '~s')")),
        color=alt.condition("datum.Organic", alt.value(ui.ACCENT), alt.value(ui.NEUTRAL_FILL)),
        tooltip=["Channel", alt.Tooltip("Sessions:Q", format=",d")],
    ).properties(title="All sessions by channel", height=70 + 30 * len(df))  # on screen the height holds the title too
    ui.altair(chart, key)


def ga4_tables(client, data, table, ctx):
    names = ["Landing pages"] + (["Search Console and GA4"] if table.get("google_pages") is not None else []) \
        + ["Devices and countries"]
    tabs = st.tabs(names)
    base = f"{ctx}-ga4"
    with tabs[0]:
        rows = ga4.page_rows(table)
        st.caption("Organic landing pages: the page each organic visit started on. \"(not set)\" is a visit GA4 "
                   "couldn't tie to a page.")
        df = pd.DataFrame(rows)
        if not df.empty and not (df["Revenue"] > 0).any():
            df = df.drop(columns=["Revenue"])
        small_table(df.to_dict("records"), f"{base}-pages", 420)
        if not df.empty:
            ui.download(df, {"key": f"ga4-{client['id']}"}, base, f"{client['domain']} landing pages")
    i = 1
    if table.get("google_pages") is not None:
        with tabs[1]:
            g = data.get("gsc") or {}
            gtable = (g.get("tables") or {}).get(str(table["days"])) or {}
            rows = ga4.joined_pages(gtable.get("pages"), table["google_pages"], client["domain"])
            dates = table.get("gsc_dates") or []
            st.caption("Each page's Search Console clicks beside its Google organic sessions in GA4, for the same "
                       "days" + (f" ({span_text(dates[0], dates[1])})" if dates else "") + ". They never match "
                       "exactly: GA4 misses visitors who decline cookies, and one click can start no session or "
                       "two.")
            small_table(rows, f"{base}-joined", 420)
        i = 2
    with tabs[i]:
        a, b = st.columns(2, gap="large")
        with a:
            small_table(ga4.split_rows(table["devices"], "deviceCategory"), f"{base}-devices")
        with b:
            small_table(ga4.split_rows(table["countries"], "country"), f"{base}-countries")


# ---------------------------------------------------------------------------
# The client card's Google numbers
# ---------------------------------------------------------------------------

def position_change_html(now, before):
    if now is None or before is None or round(now - before, 1) == 0:
        return ""
    better = now < before
    return f'<small class="{"pj-up" if better else "pj-down"}">{"+" if now > before else "-"}{abs(now - before):.1f}</small>'


def card_row(client, days):
    """A second row on the client card: Search Console clicks, impressions and position, GA4 organic sessions and
    key events. Empty when the client isn't connected or nothing is kept yet."""
    import clients_report as cr  # here, not at the top: it imports this module
    numbers = gd.card_numbers(client, days)
    if not numbers:
        return ""

    def cell(label, source, value, change, series):
        spark = ui.sparkline(series, width=120, height=34, label=f"{label} by day")
        return cr.cell(label, f'<div class="pj-big">{value}{change}</div><div class="pj-sub">{source}</div>'
                       + (f'<div class="pj-spark">{spark}</div>' if spark else ""))

    cells = []
    g = numbers.get("gsc")
    if g:
        now, before = g["current"], g["previous"]
        cells += [cell("Clicks", "Search Console", cr.number(now["clicks"]),
                       cr.change_html(now["clicks"] - before["clicks"]), g["clicks_series"]),
                  cell("Impressions", "Search Console", cr.number(now["impressions"]),
                       cr.change_html(now["impressions"] - before["impressions"]), g["shown_series"]),
                  cell("Avg. position", "Search Console", position_text(now["position"]),
                       position_change_html(now["position"], before["position"]), [])]
    a = numbers.get("ga4")
    if a:
        now, before = a["current"], a["previous"]
        cells += [cell("Organic sessions", "GA4", cr.number(now["sessions"]),
                       cr.change_html(now["sessions"] - before["sessions"]), a["sessions_series"]),
                  cell("Key events", "GA4, organic", cr.number(now["key_events"]),
                       cr.change_html(now["key_events"] - before["key_events"]), [])]
    return f'<div class="pj-grid pj-grid-google" style="--n:{len(cells)}">{"".join(cells)}</div>'
