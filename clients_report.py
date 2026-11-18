"""Screens for the Projects page: a card per client, like Ahrefs' dashboard, and a client's full picture."""

import html

import altair as alt
import pandas as pd
import streamlit as st

import client_demo
import clients as cl
import competitor_engine as ce
import competitor_report
import core
import daily_update as du
import google_report as gr
import keyword_lists as kl
import project_form
import rank_report
import rank_tracker as rt
import site_audit as sa
import tech_audit as ta
import tech_report
import ui

# Ahrefs' health bands: 91 to 100 excellent, 71 to 90 good, 31 to 70 fair, 0 to 30 weak
HEALTH_BANDS = [(91, ui.GOOD_STRONG, "Excellent"), (71, ui.GOOD_FILL, "Good"), (31, ui.WARN_FILL, "Fair"),
                (0, ui.BAD_FILL, "Weak")]
# Tracked keywords by position group: one hue, darkest for the best positions (checked with the dataviz validator as an
# ordinal ramp), grey for not ranking. Shared with the client's PDF report (pdf_client.py).
BUCKET_COLORS = ui.BUCKET_RAMP


def health_band(score):
    for floor, color, name in HEALTH_BANDS:
        if score is not None and score >= floor:
            return color, name
    return ui.NEUTRAL_FILL, "Not crawled"


def change_html(change, money=False, invert=False):
    """+303 in green or -18 in red; nothing for no change or no earlier number. invert: lower is better."""
    if change is None or change == 0:
        return ""
    good = (change < 0) if invert else (change > 0)
    text = (f"{'+' if change > 0 else '-'}${abs(change):,.0f}" if money else
            f"{'+' if change > 0 else '-'}{core.fmt_compact(abs(change))}")
    return f'<small class="{"pj-up" if good else "pj-down"}">{html.escape(text)}</small>'


def number(value):
    return "n/a" if value is None else html.escape(core.fmt_compact(value))


def cell(label, body):
    return f'<div class="pj-cell"><div class="pj-label">{html.escape(label)}</div>{body}</div>'


def rows(pairs):
    return '<div class="pj-rows">' + "".join(
        f"<div><span>{html.escape(k)}</span><b>{v}</b></div>" for k, v in pairs) + "</div>"


def health_cell(health):
    if not health:
        return cell("Health score", '<div class="pj-big pj-none">n/a</div>'
                                    '<div class="pj-empty">No technical audit yet</div>')
    color, name = health_band(health["score"])
    score = "n/a" if health["score"] is None else health["score"]
    ring = health["score"] if health["score"] is not None else 0
    body = (f'<div class="pj-big"><span class="pj-badge" style="--p:{ring};--c:{color}" title="{name}">{score}</span>'
            f'{change_html(health.get("change"))}</div>'
            + rows([("Crawled", core.fmt_int(health["crawled"])), ("Redirects", core.fmt_int(health["redirects"])),
                    ("Broken", core.fmt_int(health["broken"])), ("Blocked", core.fmt_int(health["blocked"]))]))
    return cell("Health score", body)


def metric_cell(label, snapshots, field, days, sub=None, color=ui.ACCENT, note=None):
    value, change, series = cl.trend(snapshots, field, days)
    if value is None:
        return cell(label, '<div class="pj-big pj-none">n/a</div><div class="pj-empty">Not measured yet</div>')
    body = f'<div class="pj-big">{number(value)}{change_html(change)}</div>'
    if sub:
        body += f'<div class="pj-sub">{sub}</div>'
    if note:
        body += f'<div class="pj-sub">{note}</div>'
    spark = ui.sparkline(series, width=120, height=34, color=color, label=f"{label} over the period")
    return cell(label, body + (f'<div class="pj-spark">{spark}</div>' if spark else ""))


def tracked_cell(summary, project):
    if not project.get("keywords"):
        return cell("Tracked keywords", '<div class="pj-big pj-none">0</div><div class="pj-empty">No keywords yet</div>')
    if not summary:
        return cell("Tracked keywords", f'<div class="pj-big">{len(project["keywords"])}</div>'
                                        '<div class="pj-empty">Not checked yet</div>')
    moves = ""
    if summary["up"]:
        moves += f'<small class="pj-up">&#9650;{summary["up"]}</small>'
    if summary["down"]:
        moves += f'<small class="pj-down">&#9660;{summary["down"]}</small>'
    body = f'<div class="pj-big">{summary["tracked"]}{moves}</div>'
    body += rows([(b["label"], f'{b["count"]} {change_html(b["change"])}'.strip()) for b in summary["buckets"]])
    return cell("Tracked keywords", body)


