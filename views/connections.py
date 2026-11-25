"""Google connections: the robot account that reads Search Console and GA4, and each client's two properties in one
table. Free and read-only."""

import html

import streamlit as st

import clients as cl
import core
import ga4
import google_auth as ga
import google_data as gd
import google_report as gr
import gsc
import ui

ui.page_header("Google connections", section="Clients", show_market=False,
               subtitle="Each client's Search Console and GA4, read through one robot Google account. Free and "
                        "read-only: the dashboard can see the numbers, never change anything.")

SETUP_STEPS = [
    ("Open Google Cloud", "Signed in with your intrycks.com Google account, open console.cloud.google.com and pick "
                          "your Intrycks SEO project at the top (or make one: New project)."),
    ("Switch on the APIs", "APIs and services, Library: Enable Google Search Console API, Google Analytics Data API "
                           "and Google Analytics Admin API. All three are free."),
    ("Make the robot", "IAM and admin, Service accounts, Create service account. Name it intrycks-seo, press Create "
                       "and continue, then Done. It needs no roles."),
    ("Download its key", "Click the robot, open Keys, Add key, Create new key, JSON, Create. A file downloads. If "
                         "Google says key creation is disabled, see the note below these steps."),
    ("Add it here", "Choose that file below."),
]
UNLOCK = ("Key creation is switched off by default on new Google Workspace accounts. To switch it on for this "
          "project: at the top, pick your organisation (intrycks.com), open IAM and admin, IAM, Grant access, type "
          "your email and give yourself the role Organization Policy Administrator. Then pick the project again, "
          "open IAM and admin, Organization policies, search for service account key creation, open Disable "
          "service account key creation, Manage policy, choose Override parent's policy, set Enforcement to Off "
          "and Set policy. If there are two such policies, do the same for both. Then try Create new key again.")


def steps_html(steps):
    return '<div class="steps">' + "".join(f'<div class="step"><b>{html.escape(a)}</b><span>{html.escape(b)}</span>'
                                           f'</div>' for a, b in steps) + "</div>"


def take_key():
    upload = st.session_state.get("gc_key")
    if upload is None:
        return
    try:
        email = ga.save_robot_file(upload.getvalue())
        st.session_state.pop("g_lists", None)
        core.queue_toast(f"Robot added: {email}. Now add that email to your clients' Search Console and GA4.",
                         ":material/check_circle:")
    except ValueError as err:
        core.queue_toast(str(err), ":material/error:")


def remove_key():
    ga.remove_robot()
    st.session_state.pop("g_lists", None)
    core.queue_toast("Robot key removed from this computer. Saved numbers stay.", ":material/delete:")


# The robot ------------------------------------------------------------------------------------
robot = ga.robot()
with ui.card("gc-robot"):
    if not robot:
        ui.card_title("1. The robot account", "Once, about 15 minutes in Google Cloud. The robot is a Google account "
                                              "of its own that only reads what it's given.")
        st.markdown(steps_html(SETUP_STEPS), unsafe_allow_html=True)
        st.caption(UNLOCK)
        st.file_uploader("Robot key (JSON file)", type=["json"], key="gc_key", on_change=take_key)
        st.caption("The key stays on this computer, in the data folder. It's never in a team copy or a client demo.")
        st.stop()
    ui.card_title("The robot account", "Add this email to each client's Search Console and GA4 as a user. It only "
                                       "ever reads.")
    st.code(robot["email"], language=None)
    st.markdown(steps_html([
        ("Search Console", "Open the client's property, Settings, Users and permissions, Add user. Paste the email, "
                           "choose Restricted, Add. (You need to be an Owner of the property.)"),
        ("GA4", "Admin, Property access management, the + button, Add users. Paste the email, choose Viewer, untick "
                "Notify, Add. (You need the Administrator role on the property.)"),
    ]), unsafe_allow_html=True)
    lists = gr.property_lists()
    a, b, c = st.columns([3, 1.2, 1.2], vertical_alignment="center")
    a.caption(f"The robot can see {len(lists['sites'])} Search Console "
              f"propert{'y' if len(lists['sites']) == 1 else 'ies'} and {len(lists['properties'])} GA4 "
              f"propert{'y' if len(lists['properties']) == 1 else 'ies'}.")
    if b.button("Reload the lists", key="gc_reload", type="tertiary", icon=":material/sync:"):
        gr.property_lists(force=True)
        st.rerun()
    with c.popover("Change the key", icon=":material/key:", type="tertiary"):
        st.file_uploader("A new robot key (JSON file)", type=["json"], key="gc_key", on_change=take_key)
        st.button("Remove the key", key="gc_remove", icon=":material/delete:", on_click=remove_key)
    for problem in lists["problems"]:
        st.warning(problem, icon=":material/error:")

# Each client ----------------------------------------------------------------------------------
clients = sorted(cl.load().values(), key=lambda c: (c["name"].lower(), c["id"]))
sites = {o["site"]: o for o in lists["sites"]}
props = {o["property"]: o for o in lists["properties"]}


def site_options(client):
    """Every site the robot sees, plus the client's own when the robot no longer sees it."""
    have = (gd.connection(client).get("gsc") or {}).get("site")
    return [""] + list(sites) + ([have] if have and have not in sites else [])


def prop_options(client):
    have = (gd.connection(client).get("ga4") or {}).get("property")
    return [""] + list(props) + ([have] if have and have not in props else [])


def prop_label(key, client):
    if not key:
        return "Not connected"
    if key in props:
        return ga4.label(props[key])
    conn = gd.connection(client).get("ga4") or {}
    return f"{conn.get('name') or key} (the robot can't see it now)"


