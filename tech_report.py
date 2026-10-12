"""Screens for a finished technical audit. Used by the Technical audit page and the Saved reports library."""

import html
from datetime import date, datetime, timedelta

import altair as alt
import pandas as pd
import streamlit as st

import core
import tech_audit as ta
import teamwork as tw
import ui

BADGE = {"Critical": "red", "High": "orange", "Medium": "yellow", "Low": "blue"}


def tile(label, value, sub="", color=None):
    style = f"color:{color}" if color else ""
    return (f'<div class="tile"><div class="tile-label">{html.escape(label)}</div>'
            f'<div class="tile-value" style="{style}">{value}</div><div class="tile-sub">{sub}</div></div>')


def render_report(record, ctx, how=None):
    report = record.get("report") or {}
    if not report:
        ui.empty_state("This crawl has no report yet", "Open it from the Technical audit page to finish it.")
        return
    extra = record.get("extra") or {}
    settings = extra.get("settings") or {}
    summary = report.get("summary") or {}
    pages = [p for p in (report.get("pages") or []) if p]
    findings, passed = ta.build_findings(record)
    healthy, crawled = ta.page_health(findings, pages)
    health = ta.health(findings, pages)
    counts = {s: len([f for f in findings if f["severity"] == s]) for s in ta.SEVERITY_ORDER}
    lh = ta.lighthouse_summary(report.get("lighthouse"))
    crawl = summary.get("crawl_status") or {}

    st.markdown(
        f"<div class='status-line'>Crawled <b style='color:#1B2733'>{core.fmt_int(len(pages))}</b> pages "
        f"(limit {core.fmt_int(crawl.get('max_crawl_pages') or settings.get('pages'))}) in {settings.get('mode', 'Standard')} mode. "
        f"Stop reason: {str(summary.get('crawl_stop_reason') or 'finished').replace('_', ' ')}.</div>",
        unsafe_allow_html=True)

    if health is None:
        tiles = [tile("Health score", "n/a", "No pages came back from the crawl")]
    else:
        letter = ta.grade(health)
        tiles = [tile("Health score", f"{health}<span class='tile-grade' style='background:{ta.GRADE_COLOR[letter]};color:{ui.text_on(ta.GRADE_COLOR[letter])}'>{letter}</span>",
                      f"{core.fmt_int(healthy)} of {core.fmt_int(crawled)} pages with no Critical or High issue")]
    for sev in ta.SEVERITY_ORDER:
        tiles.append(tile(sev, counts[sev], "lower the health score" if sev in ("Critical", "High") else "listed, not scored",
                          ta.SEVERITY_COLOR[sev] if counts[sev] else None))
    onpage = (summary.get("page_metrics") or {}).get("onpage_score")
    tiles.append(tile("OnPage score", "n/a" if onpage is None else f"{onpage:.0f}", "DataForSEO's own 0 to 100"))
    if lh and lh["scores"].get("Performance") is not None:
        tiles.append(tile("Mobile performance", lh["scores"]["Performance"], "Lighthouse, home page"))
    st.markdown(f'<div class="tiles">{"".join(tiles)}</div>', unsafe_allow_html=True)

    with st.expander("How the health score works"):
        st.markdown("The health score is the share of crawled pages with no Critical or High finding, the way Ahrefs "
                    f"scores site health: here {core.fmt_int(healthy)} of {core.fmt_int(crawled)} pages. Medium and Low "
                    "findings are listed but don't lower it, and a site-wide Critical or High finding counts against "
                    "the home page.\n\nCategory grades follow the Intrycks rule within each category: they start at 100 "
                    "and each finding deducts **15** for Critical, **8** for High, **3** for Medium and **1** for Low, "
                    "no matter how many pages it affects, down to 0.\n\nFor both: A is 90 or more, B 80 to 89, "
                    "C 70 to 79, D 60 to 69 and F below 60.")
    cats = ta.category_scores(findings, passed)
    if cats:
        cat_html = "".join(
            f'<div class="cat"><span class="cat-grade" style="background:{ta.GRADE_COLOR[c["Grade"]]};color:{ui.text_on(ta.GRADE_COLOR[c["Grade"]])}">{c["Grade"]}</span>'
            f'<div><div class="cat-name">{html.escape(c["Category"])}</div>'
            f'<div class="cat-sub">{c["Score"]} / 100, {c["Findings"]} finding{"s" if c["Findings"] != 1 else ""}</div></div></div>'
            for c in cats)
        st.markdown(f'<div class="cats">{cat_html}</div>', unsafe_allow_html=True)

    tabs_card = ui.card(f"ta-tabs-{ctx}")
    tabs_card.__enter__()
    tabs = st.tabs([f"Findings ({len(findings)})", f"What's working ({len(passed)})", "Needs confirmation",
                    f"Pages ({len(pages)})", "Indexing and links", "Performance"])
    with tabs[0]:
        findings_tab(record, ctx, findings, len(pages))
    with tabs[1]:
        working_tab(passed)
    with tabs[2]:
        confirm_tab(record, ctx)
    with tabs[3]:
        pages_tab(record, ctx, pages, findings)
    with tabs[4]:
        links_tab(record, ctx)
    with tabs[5]:
        performance_tab(record, ctx, pages, lh)
    tabs_card.__exit__(None, None, None)