def card_html(client, health, snapshots, summary, days):
    """The card's metrics row: health, domain rank, referring domains, organic traffic, organic keywords and
    tracked keywords, with changes over the chosen period."""
    latest = snapshots[-1] if snapshots else {}
    value = latest.get("value")
    traffic_sub = f"Value: ${value:,.0f}" if value is not None else None
    country = latest.get("country")
    keywords_sub = html.escape(country) if country else None
    return ('<div class="pj-grid">'
            + health_cell(health)
            + metric_cell("Domain rank", snapshots, "rank", days)
            + metric_cell("Referring domains", snapshots, "refdomains", days)
            + metric_cell("Organic traffic", snapshots, "traffic", days, sub=traffic_sub,
                          note=(f'<span title="DataForSEO estimates traffic a new way from '
                                f'{core.ETV_SWITCH.strftime("%d %B %Y").lstrip("0")}, so the change is counted from '
                                f'then, not across the switch.">Change since {core.ETV_SWITCH.day} '
                                f'{core.ETV_SWITCH.strftime("%b")}: new estimate</span>')
                          if cl.etv_switch_in_period(snapshots, days) else None)
            + metric_cell("Organic keywords", snapshots, "keywords", days, sub=keywords_sub)
            + tracked_cell(summary, client)
            + "</div>" + gr.card_row(client, days))


# ---------------------------------------------------------------------------
# One client's full picture
# ---------------------------------------------------------------------------

def latest_site_audit(domain, records):
    found = [r for r in records if r.get("module") == "site_audit"
             and core.clean_domain((r.get("extra") or {}).get("domain")) == core.clean_domain(domain)]
    return max(found, key=lambda r: r.get("created") or "", default=None)


ESTIMATES = {"earlier": "Earlier estimate", "new": "New estimate"}  # DataForSEO's two ways of estimating traffic


def trend_chart(snapshots, field, label, key):
    """One number over time, from the refreshes so far: a line with a soft wash under it."""
    rows = [{"Date": s["date"], "Value": s.get(field)} for s in snapshots if s.get(field) is not None]
    if len({r["Date"] for r in rows}) < 2:
        st.caption(f"{label}: a trend line appears after the second refresh. The daily update refreshes these numbers "
                   "weekly.")
        return
    df = pd.DataFrame(rows)
    df["Estimate"] = [ESTIMATES[core.etv_model(d)] for d in df["Date"]]
    df["Date"] = pd.to_datetime(df["Date"])
    y = alt.Y("Value:Q", title=None, axis=alt.Axis(labelExpr="datum.value == 0 ? '0' : format(datum.value, '~s')"))
    tips = [alt.Tooltip("Date:T", format="%d %b %Y"), alt.Tooltip("Value:Q", title=label, format=",.0f")]
    if field in cl.ETV_FIELDS and df["Estimate"].nunique() > 1:
        # Two lines that don't join: the step at DataForSEO's switch is a new way of estimating, not a change
        base = alt.Chart(df).encode(x=alt.X("Date:T", title=None, axis=alt.Axis(format="%d %b")), y=y,
                                    color=alt.Color("Estimate:N", scale=alt.Scale(domain=list(ESTIMATES.values()),
                                                                                  range=[ui.FAINT, ui.ACCENT]),
                                                    legend=alt.Legend(orient="top", title=None)),
                                    tooltip=tips + ["Estimate"])
        switch = alt.Chart(pd.DataFrame({"Date": [pd.Timestamp(core.ETV_SWITCH)]})).mark_rule(
            color=ui.FAINT, strokeDash=[4, 3]).encode(x="Date:T")
        ui.altair((base.mark_line() + base.mark_point() + switch).properties(title=label, height=170), key)
        st.caption(f"DataForSEO estimates traffic a new way from {core.ETV_SWITCH.day} "
                   f"{core.ETV_SWITCH.strftime('%B %Y')}, so the two lines aren't compared.")
        return
    base = alt.Chart(df).encode(x=alt.X("Date:T", title=None, axis=alt.Axis(format="%d %b")), y=y, tooltip=tips)
    chart = (base.mark_area(color=ui.area_fill()) + base.mark_line(color=ui.ACCENT)
             + base.mark_point(color=ui.ACCENT)).properties(title=label, height=170)
    ui.altair(chart, key)


