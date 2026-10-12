import streamlit as st

import core
import keyword_lists as kl
import rank_report
import rank_tracker as rt
import ui

ui.page_header("Rank tracker", section="Research", show_market=False,
               subtitle="Track where a client ranks in Google for its keywords, check after check, and see what moved.")
m = core.market()
st.session_state.setdefault("rank_new_country", m["country"])
st.session_state.setdefault("rank_new_language", m["language"])
st.session_state.setdefault("rank_new_device", "desktop")
st.session_state.setdefault("rank_new_depth", 20)
st.session_state.setdefault("rank_new_queue", "Standard")


def picked_location():
    """(location or None, problem or None) for the city box in the new project form."""
    city = (st.session_state.get("rank_new_city") or "").strip()
    if not city:
        return None, None
    places = core.saved_locations(core.COUNTRIES[st.session_state.rank_new_country]["iso"])
    matches = {core.location_label(p): p for p in core.match_locations(places, city)}
    choice = matches.get(st.session_state.get("rank_new_loc"))
    if not choice:
        return None, "Pick the exact location from the list, or clear the city box."
    return {"name": choice["name"], "code": choice["code"]}, None


def create():
    s = st.session_state
    location, problem = picked_location()
    try:
        if problem:
            raise ValueError(problem)
        pid = rt.create_project(s.get("rank_new_name"), s.get("rank_new_domain"), s.get("rank_new_keywords") or "",
                                s.rank_new_country, s.rank_new_language, location, s.rank_new_device,
                                s.rank_new_depth, s.rank_new_queue)
    except ValueError as err:
        s.rank_new_error = str(err)
        return
    s.rank_pick_new = pid
    for key in ("rank_new_name", "rank_new_domain", "rank_new_keywords", "rank_new_city", "rank_new_loc", "rank_new_error"):
        s.pop(key, None)
    core.queue_toast("Project created. Press Run check to see where it ranks.", ":material/add_task:")


def add_list(target_key, list_key):
    words = [k["Keyword"] for k in kl.load().get(st.session_state.get(list_key), {}).get("keywords", [])]
    st.session_state[target_key] = "\n".join(rt.clean_keywords((st.session_state.get(target_key) or "") + "\n" + "\n".join(words)))


def save_keywords(pid):
    try:
        kept = rt.set_keywords(pid, st.session_state.get(f"rank_edit_{pid}") or "")
        core.queue_toast(f"Saved {len(kept)} keywords. They're used from the next check.", ":material/check_circle:")
    except ValueError as err:
        core.queue_toast(str(err), ":material/error:")


def remove(pid):
    rt.delete_project(pid)
    st.session_state.pop("rank_pid", None)
    core.queue_toast("Project deleted. Its saved checks are still in Saved reports.", ":material/delete:")


def download_list():
    try:
        with st.spinner("Downloading locations..."):
            core.download_locations(core.COUNTRIES[st.session_state.rank_new_country]["iso"])
    except core.DataForSEOError as err:
        st.session_state.rank_new_error = str(err)