def findings_tab(record, ctx, findings, total_pages):
    if not findings:
        ui.empty_state("No findings", "Every check that ran passed. See What's working for the full list.")
        return
    owners = record.get("owners") or {}
    sent = record.get("teamwork") or {}
    owner_options = list(ta.OWNERS)
    if tw.configured():
        try:
            owner_options += [name for name in tw.people() if name not in owner_options]
        except tw.TeamworkError:
            pass
    owner_options += [o for o in owners.values() if o not in owner_options]
    rows = [{
        "Severity": [f["severity"]], "Finding": f["title"], "Category": f["category"],
        "Pages": len(f["affected"]),
        "Share": (len(f["affected"]) / total_pages * 100) if total_pages and not f.get("site") else None,
        "Owner": owners.get(f["id"], "Unassigned"),
        "Teamwork": (sent.get(f["id"]) or {}).get("url") or "", "id": f["id"],
    } for f in findings]
    table = pd.DataFrame(rows)
    if not sent:
        table = table.drop(columns=["Teamwork"])
    st.markdown("**Priority table**")
    st.caption("Sorted by severity, then by how many pages are affected. Assign an owner to each finding; "
               "it's saved with the audit and included in the action plan download.")
    edited = st.data_editor(
        table.drop(columns=["id"]), hide_index=True, width="stretch", key=f"{ctx}-{record['key']}-owners",
        disabled=[c for c in ["Severity", "Finding", "Category", "Pages", "Share", "Teamwork"] if c in table.columns],
        column_config={
            "Severity": st.column_config.MultiselectColumn(
                options=ta.SEVERITY_ORDER, color=[ta.SEVERITY_COLOR[x] for x in ta.SEVERITY_ORDER], width="small"),
            "Finding": st.column_config.TextColumn(width="large"),
            "Pages": st.column_config.NumberColumn("Pages", format="%d", width="small", help="Pages affected"),
            "Share": st.column_config.ProgressColumn("Share of pages", min_value=0, max_value=100, format="%.0f%%"),
            "Owner": st.column_config.SelectboxColumn(options=owner_options, required=True, width="small"),
            "Teamwork": st.column_config.LinkColumn("Task", display_text="Open", width="small",
                                                     help="The Teamwork task created for this finding"),
        }, height=min(42 + 35 * len(table), 460))
    new_owners = {fid: owner for fid, owner in zip(table["id"], edited["Owner"]) if owner and owner != "Unassigned"}
    if new_owners != {k: v for k, v in owners.items() if v != "Unassigned"}:
        record["owners"] = new_owners
        if record.get("mode") == "live":
            core.save_record(record)
    plan = pd.DataFrame([{
        "Severity": f["severity"], "Finding": f["title"], "Category": f["category"], "Pages affected": len(f["affected"]),
        "Owner": new_owners.get(f["id"], "Unassigned"), "What": f["what"], "Impact": f["impact"],
    } for f in findings])
    detail = pd.DataFrame([{"Severity": f["severity"], "Finding": f["title"], "URL": a["URL"], "Evidence": a["Evidence"]}
                           for f in findings for a in f["affected"]])
    domain = (record.get("extra") or {}).get("domain", "")
    with st.container(horizontal=True):
        ui.download(plan, record, f"{ctx}-plan", f"action-plan-{domain}", label="Download action plan")
        ui.download(detail, record, f"{ctx}-urls", f"affected-urls-{domain}", label="Download every affected URL")

    teamwork_panel(record, ctx, findings, new_owners)

    st.markdown("**Finding details**")
    show = st.pills("Severity", ta.SEVERITY_ORDER, selection_mode="multi", default=ta.SEVERITY_ORDER,
                    key=f"{ctx}-{record['key']}-sev", label_visibility="collapsed")
    for f in findings:
        if show and f["severity"] not in show:
            continue
        n = len(f["affected"])
        where = "Site-wide" if f.get("site") else f"{n} page{'s' if n != 1 else ''}"
        with st.expander(f":{BADGE[f['severity']]}-badge[{f['severity']}] {f['title']}, {where}"):
            st.markdown(f"**What:** {f['what']}")
            st.markdown(f"**Impact:** {f['impact']}")
            st.markdown(f"**Where and evidence** ({core.fmt_int(n)} affected)")
            df = pd.DataFrame(f["affected"])
            st.dataframe(df.head(100), hide_index=True, width="stretch", key=f"{ctx}-{record['key']}-f-{f['id']}",
                         column_config={"URL": st.column_config.LinkColumn(width="large"),
                                        "Evidence": st.column_config.TextColumn(width="medium")},
                         height=min(42 + 35 * min(len(df), 100), 320))
            if n > 100:
                st.caption(f"Showing the first 100 of {n}. The affected URLs download has all of them.")


