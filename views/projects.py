import html
from datetime import date, timedelta

import pandas as pd
import streamlit as st

import clients as cl
import clients_report as cr
import core
import daily_update as du
import project_form
import rank_tracker as rt
import scheduler
import ui

ui.page_header("Projects", section="Clients", show_market=False,
               subtitle="Every client at a glance: site health, links, organic traffic and tracked keywords. "
                        "Click a client for its full picture.")
st.session_state.setdefault("pj_period", "Last 30 days")
st.session_state.setdefault("pj_folder", "All")
st.session_state.setdefault("pj_sort", "Newest first")
st.session_state.setdefault("pj_time", "07:00")


def period_picker():
    st.selectbox("Trends", list(cl.PERIODS), key="pj_period", label_visibility="collapsed", width=170,
                 help="Changes compare today with the start of this period.", persist_state="session")


def open_client(pid):
    st.session_state.pj_open = pid


def close_client():
    st.session_state.pop("pj_open", None)


def toggle_star(pid, starred):
    cl.update(pid, starred=not starred)


def created(pid):
    st.session_state.pj_open = pid
    st.session_state.pj_adding = False
    core.queue_toast("Client added. Check its rankings now, or let the daily update do it.", ":material/add_task:")


def refresh_now(projects):
    st.session_state.pop("error_pj", None)
    live = core.is_live()
    try:
        core.require_funds(cl.refresh_estimate(projects))
    except core.DataForSEOError as err:
        st.session_state.error_pj = str(err)
        return
    history = None if live else st.session_state.setdefault("pj_sandbox_history", {})
    with st.spinner("Getting each client's domain numbers..."):
        cost, problems = cl.refresh(projects, core.LIVE_HOST if live else core.SANDBOX_HOST, history=history)
    if live:
        cl.save_refresh_record(projects, cost)
        st.session_state.spent = st.session_state.get("spent", 0.0) + cost
        st.session_state.pop("balance", None)
    if problems:
        st.session_state.error_pj = "Some numbers didn't load: " + "; ".join(problems[:3])
    core.queue_toast(f"Numbers refreshed. Cost ${cost:.4f}." if live else "Sandbox numbers loaded.",
                     ":material/refresh:")


@st.cache_data(ttl=60, show_spinner=False)
def daily_status():
    return scheduler.status()


def switch_daily(on):
    at = (st.session_state.get("pj_time") or "").strip()
    if on and not (len(at) == 5 and at[2] == ":" and at[:2].isdigit() and at[3:].isdigit()
                   and int(at[:2]) < 24 and int(at[3:]) < 60):
        core.queue_toast("Type the time like 07:00 (24-hour clock).", ":material/error:")
        return
    ok, message = scheduler.turn_on(at) if on else scheduler.turn_off()
    daily_status.clear()
    core.queue_toast(message, ":material/schedule:" if ok else ":material/error:")


def start_today():
    ok, message = scheduler.run_now()
    core.queue_toast(message, ":material/play_circle:" if ok else ":material/error:")


clients = cl.load()
days = cl.PERIODS[st.session_state.pj_period]
live = core.is_live()
records = core.list_saved()
# The saved numbers from the last Live refresh show in both modes (reading them is free), so closing the dashboard,
# which reopens in Sandbox, never hides them. Sandbox samples show only after Refresh numbers is pressed in Sandbox.
sandbox_history = None if live else st.session_state.get("pj_sandbox_history")
saved_history = cl.load_history()
history = saved_history if sandbox_history is None else sandbox_history


def checks_of(pid):
    """Saved Live rank checks, or this session's Sandbox checks of the client once there are any."""
    return rt.checks_for(pid) if live else (rt.checks_for(pid) or rt.saved_checks(pid))


def showing_note():
    if live or core.PRESENTER:  # a client demo has no Refresh numbers to explain
        return
    if sandbox_history is None:
        st.caption("Sandbox: showing your saved numbers and rank checks from Live, free. Refresh numbers here would "
                   "show made-up samples instead.")
    else:
        st.caption("Sandbox: rankings and domain numbers on this page are made-up samples from this session. Switch "
                   "to Live to see your clients' real numbers.")


# One client's full picture ------------------------------------------------------------------
open_pid = st.session_state.get("pj_open")
if open_pid in clients:
    st.button("All projects", key="pj_back", icon=":material/arrow_back:", type="tertiary", on_click=close_client)
    period_picker()
    showing_note()
    cr.render_client(clients[open_pid], checks_of(open_pid), records, history.get(open_pid) or [], days)
    st.stop()

# Toolbar ------------------------------------------------------------------------------------
names = ["All", "Starred"] + cl.folders(clients)
if st.session_state.pj_folder not in names:
    st.session_state.pj_folder = "All"
