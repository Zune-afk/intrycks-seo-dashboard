"""PDF report of one client from the Projects page: the client card's numbers, the trend charts, the tracked rankings
(as the Rank tracker PDF shows them), short summaries of the latest Technical audit and Site audit of the domain,
and the tracked competitors. Built from the same data as clients_report.render_client."""

import altair as alt
import pandas as pd

import clients as cl
import core
import pdf_gbp
import pdf_google
import pdf_rank
import pdf_report as pr
import pdf_site_audit
import rank_tracker as rt
import site_audit as sa
import tech_audit as ta
import ui

# The card's six numbers in three columns on paper (the screen's own narrow-window layout), so the trend lines fit
CARD_CSS = ("<style>.r-card .pj-grid {grid-template-columns: repeat(3, 1fr); row-gap: 16px; border-top: none; "
            "padding-top: 0; margin-bottom: 0;} .r-card .pj-cell:nth-child(4) {border-left: none; padding-left: 0;}"
            "</style>")
TOP_FINDINGS = 10      # Critical and High findings listed in the technical audit summary
SIGNALS = 6            # site audit statements listed in its summary


def period_name(days):
    return next((name for name, n in cl.PERIODS.items() if n == days), f"Last {days} days").lower()


def latest_date(snapshots, checks):
    days = [s.get("date") for s in snapshots or [] if s.get("date")]
    days += [str(c.get("finished") or c.get("created") or "")[:10] for c in pdf_rank.finished(checks)]
    return max(days) if days else None


def build(client, checks, records, snapshots, days):
    import clients_report as cr  # here, not at the top: it imports this module's button
    domain = client["domain"]
    doc = pr.Report("Client report", domain, prepared_for=client.get("name"), subtitle=rt.where(client),
                    data_date=latest_date(snapshots, checks),
                    intro=f"The site's search numbers over the {period_name(days)}: health, links, organic traffic and "
                          "keywords, Google Search Console and Analytics when connected, tracked rankings, and "
                          "summaries of the latest technical audit and site audit.")
    health = cl.health(domain, records)
    summary = cl.tracked(client, checks, days)
    doc.section("At a glance", f"Changes over the {period_name(days)}")
    doc.add(CARD_CSS)
    doc.card(cr.card_html(client, health, snapshots, summary, days))
    sources = []
    if snapshots:
        sources.append(f"Domain rank, referring domains, traffic and keywords from {pr.day_text(snapshots[-1]['date'])}"
                       + (f", in {snapshots[-1]['country']}" if snapshots[-1].get("country") else "") + ".")
    if health:
        sources.append(f"Health score from the technical audit on {pr.day_text(health['date'])}: the share of crawled "
                       "pages with no Critical or High finding.")
    if summary:
        sources.append(f"Tracked keywords from the rank check on {pr.day_text(summary['checked'])}"
                       + (f", compared with {pr.day_text(summary['compared'])}." if summary.get("compared") else "."))
    doc.note(" ".join(sources))
    trends(doc, snapshots)
    pdf_google.search_console(doc, client, days)
    pdf_google.analytics(doc, client, days)
    if pdf_rank.finished(checks):
        pdf_rank.body(doc, client, checks, title="Tracked rankings")
    technical(doc, domain, records)
    site(doc, domain, records)
    competitors(doc, client, snapshots, cr)
    return doc


TRENDS = [("refdomains", "Referring domains"), ("rank", "Domain rank"), ("traffic", "Organic traffic"),
          ("keywords", "Organic keywords")]


def trend_chart(snapshots, field):
    """One number over time, as on the Trends tab: a line with a soft wash under it, or two lines that don't join
    across DataForSEO's switch to a new traffic estimate."""
    import clients_report as cr  # here, not at the top: it imports this module's button
    rows = [{"Date": s["date"], "Value": s.get(field)} for s in snapshots if s.get(field) is not None]
    if len({r["Date"] for r in rows}) < 2:
        return None, None
    df = pd.DataFrame(rows)
    df["Estimate"] = [cr.ESTIMATES[core.etv_model(d)] for d in df["Date"]]
    df["Date"] = pd.to_datetime(df["Date"])
    x = pdf_rank.day_x(df["Date"], "Date")
    y = alt.Y("Value:Q", title=None, axis=alt.Axis(labelExpr="datum.value == 0 ? '0' : format(datum.value, '~s')"))
    if field in cl.ETV_FIELDS and df["Estimate"].nunique() > 1:
        base = alt.Chart(df).encode(x=x, y=y, color=alt.Color(
            "Estimate:N", scale=alt.Scale(domain=list(cr.ESTIMATES.values()), range=[ui.FAINT, ui.ACCENT]),
            legend=alt.Legend(orient="top", title=None)))
        switch = alt.Chart(pd.DataFrame({"Date": [pd.Timestamp(core.ETV_SWITCH)]})).mark_rule(
            color=ui.FAINT, strokeDash=[4, 3]).encode(x="Date:T")
        note = (f"DataForSEO estimates traffic a new way from {core.ETV_SWITCH.day} "
                f"{core.ETV_SWITCH.strftime('%B %Y')}, so the two lines aren't compared.")
        return (base.mark_line() + base.mark_point() + switch).properties(height=160), note
    base = alt.Chart(df).encode(x=x, y=y)
    chart = base.mark_area(color=ui.area_fill()) + base.mark_line(color=ui.ACCENT) + base.mark_point(color=ui.ACCENT)
    return chart.properties(height=160), None


