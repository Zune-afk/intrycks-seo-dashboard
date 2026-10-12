import pandas as pd
import streamlit as st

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

ui.page_header("Technical audit", section="Audits",
               subtitle="Crawl a site page by page for errors, redirects, metadata gaps and slow pages. Costs apply only when you start a crawl.")


def settings_now():
    return {"pages": int(st.session_state.ta_pages), "mode": st.session_state.ta_mode,
            "lighthouse": bool(st.session_state.ta_lighthouse), "schema": bool(st.session_state.ta_schema),
            "sitemap": bool(st.session_state.ta_sitemap), "spell": bool(st.session_state.ta_spell)}


record = st.session_state.get("record_ta")
crawling = bool(record and record.get("status") == "crawling")

# Setup -------------------------------------------------------------------------
with st.container(key="hero-ta"):
    with st.form("ta_form", border=False, enter_to_submit=True):
        with st.container(horizontal=True, vertical_alignment="bottom"):
            st.text_input("Site to crawl", key="ta_target", persist_state="session",
                         placeholder="Enter a domain or start URL, like yourclient.com", label_visibility="collapsed")
            start = st.form_submit_button("Start crawl", type="primary", icon=":material/travel_explore:", width="content",
                                         disabled=crawling)
    settings_box = st.expander("Crawl settings", expanded=not (record and record.get("report")))
    c1, c2 = settings_box.columns([1.1, 2], gap="large")
    with c1:
        st.slider("Pages to crawl, at most", 10, 1000, step=10, key="ta_pages", persist_state="session",
                  help="The crawl stops at this limit. You're only charged for pages actually crawled.")
        st.checkbox(f"Lighthouse on the home page, ${ta.LIGHTHOUSE_PRICE:.3f}", key="ta_lighthouse",
                    persist_state="session", help="Google's mobile performance test with Core Web Vitals for the home page.")
        st.checkbox("Check structured data", key="ta_schema", persist_state="session",
                    help="Validates schema markup (JSON-LD and microdata) on crawled pages.")
        st.checkbox("Read the sitemap too", key="ta_sitemap", persist_state="session",
                    help="Finds pages listed in the sitemap as well as linked pages. Makes orphan page detection more complete.")
        st.checkbox("Check spelling (English)", key="ta_spell", persist_state="session")
    with c2:
        st.radio("Crawl mode", list(ta.CRAWL_MODES), key="ta_mode", persist_state="session", horizontal=True,
                 format_func=lambda k: f"{k} (${ta.CRAWL_MODES[k]['price'] * 1000:.2f} per 1,000 pages)")
        ui.hint(ta.CRAWL_MODES[st.session_state.ta_mode]["help"])
        s = settings_now()
        est = ta.estimate(s["pages"], s["mode"], s["lighthouse"])
        if core.is_live():
            st.markdown(f"<div class='estimate'>Estimated cost: <b>about ${est:.3f}</b> for up to "
                        f"{s['pages']:,} pages. DataForSEO reserves this when the crawl starts and refunds pages "
                        "that aren't crawled. Opening the report afterwards is free.</div>", unsafe_allow_html=True)
        else:
            st.markdown(f"<div class='estimate'>Free in Sandbox, which returns sample data. "
                        f"On Live this crawl would cost about <b>${est:.3f}</b>.</div>", unsafe_allow_html=True)

if start:
    target = (st.session_state.get("ta_target") or "").strip()
    st.session_state.pop("error_ta", None)
    if not core.clean_domain(target):
        st.session_state.error_ta = "Type a domain or start URL first."
    else:
        try:
            with st.spinner("Starting the crawl..."):
                record = ta.start_crawl(target, settings_now())
            st.session_state.record_ta = record
            core.queue_toast("Crawl started. This page updates on its own.", ":material/travel_explore:")
            st.rerun()
        except core.DataForSEOError as err:
            st.session_state.error_ta = str(err)

ui.show_error("ta")


# Progress ------------------------------------------------------------------------
@st.fragment(run_every=4)
def crawl_progress():
    rec = st.session_state.get("record_ta")
    if not rec or rec.get("status") != "crawling":
        return
    domain = (rec.get("extra") or {}).get("domain", "")
    try:
        status = ta.get_status(rec)
    except core.DataForSEOError as err:
        st.warning(f"Couldn't check the crawl's progress. {err}", icon=":material/sync_problem:")
        return
    done = status["crawled"] / status["max"] if status["max"] else 0.0
    with ui.card("crawlbox"):
        st.markdown(f"**Crawling {domain}**")
        st.progress(min(done, 1.0), text=f"{core.fmt_int(status['crawled'])} of up to {core.fmt_int(status['max'])} "
                                         f"pages crawled, {core.fmt_int(status['queue'])} waiting in the queue")
        st.caption("This checks for progress every few seconds. You can use other pages meanwhile; the crawl runs on "
                   "DataForSEO's side and you can reopen it under Your crawls.")
    if status["progress"] == "finished":
        with st.spinner("Crawl finished. Building the report..."):
            ta.finish(rec)
        st.session_state.record_ta = rec
        core.queue_toast("Report ready.", ":material/task_alt:")
        st.rerun()


if crawling:
    crawl_progress()
    if st.button("Stop crawl now", key="ta_stop", icon=":material/stop_circle:",
                 help="Stops the crawl and builds the report from the pages crawled so far. "
                      "You're only charged for those pages."):
        try:
            ta.stop_crawl(record)
            core.queue_toast("Stopping the crawl. The report will build from the pages crawled so far.",
                             ":material/stop_circle:")
        except core.DataForSEOError as err:
            st.session_state.error_ta = str(err)
        st.rerun()
elif record and record.get("report"):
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
            ("Health score and grades", "Intrycks scoring: 100 minus 15, 8, 3 or 1 point per Critical, High, Medium or Low finding."),
            ("Finding cards", "What, where (full URLs with evidence) and impact for each issue, plus owners to assign."),
            ("Pages, links and speed", "Every crawled page, broken links, redirect chains, duplicates and load times."),
        ],
    )

# Past crawls ------------------------------------------------------------------------
crawls = [r for r in core.list_saved() if r.get("module") == "technical"]
if crawls:
    st.markdown("")
    st.subheader("Your crawls", anchor=False)
    table = pd.DataFrame([{
        "Started": core.format_date(r.get("created")),
        "Site": (r.get("extra") or {}).get("domain"),
        "Pages": len((r.get("report") or {}).get("pages") or []) or None,
        "Mode": ((r.get("extra") or {}).get("settings") or {}).get("mode"),
        "Status": "Finished" if r.get("report") else "Crawling",
        "Cost": float(r.get("cost") or 0),
    } for r in crawls])
    st.caption("Tick a row to open that crawl. Finished reports open for free.")
    event = st.dataframe(table, hide_index=True, width="stretch", key="ta-crawls", on_select="rerun",
                         selection_mode="single-row",
                         column_config={"Cost": st.column_config.NumberColumn(format="$%.4f")},
                         height=min(42 + 35 * len(table), 300))
    rows = event.selection.rows if event and event.selection else []
    if rows:
        chosen = crawls[rows[0]]
        current = st.session_state.get("record_ta") or {}
        if chosen.get("key") != current.get("key"):
            st.session_state.record_ta = chosen
            st.rerun()