with ui.card("pj-toolbar"):
    with st.container(horizontal=True, vertical_alignment="center", horizontal_alignment="distribute"):
        st.segmented_control("Show", names, key="pj_folder", required=True, label_visibility="collapsed",
                             persist_state="session")
        with st.container(horizontal=True, vertical_alignment="center", width="content"):
            period_picker()
            st.selectbox("Sort", ["Newest first", "Name", "Health score", "Organic traffic"], key="pj_sort",
                         label_visibility="collapsed", width=160, persist_state="session")
            with st.popover("Add client", icon=":material/add:", type="primary", key="pj_add"):
                project_form.render("pj_new", created, keywords_required=False, client_fields=True, button="Add client")

    # What the updates cost, and switching the daily update on or off
    shown = list(clients.values())
    month = du.monthly_cost(clients)
    task = daily_status()
    runs = du.read_log()
    last = runs[-1] if runs else None
    # A client demo leaves out refreshing, the daily update and what runs cost (it isn't the client's to run)
    if not core.PRESENTER:
        with st.container(horizontal=True, vertical_alignment="center", horizontal_alignment="distribute"):
            if task:
                text = f"**Daily update on.** Next run: {task.get('next') or 'n/a'}."
            else:
                text = "**Daily update off.** Rankings and numbers update only when you refresh them."
            refreshed = max((s.get("date") or "" for c in shown for s in saved_history.get(c["id"]) or []), default="")
            if refreshed:
                text += f" Numbers last refreshed {cl.as_date(refreshed):%d %b %Y}, and kept until the next refresh."
            if last:
                text += (f" Last run {core.format_date(last.get('started'))}, cost ${last.get('cost') or 0:.4f}"
                         + (f", {len(last['problems'])} problem{'s' if len(last['problems']) != 1 else ''}"
                            if last.get("problems") else "") + ".")
            st.markdown(text)
            with st.container(horizontal=True, vertical_alignment="center", width="content"):
                # Every client already refreshed today on Live: DataForSEO's numbers change every few weeks, so a second
                # refresh the same day pays again for the same numbers. It needs a tick first.
                today = date.today().isoformat()
                done_today = live and bool(shown) and all(
                    (saved_history.get(c["id"]) or [{}])[-1].get("date") == today for c in shown)
                if done_today:
                    st.checkbox("Again today", key="pj_again",
                                help="Every client's numbers were already refreshed today. Tick to refresh them again.")
                st.button("Refresh numbers", key="pj_refresh", icon=":material/refresh:", on_click=refresh_now,
                          args=(shown,), disabled=not shown or (done_today and not st.session_state.get("pj_again")),
                          help=(f"Already refreshed today. DataForSEO updates these numbers every few weeks, so "
                                f"refreshing again today would cost about ${cl.refresh_estimate(shown):.4f} for the same "
                                "numbers." if done_today else
                                f"Domain rank, referring domains, organic traffic and keywords for every client now. "
                                f"About ${cl.refresh_estimate(shown):.4f} on Live, free in Sandbox. The numbers are kept, "
                                "so you only need this when you want newer ones."))
                with st.popover("Daily update", icon=":material/schedule:", key="pj_daily"):
                    st.markdown("Every day, for each client with the daily update on: a **rank check**. Every week: the "
                                "**domain numbers** and a **crawl** for the health score. Runs on Live.")
                    daily_on = len([c for c in shown if c.get("daily", True)])
                    # Dollar signs escaped: Markdown reads text between two of them as a formula
                    st.markdown(f"About **\\${month['total']:.2f} a month** for {daily_on} client{'s' if daily_on != 1 else ''}: "
                                f"rank checks \\${month['ranks']:.2f}, domain numbers \\${month['metrics']:.2f}, crawls "
                                f"\\${month['crawls']:.2f}. Adding keywords raises it.")
                    st.text_input("Time of day", key="pj_time", persist_state="session",
                                  help="24-hour clock, like 07:00. If the computer is off then, Windows runs it as soon as "
                                       "it's back on.")
                    if task:
                        st.button("Turn the daily update off", key="pj_off", on_click=switch_daily, args=(False,),
                                  icon=":material/pause_circle:")
                    else:
                        st.button("Turn the daily update on", key="pj_on", type="primary", on_click=switch_daily,
                                  args=(True,), icon=":material/play_circle:")
                    st.caption("It uses Windows Task Scheduler and runs while you're signed in to this computer, even "
                               "when the dashboard is closed.")
                    st.divider()
                    today = du.plan(clients, records, cl.load_history())
                    st.caption(f"Today's update would cost about \\${today['cost']:.4f}: "
                               + ", ".join(f"{len(today[k])} {word}{'' if len(today[k]) == 1 else plural}"
                                           for k, word, plural in (("rank", "rank check", "s"), ("metrics", "domain refresh", "es"),
                                                                   ("crawl", "crawl", "s"))) + ".")
                    st.button("Run today's update now", key="pj_run", on_click=start_today, icon=":material/bolt:",
                              disabled=not today["rank"] and not today["metrics"] and not today["crawl"])
                    if runs:
                        st.markdown("**Recent runs**")
                        st.dataframe(pd.DataFrame([{"Started": core.format_date(r.get("started")),
                                                    "Cost": float(r.get("cost") or 0),
                                                    "What happened": "; ".join(r.get("done") or []) or "Nothing to do",
                                                    "Problems": "; ".join(r.get("problems") or [])}
                                                   for r in reversed(runs[-10:])]),
                                     hide_index=True, width="stretch", key="pj_runs",
                                     column_config={"Cost": st.column_config.NumberColumn(format="$%.4f", width="small")})
