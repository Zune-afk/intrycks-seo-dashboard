"""Screens for a finished technical audit. Used by the Technical audit page and the Saved reports library."""

import html
from datetime import date, datetime, timedelta

import altair as alt
import pandas as pd
import streamlit as st

import core
import tech_audit as ta
import tech_pdf
import teamwork as tw
import ui

BADGE = {"Critical": "red", "High": "orange", "Medium": "yellow", "Low": "gray"}


def tile(label, value, sub="", color=None):
    style = f"color:{color}" if color else ""
    return (f'<div class="tile"><div class="tile-label">{html.escape(label)}</div>'
            f'<div class="tile-value" style="{style}">{value}</div><div class="tile-sub">{sub}</div></div>')


def cost_text(record):
    """What a Live crawl was charged, beside what was reserved when it started."""
    if record.get("mode") != "live":
        return "Sandbox sample data, free."
    if not core.show_costs():  # a client demo
        return ""
    cost, reserved = float(record.get("cost") or 0), record.get("reserved")
    if reserved is not None and float(reserved) - cost > 0.00005:
        return (f"Charged about ${cost:.4f}. DataForSEO reserved ${float(reserved):.4f} for the page limit when the "
                "crawl started and refunds the pages it didn't crawl.")
    return f"Charged about ${cost:.4f}."


def failed_report(record):
    st.error(f"**This crawl came back without any pages.** {ta.failure_text(record)}", icon=":material/error:")
    st.caption(f"{cost_text(record)} The report below has nothing to audit, so it isn't counted in a client's health "
               "score.")


def details_note(record, ctx):
    """Crawls from before the evidence lists were kept: offer to fetch them (free) while DataForSEO still has them."""
    if not ta.needs_details(record):
        return
    try:
        age = (datetime.now() - datetime.fromisoformat(record.get("created"))).days
    except (TypeError, ValueError):
        age = 0
    with st.container(horizontal=True, vertical_alignment="center"):
        st.markdown("<div class='status-line'>This report is missing the evidence details: which links are broken "
                    "on each page, the images without alt text, near-duplicate pages, structured data and the sitemap. "
                    "Loading them is free.</div>", unsafe_allow_html=True)
        go = st.button("Load evidence details", key=f"{ctx}-{record['key']}-details", icon=":material/manage_search:",
                       disabled=age > 30, help="DataForSEO keeps a crawl's details for 30 days." if age <= 30 else
                       "This crawl is older than 30 days, so DataForSEO no longer has its details.")
    if go:
        with st.spinner("Loading the evidence details..."):
            ta.add_details(record)
        core.queue_toast("Evidence details loaded.", ":material/manage_search:")
        st.rerun()


def leave_out(record, ctx):
    """URL patterns left out of this report, and the pages left out of the content checks. Saved with the report."""
    view = ta.view_of(record)
    key = f"{ctx}-{record['key']}-view"
    with st.expander("Leave out of this report"):
        with st.form(f"{key}-form", border=False):
            patterns = st.text_area("Leave out URLs matching", "\n".join(view["exclude"]), key=f"{key}-exclude",
                                    placeholder="/author/*\n*?replytocom=*", height=90,
                                    help="One pattern per line. * matches anything. Matching pages leave the whole "
                                         "report: findings, health score and the page list.")
            types = st.multiselect("Page types left out of the content checks",
                                   [t for t in ta.TYPE_NAMES if t != "Home page"], default=view["skip_types"],
                                   key=f"{key}-types",
                                   help="Title, description, heading, thin and duplicate content checks skip these. "
                                        "Archive pages are lists of other pages, so their text is mostly titles.")
            noindex = st.checkbox("Leave pages kept out of search out of the content checks", value=view["skip_noindex"],
                                  key=f"{key}-noindex", help="Pages with a noindex tag or header, blocked by robots.txt, "
                                                             "or with a canonical pointing to another URL.")
            apply = st.form_submit_button("Apply", icon=":material/filter_alt:")
    if apply:
        record["view"] = {"exclude": ta.clean_patterns(patterns), "skip_types": types, "skip_noindex": noindex}
        if record.get("mode") == "live":
            core.save_record(record)
        core.queue_toast("Report updated.", ":material/filter_alt:")
        st.rerun()


