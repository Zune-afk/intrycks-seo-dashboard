import json

import pandas as pd
import streamlit as st

import clients as cl
import core
import tech_audit as ta
import tech_report
import ui

st.session_state.setdefault("ta_pages", 100)
st.session_state.setdefault("ta_mode", "Standard")
st.session_state.setdefault("ta_lighthouse", False)
st.session_state.setdefault("ta_schema", True)
st.session_state.setdefault("ta_sitemap", True)
st.session_state.setdefault("ta_spell", False)
st.session_state.setdefault("ta_agent", next(iter(ta.AGENTS)))
st.session_state.setdefault("ta_exclude", "")
st.session_state.setdefault("ta_skip", list(ta.SKIP_TYPES))

ui.page_header("Technical audit", section="Audits",
               subtitle="Crawl a site page by page for errors, redirects, metadata gaps and slow pages. Costs apply only when you start a crawl.")


def settings_now():
    return {"pages": int(st.session_state.ta_pages), "mode": st.session_state.ta_mode,
            "lighthouse": bool(st.session_state.ta_lighthouse), "schema": bool(st.session_state.ta_schema),
            "sitemap": bool(st.session_state.ta_sitemap), "spell": bool(st.session_state.ta_spell),
            "agent": st.session_state.ta_agent, "exclude": ta.clean_patterns(st.session_state.ta_exclude),
            "skip_types": list(st.session_state.ta_skip)}


def session_crawls():
    """Sandbox crawls of this visit. Live crawls are saved, so they're listed from the saved results."""
    return st.session_state.setdefault("ta_session", {})


def remember(rec):
    if rec.get("mode") != "live":
        session_crawls()[rec["key"]] = rec


def all_crawls():
    saved = [r for r in core.list_saved() if r.get("module") == "technical"]
    for r in saved:
        ta.settle(r)  # older crawls showed the amount reserved; they now show what was charged
    keys = {r["key"] for r in saved}
    return sorted(saved + [r for r in session_crawls().values() if r["key"] not in keys],
                  key=lambda r: (r.get("created") or "", r.get("key") or ""), reverse=True)


def running():
    return [r for r in all_crawls() if r.get("status") == "crawling"]


def domain_of(rec):
    return (rec.get("extra") or {}).get("domain", "")


def begin(target, settings):
    """Start a crawl, unless the same crawl (site, mode, data source) is already running."""
    domain = core.clean_domain(target)
    if not core.valid_domain(domain):
        st.session_state.error_ta = core.DOMAIN_HINT  # checked before anything is sent, so nothing is charged
        return
    mode = "live" if core.is_live() else "sandbox"
    twin = [r for r in running() if domain_of(r) == domain and ta.settings_of(r).get("mode") == settings["mode"]
            and r.get("mode") == mode]
    if twin:
        st.session_state.error_ta = (f"A {settings['mode']} crawl of {domain} is already running. Its progress is "
                                     "shown below, and you can start crawls of other sites meanwhile.")
        return
    try:
        with st.spinner("Starting the crawl..."):
            rec = ta.start_crawl(target, settings)
    except core.DataForSEOError as err:
        st.session_state.error_ta = str(err)
        return
    remember(rec)
    st.session_state.record_ta = rec
    others = len(running()) - 1
    core.queue_toast("Crawl started. This page updates on its own." + (
        f" {others} other crawl{'s are' if others != 1 else ' is'} still running." if others > 0 else ""),
        ":material/travel_explore:")
    st.rerun()


record = st.session_state.get("record_ta")
has_report = bool(record and record.get("report"))