def buckets_chart(checks, key):
    """How many tracked keywords sat in each position group, check by check."""
    rows = []
    for c in [c for c in checks if c.get("status") == "finished"]:
        day = cl.check_date(c)
        for kw in c["extra"]["keywords"]:
            label = cl.bucket_of(rt.position(c, kw)) if kw in (c.get("results") or {}) else None
            rows.append({"Date": day.isoformat() if day else None, "Group": label or "Not ranking"})
    if len({r["Date"] for r in rows}) < 2:
        st.caption("A chart of the position groups appears after the second rank check.")
        return
    df = pd.DataFrame(rows).groupby(["Date", "Group"]).size().reset_index(name="Keywords")
    order = [b[0] for b in cl.BUCKETS] + ["Not ranking"]
    # One hue, darkest for the best positions (checked with the dataviz validator as an ordinal ramp), grey for not
    # ranking. The white stroke is the 2px gap between stacked segments.
    df["Order"] = df["Group"].map({g: n for n, g in enumerate(order)})
    chart = alt.Chart(df).mark_bar(size=16, stroke=ui.WHITE, strokeWidth=2, cornerRadius=3).encode(
        x=alt.X("Date:O", title=None),
        y=alt.Y("Keywords:Q", title="Keywords", axis=alt.Axis(tickMinStep=1, format=",d")),
        color=alt.Color("Group:N", scale=alt.Scale(domain=order, range=BUCKET_COLORS),
                        legend=alt.Legend(orient="top", title=None)),
        order=alt.Order("Order:Q"), tooltip=["Date", "Group", "Keywords"],
    ).properties(height=220)
    ui.altair(chart, key)


def competitors_table(client, snapshots):
    latest = snapshots[-1] if snapshots else {}
    rows = [{"Site": client["domain"], "Domain rank": latest.get("rank"), "Referring domains": latest.get("refdomains"),
             "Organic traffic": latest.get("traffic"), "Organic keywords": latest.get("keywords"), "Yours": True}]
    for d in client.get("competitors") or []:
        theirs = (latest.get("competitors") or {}).get(d) or {}
        rows.append({"Site": d, "Domain rank": theirs.get("rank"), "Referring domains": theirs.get("refdomains"),
                     "Organic traffic": theirs.get("traffic"), "Organic keywords": theirs.get("keywords"), "Yours": False})
    return pd.DataFrame(rows)


def show_competitors(client, snapshots, key):
    df = competitors_table(client, snapshots)
    numbers = ("Domain rank", "Referring domains", "Organic traffic", "Organic keywords")
    # Blank until the next refresh brings a site's numbers, not the word None
    styled = df.style.apply(lambda r: [ui.ROW_HIGHLIGHT if r["Yours"] else "" for _ in r], axis=1).format(
        {c: lambda v: "" if v is None or pd.isna(v) else f"{v:,.0f}" for c in numbers})
    st.dataframe(styled, hide_index=True, width="stretch", key=key,
                 column_order=["Site", "Domain rank", "Referring domains", "Organic traffic", "Organic keywords"],
                 column_config={c: st.column_config.NumberColumn(format="localized")
                                for c in ("Domain rank", "Referring domains", "Organic traffic", "Organic keywords")})


def find_competitors(client, scope):
    """The client's competitor search on its own keywords, in its country or worldwide (Labs, about $0.024 or
    $0.09 on Live; the saved copy is reopened for free unless Fetch fresh data is on)."""
    world = scope == "Worldwide"
    target = client["domain"]
    loc = cl.location_of(client)
    if world:
        tasks = ce.world_tasks(ce.overlap_task, target)
    else:
        tasks = [ce.overlap_task(target, loc["location_code"], loc["language_code"])]
    core.execute(f"pjcomp_{client['id']}_{scope.lower()}", "competitors_world" if world else "competitors",
                 f"Competitors of {target} ({'worldwide' if world else client['country']})", ce.PATH_OVERLAP, tasks,
                 extra={"target": target, "scope": scope, "basis": "client", "country": None if world else client["country"]},
                 estimate=ce.estimate(scope, "client"), runner=core.run_tasks if world else None)