def render_report(record, ctx, how=None):
    report = record.get("report") or {}
    if not report:
        ui.empty_state("This crawl has no report yet", "Open it from the Technical audit page to finish it.")
        return
    if ta.failed(record):
        failed_report(record)
        return
    extra = record.get("extra") or {}
    settings = extra.get("settings") or {}
    summary = report.get("summary") or {}
    pages = ta.report_pages(record)
    findings, passed = ta.build_findings(record)
    healthy, crawled = ta.page_health(findings, pages)
    health = ta.health(findings, pages)
    counts = {s: len([f for f in findings if f["severity"] == s]) for s in ta.SEVERITY_ORDER}
    lh = ta.lighthouse_summary(report.get("lighthouse"))
    crawl = summary.get("crawl_status") or {}
    agent = settings.get("agent") if ta.AGENTS.get(settings.get("agent")) else None

    st.markdown(
        f"<div class='status-line'>Crawled <b style='color:{ui.INK}'>{core.fmt_int(len(pages))}</b> pages "
        f"(limit {core.fmt_int(crawl.get('max_crawl_pages') or settings.get('pages'))}) in {settings.get('mode', 'Standard')} mode"
        f"{f' as {html.escape(agent)}' if agent else ''}. "
        f"Stop reason: {str(summary.get('crawl_stop_reason') or 'finished').replace('_', ' ')}. "
        f"{html.escape(cost_text(record))}</div>",
        unsafe_allow_html=True)
    details_note(record, ctx)
    leave_out(record, ctx)

    if health is None:
        tiles = [tile("Health score", "n/a", "No pages came back from the crawl")]
    else:
        letter = ta.grade(health)
        tiles = [tile("Health score", f"{health}<span class='tile-grade' style='{ta.grade_style(letter)}'>{letter}</span>",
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
            f'<div class="cat"><span class="cat-grade" style="{ta.grade_style(c["Grade"])}">{c["Grade"]}</span>'
            f'<div><div class="cat-name">{html.escape(c["Category"])}</div>'
            f'<div class="cat-sub">{c["Score"]} / 100, {c["Findings"]} finding{"s" if c["Findings"] != 1 else ""}</div></div></div>'
            for c in cats)
        st.markdown(f'<div class="cats">{cat_html}</div>', unsafe_allow_html=True)

    tabs_card = ui.card(f"ta-tabs-{ctx}")
    tabs_card.__enter__()
    tabs = st.tabs([f"Findings ({len(findings)})", f"What's working ({len(passed)})", "Needs confirmation",
                    f"Pages ({len(pages)})", "Indexing and links", "Structured data", "Performance"])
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
        schema_tab(record, ctx, pages)
    with tabs[6]:
        performance_tab(record, ctx, pages, lh)
    tabs_card.__exit__(None, None, None)


def findings_tab(record, ctx, findings, total_pages):
    if not findings:
        ui.empty_state("No findings", "Every check that ran passed. See What's working for the full list.")
        return
    owners = record.get("owners") or {}
    sent = record.get("teamwork") or {}
    owner_options = list(ta.OWNERS)
    if tw.configured() and not core.PRESENTER:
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
                options=ta.SEVERITY_ORDER, color=[ta.SEVERITY_TINT[x] for x in ta.SEVERITY_ORDER], width="small"),
            "Finding": st.column_config.TextColumn(width="large"),
            "Pages": st.column_config.NumberColumn("Pages", format="%d", width="small", help="Pages affected"),
            "Share": st.column_config.ProgressColumn("Share of pages", min_value=0, max_value=100, format="%.0f%%"),
            "Owner": st.column_config.SelectboxColumn(options=owner_options, required=True, width="small"),
            "Teamwork": st.column_config.LinkColumn("Task", display_text="Open", width="small",
                                                     help="The Teamwork task created for this finding"),
        }, height=ui.table_height(len(table), 460))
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
        pdf_button(record, ctx)

    if not core.PRESENTER:  # a client demo never sends tasks to your Teamwork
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
                         column_config={"URL": st.column_config.LinkColumn(width="medium"),
                                        "Evidence": st.column_config.TextColumn(width="large")},
                         height=ui.table_height(min(len(df), 100), 320))
            if n > 100:
                st.caption(f"Showing the first 100 of {n}. The affected URLs download has all of them.")


