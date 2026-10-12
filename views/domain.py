import streamlit as st

import core
import renderers
import ui

st.session_state.setdefault("dom_kw", True)
st.session_state.setdefault("dom_rows", 25)
st.session_state.setdefault("dom_bl", False)

ui.page_header("Domain overview",
               "Organic traffic, rankings and links for any domain, so you can size up a client or a competitor fast.")
m = core.market()

with st.container(key="hero-dom"):
    with st.form("dom_form", border=False, enter_to_submit=True):
        q, b = st.columns([6, 1], vertical_alignment="bottom")
        q.text_input("Domain", key="dom_target", persist_state="session",
                     placeholder="Enter a domain, like yourclient.com", label_visibility="collapsed")
        searched = b.form_submit_button("Analyze", type="primary", icon=":material/query_stats:", width="stretch")
    c1, c2, c3 = st.columns([1.3, 2, 1.7], vertical_alignment="bottom")
    c1.toggle("Top keywords", key="dom_kw", persist_state="session")
    c2.slider("Top keywords to load", 10, 100, step=5, key="dom_rows", persist_state="session",
              disabled=not st.session_state.get("dom_kw"))
    c3.toggle("Backlink summary", key="dom_bl", persist_state="session", help="Adds one Backlinks API request.")

dom = core.clean_domain(st.session_state.get("dom_target"))
if searched:
    for slot in ("dom", "dom_kw", "dom_bl"):
        st.session_state.pop(f"record_{slot}", None)
        st.session_state.pop(f"error_{slot}", None)
    if not dom:
        st.session_state.error_dom = "Type a domain first."
    else:
        base = {"target": dom, "location_code": m["loc_code"], "language_code": m["lang_code"]}
        core.execute("dom", "overview", f"Overview of {dom} ({m['country']})",
                     "/v3/dataforseo_labs/google/domain_rank_overview/live", [base])
        if st.session_state.get("dom_kw"):
            core.execute("dom_kw", "ranked", f"Top keywords for {dom} ({m['country']})",
                         "/v3/dataforseo_labs/google/ranked_keywords/live",
                         [{**base, "limit": int(st.session_state.dom_rows), "item_types": ["organic"],
                           "order_by": ["ranked_serp_element.serp_item.etv,desc"]}])
        if st.session_state.get("dom_bl"):
            core.execute("dom_bl", "backlinks", f"Backlinks for {dom}", "/v3/backlinks/summary/live",
                         [{"target": dom, "include_subdomains": True, "rank_scale": "one_hundred"}])

ui.show_error("dom")
record = st.session_state.get("record_dom")
if not record and not st.session_state.get("error_dom"):
    st.markdown("")
    ui.empty_state(
        "Size up any domain",
        "Type a client's or competitor's domain and press Analyze.",
        steps=[
            ("Traffic and rankings", "Estimated organic visits, ranking keywords and where they rank."),
            ("Top keywords", "The keywords sending the most traffic, with the page that ranks."),
            ("Links", "Turn on Backlink summary for domain rank and referring domains."),
        ],
    )
if record:
    how = st.session_state.get("how_dom", record.get("mode"))
    ui.status_line(record, how, extra_text=record.get("label", ""))
    renderers.render_overview(record, "dom", how=how)

if st.session_state.get("record_dom_bl") or st.session_state.get("error_dom_bl"):
    st.subheader("Backlinks", anchor=False)
    ui.show_error("dom_bl")
    if st.session_state.get("record_dom_bl"):
        renderers.render_backlinks(st.session_state.record_dom_bl, "dom_bl")

if st.session_state.get("record_dom_kw") or st.session_state.get("error_dom_kw"):
    st.subheader("Top ranking keywords", anchor=False)
    st.caption("Sorted by the traffic each keyword is estimated to send.")
    ui.show_error("dom_kw")
    if st.session_state.get("record_dom_kw"):
        renderers.render_ranked(st.session_state.record_dom_kw, "dom_kw")
