import streamlit as st

import clients as cl
import competitor_engine as ce
import competitor_report as cr
import core
import keyword_lists as kl
import project_form
import rank_tracker as rt
import renderers
import ui

st.session_state.setdefault("gap_rows", 50)

ui.page_header("Competitors and keyword gap", section="Research",
               subtitle="Find who really competes with a client in Google, nearby, in its country or worldwide, then "
                        "compare the keywords they win.")
m = core.market()


def download_locations():
    try:
        with st.spinner("Downloading locations..."):
            core.download_locations(m["iso"])
    except core.DataForSEOError as err:
        st.session_state.error_comp = str(err)


def fill_from(pid, most):
    """The client's tracked keywords (up to `most`) and its city, ready to search."""
    client = cl.load().get(pid)
    if not client:
        return
    st.session_state.comp_keywords = "\n".join(client["keywords"][:most])
    loc = client.get("location") or {}
    if loc.get("name"):
        st.session_state.comp_city = loc["name"].split(",")[0]
        places = core.saved_locations(m["iso"]) or []
        match = next((p for p in places if p["code"] == loc.get("code")), None)
        if match:
            st.session_state.comp_pick = core.location_label(match)


def open_client(pid):
    st.session_state.pj_open = pid
    st.session_state.goto_page = "views/projects.py"


# Step 1 --------------------------------------------------------------------------
st.subheader("1. Find competitors", anchor=False)
chosen = None
with st.container(key="hero-comp"):
    with st.form("comp_form", border=False, enter_to_submit=True):
        with st.container(horizontal=True, vertical_alignment="bottom"):
            st.text_input("Client domain", key="comp_target", persist_state="session",
                          placeholder="Enter the client's domain, like yourclient.com", label_visibility="collapsed")
            searched = st.form_submit_button("Find", type="primary", icon=":material/search:", width="content")
    target = core.clean_domain(st.session_state.get("comp_target"))
    s1, s2 = st.columns([1.2, 2], vertical_alignment="bottom")
    scope = s1.segmented_control(
        "Where they compete", ce.SCOPES, key="comp_scope", default="Country", required=True, persist_state="session",
        help="Local: Google's first page in the client's city, for the services it offers. Country: everyone ranking "
             f"in {m['country']}. Worldwide: the US, Australia, the UK, Canada and New Zealand together, for SaaS "
             "and content sites.") or "Country"
    if scope == "Local":
        basis = "topics"
    else:
        basis = s2.segmented_control(
            "Compare", list(ce.BASES), key="comp_basis", default="client", required=True, format_func=ce.BASES.get,
            persist_state="session",
            help="The client's keywords: sites ranking for what the client already ranks for. Keywords you choose: "
                 "sites ranking for the services or topics you list, best for new sites and SaaS or content sites.") \
            or "client"

    keywords, client_match = [], cr.clients_for(target)
    if basis == "topics":
        most = ce.MAX_LOCAL if scope == "Local" else ce.MAX_TOPICS
        st.text_area("Keywords", key="comp_keywords", height=110, persist_state="session",
                     placeholder="One per line: the services or topics the client wants to be found for, like "
                                 "emergency dentist", help=f"Up to {most}.")
        keywords = rt.clean_keywords(st.session_state.get("comp_keywords") or "")
        with st.container(horizontal=True, vertical_alignment="bottom"):
            for pid, c in list(client_match.items())[:1]:
                if c["keywords"]:
                    st.button(f"Use {c['name']}'s tracked keywords" + (" and city" if scope == "Local" else ""),
                              key="comp_fill", on_click=fill_from, args=(pid, most), icon=":material/person_search:")
            if kl.names():
                st.selectbox("Add the keywords from a keyword list", kl.names(), index=None, key="comp_list",
                             placeholder="Pick a keyword list", label_visibility="collapsed", width=260)
                st.button("Add them", key="comp_fromlist", on_click=project_form.add_list,
                          args=("comp_keywords", "comp_list"), disabled=not st.session_state.get("comp_list"),
                          icon=":material/playlist_add:")
        if len(keywords) > most:
            st.warning(f"{len(keywords)} keywords: the first {most} are searched.", icon=":material/warning:")
            keywords = keywords[:most]
    queue = "Standard"
    if scope == "Local":
        c1, c2 = st.columns([2, 1.2], vertical_alignment="bottom")
        c1.text_input("City or region", key="comp_city", persist_state="session", placeholder="Like Saint Louis Park")
        queue = c2.segmented_control("Speed", list(rt.QUEUES), key="comp_queue", default="Standard", required=True,
                                     persist_state="session",
                                     help=" ".join(f"{k}: {v['help']}" for k, v in rt.QUEUES.items())) or "Standard"
        city = (st.session_state.get("comp_city") or "").strip()
        if city:
            places = core.saved_locations(m["iso"])
            if places is None:
                l1, l2 = st.columns([4, 1.3], vertical_alignment="center")
                l1.caption(f"To search from a city, download the {m['country']} location list first. It's free, "
                           "happens once per country and is saved on your computer.")
                l2.button("Download list", key="comp_loc_dl", on_click=download_locations, icon=":material/download:",
                          width="stretch")
            else:
                options = {core.location_label(p): p for p in core.match_locations(places, city)}
                if options:
                    pick = st.selectbox("Exact location", list(options), key="comp_pick")
                    chosen = options.get(pick)
                else:
                    st.warning(f"No place in {m['country']} matches \"{city}\". Try a shorter spelling.",
                               icon=":material/location_off:")
        for pid, c in client_match.items():
            if c.get("location") and any(r.get("status") == "finished" for r in rt.checks_for(pid)):
                with st.container(horizontal=True, vertical_alignment="center"):
                    ui.hint(f"{c['name']}'s rank checks already show its local competitors in {rt.where(c)}, free, "
                            "on the Projects page.")
                    st.button(f"Open {c['name']}", key=f"comp_open_{pid}", on_click=open_client, args=(pid,),
                              icon=":material/arrow_forward:", type="tertiary")
                break

    est = ce.estimate(scope, basis, len(keywords), queue)
    if scope == "Local":
        what = (f"{ce.plural(len(keywords), 'search', 'searches')} of Google's first page in "
                f"{chosen['name'].split(',')[0] if chosen else 'the city'}, {queue} queue")
    elif basis == "topics":
        what = (f"{ce.plural(len(keywords), 'keyword')}, one search of DataForSEO's database"
                + (" per market" if scope == "Worldwide" else f" for {m['country']}"))
    else:
        what = ("one search of DataForSEO's database per market" if scope == "Worldwide"
                else f"one search of DataForSEO's database for {m['country']}")
    ui.hint(f"{what[0].upper() + what[1:]}: about ${est:.4f} on Live, free in Sandbox.")

