import pandas as pd
import streamlit as st

import clients_report
import competitor_report
import core
import renderers
import gbp_report
import lg_report
import prospect
import rank_report
import schema_report
import site_audit as sa
import tech_report
import ui

TYPE_FILTERS = {"All": None, "Keywords": "keywords", "SERP": "serp",
                "Competitors": ("competitors", "competitors_topics", "competitors_world", "comp_local"),
                "Keyword gap": "gap", "Rank checks": "rank_check",
                "Site audits": ("site_audit", "overview", "ranked", "backlinks"),
                "Technical audits": "technical", "Local grids": "localgrid", "Profile audits": "gbp",
                "Schema checks": ("schema", "schema_site"), "Project refreshes": "client_refresh"}
RENDERERS = dict(renderers.RENDERERS)
RENDERERS["site_audit"] = ("Site audit", sa.render_site_audit)
RENDERERS["technical"] = ("Technical audit", tech_report.render_report)
RENDERERS["localgrid"] = ("Local rank grid", lg_report.render_scan)
RENDERERS["gbp"] = ("Business Profile audit", gbp_report.render_report)
RENDERERS["rank_check"] = ("Rank check", rank_report.render_check)
RENDERERS["schema"] = ("Schema check", schema_report.render_report)
RENDERERS["schema_site"] = ("Site schema check", schema_report.render_site)
RENDERERS["client_refresh"] = ("Project refresh", clients_report.render_refresh)
RENDERERS["prospects"] = ("Prospect search", prospect.render_saved)
for module in ("competitors", "competitors_topics", "competitors_world", "comp_local"):
    RENDERERS[module] = ("Competitors", competitor_report.render_saved)

ui.page_header("Saved reports", section="Library",
               subtitle="Every Live search is saved here, and reopening one is free.", show_market=False)

records = list_all = core.list_saved()
if not list_all:
    ui.empty_state(icon="bookmarks", title="Nothing saved yet", text=
                   "Switch to Live in the sidebar and run any search. It lands here so you can reopen it "
                   "without using credit. Sandbox searches aren't saved.")
    st.page_link("views/keywords.py", label="Go to Keyword explorer", icon=":material/arrow_forward:")
    st.stop()

total = sum(float(r.get("cost") or 0) for r in list_all)
with st.container(key="kpis-saved"):
    k1, k2, k3, _ = st.columns(4)
    k1.metric("Saved searches", core.fmt_int(len(list_all)))
    k2.metric("Credit they cost", f"${total:.4f}")
    k3.metric("Latest", core.format_date(list_all[0].get("created")).split(",")[0])

library_card = ui.card("library")
library_card.__enter__()
# The type filter gets its own row: next to the search box it was too narrow to show every type.
kind = st.segmented_control("Type", list(TYPE_FILTERS), key="saved_type", default="All", required=True,
                            persist_state="session")
needle = st.text_input("Search saved reports", key="saved_q", placeholder="Search by keyword or domain",
                       persist_state="session", label_visibility="collapsed", icon=":material/search:")

wanted = TYPE_FILTERS.get(kind or "All")
if wanted:
    wanted = wanted if isinstance(wanted, tuple) else (wanted,)
    records = [r for r in records if r.get("module") in wanted]
else:
    # The daily update adds a rank check per client per day; they're under Rank checks
    records = [r for r in records if not (r.get("module") == "rank_check" and (r.get("extra") or {}).get("scheduled"))]
if needle:
    records = [r for r in records if needle.lower() in (r.get("label") or "").lower()]

if not records:
    library_card.__exit__(None, None, None)
    ui.empty_state("No saved reports match", "Try another type or a different search word.")
    st.stop()

table = pd.DataFrame([{
    "Date": core.format_date(r.get("created")),
    "Type": RENDERERS.get(r.get("module"), ("Other",))[0],
    "Search": r.get("label"),
    "Cost": float(r.get("cost") or 0),
} for r in records])
st.caption("Tick the box at the start of a row to open that report.")
event = st.dataframe(table, hide_index=True, width="stretch", key="saved-table",
                     on_select="rerun", selection_mode="single-row",
                     column_config={"Cost": st.column_config.NumberColumn(format="$%.4f", width="small"),
                                    "Date": st.column_config.TextColumn(width="small"),
                                    "Type": st.column_config.TextColumn(width="small")},
                     height=ui.table_height(len(table), 360))
library_card.__exit__(None, None, None)
rows = event.selection.rows if event and event.selection else []
if rows:
    chosen = records[rows[0]]
    name, renderer = RENDERERS.get(chosen.get("module"), (None, None))
    st.markdown("")
    st.subheader(chosen.get("label") or name, anchor=False)
    ui.status_line(chosen, "saved")
    if chosen.get("module") == "localgrid" and chosen.get("status") != "finished":
        st.info("This scan is still collecting results. Open it from the Local rank grid page.", icon=":material/info:")
    elif chosen.get("module") == "rank_check" and chosen.get("status") != "finished":
        st.info("This check is still collecting results. Open it from the Rank tracker page.", icon=":material/info:")
    elif chosen.get("module") == "comp_local" and chosen.get("status") != "finished":
        st.info("This search is still collecting results. Open it from the Competitors page.", icon=":material/info:")
    elif chosen.get("module") == "gbp" and chosen.get("status") != "finished":
        st.info("This audit is still collecting reviews and posts. Open it from the Business Profile audit page.",
                icon=":material/info:")
    elif chosen.get("module") == "technical" and not chosen.get("report"):
        st.info("This crawl hasn't finished building its report. Open it from the Technical audit page.",
                icon=":material/info:")
    elif renderer:
        renderer(chosen, "saved")