# 1. Project ---------------------------------------------------------------------------
projects = rt.load_projects()
with ui.card("rank-project"):
    ui.card_title("1. Project", "One project per client: its domain, keywords and search settings. Setting one up is free.")
    pid = None
    if projects:
        ids = sorted(projects, key=lambda p: projects[p]["name"].lower())
        if st.session_state.get("rank_pick_new") in projects:
            st.session_state.rank_pid = st.session_state.pop("rank_pick_new")
        if st.session_state.get("rank_pid") not in projects:
            st.session_state.rank_pid = ids[0]
        pid = st.selectbox("Project", ids, key="rank_pid", label_visibility="collapsed",
                           format_func=lambda p: f"{projects[p]['name']} ({projects[p]['domain']})")
    with st.expander("New project", expanded=not projects):
        n1, n2 = st.columns(2)
        n1.text_input("Project name", key="rank_new_name", placeholder="Like: Client Dental")
        n2.text_input("Client domain", key="rank_new_domain", placeholder="Like: clientdental.com")
        st.text_area("Keywords", key="rank_new_keywords", height=110,
                     placeholder=f"One per line, up to {rt.MAX_KEYWORDS}. Like: dentist st louis park")
        if kl.names():
            l1, l2 = st.columns([3, 1.2], vertical_alignment="bottom")
            l1.selectbox("Add the keywords from a keyword list", kl.names(), index=None, key="rank_new_list",
                         placeholder="Pick a keyword list")
            l2.button("Add them", key="rank_new_fromlist", on_click=add_list, args=("rank_new_keywords", "rank_new_list"),
                      disabled=not st.session_state.get("rank_new_list"), icon=":material/playlist_add:", width="stretch")
        s1, s2, s3, s4 = st.columns(4, vertical_alignment="bottom")
        s1.selectbox("Country", list(core.COUNTRIES), key="rank_new_country")
        s2.selectbox("Language", list(core.LANGUAGES), key="rank_new_language")
        s3.segmented_control("Device", ["desktop", "mobile"], key="rank_new_device", required=True, format_func=str.capitalize)
        s4.selectbox("Results to look through", rt.DEPTHS, key="rank_new_depth", format_func=lambda d: f"Top {d}",
                     help="Positions past this count as not ranking. Every 10 results cost the same again.")
        c1, c2 = st.columns([2, 1.4], vertical_alignment="bottom")
        c1.text_input("City or region (optional)", key="rank_new_city", placeholder="Like: Saint Louis Park",
                      help="Search from one city, the way locals see Google. Empty searches the whole country.")
        c2.segmented_control("Queue", list(rt.QUEUES), key="rank_new_queue", required=True,
                             help=" ".join(f"{k}: {v['help']}" for k, v in rt.QUEUES.items()))
        city = (st.session_state.get("rank_new_city") or "").strip()
        if city:
            places = core.saved_locations(core.COUNTRIES[st.session_state.rank_new_country]["iso"])
            if places is None:
                d1, d2 = st.columns([4, 1.3], vertical_alignment="center")
                d1.caption(f"To track from a city, download the {st.session_state.rank_new_country} location list "
                           "first. It's free, happens once per country and is saved on your computer.")
                d2.button("Download list", key="rank_loc_dl", on_click=download_list, icon=":material/download:",
                          width="stretch")
            else:
                options = [core.location_label(p) for p in core.match_locations(places, city)]
                if options:
                    st.selectbox("Exact location", options, key="rank_new_loc")
                else:
                    st.warning(f"No place matches \"{city}\". Try a shorter spelling.", icon=":material/location_off:")
        n = len(rt.clean_keywords(st.session_state.get("rank_new_keywords") or ""))
        ui.hint(f"{n} keyword{'s' if n != 1 else ''}. Each check would cost about "
                f"${rt.estimate(n, st.session_state.rank_new_depth, st.session_state.rank_new_queue):.4f} on Live.")
        if st.session_state.get("rank_new_error"):
            st.error(st.session_state.rank_new_error)
        st.button("Create project", type="primary", key="rank_create", on_click=create, icon=":material/add:")

if not pid:
    ui.empty_state(
        icon="trending_up", title="Track a client's rankings over time",
        text="Create a project with the client's domain and keywords, then run a check each week.",
        steps=[("Exact positions", "Where the site ranks in Google for each keyword, from the country or one city."),
               ("What moved", "Up, down, new and lost since the last check, with each keyword's best position."),
               ("Low cost", "About a tenth of a cent per keyword, on DataForSEO's Standard queue.")])
    st.stop()