if searched:
    st.session_state.pop("record_comp", None)
    if not target:
        st.session_state.error_comp = "Type the client's domain first."
    elif basis == "topics" and not keywords:
        st.session_state.error_comp = "Add the keywords to search for, one per line."
    elif scope == "Local" and not chosen:
        st.session_state.error_comp = "Type the city and pick the exact location."
    elif scope == "Local":
        place = chosen["name"].split(",")[0]
        project = {"id": None, "name": target, "domain": target, "keywords": keywords, "country": m["country"],
                   "language": m["language"], "location": {"name": chosen["name"], "code": chosen["code"]},
                   "device": "desktop", "depth": ce.LOCAL_DEPTH, "queue": queue}
        try:
            record = rt.start_check(project, module="comp_local",
                                    label=f"Local competitors of {target} in {place} ({ce.plural(len(keywords), 'keyword')})",
                                    extra={"target": target, "scope": "Local"})
            if record["status"] == "failed":
                st.session_state.error_comp = "DataForSEO didn't accept the searches. " + "; ".join(record["errors"][:3])
            else:
                st.session_state.pop("error_comp", None)
                st.session_state.record_comp = record
                st.session_state.how_comp = "live" if record["mode"] == "live" else "sandbox"
        except core.DataForSEOError as err:
            st.session_state.error_comp = str(err)
    else:
        world = scope == "Worldwide"
        extra = {"target": target, "scope": scope, "basis": basis, "country": None if world else m["country"]}
        if basis == "topics":
            extra["keywords"] = keywords
            label = f"Competitors for {ce.plural(len(keywords), 'keyword')} ({'worldwide' if world else m['country']})"
            tasks = ce.world_tasks(ce.topics_task, keywords) if world else \
                [ce.topics_task(keywords, m["loc_code"], m["lang_code"])]
            path, module = ce.PATH_TOPICS, "competitors_world" if world else "competitors_topics"
        else:
            label = f"Competitors of {target} ({'worldwide' if world else m['country']})"
            tasks = ce.world_tasks(ce.overlap_task, target) if world else \
                [ce.overlap_task(target, m["loc_code"], m["lang_code"])]
            path, module = ce.PATH_OVERLAP, "competitors_world" if world else "competitors"
        core.execute("comp", module, label, path, tasks, extra=extra, estimate=est,
                     runner=core.run_tasks if world else None)


@st.fragment(run_every=6)
def local_progress(record):
    rt.poll(record)
    back, total = len(record["results"]), len(record["tasks"])
    st.progress(back / total if total else 0.0, text=f"Searching Google: {back} of {total} keywords back. "
                                                     "Standard queue results usually arrive within minutes.")
    if record["status"] == "finished":
        st.rerun()


ui.show_error("comp")
record = st.session_state.get("record_comp")
picked = []
if not record:
    ui.empty_state(icon="compare_arrows", title="Who really competes with your client?", text=
                   "Type the client's domain, choose where they compete, and press Find.",
                   steps=[("Local", "Google's first page in the client's city, for the services it offers. "
                                    "Directories like Yelp are listed apart."),
                          ("Country or worldwide", "Sites ranking for the same keywords, closest match first. "
                                                   "Giant sites and directories are left out, with the reason."),
                          ("Track them", "Tick competitors to compare one in step 2, or track them for a client on "
                                         "the Projects page.")])
elif record.get("status") == "running":
    with ui.card("comp-results"):
        ui.card_title(record.get("label") or "Local competitors")
        local_progress(record)
else:
    how = st.session_state.get("how_comp", record.get("mode"))
    ui.status_line(record, how, extra_text=record.get("label", ""))
    with ui.card("comp-results"):
        ui.card_title("Competitors", "Tick a site to compare it in step 2, or tick several to track them for a client.")
        picked = cr.render(record, "comp", how=how, selectable=True)

# Step 2 --------------------------------------------------------------------------
st.markdown("")
st.subheader("2. Find the keyword gap", anchor=False)
picked_row = picked[0] if len(picked) == 1 else None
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
        ui.hint(f"Shows keywords the competitor ranks for in Google's organic results in {m['country']} and "
                f"{target or 'the client'} doesn't rank for at all. Google Ads aren't counted.")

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
