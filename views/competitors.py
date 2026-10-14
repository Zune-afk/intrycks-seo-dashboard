import streamlit as st

import core
import renderers
import ui

st.session_state.setdefault("comp_rows", 10)
st.session_state.setdefault("comp_ex", True)
st.session_state.setdefault("gap_rows", 50)

ui.page_header("Competitors and keyword gap", section="Research",
               subtitle="Find who competes with a client in Google, then compare the keywords they win.")
m = core.market()

# Step 1 --------------------------------------------------------------------------
st.subheader("1. Find competitors", anchor=False)
with st.container(key="hero-comp"):
    with st.form("comp_form", border=False, enter_to_submit=True):
        with st.container(horizontal=True, vertical_alignment="bottom"):
            st.text_input("Client domain", key="comp_target", persist_state="session",
                         placeholder="Enter the client's domain, like yourclient.com", label_visibility="collapsed")
            searched = st.form_submit_button("Find", type="primary", icon=":material/search:", width="content")
    c1, c2 = st.columns([2, 3], vertical_alignment="center")
    c1.slider("Competitors to load", 5, 50, step=5, key="comp_rows", persist_state="session")
    c2.toggle("Leave out giant sites like Wikipedia, Amazon and YouTube", key="comp_ex", persist_state="session")

target = core.clean_domain(st.session_state.get("comp_target"))
if searched:
    if not target:
        st.session_state.error_comp = "Type the client's domain first."
        st.session_state.pop("record_comp", None)
    else:
        # Organic results only. Without item_types, DataForSEO also counts Google Ads (its default is organic and paid).
        task = {"target": target, "location_code": m["loc_code"], "language_code": m["lang_code"],
                "limit": int(st.session_state.comp_rows) + 1, "exclude_top_domains": bool(st.session_state.comp_ex),
                "item_types": ["organic"]}
        core.execute("comp", "competitors", f"Competitors of {target} ({m['country']})",
                     "/v3/dataforseo_labs/google/competitors_domain/live", [task], extra={"target": target},
                     estimate=core.labs_estimate(task["limit"]))

ui.show_error("comp")
record = st.session_state.get("record_comp")
picked_row = None
if not record:
    ui.empty_state(icon="compare_arrows", title="Who else ranks for your client's keywords?", text=
                   "Type the client's domain and press Find. You'll get the domains that share the most keywords "
                   "with it, and you can pick one to compare in step 2.")
else:
    how = st.session_state.get("how_comp", record.get("mode"))
    ui.status_line(record, how, extra_text=record.get("label", ""))
    with ui.card("comp-results"):
        ui.card_title("Organic competitors", "Tick the box next to a competitor to load it into step 2.")
        picked_row = renderers.render_competitors(record, "comp", how=how, selectable=True)

# Step 2 --------------------------------------------------------------------------
st.markdown("")
st.subheader("2. Find the keyword gap", anchor=False)
if picked_row and picked_row != st.session_state.get("gap_last_pick"):
    st.session_state.gap_last_pick = picked_row
    st.session_state.gap_typed = picked_row
with st.container(key="hero-gap"):
    with st.form("gap_form", border=False, enter_to_submit=True):
        with st.container(horizontal=True, vertical_alignment="bottom"):
            st.text_input("Competitor domain", key="gap_typed", persist_state="session",
                         placeholder="Select a competitor above, or type one, like competitor.com",
                         label_visibility="collapsed")
            gap_go = st.form_submit_button("Compare", type="primary", icon=":material/compare_arrows:", width="content")
    g1, g2 = st.columns([2, 3], vertical_alignment="center")
    g1.slider("Gap keywords to load", 10, 200, step=10, key="gap_rows", persist_state="session")
    with g2:
        ui.hint(f"Shows keywords the competitor ranks for in Google's organic results and {target or 'the client'} "
                "doesn't rank for at all. Google Ads aren't counted.")

gap_comp = core.clean_domain(st.session_state.get("gap_typed"))
if gap_go:
    if not target or not gap_comp:
        st.session_state.error_gap = "Fill in the client's domain in step 1 and a competitor here."
        st.session_state.pop("record_gap", None)
    else:
        task = {"target1": gap_comp, "target2": target, "intersections": False,
                "location_code": m["loc_code"], "language_code": m["lang_code"],
                "limit": int(st.session_state.gap_rows), "item_types": ["organic"],
                "order_by": ["keyword_data.keyword_info.search_volume,desc"]}
        core.execute("gap", "gap", f"Gap: {gap_comp} vs {target} ({m['country']})",
                     "/v3/dataforseo_labs/google/domain_intersection/live", [task],
                     extra={"competitor": gap_comp, "client": target, "country": m["country"], "language": m["language"]},
                     estimate=core.labs_estimate(task["limit"]))

ui.show_error("gap")
gap_record = st.session_state.get("record_gap")
if gap_record:
    how = st.session_state.get("how_gap", gap_record.get("mode"))
    ui.status_line(gap_record, how, extra_text=gap_record.get("label", ""))
    with ui.card("gap-results"):
        renderers.render_gap(gap_record, "gap", how=how)
