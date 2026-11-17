import pandas as pd
import streamlit as st

import core
import schema_check as sc
import schema_report
import schema_site
import ui

ui.page_header("Schema checker", section="Audits", show_market=False,
               subtitle="Check any page's structured data: how many schema items it has, what types they are, and "
                        "anything that doesn't follow schema.org's rules.")
st.session_state.setdefault("schema_source", "Page address")

with st.container(key="hero-schema"):
    ui.card_title("Check a page or a site", "Paste a page's address, check the pages of a whole site from its home "
                                            "page, or paste code to check structured data before it goes live. "
                                            "JSON-LD, Microdata and RDFa are all read.")
    source = st.segmented_control("Check", ["Page address", "Site pages", "Pasted code"], key="schema_source",
                                  required=True, label_visibility="collapsed")
    if source == "Page address":
        st.text_input("Page address", key="schema_url", placeholder="Like: clientdental.com/services/implants",
                      persist_state="session")
    elif source == "Site pages":
        st.text_input("Home page", key="schema_home", placeholder="Like: clientdental.com", persist_state="session")
        a, b = st.columns([2, 1], vertical_alignment="bottom")
        a.segmented_control("Which pages", list(schema_site.SCOPES), key="schema_scope", required=True,
                            default="Menu pages", persist_state="session",
                            help="Menu pages: the home page and the pages its menu links to. Whole site: the pages "
                                 "in the site's XML sitemap (or the home page's links when it has none).")
        b.selectbox("Up to", schema_site.LIMITS, index=1, key="schema_limit", persist_state="session",
                    format_func=lambda n: f"{n} pages")
    else:
        st.text_area("Page code or JSON-LD", key="schema_code", height=180,
                     placeholder="Paste the page's HTML (in your browser: right click, View page source), or just "
                                 "the JSON-LD.")
    note = {"Page address": "Free: the page is read straight from your computer, not through DataForSEO.",
            "Site pages": f"Free: each page is read straight from your computer, one at a time, not through "
                          f"DataForSEO. Each page takes about 2 to 4 seconds to read.",
            "Pasted code": "Free: the code is checked on your computer and isn't sent anywhere."}[source]
    st.markdown(f"<div class='estimate'>{note}</div>", unsafe_allow_html=True)
    go = st.button({"Page address": "Check page", "Site pages": "Check pages", "Pasted code": "Check code"}[source],
                   type="primary", key="schema_go", icon=":material/data_object:")

if go:
    st.session_state.pop("error_schema", None)
    try:
        if source == "Page address":
            with st.spinner("Reading the page..."):
                record = sc.check_page(st.session_state.get("schema_url") or "")
        elif source == "Site pages":
            home = (st.session_state.get("schema_home") or "").strip()
            if not home:
                raise sc.FetchError("Type the site's home page first.")
            bar = st.progress(0.0, text="Reading the home page...")

            def show(done, total, url):
                bar.progress(done / total if total else 1.0,
                             text=f"Page {done + 1} of {total}: {url}" if url else "Done")

            record = schema_site.check_site(home, st.session_state.get("schema_scope") or "Menu pages",
                                            int(st.session_state.get("schema_limit") or 50), progress=show)
            bar.empty()
            st.session_state.record_schema = record
            st.rerun()
        else:
            if not (st.session_state.get("schema_code") or "").strip():
                raise sc.FetchError("Paste the code first.")
            record = sc.check_code(st.session_state.schema_code, source="code")
        st.session_state.record_schema = sc.save(record)
        st.rerun()
    except sc.FetchError as err:
        st.session_state.error_schema = str(err)

ui.show_error("schema")

record = st.session_state.get("record_schema")
if record and record.get("module") == "schema_site":
    ui.status_line(record, "free", extra_text=record.get("label", ""))
    schema_report.render_site(record, "schema")
elif record:
    ui.status_line(record, "free", extra_text=record.get("label", ""))
    schema_report.render_report(record, "schema")
else:
    ui.empty_state(
        icon="data_object", title="Check a page's structured data",
        text="Paste a page address and press Check page. It's free and takes a few seconds.",
        steps=[("What's there", "Every schema item on the page, in JSON-LD, Microdata or RDFa, with its type."),
               ("Schema.org's rules", "Unknown types and properties, properties on the wrong type, and values not "
                                      "written the way schema.org expects."),
               ("Before it goes live", "Paste code instead of an address to check markup you're still writing.")])

# Past checks ----------------------------------------------------------------------
checks = [r for r in core.list_saved() if r.get("module") in ("schema", "schema_site")]
if checks:
    st.markdown("")
    st.subheader("Your schema checks", anchor=False)
    def row(r):
        if r.get("module") == "schema_site":
            s = schema_site.summary(r)
            return {"Date": core.format_date(r.get("created")),
                    "Page": f"{(r.get('extra') or {}).get('home')} ({(r.get('extra') or {}).get('scope', '').lower()}, "
                            f"{s['pages']} pages)", "Items": None, "Errors": s["errors"], "Warnings": s["warnings"]}
        s = sc.summary(r)
        return {"Date": core.format_date(r.get("created")), "Page": (r.get("extra") or {}).get("url") or "Pasted code",
                "Items": s["items"], "Errors": s["errors"], "Warnings": s["warnings"]}

    table = pd.DataFrame([row(r) for r in checks])
    with ui.card("schema-checks"):
        st.caption("Tick a row to open that check.")
        event = st.dataframe(table, hide_index=True, width="stretch", key="schema-checks-table", on_select="rerun",
                             selection_mode="single-row", height=ui.table_height(len(table), 320))
    rows = event.selection.rows if event and event.selection else []
    if rows and checks[rows[0]].get("key") != (st.session_state.get("record_schema") or {}).get("key"):
        st.session_state.record_schema = checks[rows[0]]
        st.rerun()