def pdf_button(record, ctx):
    """The client-ready PDF, drawn when the button is pressed (it takes a second or two for a big crawl)."""
    if not tech_pdf.available():
        st.caption("Run setup.bat once to switch on the client PDF report.")
        return
    st.download_button("Download client report (PDF)", lambda: tech_pdf.build(record), file_name=tech_pdf.file_name(record),
                       mime="application/pdf", key=f"dl-{ctx}-{record['key']}-pdf", on_click="ignore",
                       icon=":material/picture_as_pdf:",
                       help="The health score, grades and every finding with what, where and impact, in the Intrycks "
                            "look, ready to send to the client. Owners and Teamwork aren't in it.")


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
            st.markdown(f'<div class="status-line"><b style="min-width:190px;color:{ui.INK}">{cat}</b>{chips}</div>',
                        unsafe_allow_html=True)


def confirm_tab(record, ctx):
    items = ta.needs_confirmation(record)
    if not items:
        st.caption("Nothing needs confirming for this crawl.")
    for title, text in items:
        st.markdown(f"**{title}.** {text}")


def indexable_text(p, not_indexed):
    url = ta.norm_url(p.get("url"))
    if url in not_indexed:
        return f"No: {not_indexed[url]}"
    if (p.get("status_code") or 0) != 200:
        return f"No: status {p.get('status_code') or 'none'}"
    if ta.canonical_elsewhere(p):
        return "No: canonical elsewhere"
    return "Yes"


def canonical_text(p):
    canonical = ta.meta(p).get("canonical")
    if not canonical:
        return "None"
    return "Self" if not ta.canonical_elsewhere(p) else canonical


def schema_text(p, details):
    found = (details.get(p.get("url")) or {}).get("schema")
    if found and found.get("types"):
        return ", ".join(found["types"])
    if not ta.has(p, "has_micromarkup"):
        return None
    return "Yes" if ta.chk(p, "has_micromarkup") else "None"


def page_row(p, issue_count, not_indexed=None, details=None, sitemap=None, timed=True):
    m = ta.meta(p)
    timing = p.get("page_timing") or {}
    load = timing.get("duration_time")
    wait = timing.get("waiting_time") if timed else None
    return {
        "URL": p.get("url"), "Status": p.get("status_code"), "Type": ta.page_type(p.get("url")),
        "Indexable": indexable_text(p, not_indexed or {}), "Title": m.get("title"),
        "H1": " | ".join(ta.h1s(p))[:120] or None, "Words": (m.get("content") or {}).get("plain_text_word_count"),
        "Links in": m.get("inbound_links_count"), "Click depth": p.get("click_depth"),
        "Load time (s)": None if load is None else round(load / 1000, 2),
        "Schema": schema_text(p, details or {}), "Canonical": canonical_text(p),
        "In sitemap": None if sitemap is None else ("Yes" if ta.norm_url(p.get("url")) in sitemap else "No"),
        "Title length": m.get("title_length"), "Description length": m.get("description_length"),
        "First byte (s)": None if wait is None else round(wait / 1000, 2),
        "Size (KB)": round((p.get("size") or 0) / 1024), "Links out": m.get("internal_links_count"),
        "OnPage score": p.get("onpage_score"), "Issues": issue_count,
    }


PAGE_COLUMNS = ["URL", "Status", "Type", "Indexable", "Title", "H1", "Words", "Links in", "Click depth", "Load time (s)",
                "Schema", "Canonical", "Issues"]