def competitors_tab(client, checks, records, snapshots, ctx):
    """The competitors the client tracks, then finding more: locally from its rank checks (free), or in its
    country or worldwide from DataForSEO Labs. Ticked sites can be tracked straight away."""
    pid = client["id"]
    with ui.card(f"{ctx}-tracked"):
        ui.card_title("Tracked competitors", f"Their numbers next to {client['name']}'s, refreshed with the client's. "
                                             f"Up to {cl.MAX_COMPETITORS}; remove them under Settings.")
        if client.get("competitors"):
            show_competitors(client, snapshots, f"{ctx}-rivals")
            if not (snapshots and (snapshots[-1].get("competitors") or {})):
                st.caption("Their numbers fill in at the next refresh: Refresh numbers on the Projects page, or the "
                           "daily update's weekly refresh.")
        else:
            st.caption("None yet. Find them below and tick the ones to track.")
    with ui.card(f"{ctx}-find"):
        ui.card_title("Find competitors", "Sites that really compete with the client, closest first. Giant sites "
                                          "and directories are listed apart, with the reason.")
        options = (["Local"] if client.get("location") else []) + ["Country", "Worldwide"]
        scope = st.segmented_control(
            "Where they compete", options, key=f"{ctx}-scope", default=options[0], required=True,
            help=(f"Local: who's on Google's first page in {rt.where(client)} for the client's tracked keywords, "
                  "from its rank checks. " if "Local" in options else "")
                 + f"Country: sites ranking for the same keywords in {client['country']}. Worldwide: the US, "
                   "Australia, the UK, Canada and New Zealand together.") or options[0]
        if scope == "Local":
            done = [c for c in checks if c.get("status") == "finished"]
            if not done:
                ui.empty_state("No local results yet", f"Local competitors come from the client's rank checks: who's on "
                               f"Google's first page in {rt.where(client)} for its keywords. Check rankings on the "
                               "Rankings tab, or let the daily update do it.", icon="trending_up")
            else:
                latest = done[-1]
                st.caption(f"From the rank check on {core.format_date(latest.get('finished') or latest.get('created'))}, "
                           "so it costs nothing. Each rank check updates it.")
                competitor_report.render(latest, ctx, selectable=True, client_pid=pid)
            return
        slot = f"pjcomp_{pid}_{scope.lower()}"
        record, how = st.session_state.get(f"record_{slot}"), st.session_state.get(f"how_{slot}")
        if not record and core.is_live():
            record = ce.latest_saved(records, client["domain"], scope, cl.location_of(client)["location_code"])
            how = "saved"
        est = ce.estimate(scope, "client")
        st.button("Find competitors", key=f"{ctx}-find-go", icon=":material/search:", on_click=find_competitors,
                  args=(client, scope), type="secondary" if record else "primary",
                  help=f"About ${est:.4f} on Live, free in Sandbox. A saved search reopens for free unless Fetch "
                       "fresh data is on in the sidebar.")
        ui.show_error(slot)
        if record:
            ui.status_line(record, how or record.get("mode"), extra_text=record.get("label", ""))
            competitor_report.render(record, ctx, how=how, selectable=True, client_pid=pid)


def open_page(page, **state):
    """Open another page with its fields filled in, ready but not run."""
    for key, value in state.items():
        st.session_state[key] = value
    st.session_state.goto_page = page


def run_check(client):
    st.session_state.pop("error_pj", None)
    try:
        record = rt.start_check(client)
        if record["status"] == "failed":
            st.session_state.error_pj = "DataForSEO didn't accept the check. " + "; ".join(record["errors"][:3])
        else:
            core.queue_toast("Check sent. Results arrive over the next few minutes." if record["status"] == "running"
                             else "Sandbox check finished.", ":material/trending_up:")
    except core.DataForSEOError as err:
        st.session_state.error_pj = str(err)


@st.fragment(run_every=6)
def check_progress(record, name):
    rt.poll(record)
    back, total = len(record["results"]), len(record["tasks"])
    st.progress(back / total if total else 0.0, text=f"Checking {name}: {back} of {total} keywords back")
    if record["status"] == "finished":
        st.rerun()