def working_tab(passed):
    if not passed:
        st.caption("No checks passed, or the crawl returned no data for them.")
        return
    st.caption("Checks that ran on this crawl and found nothing.")
    by_cat = {}
    for f in passed:
        by_cat.setdefault(f["category"], []).append(f["title"])
    for cat in ta.CATEGORIES:
        if cat in by_cat:
            chips = "".join(f'<span class="tag ok">{html.escape(t)}</span>' for t in by_cat[cat])
            st.markdown(f'<div class="status-line"><b style="min-width:190px;color:#1B2733">{cat}</b>{chips}</div>',
                        unsafe_allow_html=True)


def confirm_tab(record, ctx):
    items = ta.needs_confirmation(record)
    if not items:
        st.caption("Nothing needs confirming for this crawl.")
    for title, text in items:
        st.markdown(f"**{title}.** {text}")
    report = record.get("report") or {}
    if report.get("non_indexable"):
        st.markdown("**Pages blocked from indexing**")
        df = pd.DataFrame([{"URL": i.get("url"), "Reason": str(i.get("reason") or "").replace("_", " ")}
                           for i in report["non_indexable"] if i])
        st.dataframe(df, hide_index=True, width="stretch", key=f"{ctx}-{record['key']}-noindex",
                     column_config={"URL": st.column_config.LinkColumn(width="large")},
                     height=min(42 + 35 * len(df), 360))
        ui.download(df, record, f"{ctx}-noindex", "non-indexable-pages")


def page_row(p, issue_count):
    m = ta.meta(p)
    timing = p.get("page_timing") or {}
    return {
        "URL": p.get("url"), "Status": p.get("status_code"), "Title": m.get("title"),
        "Title length": m.get("title_length"), "Description length": m.get("description_length"),
        "H1": " | ".join(ta.h1s(p))[:120] or None,
        "Words": (m.get("content") or {}).get("plain_text_word_count"),
        "Load time (ms)": timing.get("duration_time"), "First byte (ms)": timing.get("waiting_time"),
        "Size (KB)": round((p.get("size") or 0) / 1024), "Internal links": m.get("internal_links_count"),
        "Links in": m.get("inbound_links_count"), "Click depth": p.get("click_depth"),
        "OnPage score": p.get("onpage_score"), "Issues": issue_count,
    }