def pages_tab(record, ctx, pages, findings):
    if not pages:
        st.caption("No pages came back from the crawl.")
        return
    report = record.get("report") or {}
    page_findings = [f for f in findings if not f.get("site")]
    issues = {}
    for f in page_findings:
        for a in f["affected"]:
            issues[a["URL"]] = issues.get(a["URL"], 0) + 1
    a, b = st.columns([1, 2])
    choice = a.selectbox("Show pages with", ["All pages"] + [f["title"] for f in page_findings],
                         key=f"{ctx}-{record['key']}-pagefilter")
    sitemap = report.get("sitemap") or {}
    in_map = {ta.norm_url(u) for u in sitemap.get("urls") or []} if sitemap.get("urls") else None
    not_indexed = ta.not_indexed_reasons(report)
    timed = not ta.timings_unmeasured(pages)
    rows = [page_row(p, issues.get(p.get("url"), 0), not_indexed, report.get("page_details"), in_map, timed)
            for p in pages]
    every = list(rows[0])
    shown = b.multiselect("Columns", every, default=[c for c in PAGE_COLUMNS + (["In sitemap"] if in_map else [])
                                                      if c in every], key=f"{ctx}-{record['key']}-pagecols")
    wanted = None
    if choice != "All pages":
        wanted = {a["URL"] for f in page_findings if f["title"] == choice for a in f["affected"]}
    df = pd.DataFrame([r for r in rows if wanted is None or r["URL"] in wanted])
    df = df.sort_values(["Issues", "URL"], ascending=[False, True])
    st.dataframe(df[["URL"] + [c for c in shown if c != "URL"]], hide_index=True, width="stretch",
                 key=f"{ctx}-{record['key']}-pagestable",
                 column_config={"URL": st.column_config.LinkColumn(width="medium"),
                                "Title": st.column_config.TextColumn(width="medium"),
                                "OnPage score": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.0f"),
                                "Load time (s)": st.column_config.NumberColumn(format="%.2f"),
                                "First byte (s)": st.column_config.NumberColumn(format="%.2f")},
                 height=ui.table_height(len(df), 560))
    if not timed:
        st.caption("First byte isn't shown: DataForSEO returned 0 for it on every page of this crawl.")
    ui.download(df, record, f"{ctx}-pages", f"crawled-pages-{(record.get('extra') or {}).get('domain', '')}")


def where_text(row, html_count, template):
    if row["target"] in template:
        return f"Site template (on {core.fmt_int(len(row['pages']))} of {core.fmt_int(html_count)} pages)"
    return "Page content"


def grouped_links(record, ctx, key, links, html_count, template, label, empty):
    """Links grouped by where they point: one row per target, with the pages linking to it."""
    st.markdown(f"**{label}** ({len(links)} links)")
    if not links:
        st.caption(empty)
        return
    targets = ta.link_targets(links)
    follow = {}
    for link in links:
        follow.setdefault(ta.target_of(link), set()).add(ta.follow_text(link))
    rows = [{"Links to": target, "Status": row["status"], "Pages linking": len(row["pages"]),
             "Anchor text": ", ".join(sorted(row["anchors"])[:3]),
             "Where": where_text({"target": target, "pages": row["pages"]}, html_count, template),
             "Follow": ", ".join(sorted(follow.get(target) or [])),
             "Example page": sorted(row["pages"])[0] if row["pages"] else None}
            for target, row in targets.items()]
    df = pd.DataFrame(rows).sort_values(["Pages linking", "Links to"], ascending=[False, True])
    st.dataframe(df, hide_index=True, width="stretch", key=f"{ctx}-{record['key']}-{key}",
                 column_config={"Links to": st.column_config.LinkColumn(width="medium"),
                                "Example page": st.column_config.LinkColumn(width="medium")},
                 height=ui.table_height(len(df), 300))
    every = pd.DataFrame([{"On page": link.get("link_from"), "Links to": ta.target_of(link),
                           "Status": link.get("page_to_status_code"), "Anchor text": ta.anchor_of(link),
                           "Follow": ta.follow_text(link), "Type": link.get("type")} for link in links])
    ui.download(every, record, f"{ctx}-{key}", f"{key.replace('_', '-')}-{(record.get('extra') or {}).get('domain', '')}",
                label=f"Download every link ({len(every)})")