# Setup -------------------------------------------------------------------------
with st.container(key="hero-ta"):
    with st.form("ta_form", border=False, enter_to_submit=True):
        with st.container(horizontal=True, vertical_alignment="bottom"):
            st.text_input("Site to crawl", key="ta_target", persist_state="session",
                         placeholder="Enter a domain or start URL, like yourclient.com", label_visibility="collapsed")
            start = st.form_submit_button("Start crawl", type="primary", icon=":material/travel_explore:", width="content")
    # a key keeps the box open or closed as you left it, so a click inside it isn't lost when a report loads
    settings_box = st.expander("Crawl settings", expanded=not has_report, key="ta_settings_box")
    c1, c2 = settings_box.columns([1.1, 2], gap="large")
    with c1:
        st.slider("Pages to crawl, at most", 10, 1000, step=10, key="ta_pages", persist_state="session",
                  help="The crawl stops at this limit. You're only charged for pages actually crawled.")
        st.checkbox(f"Lighthouse on the home page, ${ta.LIGHTHOUSE_PRICE:.3f}", key="ta_lighthouse",
                    persist_state="session", help="Google's mobile performance test with Core Web Vitals for the home page.")
        st.checkbox("Check structured data", key="ta_schema", persist_state="session",
                    help="Validates schema markup (JSON-LD, Microdata and RDFa) on crawled pages, with the types on "
                         "each page.")
        st.checkbox("Read the sitemap too", key="ta_sitemap", persist_state="session",
                    help="Finds pages listed in the sitemap as well as linked pages, and checks the sitemap against "
                         "the crawl. Makes orphan page detection more complete.")
        st.checkbox("Check spelling (English)", key="ta_spell", persist_state="session")
    with c2:
        st.radio("Crawl mode", list(ta.CRAWL_MODES), key="ta_mode", persist_state="session", horizontal=True,
                 format_func=lambda k: f"{k} (${ta.CRAWL_MODES[k]['price'] * 1000:.2f} per 1,000 pages)")
        ui.hint(ta.CRAWL_MODES[st.session_state.ta_mode]["help"])
        st.selectbox("Crawl as", list(ta.AGENTS), key="ta_agent", persist_state="session",
                     help="The name the crawler gives the site. Googlebot shows what Google is served; some sites "
                          "and firewalls block crawlers that say they're Googlebot but don't come from Google.")
        s = settings_now()
        est = ta.estimate(s["pages"], s["mode"], s["lighthouse"])
        if core.is_live():
            st.markdown(f"<div class='estimate'>Estimated cost: <b>about ${est:.3f}</b> for up to "
                        f"{s['pages']:,} pages. DataForSEO reserves this when the crawl starts and refunds pages "
                        "that aren't crawled. Opening the report afterwards is free.</div>", unsafe_allow_html=True)
        else:
            st.markdown(f"<div class='estimate'>Free in Sandbox, which returns sample data. "
                        f"On Live this crawl would cost about <b>${est:.3f}</b>.</div>", unsafe_allow_html=True)
    e1, e2 = settings_box.columns([1.1, 2], gap="large")
    e1.text_area("Leave out URLs matching", key="ta_exclude", persist_state="session", height=90,
                 placeholder="/author/*\n*?replytocom=*",
                 help="One pattern per line; * matches anything. Patterns that start with / are sent to the crawler "
                      "as robots.txt rules, so those pages aren't crawled or charged. All of them are left out of "
                      "the report.")
    e2.multiselect("Page types left out of the content checks", [t for t in ta.TYPE_NAMES if t != "Home page"],
                   key="ta_skip", persist_state="session",
                   help="Archive pages are lists of other pages, so title, description, heading, thin and duplicate "
                        "content checks skip them. Pages kept out of search (noindex, blocked or canonicalised "
                        "elsewhere) are skipped too. Both can be changed on a report later.")

if start:
    target = (st.session_state.get("ta_target") or "").strip()
    st.session_state.pop("error_ta", None)
    if not core.clean_domain(target):
        st.session_state.error_ta = "Type a domain or start URL first."
    else:
        begin(target, settings_now())

ui.show_error("ta")