def pages_tab(record, ctx, pages, findings):
    if not pages:
        st.caption("No pages came back from the crawl.")
        return
    page_findings = [f for f in findings if not f.get("site")]
    issues = {}
    for f in page_findings:
        for a in f["affected"]:
            issues[a["URL"]] = issues.get(a["URL"], 0) + 1
    choice = st.selectbox("Show pages with", ["All pages"] + [f["title"] for f in page_findings],
                          key=f"{ctx}-{record['key']}-pagefilter")
    wanted = None
    if choice != "All pages":
        wanted = {a["URL"] for f in page_findings if f["title"] == choice for a in f["affected"]}
    df = pd.DataFrame([page_row(p, issues.get(p.get("url"), 0)) for p in pages
                       if wanted is None or p.get("url") in wanted])
    df = df.sort_values(["Issues", "URL"], ascending=[False, True])
    st.dataframe(df, hide_index=True, width="stretch", key=f"{ctx}-{record['key']}-pagestable",
                 column_config={"URL": st.column_config.LinkColumn(width="large"),
                                "OnPage score": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.0f"),
                                "Load time (ms)": st.column_config.NumberColumn(format="localized"),
                                "First byte (ms)": st.column_config.NumberColumn(format="localized")},
                 height=min(42 + 35 * len(df), 560))
    ui.download(df, record, f"{ctx}-pages", f"crawled-pages-{(record.get('extra') or {}).get('domain', '')}")


def links_tab(record, ctx):
    report = record.get("report") or {}
    broken = [i for i in (report.get("broken_links") or []) if i]
    st.markdown(f"**Broken links** ({len(broken)})")
    if broken:
        df = pd.DataFrame([{"On page": i.get("link_from") or i.get("page_from"), "Links to": i.get("link_to"),
                            "Status": i.get("page_to_status_code"), "Type": i.get("direction") or i.get("type")}
                           for i in broken])
        st.dataframe(df, hide_index=True, width="stretch", key=f"{ctx}-{record['key']}-broken",
                     column_config={"On page": st.column_config.LinkColumn(width="medium"),
                                    "Links to": st.column_config.LinkColumn(width="medium")},
                     height=min(42 + 35 * len(df), 360))
        ui.download(df, record, f"{ctx}-broken", "broken-links")
    else:
        st.caption("No broken links found.")

    chains = [i for i in (report.get("redirects") or []) if i]
    st.markdown(f"**Redirect chains** ({len(chains)})")
    if chains:
        rows = []
        for c in chains:
            steps = [s for s in (c.get("chain") or []) if s]
            path = [steps[0].get("link_from") or steps[0].get("page_from")] if steps else []
            path += [s.get("link_to") or s.get("page_to") for s in steps]
            rows.append({"Chain": "  →  ".join(str(x) for x in path if x), "Hops": len(steps),
                         "Loop": "Yes" if c.get("is_redirect_loop") else "No"})
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", key=f"{ctx}-{record['key']}-chains")
    else:
        st.caption("No redirect chains found.")

    for key, label in (("dup_titles", "Duplicate titles"), ("dup_desc", "Duplicate meta descriptions")):
        groups = [g for g in (report.get(key) or []) if g]
        st.markdown(f"**{label}** ({len(groups)} groups)")
        if not groups:
            st.caption("None found.")
            continue
        df = pd.DataFrame([{"Shared text": g.get("accumulator"), "Pages": g.get("total_count") or len(g.get("pages") or []),
                            "URLs": ", ".join(p.get("url", "") for p in (g.get("pages") or []) if p)} for g in groups])
        st.dataframe(df, hide_index=True, width="stretch", key=f"{ctx}-{record['key']}-{key}",
                     column_config={"URLs": st.column_config.TextColumn(width="large")})
        ui.download(df, record, f"{ctx}-{key}", key.replace("_", "-"))


def cwv_status(value, good, poor):
    if value is None:
        return "n/a"
    return "Good" if value <= good else ("Needs improvement" if value <= poor else "Poor")