def page_links(record, ctx, pages):
    """Every link on one page, looked up from DataForSEO (free for 30 days after the crawl)."""
    st.markdown("**Links on a page**")
    st.caption("Anchor text, where each link points, its status and nofollow flags. DataForSEO doesn't say where on "
               "the page a link sits, so a link that's also on the home page and on another page is shown as part of "
               "the site template (header, menu or footer). Free for 30 days after the crawl.")
    urls = sorted(p.get("url") for p in pages if p.get("url"))
    key = f"{ctx}-{record['key']}-pagelinks"
    with st.container(horizontal=True, vertical_alignment="bottom"):
        url = st.selectbox("Page", urls, index=None, placeholder="Pick a crawled page", key=f"{key}-url")
        go = st.button("Show its links", key=f"{key}-go", icon=":material/link:", disabled=not url)
    found = st.session_state.setdefault("ta_page_links", {})
    if go and url:
        try:
            with st.spinner("Loading the page's links..."):
                found[(record["key"], url)] = ta.links_with_places(record, url, pages)
        except core.DataForSEOError as err:
            st.error(f"Couldn't load the links. {err}")
    links = found.get((record["key"], url)) if url else None
    if links is None:
        return
    if not links:
        st.caption("DataForSEO listed no links on this page.")
        return
    df = pd.DataFrame([{"Links to": ta.target_of(link), "Anchor text": ta.anchor_of(link),
                        "Status": link.get("page_to_status_code"), "Follow": ta.follow_text(link),
                        "Direction": link.get("direction"), "Type": link.get("type"), "Where": link["_where"]}
                       for link in links])
    st.dataframe(df, hide_index=True, width="stretch", key=f"{key}-table",
                 column_config={"Links to": st.column_config.LinkColumn(width="large")},
                 height=ui.table_height(len(df), 420))
    ui.download(df, record, f"{key}-dl", f"links-on-{core.slug(ta.path_of(url))}")


def links_tab(record, ctx):
    report = record.get("report") or {}
    context = ta.context(record)
    html_count = context["html_count"]
    grouped_links(record, ctx, "broken", context["links"]["broken_links"], html_count,
                  context["template"]["broken_links"], "Broken links, by where they point", "No broken links found.")
    if "redirect_links" in report:
        grouped_links(record, ctx, "to-redirects", context["links"]["redirect_links"], html_count,
                      context["template"]["redirect_links"], "Internal links to redirects",
                      "No internal links point to a redirect.")
        grouped_links(record, ctx, "to-http", context["links"]["http_links"], html_count,
                      context["template"]["http_links"], "Links from https pages to http addresses",
                      "No https page links to an http address.")
        grouped_links(record, ctx, "nofollow", context["links"]["nofollow_links"], html_count,
                      context["template"]["nofollow_links"], "Nofollowed internal links",
                      "Every internal link is followed.")
    page_links(record, ctx, context["pages"])

    blocked = [i for i in report.get("non_indexable") or [] if i and not ta.excluded(i.get("url"), context["view"]["exclude"])]
    st.markdown(f"**Pages kept out of search** ({len(blocked)})")
    if blocked:
        df = pd.DataFrame([{"URL": i.get("url"), "Reason": ta.REASON_WORDS.get(i.get("reason"), str(i.get("reason") or "")
                                                                               .replace("_", " "))} for i in blocked])
        st.dataframe(df, hide_index=True, width="stretch", key=f"{ctx}-{record['key']}-noindex",
                     column_config={"URL": st.column_config.LinkColumn(width="large")},
                     height=ui.table_height(len(df), 360))
        ui.download(df, record, f"{ctx}-noindex", "non-indexable-pages")
    else:
        st.caption("Nothing is blocked by robots.txt, a noindex tag or a header.")
    sitemap_section(record, ctx, context)
    hreflang_section(record, ctx, context)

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