# Progress ------------------------------------------------------------------------
@st.fragment(run_every=4)
def crawl_progress():
    now = running()
    if not now:
        return
    stopping = st.session_state.setdefault("ta_stopping", set())
    done = []
    with ui.card("crawlbox"):
        st.markdown(f"**Crawling {len(now)} sites**" if len(now) > 1 else f"**Crawling {domain_of(now[0])}**")
        for rec in now:
            try:
                status = ta.get_status(rec)
            except core.DataForSEOError as err:
                st.warning(f"Couldn't check the progress of {domain_of(rec)}. {err}", icon=":material/sync_problem:")
                continue
            st.session_state.setdefault("ta_progress", {})[rec["key"]] = status
            share = status["crawled"] / status["max"] if status["max"] else 0.0
            name = f"{domain_of(rec)}, {ta.settings_of(rec).get('mode', 'Standard')}: " if len(now) > 1 else ""
            with st.container(horizontal=True, vertical_alignment="center"):
                st.progress(min(share, 1.0), text=f"{name}{core.fmt_int(status['crawled'])} of up to "
                                                  f"{core.fmt_int(status['max'])} pages crawled, "
                                                  f"{core.fmt_int(status['queue'])} waiting in the queue")
                if rec["key"] in stopping:
                    st.caption("Stopping...")
                elif st.button("Stop", key=f"ta_stop_{rec['key']}", icon=":material/stop_circle:",
                               help="Stops the crawl and builds the report from the pages crawled so far. "
                                    "You're only charged for those pages."):
                    try:
                        ta.stop_crawl(rec)
                        stopping.add(rec["key"])
                        st.toast("Stopping the crawl. The report will build from the pages crawled so far.",
                                 icon=":material/stop_circle:")
                    except core.DataForSEOError as err:
                        st.warning(str(err))
            if status["progress"] == "finished":
                done.append(rec)
        st.caption("This checks for progress every few seconds. You can start other crawls or use other pages "
                   "meanwhile; crawls run on DataForSEO's side and you can reopen them under Your crawls.")
    for rec in done:
        with st.spinner(f"The crawl of {domain_of(rec)} finished. Building the report..."):
            ta.finish(rec)
        remember(rec)
        stopping.discard(rec["key"])
        current = st.session_state.get("record_ta") or {}
        if current.get("key") == rec["key"] or not current.get("report"):
            st.session_state.record_ta = rec
            core.queue_toast("Report ready.", ":material/task_alt:")
        else:
            core.queue_toast(f"The report for {domain_of(rec)} is ready. Open it under Your crawls.",
                             ":material/task_alt:")
    if done:
        st.rerun()


if running():
    crawl_progress()


def retry_box(rec):
    settings = ta.settings_of(rec)
    est = ta.estimate(int(settings.get("pages") or 100), settings.get("mode") or "Standard", settings.get("lighthouse"))
    target = (rec.get("extra") or {}).get("target") or domain_of(rec)
    with st.container(horizontal=True, vertical_alignment="center"):
        again = st.button("Retry this crawl", type="primary", key=f"ta_retry_{rec['key']}", icon=":material/refresh:")
        st.caption("Same site and settings. " + (f"About ${est:.3f}, reserved at the start and refunded for pages "
                                                  "that aren't crawled." if core.is_live() else "Free in Sandbox."))
    if again:
        st.session_state.pop("error_ta", None)
        begin(target, {**{"pages": 100, "mode": "Standard"}, **settings})
        ui.show_error("ta")


if record and record.get("status") == "crawling":
    st.caption("The report opens here when the crawl finishes.")
elif has_report:
    if ta.failed(record):
        retry_box(record)
    how = "sandbox" if record.get("mode") == "sandbox" else "saved"
    ui.status_line(record, how if how == "sandbox" else "live", extra_text=record.get("label", ""))
    tech_report.render_report(record, "ta")
else:
    st.markdown("")
    ui.empty_state(
        icon="construction", title="Crawl a site to see its technical health", text=
        "Type the client's domain, pick how many pages and a crawl mode, and press Start crawl. "
        "Standard mode checks 100 pages for about a cent and a half.",
        steps=[
            ("Health score and grades", "The share of pages with no Critical or High issue, plus a grade for each category."),
            ("Finding cards", "What, where (full URLs with evidence) and impact for each issue, plus owners to assign."),
            ("Pages, links and speed", "Every crawled page, broken links, redirect chains, duplicates and load times."),
        ],
    )


# Past crawls ------------------------------------------------------------------------
def pages_text(rec):
    if rec.get("status") == "crawling":
        seen = (st.session_state.get("ta_progress") or {}).get(rec["key"]) or {}
        return f"{core.fmt_int(seen.get('crawled') or 0)} so far"
    return core.fmt_int(len(ta.report_pages(rec)))


def status_text(rec):
    if rec.get("status") == "crawling":
        return "Crawling"
    return "Didn't crawl" if ta.failed(rec) else "Finished"