def rankings_tab(client, checks, ctx):
    running = next((c for c in checks if c.get("status") == "running"), None)
    est = rt.estimate(len(client["keywords"]), client["depth"], client["queue"])
    done_today = core.is_live() and rt.checked_today(checks)
    st.caption(f"{len(client['keywords'])} keyword{'s' if len(client['keywords']) != 1 else ''}, {rt.where(client)}, "
               f"{client['device']}, top {client['depth']}, {client['queue']} queue. "
               + ("" if core.PRESENTER else f"A check costs about ${est:.4f} on Live." if client["keywords"] else
                  "Add keywords under Settings."))
    st.button("Check rankings now", key=f"{ctx}-check", icon=":material/trending_up:", on_click=run_check,
              args=(client,), disabled=bool(running) or not client["keywords"] or done_today,
              help="Already checked today. The daily update checks again tomorrow." if done_today else None)
    ui.show_error("pj")
    if running:
        check_progress(running, client["name"])
    if any(c.get("status") == "finished" for c in checks):
        rank_report.render_report(client, checks, ctx)
    elif not running:
        ui.empty_state("No rank check yet", "Press Check rankings now." if core.PRESENTER else
                       "Press Check rankings now, or wait for the daily update.", icon="trending_up")


def audit_tab(client, records, ctx):
    crawls = cl.crawls_for(client["domain"], records)
    every = {v: k for k, v in cl.CRAWL_SCHEDULES.items()}.get(du.crawl_every(client), "on a schedule").lower()
    st.caption(f"Scheduled crawls: up to {client.get('crawl_pages') or 100} pages {every} "
               f"({du.crawl_settings(client)['mode']} mode), with the daily update. Change it in Settings."
               if du.crawl_every(client) and client.get("daily", True) else
               "Scheduled crawls are off for this client. Switch them on in Settings.")
    st.button("Open the Technical audit", key=f"{ctx}-ta", icon=":material/construction:", on_click=open_page,
              args=("views/technical_audit.py",), kwargs={"ta_target": client["domain"]},
              help="For a bigger crawl, another crawl mode or Lighthouse.")
    if crawls:
        tech_report.render_report(crawls[-1], ctx)
    else:
        ui.empty_state("No technical audit yet", "The daily update crawls the site within a week, or start one now.",
                       icon="construction")


def site_tab(client, records, ctx):
    record = latest_site_audit(client["domain"], records)
    st.button("Run a site audit", key=f"{ctx}-sa", icon=":material/health_and_safety:", on_click=open_page,
              args=("views/site_audit.py",), kwargs={"sa_domain": client["domain"], "country": client["country"],
                                                    "language": client["language"]},
              help="Opens the Site audit with this domain filled in. You pick the sections and see the cost first.")
    if record:
        ui.status_line(record, "live", extra_text=record.get("label", ""))
        sa.render_site_audit(record, ctx)
    else:
        ui.empty_state("No site audit yet", "Run one for the client's traffic history, top pages, top keywords and "
                       "backlink profile.", icon="health_and_safety")


def save_settings(pid, ctx):
    s = st.session_state
    try:
        cl.update(pid, folder=s.get(f"{ctx}-folder"), competitors=s.get(f"{ctx}-rivals") or "",
                  daily=bool(s.get(f"{ctx}-daily")), crawl_pages=int(s.get(f"{ctx}-pages") or 100),
                  crawl_every=cl.CRAWL_SCHEDULES[s.get(f"{ctx}-every") or "Every week"],
                  crawl_mode=s.get(f"{ctx}-mode") or "Standard")
        rt.set_keywords(pid, s.get(f"{ctx}-keywords") or "", required=False)
        core.queue_toast("Saved.", ":material/check_circle:")
    except ValueError as err:
        core.queue_toast(str(err), ":material/error:")


def delete_client(pid):
    """Remove a client, from its card's menu or its Settings tab. Its saved checks and audits stay."""
    name = (rt.load_projects().get(pid) or {}).get("name") or "Client"
    rt.delete_project(pid)
    st.session_state.pop("pj_open", None)
    core.queue_toast(f"{name} removed. Its saved checks and audits stay in Saved reports.", ":material/delete:")


def make_demo(pid):
    try:
        made = client_demo.make(pid)
    except (OSError, ValueError) as err:
        core.queue_toast(f"The client demo wasn't made. {err}", ":material/error:")
        return
    name = demo_shortcut_name(made["client"])
    ok, problem = shortcut_maker()(name, made["folder"])
    core.queue_toast(f"Client demo ready: double-click {name} on your desktop." if ok else
                     f"The demo copy is made, but its shortcut couldn't be. {problem}",
                     ":material/check_circle:" if ok else ":material/error:")