def sitemap_section(record, ctx, context):
    report = record.get("report") or {}
    sitemap = report.get("sitemap")
    st.markdown("**Sitemap against the crawl**")
    if not sitemap:
        st.caption("The sitemap wasn't read for this crawl. Tick Read the sitemap too in the crawl settings, or load "
                   "the evidence details." if not (record.get("extra") or {}).get("settings", {}).get("sitemap")
                   else "Load the evidence details above to read the sitemap.")
        return
    if sitemap.get("problem"):
        st.caption(sitemap["problem"])
        return
    listed = sitemap.get("urls") or []
    crawled = {ta.norm_url(p.get("url")): p for p in context["pages"]}
    in_map = {ta.norm_url(u) for u in listed}
    reached = [u for u in listed if ta.norm_url(u) in crawled]
    missing = [p for p in context["pages"] if ta.is_html_ok(p) and ta.norm_url(p.get("url")) not in in_map
               and ta.norm_url(p.get("url")) not in context["not_indexed"] and not ta.canonical_elsewhere(p)
               and p.get("url") not in context["skip"]]
    files = sitemap.get("files") or []
    a, b, c, d = st.columns(4)
    a.metric("URLs in the sitemap", core.fmt_int(len(listed)))
    b.metric("Of those, crawled", core.fmt_int(len(reached)))
    c.metric("Indexable pages not in it", core.fmt_int(len(missing)))
    d.metric("Sitemap files", core.fmt_int(len(files)))
    more = f", and {len(files) - 1} more it lists" if len(files) > 1 else ""
    st.caption(f"Read from the site on {core.format_date(sitemap.get('read'))}, starting at {files[0]}{more}. Listed "
               "URLs that don't return 200, are kept out of search, or weren't reached are findings; so are indexable "
               "pages missing from it.")
    unreached = [u for u in listed if ta.norm_url(u) not in crawled and ta.norm_url(u) not in context["not_indexed"]]
    if unreached:
        df = pd.DataFrame({"Sitemap URL not crawled": unreached})
        st.dataframe(df, hide_index=True, width="stretch", key=f"{ctx}-{record['key']}-unreached",
                     column_config={"Sitemap URL not crawled": st.column_config.LinkColumn(width="large")},
                     height=ui.table_height(len(df), 240))
        ui.download(df, record, f"{ctx}-unreached", "sitemap-urls-not-crawled")


def hreflang_section(record, ctx, context):
    links = context["links"]["hreflang_links"]
    if not links:
        return
    st.markdown(f"**hreflang annotations** ({len(links)})")
    df = pd.DataFrame([{"On page": link.get("link_from"), "Language": link.get("hreflang"),
                        "Points to": ta.target_of(link), "Status": link.get("page_to_status_code"),
                        "Valid code": "No" if link.get("is_valid_hreflang") is False else "Yes"} for link in links])
    st.dataframe(df, hide_index=True, width="stretch", key=f"{ctx}-{record['key']}-hreflang",
                 column_config={"On page": st.column_config.LinkColumn(width="medium"),
                                "Points to": st.column_config.LinkColumn(width="medium")},
                 height=ui.table_height(len(df), 300))
    ui.download(df, record, f"{ctx}-hreflang", "hreflang")


def schema_tab(record, ctx, pages):
    settings = (record.get("extra") or {}).get("settings") or {}
    if not settings.get("schema"):
        st.caption("Structured data wasn't validated in this crawl. Tick Check structured data in the crawl settings.")
        return
    details = (record.get("report") or {}).get("page_details") or {}
    html_pages = [p for p in pages if ta.is_html_ok(p)]
    with_markup = [p for p in html_pages if ta.chk(p, "has_micromarkup")]
    with_errors = [p for p in html_pages if ta.chk(p, "has_micromarkup_errors")]
    a, b, c = st.columns(3)
    a.metric("Pages with structured data", f"{core.fmt_int(len(with_markup))} of {core.fmt_int(len(html_pages))}")
    b.metric("Pages without any", core.fmt_int(len(html_pages) - len(with_markup)))
    c.metric("Pages with validator errors", core.fmt_int(len(with_errors)))
    found = {p.get("url"): (details.get(p.get("url")) or {}).get("schema") for p in with_markup}
    if not any(found.values()):
        st.caption("The types and messages on each page come with the evidence details. Load them above (free).")
        return
    counts = {}
    for item in found.values():
        for kind in (item or {}).get("types") or []:
            counts[kind] = counts.get(kind, 0) + 1
    if counts:
        st.markdown("**Types used**")
        chips = "".join(f'<span class="tag">{html.escape(k)} <b>{v}</b></span>'
                        for k, v in sorted(counts.items(), key=lambda x: (-x[1], x[0])))
        st.markdown(f'<div class="status-line">{chips}</div>', unsafe_allow_html=True)
    df = pd.DataFrame([{"URL": url, "Types": ", ".join(item["types"]) if item else None,
                        "Errors": item["error_count"] if item else None,
                        "Warnings": item["warning_count"] if item else None,
                        "First messages": "; ".join((item["errors"] + item["warnings"])[:3]) if item else
                        "Not looked up"} for url, item in found.items()])
    df = df.sort_values(["Errors", "URL"], ascending=[False, True], na_position="last")
    st.markdown("**By page**")
    st.dataframe(df, hide_index=True, width="stretch", key=f"{ctx}-{record['key']}-schema",
                 column_config={"URL": st.column_config.LinkColumn(width="medium"),
                                "First messages": st.column_config.TextColumn(width="large")},
                 height=ui.table_height(len(df), 420))
    st.caption("Messages come from DataForSEO's validator, which checks against the whole schema.org vocabulary, so "
               "it's stricter than Google's rich result rules. The Schema checker page shows one page in full.")
    ui.download(df, record, f"{ctx}-schema", f"structured-data-{(record.get('extra') or {}).get('domain', '')}")