def health_of(rec):
    if not rec.get("report") or ta.failed(rec):
        return ""
    score = cl.crawl_summary(rec)["score"]
    return "" if score is None else str(score)


def charged_text(rec):
    if rec.get("mode") != "live":
        return "Free"
    return f"${float(rec.get('cost') or 0):.4f}" + (" reserved" if rec.get("status") == "crawling" else "")


crawls = all_crawls()
if crawls:
    st.markdown("")
    st.subheader("Your crawls", anchor=False)
    table = pd.DataFrame([{
        "Started": core.format_date(r.get("created")), "Site": domain_of(r),
        "Mode": ta.settings_of(r).get("mode"), "Pages": pages_text(r), "Health": health_of(r),
        "Status": status_text(r), "Data": "Live" if r.get("mode") == "live" else "Sandbox",
        "Charged": charged_text(r),
    } for r in crawls])
    if (table["Data"] == "Live").all():
        table = table.drop(columns=["Data"])
    table = ui.without_costs(table)
    st.caption("Tick a row to open that crawl. Every Live crawl is kept here; Sandbox crawls stay until you close "
               "the dashboard. Finished reports open for free.")
    event = st.dataframe(table, hide_index=True, width="stretch", key="ta-crawls", on_select="rerun",
                         selection_mode="single-row",
                         column_config={"Charged": st.column_config.TextColumn(
                                            help="What DataForSEO charged: the pages crawled, plus Lighthouse. Crawls "
                                                 "still running show the amount reserved."),
                                        "Health": st.column_config.TextColumn(help="The share of pages with no "
                                                                                   "Critical or High finding")},
                         height=ui.table_height(len(table), 300))
    rows = event.selection.rows if event and event.selection else []
    if rows:
        chosen = crawls[rows[0]]
        current = st.session_state.get("record_ta") or {}
        if chosen.get("key") != current.get("key"):
            st.session_state.record_ta = chosen
            st.rerun()


# Compare ------------------------------------------------------------------------------
def crawl_label(rec):
    return (f"{core.format_date(rec.get('created'))}, {ta.settings_of(rec).get('mode', 'Standard')}"
            f"{', Sandbox' if rec.get('mode') != 'live' else ''}")


def compared(old, new):
    """The comparison of two crawls, kept for this visit while neither report changes."""
    def sig(rec):
        report = rec.get("report") or {}
        return [rec["key"], report.get("fetched"), report.get("details"), ta.view_of(rec)]

    key = json.dumps([sig(old), sig(new)], sort_keys=True, default=str)
    cache = st.session_state.setdefault("ta_compare_cache", {})
    if key not in cache:
        cache.clear()
        js = None
        if ta.renders_js(old) != ta.renders_js(new):
            raw, rendered = (new, old) if ta.renders_js(old) else (old, new)
            js = ta.render_diff(raw, rendered)
        cache[key] = (ta.compare(old, new), js)
    return cache[key]