def demo_shortcut_name(client_name):
    banned = chr(92) + '/:*?"<>|'  # characters Windows doesn't allow in a file name
    safe = " ".join("".join(" " if ch in banned else ch for ch in str(client_name)).split())
    return f"{safe or 'Client'} demo (Intrycks SEO)"


def shortcut_maker():
    """desktop_app.make_shortcuts for a demo; tests swap it for a stand-in."""
    import desktop_app
    return lambda name, folder: desktop_app.make_shortcuts(name, demo=folder)


def demo_section(client, ctx):
    """Make a copy of this client's data for the client to try, opened by its own desktop shortcut."""
    st.markdown("**Client demo**")
    st.caption("A copy of this client's data only, opened from its own desktop shortcut. It hides your balance, "
               "spending, Saved reports and other clients, and new searches there use free sample data, so nothing "
               "in it costs credit. Your own data isn't changed.")
    made = client_demo.info(client)
    if made:
        st.caption(f"Made {core.format_date(made.get('made'))} with {made.get('reports', 0)} saved reports. Its "
                   f"shortcut is {demo_shortcut_name(client['name'])}. Making it again replaces that copy with "
                   "today's data.")
    st.button("Make the demo again" if made else "Make a client demo", key=f"{ctx}-demo", icon=":material/co_present:",
              on_click=make_demo, args=(client["id"],))


def settings_tab(client, ctx):
    pid = client["id"]
    st.session_state.setdefault(f"{ctx}-folder", client.get("folder") or "")
    st.session_state.setdefault(f"{ctx}-rivals", ", ".join(client.get("competitors") or []))
    st.session_state.setdefault(f"{ctx}-daily", bool(client.get("daily", True)))
    st.session_state.setdefault(f"{ctx}-pages", int(client.get("crawl_pages") or 100))
    st.session_state.setdefault(f"{ctx}-every", {v: k for k, v in cl.CRAWL_SCHEDULES.items()}.get(
        du.crawl_every(client), "Every week"))
    st.session_state.setdefault(f"{ctx}-mode", du.crawl_settings(client)["mode"])
    st.session_state.setdefault(f"{ctx}-keywords", "\n".join(client["keywords"]))
    a, b = st.columns(2)
    a.text_input("Folder", key=f"{ctx}-folder", placeholder="Like: Alaina's Clients")
    b.text_input("Competitors", key=f"{ctx}-rivals", placeholder=f"Up to {cl.MAX_COMPETITORS}, separated by commas")
    st.text_area("Tracked keywords", key=f"{ctx}-keywords", height=160,
                 help=f"One per line, up to {rt.MAX_KEYWORDS}. Changes apply from the next check.")
    if kl.names():
        k1, k2 = st.columns([3, 1.2], vertical_alignment="bottom")
        k1.selectbox("Add the keywords from a keyword list", kl.names(), index=None, key=f"{ctx}-list",
                     placeholder="Pick a keyword list")
        k2.button("Add them", key=f"{ctx}-fromlist", on_click=project_form.add_list,
                  args=(f"{ctx}-keywords", f"{ctx}-list"), disabled=not st.session_state.get(f"{ctx}-list"),
                  icon=":material/playlist_add:", width="stretch")
    st.toggle("Include in the daily update", key=f"{ctx}-daily",
              help="A rank check every day, the domain numbers every week, and the scheduled crawl, on Live.")
    c, d, e = st.columns(3, vertical_alignment="bottom")
    c.selectbox("Scheduled crawl", list(cl.CRAWL_SCHEDULES), key=f"{ctx}-every",
                help="How often the daily update crawls the site for its health score. A crawl you start yourself "
                     "counts too, so the next one waits.")
    d.selectbox("Crawl mode", list(ta.CRAWL_MODES), key=f"{ctx}-mode",
                format_func=lambda k: f"{k} (${ta.CRAWL_MODES[k]['price'] * 1000:.2f} per 1,000 pages)")
    e.number_input("Pages to crawl, at most", 10, 1000, step=10, key=f"{ctx}-pages")
    every = cl.CRAWL_SCHEDULES[st.session_state.get(f"{ctx}-every") or "Every week"]
    if every:
        each = ta.estimate(int(st.session_state.get(f"{ctx}-pages") or 100), st.session_state.get(f"{ctx}-mode")
                           or "Standard", False)
        st.caption(f"Each crawl costs up to ${each:.3f} (less when the site has fewer pages), about "
                   f"${each * 30 / every:.2f} a month.")
    st.caption(f"{rt.where(client)}, {client['device']}, top {client['depth']}: these stay fixed so every check "
               "compares like with like.")
    st.button("Save settings", key=f"{ctx}-save", type="primary", icon=":material/save:", on_click=save_settings,
              args=(pid, ctx))
    st.divider()
    gr.settings_section(client, f"{ctx}-g")
    st.divider()
    demo_section(client, ctx)
    st.divider()
    sure = st.checkbox("Yes, remove this client", key=f"{ctx}-sure")
    st.button("Remove client", key=f"{ctx}-delete", icon=":material/delete:", on_click=delete_client, args=(pid,),
              disabled=not sure)