# 2. Check ------------------------------------------------------------------------------
project = projects[pid]
checks = rt.checks_for(pid)
running = next((c for c in checks if c.get("status") == "running"), None)
done = [c for c in checks if c.get("status") == "finished"]
est = rt.estimate(len(project["keywords"]), project["depth"], project["queue"])
with st.container(key="hero-rank"):
    ui.card_title(f"2. Check {project['name']}",
                  f"{project['domain']}, {len(project['keywords'])} keyword{'s' if len(project['keywords']) != 1 else ''}, "
                  f"{rt.where(project)}, "
                  f"{project['device']}, top {project['depth']}, {project['queue']} queue.")
    if done:
        age = rt.days_since(done[-1])
        due = age is not None and age >= rt.DUE_DAYS
        ui.hint(f"Last checked {'today' if age == 0 else f'{age} days ago'}."
                + (" Due for its weekly check." if due else ""))
    else:
        ui.hint("Not checked yet.")
    st.markdown("<div class='estimate'>" + (
        f"Estimated cost: about <b>${est:.4f}</b> for {len(project['keywords'])} Google searches. Results are collected "
        "for free as they arrive." if core.is_live() else
        f"Free in Sandbox, which returns sample results. On Live this check would cost about ${est:.4f}.") + "</div>",
        unsafe_allow_html=True)
    again = True
    if core.is_live() and rt.checked_today(checks) and not running:
        st.info("This project was already checked today. Rankings rarely change within a day, so the latest check is "
                "below. Tick the box to pay for another one.", icon=":material/bookmark:")
        again = st.checkbox("Check again anyway", key="rank_again")
    with st.container(horizontal=True, vertical_alignment="center"):
        go = st.button("Run check", type="primary", key="rank_go", icon=":material/trending_up:",
                       disabled=bool(running) or not again)
        with st.popover("Edit project", icon=":material/edit:"):
            st.session_state.setdefault(f"rank_edit_{pid}", "\n".join(project["keywords"]))
            st.text_area("Keywords", key=f"rank_edit_{pid}", height=180,
                         help="One per line. Changes apply from the next check; earlier checks keep their keywords.")
            if kl.names():
                st.selectbox("Add the keywords from a keyword list", kl.names(), index=None, key=f"rank_editlist_{pid}",
                             placeholder="Pick a keyword list")
                st.button("Add them", key=f"rank_editfromlist_{pid}", on_click=add_list,
                          args=(f"rank_edit_{pid}", f"rank_editlist_{pid}"), icon=":material/playlist_add:",
                          disabled=not st.session_state.get(f"rank_editlist_{pid}"))
            st.button("Save keywords", key=f"rank_save_{pid}", on_click=save_keywords, args=(pid,), icon=":material/save:")
            st.divider()
            st.caption("Country, city, device and depth stay fixed so every check compares like with like. "
                       "For different settings, create a new project.")
            sure = st.checkbox("Yes, delete this project", key=f"rank_sure_{pid}")
            st.button("Delete project", key=f"rank_delete_{pid}", on_click=remove, args=(pid,), disabled=not sure,
                      icon=":material/delete:")

if go:
    st.session_state.pop("error_rank", None)
    try:
        with st.spinner("Sending the searches to DataForSEO..." if core.is_live() else "Running the sandbox check..."):
            record = rt.start_check(project)
        if record["status"] == "failed":
            st.session_state.error_rank = "DataForSEO didn't accept the check. " + "; ".join(record["errors"][:3])
        else:
            core.queue_toast("Check sent. Results arrive over the next few minutes." if record["status"] == "running"
                             else "Sandbox check finished.", ":material/trending_up:")
        st.rerun()
    except core.DataForSEOError as err:
        st.session_state.error_rank = str(err)

ui.show_error("rank")


@st.fragment(run_every=6)
def check_progress(record):
    rt.poll(record)
    back, total = len(record["results"]), len(record["tasks"])
    with ui.card("rank-progress"):
        ui.card_title(f"Checking {project['name']}", "Results are collected for free as they arrive. You can use other "
                                                     "pages meanwhile; the check keeps going.")
        st.progress(back / total if total else 0.0, text=f"{back} of {total} keywords back")
    if record["status"] == "finished":
        core.queue_toast("Rank check finished.", ":material/task_alt:")
        st.rerun()


if running:
    check_progress(running)
if done:
    latest = done[-1]
    ui.status_line(latest, "sandbox" if latest.get("mode") == "sandbox" else "live",
                   extra_text=f"Latest check of {project['name']}")
    if not core.is_live():
        st.caption("Sandbox checks use made-up results and are kept only until the dashboard closes.")
    rank_report.render_report(project, checks, "rank")