def site_label(key):
    if not key:
        return "Not connected"
    return gsc.label(key) + ("" if key in sites else " (the robot can't see it now)")


def chosen(client):
    """What the table has for a client: {"gsc": {...}, "ga4": {...}}, or {} for neither."""
    site = st.session_state.get(f"gc-gsc-{client['id']}") or ""
    prop = st.session_state.get(f"gc-ga4-{client['id']}") or ""
    google = {}
    if site:
        google["gsc"] = {"site": site, "account": robot["email"]}
    if prop:
        name = props[prop]["name"] if prop in props else (gd.connection(client).get("ga4") or {}).get("name")
        google["ga4"] = {"property": prop, "name": name, "account": robot["email"]}
    return google


def saved(client):
    """The client's saved connection, in the table's terms (properties only)."""
    conn = gd.connection(client)
    return (conn.get("gsc") or {}).get("site") or "", (conn.get("ga4") or {}).get("property") or ""


def status(client):
    """A line on whether the client's numbers come through."""
    site, prop = saved(client)
    if (st.session_state.get(f"gc-gsc-{client['id']}") or "", st.session_state.get(f"gc-ga4-{client['id']}") or "") \
            != (site, prop):
        return "Not saved yet", "muted"
    if not (site or prop):
        return "Not connected", "muted"
    data = gd.load(client["id"])
    problems = [p for p in ((data.get("gsc") or {}).get("error") if site else None,
                            (data.get("ga4") or {}).get("error") if prop else None) if p]
    if problems:
        return problems[0], "bad"
    numbers = gd.card_numbers(client, 30) or {}
    parts = []
    if numbers.get("gsc"):
        parts.append(f"{core.fmt_int(numbers['gsc']['current']['clicks'])} clicks")
    if numbers.get("ga4"):
        parts.append(f"{core.fmt_int(numbers['ga4']['current']['sessions'])} organic sessions")
    if not parts:
        return "Saved; the numbers load when the client is opened", "muted"
    return "Working: " + ", ".join(parts) + " in the last 30 days", "good"


with ui.card("gc-clients"):
    ui.card_title("Each client's properties", "Matches for each client's domain are picked for you. Check them, "
                                              "change any, and press Save connections.")
    if not clients:
        st.caption("No clients yet. Add them on the Projects page.")
        st.stop()
    head = st.columns([2.2, 3, 3, 2.4])
    for col, text in zip(head, ["Client", "Search Console property", "GA4 property", "Status"]):
        col.markdown(f'<p class="card-sub" style="margin:0">{text}</p>', unsafe_allow_html=True)
    for client in clients:
        pid = client["id"]
        site, prop = saved(client)
        suggested_site = (gsc.suggest(client["domain"], lists["sites"]) or {}).get("site", "")
        suggested_prop = (ga4.suggest(client, lists["properties"]) or {}).get("property", "")
        fresh = "google" not in client  # never saved here: start from the matches for its domain
        st.session_state.setdefault(f"gc-gsc-{pid}", suggested_site if fresh else site)
        st.session_state.setdefault(f"gc-ga4-{pid}", suggested_prop if fresh else prop)
        a, b, c, d = st.columns([2.2, 3, 3, 2.4], vertical_alignment="center")
        a.markdown(f"**{html.escape(client['name'])}**<br><small>{html.escape(client['domain'])}</small>",
                   unsafe_allow_html=True)
        b.selectbox("Search Console property", site_options(client), key=f"gc-gsc-{pid}", format_func=site_label,
                    label_visibility="collapsed")
        c.selectbox("GA4 property", prop_options(client), key=f"gc-ga4-{pid}",
                    format_func=lambda k, cl_=client: prop_label(k, cl_), label_visibility="collapsed")
        text, tone = status(client)
        icon = {"good": ":material/check_circle:", "bad": ":material/error:"}.get(tone, "")
        d.caption(f"{icon} {text}".strip())
    changed = [c for c in clients if chosen(c) != (c.get("google") or {})]
    x, y = st.columns([1.4, 3], vertical_alignment="center")
    save = x.button(f"Save connections ({len(changed)})" if changed else "Save connections", key="gc_save",
                    type="primary", icon=":material/link:", disabled=not changed)
    check = y.button("Check every connection now", key="gc_check", type="tertiary", icon=":material/refresh:")
    if save or check:
        todo = []
        for client in (changed if save else clients):
            google = chosen(client) if save else client.get("google")
            if save:
                client = cl.update(client["id"], google=google)
                if not google:
                    gd.forget(client["id"])
            if google:
                todo.append(client)
        bar = st.progress(0.0, text="Getting the numbers from Google...")
        problems = []
        for n, client in enumerate(todo):
            bar.progress(n / len(todo), text=f"Getting {client['name']}'s numbers ({n + 1} of {len(todo)})...")
            problems += [f"{client['name']}: {p}" for p in gd.refresh(client, 30, force=True)]
        bar.empty()
        if problems:
            core.queue_toast(problems[0] + (f" And {len(problems) - 1} more." if len(problems) > 1 else ""),
                             ":material/error:")
        else:
            core.queue_toast("Saved. The numbers came through." if save else "Every connection works.",
                             ":material/check_circle:")
        st.rerun()
    unused_sites = [s for s in sites if s not in {saved(c)[0] for c in clients}]
    unused_props = [p for p in props if p not in {saved(c)[1] for c in clients}]
    if unused_sites or unused_props:
        st.caption("Not used by any client yet: " + ", ".join(
            [gsc.label(s) for s in unused_sites] + [ga4.label(props[p]) for p in unused_props]) + ".")
