import pandas as pd
import streamlit as st

import core
import schema_check as sc
import schema_report
import ui

ui.page_header("Schema checker", section="Audits", show_market=False,
               subtitle="Check any page's structured data: how many schema items it has, what types they are, and "
                        "anything that doesn't follow schema.org's rules.")
st.session_state.setdefault("schema_source", "Page address")

with st.container(key="hero-schema"):
    ui.card_title("Check a page", "Paste the page's address, or paste its code to check structured data before it "
                                  "goes live. JSON-LD, Microdata and RDFa are all read.")
    source = st.segmented_control("Check", ["Page address", "Pasted code"], key="schema_source", required=True,
                                  label_visibility="collapsed")
    if source == "Page address":
        st.text_input("Page address", key="schema_url", placeholder="Like: clientdental.com/services/implants",
                      persist_state="session")
    else:
        st.text_area("Page code or JSON-LD", key="schema_code", height=180,
                     placeholder="Paste the page's HTML (in your browser: right click, View page source), or just "
                                 "the JSON-LD.")
    st.markdown("<div class='estimate'>" + ("Free: the page is read straight from your computer, not through DataForSEO."
                if source == "Page address" else "Free: the code is checked on your computer and isn't sent anywhere.")
                + "</div>", unsafe_allow_html=True)
    go = st.button("Check page" if source == "Page address" else "Check code", type="primary", key="schema_go",
                   icon=":material/data_object:")

if go:
    st.session_state.pop("error_schema", None)
    try:
        if source == "Page address":
            with st.spinner("Reading the page..."):
                record = sc.check_page(st.session_state.get("schema_url") or "")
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
if record:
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
checks = [r for r in core.list_saved() if r.get("module") == "schema"]
if checks:
    st.markdown("")
    st.subheader("Your schema checks", anchor=False)
    table = pd.DataFrame([{**{"Date": core.format_date(r.get("created")),
                              "Page": (r.get("extra") or {}).get("url") or "Pasted code"},
                           **{k: v for k, v in sc.summary(r).items() if k in ("items", "errors", "warnings")}}
                          for r in checks]).rename(columns={"items": "Items", "errors": "Errors", "warnings": "Warnings"})
    with ui.card("schema-checks"):
        st.caption("Tick a row to open that check.")
        event = st.dataframe(table, hide_index=True, width="stretch", key="schema-checks-table", on_select="rerun",
                             selection_mode="single-row", height=ui.table_height(len(table), 320))
    rows = event.selection.rows if event and event.selection else []
    if rows and checks[rows[0]].get("key") != (st.session_state.get("record_schema") or {}).get("key"):
        st.session_state.record_schema = checks[rows[0]]
        st.rerun()
