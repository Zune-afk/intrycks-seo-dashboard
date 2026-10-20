import streamlit as st

import core
import keyword_lists as kl
import project_form
import rank_report
import rank_tracker as rt
import ui

ui.page_header("Rank tracker", section="Research", show_market=False,
               subtitle="Track where a client ranks in Google for its keywords, check after check, and see what moved.")


def created(pid):
    st.session_state.rank_pick_new = pid
    core.queue_toast("Project created. Press Run check to see where it ranks.", ":material/add_task:")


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
        project_form.render("rank_new", created, create_key="rank_create")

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
                       disabled=bool(running) or not again or not project["keywords"])
        with st.popover("Edit project", icon=":material/edit:"):
            st.session_state.setdefault(f"rank_edit_{pid}", "\n".join(project["keywords"]))
            st.text_area("Keywords", key=f"rank_edit_{pid}", height=180,
                         help="One per line. Changes apply from the next check; earlier checks keep their keywords.")
            if kl.names():
                st.selectbox("Add the keywords from a keyword list", kl.names(), index=None, key=f"rank_editlist_{pid}",
                             placeholder="Pick a keyword list")
                st.button("Add them", key=f"rank_editfromlist_{pid}", on_click=project_form.add_list,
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