def cwv_status(value, good, poor):
    if value is None:
        return "n/a"
    return "Good" if value <= good else ("Needs improvement" if value <= poor else "Poor")


def performance_tab(record, ctx, pages, lh):
    if lh:
        st.markdown(f"**Lighthouse on the home page (mobile)**  \n{html.escape(lh.get('url') or '')}")
        scores = "".join(tile(k, "n/a" if v is None else v, "out of 100",
                              None if v is None else (ui.GOOD if v >= 90 else ui.WARN if v >= 50 else ui.BAD))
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

    measured = not ta.timings_unmeasured(pages)
    timings = pd.DataFrame([{"URL": p.get("url"), "Load time (s)": ((p.get("page_timing") or {}).get("duration_time") or 0) / 1000,
                             "First byte (s)": (((p.get("page_timing") or {}).get("waiting_time") or 0) / 1000) if measured
                             else None}
                            for p in pages if ta.is_html_ok(p) and (p.get("page_timing") or {}).get("duration_time")])
    if timings.empty:
        return
    a, b, c = st.columns(3)
    a.metric("Median load time", f"{timings['Load time (s)'].median():.1f} s")
    b.metric("Slowest page", f"{timings['Load time (s)'].max():.1f} s")
    c.metric("Median first byte", f"{timings['First byte (s)'].median():.2f} s" if measured else "n/a")
    if not measured:
        st.caption("DataForSEO returned 0 for time to first byte on every page of this crawl, which it does in With "
                   "resources crawls, so first byte isn't shown and these load times leave out the server's response. "
                   "They can look far faster than a visit really is. JavaScript and Browser rendering crawls measure "
                   "both; Lighthouse measures the home page as a phone would load it.")
    else:
        st.caption("Times from DataForSEO's crawler, which fetches each page from its servers. They show how quickly "
                   "the server sends the page, not how fast it looks to a visitor on a phone.")
    chart = alt.Chart(timings).mark_bar(color=ui.ACCENT, cornerRadiusEnd=3).encode(
        x=alt.X("Load time (s):Q", bin=alt.Bin(maxbins=20), title="Load time (seconds)"),
        y=alt.Y("count():Q", title="Pages", axis=alt.Axis(tickMinStep=1, format=",d")),
        tooltip=[alt.Tooltip("count():Q", title="Pages")])
    rule = alt.Chart(pd.DataFrame({"x": [3]})).mark_rule(color=ui.BAD_FILL, strokeDash=[4, 3], strokeWidth=1.5).encode(x="x:Q")
    ui.altair((chart + rule).properties(title="Load time across crawled pages (red line: 3 seconds)", height=220),
              f"{ctx}-{record['key']}-loadhist")
    st.markdown("**Slowest pages**")
    slowest = timings if measured else timings.drop(columns=["First byte (s)"])
    st.dataframe(slowest.sort_values("Load time (s)", ascending=False).head(10), hide_index=True, width="stretch",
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