def trends(doc, snapshots):
    charts, notes = [], []
    for field, label in TRENDS:
        chart, note = trend_chart(snapshots or [], field)
        if chart is not None:
            charts.append(doc.chart_html(chart, label, pr.HALF))
        if note and note not in notes:
            notes.append(note)
    if not charts:
        return
    doc.section("Trends", "The domain numbers at each refresh")
    for i in range(0, len(charts), 2):
        doc.row(charts[i:i + 2])
    for note in notes:
        doc.note(note)


def technical(doc, domain, records):
    crawls = cl.crawls_for(domain, records)
    if not crawls:
        return
    record = crawls[-1]
    summary = cl.crawl_summary(record)
    pages = ta.report_pages(record)
    findings, passed = ta.build_findings(record)
    healthy, crawled = ta.page_health(findings, pages)
    counts = {s: len([f for f in findings if f["severity"] == s]) for s in ta.SEVERITY_ORDER}
    doc.section("Technical audit", f"A summary of the latest crawl of the site, on {pr.day_text(record.get('created'))}")
    score = summary["score"]
    first = [("Health score", "n/a" if score is None else pdf_gbp.grade_html(score),
              f"{core.fmt_int(healthy)} of {core.fmt_int(crawled)} pages with no Critical or High issue", None),
             ("Pages crawled", core.fmt_int(summary["crawled"]), None, None),
             ("Redirects", core.fmt_int(summary["redirects"]), None, None),
             ("Broken", core.fmt_int(summary["broken"]), None, None),
             ("Blocked", core.fmt_int(summary["blocked"]), "by robots.txt", None)]
    doc.add(pdf_gbp.tiles_html(first))
    doc.add(pdf_gbp.tiles_html([(sev, str(counts[sev]), "lower the health score" if sev in ("Critical", "High")
                         else "listed, not scored", ta.SEVERITY_COLOR[sev] if counts[sev] else None)
                        for sev in ta.SEVERITY_ORDER]))
    cats = ta.category_scores(findings, passed)
    if cats:
        doc.add(pdf_gbp.cats_html(cats))
    serious = [f for f in findings if f["severity"] in ("Critical", "High")]
    if serious:
        doc.heading("Critical and High findings")
        doc.table(pd.DataFrame([{"Severity": pdf_gbp.severity_pill(f["severity"]), "Finding": f["title"],
                                 "Category": f["category"], "Pages": len(f["affected"])}
                                for f in serious]),
                  {"Severity": "html", "Pages": "int"}, max_rows=TOP_FINDINGS, more_note="findings",
                  widths={"Severity": "12%", "Finding": "50%"})
    doc.note("The full technical audit report lists every finding with the pages it affects and the evidence.")


def site(doc, domain, records):
    import clients_report as cr
    record = cr.latest_site_audit(domain, records)
    if not record:
        return
    doc.section("Site audit", f"A summary of the latest site audit, on {pr.day_text(record.get('created'))}")
    pdf_site_audit.headline(doc, record)
    signals = sorted(sa.compute_signals(record), key=lambda s: pdf_site_audit.SIGNAL_ORDER.get(s["kind"], 9))
    if signals:
        doc.heading("What stands out")
        doc.signals(signals[:SIGNALS], sa.signal_html)
        if len(signals) > SIGNALS:
            doc.note(f"The first {SIGNALS} of {len(signals)} statements are shown. The full site audit report has them "
                     "all.")


def competitors(doc, client, snapshots, cr):
    if not client.get("competitors"):
        return
    df = cr.competitors_table(client, snapshots)
    doc.section("Competitors", "The client's numbers next to the competitors it tracks, from the latest refresh")
    doc.table(df, {"Domain rank": "int", "Referring domains": "int", "Organic traffic": "int",
                   "Organic keywords": "int"}, mine="Yours", widths={"Site": "34%"}, more_note="sites")
    if not (snapshots and (snapshots[-1].get("competitors") or {})):
        doc.note("The competitors' numbers fill in at the next refresh.")


def file_name(client):
    return pr.file_name("client-report", client.get("domain"))
