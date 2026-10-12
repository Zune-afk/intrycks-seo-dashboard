import json
import math

import streamlit as st

import core
import renderers
import ui

st.session_state.setdefault("serp_device", "Desktop")
st.session_state.setdefault("serp_depth", 10)

ui.page_header("SERP checker", section="Research",
               subtitle="See Google's live results for a keyword, down to a single city, and where a client ranks.")
m = core.market()
location_file = core.LOCATION_DIR / f"{m['iso']}.json"


def download_locations():
    try:
        with st.spinner("Downloading locations..."):
            out = core.call_api(f"/v3/serp/google/locations/{m['iso']}", host=core.LIVE_HOST, method="GET")
        places = [{"name": r.get("location_name"), "code": r.get("location_code"),
                   "type": r.get("location_type") or "Location"}
                  for r in out["result"] if r and r.get("location_name")]
        core.LOCATION_DIR.mkdir(exist_ok=True)
        location_file.write_text(json.dumps(places), encoding="utf-8")
        st.session_state.spent = st.session_state.get("spent", 0.0) + out["cost"]
    except core.DataForSEOError as err:
        st.session_state.error_serp = str(err)


with st.container(key="hero-serp"):
    with st.form("serp_form", border=False, enter_to_submit=True):
        with st.container(horizontal=True, vertical_alignment="bottom"):
            st.text_input("Keyword", key="serp_kw", persist_state="session",
                         placeholder="Enter a keyword, like emergency dentist", label_visibility="collapsed")
            searched = st.form_submit_button("Check", type="primary", icon=":material/search:", width="content")
    c1, c2, c3, c4 = st.columns([2.2, 1.3, 1, 2])
    c1.text_input("City or region", key="serp_city", persist_state="session", placeholder="Optional, like Saint Louis Park",
                  help=f"Leave empty to search {m['country']} as a whole.")
    c2.segmented_control("Device", ["Desktop", "Mobile"], key="serp_device", required=True, persist_state="session")
    c3.selectbox("Results", [10, 20, 30, 50, 100], key="serp_depth", persist_state="session",
                 help=f"On Live, every 10 results cost ${core.SERP_LIVE_PAGE:.3f}, so 100 results cost "
                      f"${core.SERP_LIVE_PAGE * 10:.2f}.")
    c4.text_input("Highlight a domain", key="serp_hl", persist_state="session", placeholder="Optional, like yourclient.com")

    city_query = (st.session_state.get("serp_city") or "").strip()
    chosen = None
    if city_query:
        if location_file.exists():
            places = json.loads(location_file.read_text(encoding="utf-8"))
            needle = city_query.lower()
            matches = [p for p in places if needle in (p["name"] or "").lower()][:60]
            if matches:
                options = {f"{p['name'].replace(',', ', ')} ({p['type']})": p for p in matches}
                pick = st.selectbox("Exact location", list(options), key="serp_pick")
                chosen = options[pick]
            else:
                st.warning(f"No place in {m['country']} matches \"{city_query}\". Try a shorter spelling.",
                           icon=":material/location_off:")
        else:
            l1, l2 = st.columns([4, 1.3], vertical_alignment="center")
            l1.caption(f"To search by city, download the {m['country']} location list first. "
                       "It happens once per country and is saved on your computer.")
            l2.button("Download list", key="serp_loc_dl", on_click=download_locations, icon=":material/download:",
                      width="stretch")

if searched:
    keyword = (st.session_state.get("serp_kw") or "").strip()
    if not keyword:
        st.session_state.error_serp = "Type a keyword first."
        st.session_state.pop("record_serp", None)
    elif city_query and not chosen:
        st.session_state.error_serp = "Pick a location from the list, or clear the city box."
        st.session_state.pop("record_serp", None)
    else:
        device = (st.session_state.get("serp_device") or "Desktop").lower()
        where = chosen["name"].split(",")[0] if chosen else m["country"]
        task = {"keyword": keyword, "language_code": m["lang_code"], "device": device,
                "depth": int(st.session_state.get("serp_depth") or 10),
                "location_code": chosen["code"] if chosen else m["loc_code"]}
        core.execute("serp", "serp", f"{keyword} in {where} ({device})",
                     "/v3/serp/google/organic/live/advanced", [task],
                     extra={"highlight": core.clean_domain(st.session_state.get("serp_hl"))},
                     estimate=core.SERP_LIVE_PAGE * math.ceil(task["depth"] / 10))

ui.show_error("serp")
record = st.session_state.get("record_serp")
if not record:
    st.markdown("")
    ui.empty_state(
        icon="travel_explore", title="Check a live results page", text=
        "Type a keyword and press Check. Add a city to see local results, and a client domain to spot it on the page.",
        steps=[
            ("Local results", "Type a city to see what searchers there see, including the local pack."),
            ("Find your client", "Add their domain under Highlight. Their results turn yellow."),
            ("Cheap to run", "One results page costs a fraction of a cent on Live."),
        ],
    )
else:
    how = st.session_state.get("how_serp", record.get("mode"))
    ui.status_line(record, how, extra_text=record.get("label", ""))
    renderers.render_serp(record, "serp", highlight=core.clean_domain(st.session_state.get("serp_hl")), how=how)