def performance_tab(record, ctx, pages, lh):
    if lh:
        st.markdown(f"**Lighthouse on the home page (mobile)**  \n{html.escape(lh.get('url') or '')}")
        scores = "".join(tile(k, "n/a" if v is None else v, "out of 100",
                              None if v is None else ("#009F81" if v >= 90 else "#FF8C43" if v >= 50 else "#FF4953"))
                         for k, v in lh["scores"].items())
        st.markdown(f'<div class="tiles">{scores}</div>', unsafe_allow_html=True)
        metrics = pd.DataFrame([
            {"Metric": "Largest Contentful Paint", "Value": ta.ms(lh.get("lcp")), "Rating": cwv_status(lh.get("lcp"), 2500, 4000)},
            {"Metric": "Cumulative Layout Shift", "Value": "n/a" if lh.get("cls") is None else f"{lh['cls']:.2f}",
             "Rating": cwv_status(lh.get("cls"), 0.1, 0.25)},
            {"Metric": "Total Blocking Time", "Value": "n/a" if lh.get("tbt") is None else f"{lh['tbt']:,.0f} ms",
             "Rating": cwv_status(lh.get("tbt"), 200, 600)},
            {"Metric": "First Contentful Paint", "Value": ta.ms(lh.get("fcp")), "Rating": cwv_status(lh.get("fcp"), 1800, 3000)},
            {"Metric": "Speed Index", "Value": ta.ms(lh.get("si")), "Rating": cwv_status(lh.get("si"), 3400, 5800)},
        ])
        st.dataframe(metrics, hide_index=True, width="stretch", key=f"{ctx}-{record['key']}-lh")
    else:
        st.caption("Lighthouse wasn't run for this crawl. Turn it on in the crawl options to measure the home page.")

    timings = pd.DataFrame([{"URL": p.get("url"), "Load time (s)": ((p.get("page_timing") or {}).get("duration_time") or 0) / 1000,
                             "First byte (s)": ((p.get("page_timing") or {}).get("waiting_time") or 0) / 1000}
                            for p in pages if (p.get("page_timing") or {}).get("duration_time")])
    if timings.empty:
        return
    a, b, c = st.columns(3)
    a.metric("Median load time", f"{timings['Load time (s)'].median():.1f} s")
    b.metric("Slowest page", f"{timings['Load time (s)'].max():.1f} s")
    c.metric("Median first byte", f"{timings['First byte (s)'].median():.2f} s")
    chart = alt.Chart(timings).mark_bar(color=ui.SERP_BLUE, cornerRadiusEnd=2).encode(
        x=alt.X("Load time (s):Q", bin=alt.Bin(maxbins=20), title="Load time (seconds)"),
        y=alt.Y("count():Q", title="Pages", axis=alt.Axis(tickMinStep=1, format=",d")),
        tooltip=[alt.Tooltip("count():Q", title="Pages")])
    rule = alt.Chart(pd.DataFrame({"x": [3]})).mark_rule(color="#FF4953", strokeDash=[4, 3]).encode(x="x:Q")
    st.altair_chart((chart + rule).properties(title="Load time across crawled pages (red line: 3 seconds)", height=220),
                    width="stretch", key=f"{ctx}-{record['key']}-loadhist")
    st.markdown("**Slowest pages**")
    st.dataframe(timings.sort_values("Load time (s)", ascending=False).head(10), hide_index=True, width="stretch",
                 key=f"{ctx}-{record['key']}-slowest",
                 column_config={"URL": st.column_config.LinkColumn(width="large"),
                                "Load time (s)": st.column_config.NumberColumn(format="%.1f"),
                                "First byte (s)": st.column_config.NumberColumn(format="%.2f")})


# ---------------------------------------------------------------------------
# Send findings to Teamwork
# ---------------------------------------------------------------------------