def render_client(client, checks, records, snapshots, days, ctx="pj"):
    """The client's numbers, then tabs for rankings, trends, the technical and site audits, competitors and
    settings."""
    gr.ensure_fresh(client, days)  # Search Console and GA4, when they're from an earlier day
    health = cl.health(client["domain"], records)
    summary = cl.tracked(client, checks, days)
    with ui.card(f"pj-{client['id']}-detail"):
        site = core.url_for(client["domain"])
        folder = f'<span class="tag saved">{html.escape(client["folder"])}</span>' if client.get("folder") else ""
        # One block, so Streamlit's spacing between blocks can't pull the numbers up over the address
        st.markdown(f'<div class="gbp-name">{html.escape(client["name"])} {folder}</div>'
                    f'<div class="pj-domain" style="margin-bottom:10px"><a href="{html.escape(site, quote=True)}" '
                    f'target="_blank" rel="noopener">{html.escape(client["domain"])}</a>, {html.escape(rt.where(client))}'
                    f'</div>{card_html(client, health, snapshots, summary, days)}', unsafe_allow_html=True)
    import pdf_client, pdf_report  # here, not at the top: they import this module
    pdf_report.download_button(lambda: pdf_client.build(client, checks, records, snapshots, days),
                               pdf_client.file_name(client), key=f"pdf-{ctx}-{client['id']}",
                               help_text="A client-ready PDF of this client: the card's numbers, trends, tracked "
                                         "rankings and summaries of the latest technical and site audits, in the "
                                         "Intrycks look. Costs and settings aren't in it.")
    # A client demo has no Settings tab: the daily update, crawl schedule and their prices aren't the client's
    tabs = st.tabs(["Rankings", "Search Console", "Analytics", "Trends", "Technical audit", "Site audit",
                    "Competitors"] + ([] if core.PRESENTER else ["Settings"]))
    base = f"{ctx}-{client['id']}"
    with tabs[0]:
        rankings_tab(client, checks, base)
    with tabs[1]:
        gr.gsc_tab(client, days, base)
    with tabs[2]:
        gr.ga4_tab(client, days, base)
    with tabs[3]:
        with ui.card(f"pj-{client['id']}-trends"):
            a, b = st.columns(2, gap="large")
            with a:
                trend_chart(snapshots, "refdomains", "Referring domains", f"{base}-tr-links")
                trend_chart(snapshots, "traffic", "Organic traffic", f"{base}-tr-traffic")
            with b:
                trend_chart(snapshots, "rank", "Domain rank", f"{base}-tr-rank")
                trend_chart(snapshots, "keywords", "Organic keywords", f"{base}-tr-keywords")
            st.markdown('<p class="card-title" style="margin-top:8px">Tracked keywords by position</p>',
                        unsafe_allow_html=True)
            buckets_chart(checks, f"{base}-tr-buckets")
    with tabs[4]:
        audit_tab(client, records, base)
    with tabs[5]:
        site_tab(client, records, base)
    with tabs[6]:
        competitors_tab(client, checks, records, snapshots, f"{base}-comp")
    if not core.PRESENTER:
        with tabs[7]:
            settings_tab(client, f"{base}-set")


def render_refresh(record, ctx, how=None):
    """A refresh of the domain numbers, in the library."""
    df = pd.DataFrame(record.get("rows") or [])
    if df.empty:
        st.caption("No numbers were kept from this refresh.")
        return
    st.dataframe(df.rename(columns={"rank": "Domain rank", "refdomains": "Referring domains", "traffic": "Organic traffic",
                                    "value": "Traffic value ($)", "keywords": "Organic keywords"}),
                 hide_index=True, width="stretch", key=f"{ctx}-{record['key']}-refresh")