def compare_section(finished):
    by_site = {}
    for rec in finished:
        by_site.setdefault(domain_of(rec), []).append(rec)
    sites = [d for d, recs in by_site.items() if len(recs) > 1]
    if not sites:
        return
    st.markdown("")
    st.subheader("Compare two crawls", anchor=False)
    st.caption("Issues that are new, fixed or still open between two crawls of a site. A JavaScript crawl against "
               "one without JavaScript also shows what only exists after JavaScript runs.")
    current = domain_of(st.session_state.get("record_ta") or {})
    a, b, c = st.columns([1, 1.2, 1.2])
    site = a.selectbox("Site", sites, index=sites.index(current) if current in sites else 0, key="ta_cmp_site")
    recs = sorted(by_site[site], key=lambda r: r.get("created") or "")
    labels = {r["key"]: crawl_label(r) for r in recs}
    keys = [r["key"] for r in recs]
    older_key = b.selectbox("Older crawl", keys, index=len(keys) - 2, format_func=labels.get, key=f"ta_cmp_old_{site}")
    newer_key = c.selectbox("Newer crawl", keys, index=len(keys) - 1, format_func=labels.get, key=f"ta_cmp_new_{site}")
    if older_key == newer_key:
        st.caption("Pick two different crawls.")
        return
    old, new = (next(r for r in recs if r["key"] == k) for k in (older_key, newer_key))
    if (old.get("created") or "") > (new.get("created") or ""):
        old, new = new, old
    diff, js = compared(old, new)
    counts = {k: len([r for r in diff["rows"] if r["Change"] == k]) for k in ("New", "Fixed", "Still open", "Not checked")}
    before, after = diff["health"]
    move = "" if None in (before, after) else f"{'+' if after - before > 0 else ''}{after - before} points"
    tiles = [tech_report.tile("Health score", f"{'n/a' if after is None else after}",
                              f"was {'n/a' if before is None else before}{f', {move}' if move else ''}"),
             tech_report.tile("New issues", counts["New"], "pages with an issue the older crawl didn't have",
                              ui.BAD if counts["New"] else None),
             tech_report.tile("Fixed", counts["Fixed"], "issues gone in the newer crawl",
                              ui.GOOD if counts["Fixed"] else None),
             tech_report.tile("Still open", counts["Still open"], "in both crawls"),
             tech_report.tile("Pages crawled", core.fmt_int(diff["pages"][1]), f"was {core.fmt_int(diff['pages'][0])}")]
    st.markdown(f'<div class="tiles">{"".join(tiles)}</div>', unsafe_allow_html=True)
    if counts["Not checked"]:
        st.caption(f"{counts['Not checked']} issues from the older crawl weren't checked in the newer one (another "
                   "crawl mode or setting), so they're not counted as fixed.")
    if diff["by_finding"]:
        st.markdown("**By finding**")
        summary = pd.DataFrame(diff["by_finding"])
        summary = summary[["Severity", "Finding", "New", "Fixed", "Still open", "Not checked"]]
        if not counts["Not checked"]:
            summary = summary.drop(columns=["Not checked"])
        summary["Severity"] = summary["Severity"].apply(lambda s: [s])
        st.dataframe(summary, hide_index=True, width="stretch", key="ta-cmp-findings",
                     column_config={"Severity": st.column_config.MultiselectColumn(
                         options=ta.SEVERITY_ORDER, color=[ta.SEVERITY_TINT[x] for x in ta.SEVERITY_ORDER], width="small"),
                         "Finding": st.column_config.TextColumn(width="large")},
                     height=ui.table_height(len(summary), 360))
        show = st.pills("Show", ["New", "Fixed", "Still open", "Not checked"], selection_mode="multi",
                        default=["New", "Fixed"], key="ta_cmp_show")
        detail = pd.DataFrame([r for r in diff["rows"] if r["Change"] in (show or [])])
        if not detail.empty:
            st.dataframe(detail, hide_index=True, width="stretch", key="ta-cmp-rows",
                         column_config={"URL": st.column_config.LinkColumn(width="medium"),
                                        "Evidence": st.column_config.TextColumn(width="medium")},
                         height=ui.table_height(len(detail), 420))
        ui.download(pd.DataFrame(diff["rows"]), new, "ta-cmp", f"crawl-compare-{site}", label="Download the comparison")
    if diff["only_new"] or diff["only_old"]:
        st.caption(f"{len(diff['only_new'])} pages were crawled only in the newer crawl and {len(diff['only_old'])} "
                   "only in the older one.")
    if js is not None:
        st.markdown("**Only after JavaScript runs**")
        if js["rows"]:
            df = pd.DataFrame(js["rows"])
            st.dataframe(df, hide_index=True, width="stretch", key="ta-cmp-js",
                         column_config={"URL": st.column_config.LinkColumn(width="medium")},
                         height=ui.table_height(len(df), 420))
            ui.download(df, new, "ta-cmp-js", f"javascript-differences-{site}")
        else:
            st.caption("Text, links, canonicals, titles, H1s and descriptions match with and without JavaScript.")
        if js["only_rendered"]:
            st.markdown(f"Pages found only when JavaScript ran ({len(js['only_rendered'])}), reached through links "
                        "that JavaScript adds:")
            st.dataframe(pd.DataFrame({"URL": js["only_rendered"]}), hide_index=True, width="stretch",
                         key="ta-cmp-jspages", column_config={"URL": st.column_config.LinkColumn(width="large")},
                         height=ui.table_height(len(js["only_rendered"]), 240))


compare_section([r for r in crawls if r.get("report") and not ta.failed(r)])