def teamwork_panel(record, ctx, findings, owners):
    st.markdown("")
    st.markdown("**Send to Teamwork**")
    if not tw.configured():
        st.caption("Turn findings into Teamwork tasks assigned to the owner you picked. Connect Teamwork once to switch this on.")
        with st.expander("How to connect Teamwork"):
            st.markdown(
                "1. In Teamwork, click your profile picture, then **Edit my details**, then the **API & Mobile** tab, "
                "and copy your API key.\n"
                "2. Open the **.streamlit** folder, then **secrets.toml** with Notepad, and add these lines at the end:\n\n"
                "```toml\n[teamwork]\nsite = \"yourcompany\"\napi_key = \"paste your Teamwork API key here\"\n```\n"
                "3. Use the part of your Teamwork address before .teamwork.com as the site. Save, then restart run.bat.")
        return
    key = f"{ctx}-{record['key']}"
    if record.get("mode") == "sandbox":
        st.caption("This report uses Sandbox sample data, so it can't create real tasks. Run a Live crawl, then send its findings.")
        if st.button("Test the Teamwork connection", key=f"{key}-twtest", icon=":material/link:"):
            try:
                st.success(f"Connected to Teamwork as {tw.me()}.", icon=":material/check_circle:")
            except tw.TeamworkError as err:
                st.error(str(err))
        return
    try:
        people_map, project_map = tw.people(), tw.projects()
    except tw.TeamworkError as err:
        st.error(str(err))
        return
    sent = record.get("teamwork") or {}
    c1, c2 = st.columns(2)
    project = c1.selectbox("Teamwork project", list(project_map), index=None, placeholder="Pick a project",
                           key=f"{key}-twproject")
    lists, tasklist = {}, None
    if project:
        try:
            lists = tw.tasklists(project_map[project])
        except tw.TeamworkError as err:
            st.error(str(err))
        tasklist = c2.selectbox("Task list", list(lists), index=None, placeholder="Pick a task list",
                                key=f"{key}-twlist")
    by_title = {f["title"]: f for f in findings}
    default = [f["title"] for f in findings if owners.get(f["id"], "Unassigned") != "Unassigned" and f["id"] not in sent]
    owner_sig = core.request_key("owners", sorted(owners.items()))[:8]
    chosen = st.multiselect("Findings to send", list(by_title), default=default, key=f"{key}-twpick-{owner_sig}",
                            help="Findings with an owner are picked for you. Each becomes one task.")
    d1, d2, _ = st.columns([1, 1, 2], vertical_alignment="bottom")
    with_due = d1.checkbox("Add a due date", key=f"{key}-twdue")
    due = d2.date_input("Due date", value=date.today() + timedelta(days=7), key=f"{key}-twdate",
                        disabled=not with_due, label_visibility="collapsed")
    plan = []
    for title in chosen:
        f = by_title[title]
        owner = owners.get(f["id"], "Unassigned")
        match = tw.match_person(owner, people_map)
        plan.append({"Finding": title, "Severity": f["severity"], "Owner in audit": owner,
                     "Assigned to in Teamwork": match or "Nobody (unassigned)",
                     "Already sent": "Yes" if f["id"] in sent else ""})
    if plan:
        st.dataframe(plan, hide_index=True, width="stretch", key=f"{key}-twplan")
    resend = False
    if any(by_title[t]["id"] in sent for t in chosen):
        resend = st.checkbox("Create tasks again for findings already sent", key=f"{key}-twresend")
    to_send = [by_title[t] for t in chosen if resend or by_title[t]["id"] not in sent]
    domain = (record.get("extra") or {}).get("domain", "")
    if st.button(f"Create {len(to_send)} task{'s' if len(to_send) != 1 else ''} in Teamwork", type="primary",
                 key=f"{key}-twgo", icon=":material/add_task:", disabled=not (tasklist and to_send)):
        results = []
        with st.spinner("Creating tasks in Teamwork..."):
            for f in to_send:
                match = tw.match_person(owners.get(f["id"], "Unassigned"), people_map)
                n = len(f["affected"])
                name = f"{f['title']} ({n} page{'s' if n != 1 else ''}) on {domain}" if not f.get("site") else f"{f['title']} on {domain}"
                try:
                    task_id, note = tw.create_task(lists[tasklist], name, tw.task_text(f, domain, core.format_date(record.get("created"))),
                                                   user_id=people_map.get(match) if match else None,
                                                   priority=tw.PRIORITY.get(f["severity"]), due=due if with_due else None)
                    sent[f["id"]] = {"task_id": task_id, "url": tw.task_url(task_id), "assignee": match,
                                     "created": datetime.now().isoformat(timespec="seconds")}
                    results.append(("ok", f["title"], tw.task_url(task_id), match, note))
                except tw.TeamworkError as err:
                    results.append(("error", f["title"], None, match, str(err)))
        record["teamwork"] = sent
        if record.get("mode") == "live":
            core.save_record(record)
        st.session_state[f"{key}-twresults"] = results
        st.rerun()
    for status, title, url, who, note in st.session_state.get(f"{key}-twresults", []):
        if status == "ok":
            extra = f" ({note})" if note else ""
            st.success(f"Created [{title}]({url}), assigned to {who or 'nobody'}{extra}.", icon=":material/check_circle:")
        else:
            st.error(f"Couldn't create {title}: {note}")