ui.show_error("pj")
showing_note()

if not clients:
    ui.empty_state(
        icon="dashboard", title="Add your first client",
        text="Press Add client, then give it the client's name, domain and the keywords to track.",
        steps=[("Daily rankings", "Where the client ranks in Google for its keywords, checked every day."),
               ("Health, links and traffic", "The health score from a weekly crawl, plus domain rank, referring "
                                             "domains, organic traffic and keywords every week."),
               ("Changes over time", "What moved in the last 7 days, 30 days or 3 months, for every client at once.")])
    st.stop()

# Cards --------------------------------------------------------------------------------------
folder = st.session_state.pj_folder
picked = [c for c in clients.values() if folder == "All" or (folder == "Starred" and c.get("starred"))
          or c.get("folder") == folder]
healths = {c["id"]: cl.health(c["domain"], records) for c in picked}


def sort_key(c):
    snaps = history.get(c["id"]) or []
    if st.session_state.pj_sort == "Name":
        return c["name"].lower()
    if st.session_state.pj_sort == "Health score":
        return -((healths[c["id"]] or {}).get("score") or -1)
    if st.session_state.pj_sort == "Organic traffic":
        return -((snaps[-1].get("traffic") if snaps else None) or -1)
    return 0  # newest first: the list is already in that order


if not picked:
    st.info("No clients here yet." if folder != "Starred" else "No starred clients. Press the star on a client's card.",
            icon=":material/folder_open:")
for c in sorted(sorted(picked, key=lambda c: c.get("created") or "", reverse=True), key=sort_key):
    pid = c["id"]
    snaps = history.get(pid) or []
    with ui.card(f"pj-{pid}"):
        with st.container(horizontal=True, vertical_alignment="center", horizontal_alignment="distribute"):
            with st.container(horizontal=True, vertical_alignment="center", width="content", gap="small"):
                st.button(c["name"], key=f"pjname-{pid}", type="tertiary", on_click=open_client, args=(pid,),
                          help="Open this client's full picture")
                tag = f'<span class="tag saved">{html.escape(c["folder"])}</span>' if c.get("folder") else ""
                st.markdown(f'<span class="pj-domain">{html.escape(c["domain"])}, {html.escape(rt.where(c))}</span> {tag}',
                            unsafe_allow_html=True, width="content")
            with st.container(horizontal=True, vertical_alignment="center", width="content", gap="small"):
                st.button("", key=f"pjstar-{pid}", type="tertiary", on_click=toggle_star,
                          args=(pid, bool(c.get("starred"))),
                          icon=":material/star:" if c.get("starred") else ":material/star_border:",
                          help="Unstar" if c.get("starred") else "Star this client")
                with st.popover("", icon=":material/more_vert:", type="tertiary", key=f"pjmenu-{pid}",
                                help="More: remove this client"):
                    st.markdown(f"**Remove {c['name']}?**")
                    st.caption("It leaves the Projects page and the daily update stops checking it. Its rank checks, "
                               "audits and other saved reports stay in Saved reports.")
                    sure = st.checkbox("Yes, remove this client", key=f"pjsure-{pid}")
                    st.button("Remove client", key=f"pjremove-{pid}", type="primary", icon=":material/delete:",
                              on_click=cr.delete_client, args=(pid,), disabled=not sure)
        st.markdown(cr.card_html(c, healths[pid], snaps, cl.tracked(c, checks_of(pid), days), days),
                    unsafe_allow_html=True)
        if c.get("competitors"):
            with st.expander(f"Show competitors ({len(c['competitors'])})"):
                cr.show_competitors(c, snaps, f"pj-{pid}-rivals")
st.caption(f"Changes compare with {(date.today() - timedelta(days=days)).strftime('%d %b %Y')}, "
           "or with the earliest numbers when there aren't that many days yet. Domain rank is DataForSEO's link "
           "score out of 100, not Ahrefs' DR. Organic traffic and keywords are for the client's country.")
