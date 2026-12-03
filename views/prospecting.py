"""Prospecting: find businesses with their own website for the sales team (step 1 of the plan: a Google Maps
search by category and place, or a CSV of domains)."""

import pandas as pd
import streamlit as st

import core
import prospect as pr
import ui

ui.page_header("Prospecting", section="Sales",
               subtitle="Find businesses with their own website, by category and place, or from a list of domains. "
                        "Traffic, leads, contacts and email drafts come next.")
st.session_state.setdefault("pr_source", "Search Google Maps")
st.session_state.setdefault("pr_depth", 100)


def search():
    category = (st.session_state.get("pr_category") or "").strip()
    place = (st.session_state.get("pr_place") or "").strip()
    if not category:
        st.session_state.error_pr = "Type the kind of business first, like dentist or plumber."
        return
    m = core.market()
    payload = pr.search_payload(category, place, m, int(st.session_state.get("pr_depth") or 100))
    label = f"Prospects: {payload[0]['keyword']} ({m['country']})"
    if core.execute("pr", pr.MODULE, label, pr.PATH_MAPS, payload,
                    extra={"category": category, "place": place, "country": m["country"]},
                    estimate=pr.MAPS_PRICE, runner=pr.runner()):
        record = st.session_state["record_pr"]
        rows, skipped = pr.businesses(record)
        st.session_state.pr_list = pr.prospect_list(rows, skipped, "search", label, record)


def upload():
    file = st.session_state.get("pr_csv")
    if file is None:
        st.session_state.error_pr = "Choose a CSV file first."
        return
    rows, skipped = pr.read_csv(file.getvalue())
    extra = max(len(rows) - pr.MAX_DOMAINS, 0)
    st.session_state.pop("error_pr", None)
    st.session_state.pr_list = pr.prospect_list(rows[:pr.MAX_DOMAINS], skipped, "csv", f"Prospects: {file.name}")
    st.session_state.pr_list["extra"] = extra


with ui.card("pr-find"):
    ui.card_title("1. Find businesses", "Search Google Maps for a kind of business in a place, or bring your own "
                                        "list of domains.")
    source = st.segmented_control("Source", ["Search Google Maps", "Upload a CSV"], key="pr_source", required=True,
                                  label_visibility="collapsed")
    if source == "Search Google Maps":
        a, b, c = st.columns([2, 2, 1.1])
        a.text_input("Kind of business", key="pr_category", placeholder="Like: dentist")
        b.text_input("Place", key="pr_place", placeholder="Like: Austin, Texas",
                     help="A city, area or neighbourhood. The country is the one at the top right of the page.")
        c.selectbox("Up to", pr.DEPTHS, key="pr_depth", format_func=lambda n: f"{n} businesses")
        if core.is_live():
            note = (f"Live: one Google Maps search, ${pr.MAPS_PRICE:.3f} (up to 100 businesses cost the same). "
                    f"Saved for {pr.KEEP_DAYS} days, so the same search again is free.")
        else:
            note = "Sandbox: free made-up businesses, to learn the screen. Switch to Live in the sidebar for real ones."
        st.markdown(f"<div class='estimate'>{note}</div>", unsafe_allow_html=True)
        st.button("Find businesses", key="pr_go", type="primary", icon=":material/search:", on_click=search)
    else:
        st.file_uploader("CSV of domains", type=["csv", "txt"], key="pr_csv",
                         help="One domain per line, or a column headed Domain, Website or URL. Name and Phone "
                              "columns are kept too.")
        st.markdown("<div class='estimate'>Free: the file is read on your computer.</div>", unsafe_allow_html=True)
        st.button("Use these domains", key="pr_use", type="primary", icon=":material/upload_file:", on_click=upload)
    ui.show_error("pr")

plist = st.session_state.get("pr_list")
if plist:
    rows = plist["rows"]
    with ui.card("pr-list"):
        ui.card_title(plist["label"].replace("Prospects: ", ""),
                      f"{len(rows)} business{'es' if len(rows) != 1 else ''} with their own website. "
                      + pr.skipped_text(plist["skipped"], plist.get("extra", 0)))
        if not rows:
            st.caption("No business with its own website came back. Try a wider place or another wording.")
        else:
            df = pd.DataFrame(rows)
            if plist["source"] == "csv":
                df = df[[c for c in ("Name", "Domain", "Phone") if c == "Domain" or df[c].astype(bool).any()]]
            st.dataframe(df, key="pr_table", hide_index=True, width="stretch",
                         height=ui.table_height(len(df), 520),
                         column_config={"Domain": st.column_config.TextColumn(width="medium"),
                                        "Rating": st.column_config.NumberColumn(format="%.1f"),
                                        "Reviews": st.column_config.NumberColumn(format="localized"),
                                        "Branches": st.column_config.NumberColumn(
                                            help="Listings on Google Maps that share this website")})
            st.download_button("Download CSV", core.csv_bytes(df), file_name=f"{core.slug(plist['label'])}.csv",
                               mime="text/csv", key="pr_dl", on_click="ignore", icon=":material/download:")
            st.caption("Next: each site's traffic and a lead estimate (step 2, coming next).")
