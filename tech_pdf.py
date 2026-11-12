"""A client-ready PDF of a technical audit, in the dashboard's own look (pdf_report.py): the health score as a ring
with the crawl's page counts, the findings by severity, the category grades as the screen's cards, every finding as a
card (What, Where with full URLs and evidence, Impact), what's working, what to confirm, then speed, indexing and
links, and the crawled pages. No costs, owners or Teamwork."""

import math

import altair as alt
import pandas as pd

import core
import pdf_report as pr
import tech_audit as ta
import ui

EXAMPLES = 8  # affected URLs listed per finding; the affected URLs download has every one
INTERNAL = {"Evidence details not loaded", "Data that didn't load"}  # notes for the team, not the client
# The screen's notes point at its own buttons and tabs; on paper the client gets what they mean instead
CLIENT_TEXT = [
    (" Change this under Leave out of this report.", ""),
    (" The list is in the Sitemap section of the Indexing and links tab.", ""),
    (" The list is in the Indexing and links tab.", " They're listed under Indexing and links."),
    ("Turn on Check structured data to include schema markup.", "This crawl didn't check schema markup."),
    ("LCP and CLS need Browser rendering mode or the Lighthouse option.",
     "This crawl didn't measure LCP and CLS, which need the page drawn in a full browser."),
    ("Broken images and heavy files are only checked in With resources or Browser rendering mode.",
     "This crawl didn't check images, scripts and stylesheets for errors or size."),
]
CLIENT_TITLES = {"Pages left out by your patterns": "Pages left out of this report"}


def client_wording(title, text):
    for screen, paper in CLIENT_TEXT:
        text = text.replace(screen, paper)
    return CLIENT_TITLES.get(title, title), text
RING = 104    # the health ring's size on paper, in CSS pixels

# The finding cards and the health ring, sized for paper. Colours are ui tokens.
CSS = f"""<style>
.th-hero {{display: flex; align-items: center; gap: 22px;}}
.th-hero .pj-badge {{width: {RING}px; height: {RING}px; font-size: 30px; flex: 0 0 {RING}px;}}
.th-score {{flex: 1 1 auto; min-width: 0;}}
.th-label {{color: {ui.MUTED}; font-size: 10.5px; font-weight: 500;}}
.th-big {{display: flex; align-items: center; gap: 10px; font-size: 19px; font-weight: 650; color: {ui.INK};
  letter-spacing: -0.015em; margin: 2px 0;}}
.th-big .tile-grade {{font-size: 11px;}}
.th-sub {{color: {ui.INK_3}; font-size: 11px;}}
.th-counts {{display: grid; grid-template-columns: repeat(4, auto); gap: 0; flex: 0 0 auto;
  border-left: 1px solid {ui.LINE_SOFT};}}
.th-counts div {{padding: 2px 16px;}}
.th-counts b {{display: block; font-size: 19px; font-weight: 650; color: {ui.INK}; font-feature-settings: "tnum";
  line-height: 1.3;}}
.th-counts span {{color: {ui.MUTED}; font-size: 10px;}}
.cats {{grid-template-columns: repeat(3, 1fr); gap: 8px; margin: 8px 0 4px 0;}}
.cat {{box-shadow: none; break-inside: avoid;}}
.tf-head {{display: flex; align-items: baseline; gap: 8px; break-after: avoid;}}
.tf-title {{font-size: 12.5px; font-weight: 650; color: {ui.INK}; flex: 1 1 auto;}}
.tf-where {{color: {ui.MUTED}; font-size: 10px; white-space: nowrap;}}
.tf-line {{margin: 6px 0 0 0;}}
.tf-line b, .tf-label {{color: {ui.INK}; font-weight: 600;}}
.tf-label {{margin: 10px 0 2px 0; break-after: avoid;}}
.tf-card {{padding: 12px 16px;}}
.tf-card .r-table {{font-size: 9.5px;}}
.tw-row {{margin: 0 0 6px 0;}}
.tw-row b {{min-width: 170px; color: {ui.INK};}}
.tc-item {{margin: 0 0 8px 0;}}
.tc-item:last-child {{margin-bottom: 0;}}
.tc-item b {{color: {ui.INK};}}
</style>"""


def available():
    return pr.problem() is None


def outline(record):
    """What the PDF says, as plain data: the cover numbers, the grades, the findings with their examples, what's
    working and what to confirm."""
    import clients  # here, not at the top: clients reaches tech_report, which imports this file
    extra = record.get("extra") or {}
    settings = extra.get("settings") or {}
    pages = ta.report_pages(record)
    findings, passed = ta.build_findings(record)
    healthy, crawled = ta.page_health(findings, pages)
    working = {}
    for f in passed:
        working.setdefault(f["category"], []).append(f["title"])
    summary = clients.crawl_summary(record)  # the page counts as the Projects card shows them
    return {
        "domain": extra.get("domain", ""),
        "date": core.format_date(record.get("created")).split(",")[0],
        "scope": f"{core.fmt_int(len(pages))} pages crawled in {settings.get('mode', 'Standard')} mode",
        "health": ta.health(findings, pages), "healthy": healthy, "crawled": crawled,
        "pages": {k: summary[k] for k in ("crawled", "redirects", "broken", "blocked")},
        "counts": {s: len([f for f in findings if f["severity"] == s]) for s in ta.SEVERITY_ORDER},
        "grades": ta.category_scores(findings, passed),
        "findings": [{"severity": f["severity"], "title": f["title"], "category": f["category"], "what": f["what"],
                      "impact": f["impact"], "site": bool(f.get("site")), "count": len(f["affected"]),
                      "examples": [(a["URL"], a.get("Evidence") or "") for a in f["affected"][:EXAMPLES]]}
                     for f in findings],
        "working": [(cat, working[cat]) for cat in ta.CATEGORIES if cat in working],
        "confirm": [client_wording(title, text) for title, text in ta.needs_confirmation(record)
                    if title not in INTERNAL],
    }


def plural(n, word):
    return f"{core.fmt_int(n)} {word}{'' if n == 1 else 's'}"


def where_text(f):
    return "Site-wide" if f["site"] else plural(f["count"], "page")


def severity_pill(sev):
    return pr.pill(sev, ta.SEVERITY_COLOR[sev], ta.SEVERITY_TINT[sev])


# ---------------------------------------------------------------------------
# The report
# ---------------------------------------------------------------------------

def report(record):
    """The report as a pdf_report.Report; .pdf() prints it."""
    data = outline(record)
    domain = data["domain"]
    doc = pr.Report("Technical SEO audit", domain, prepared_for=pr.client_name(domain), data_date=record.get("created"),
                    subtitle=data["scope"],
                    intro="A crawl of the site's pages, checked for status codes, indexing, titles and metadata, "
                          "content, links, images, structured data, speed, security and HTML. Each finding says what "
                          "was found, where, with the evidence, and its impact.")
    doc.add(CSS)
    health(doc, data)
    grades(doc, data)
    findings(doc, data)
    working(doc, data)
    confirm(doc, data)
    performance(doc, record)
    indexing_and_links(doc, record)
    crawled_pages(doc, record)
    return doc


def build(record):
    """The PDF, as bytes."""
    return report(record).pdf()


def health(doc, data):
    import clients_report  # here, not at the top: it imports tech_report, which imports this file
    score = data["health"]
    color, _ = clients_report.health_band(score)
    ring = f'<span class="pj-badge" style="--p:{score or 0};--c:{color}">{"n/a" if score is None else score}</span>'
    if score is None:
        big, sub = "No pages came back from the crawl", ""
    else:
        letter = ta.grade(score)
        big = f'Health score <span class="tile-grade" style="{ta.grade_style(letter)}">{letter}</span>'
        sub = (f"{core.fmt_int(data['healthy'])} of {core.fmt_int(data['crawled'])} pages with no Critical or High "
               "finding")
    counts = "".join(f"<div><b>{core.fmt_int(data['pages'][key])}</b><span>{label}</span></div>"
                     for key, label in (("crawled", "Crawled"), ("redirects", "Redirects"), ("broken", "Broken"),
                                        ("blocked", "Blocked")))
    doc.section("Site health")
    doc.card(f'<div class="th-hero">{ring}<div class="th-score"><div class="th-label">Share of pages without a '
             f'serious issue</div><div class="th-big">{big}</div><div class="th-sub">{pr.esc(sub)}</div></div>'
             f'<div class="th-counts">{counts}</div></div>')
    tiles = []
    for sev in ta.SEVERITY_ORDER:
        n = data["counts"][sev]
        style = f' style="color:{ta.SEVERITY_COLOR[sev]}"' if n else ""
        note = "lower the health score" if sev in ("Critical", "High") else "listed, not scored"
        tiles.append(f'<div class="r-tile"><div class="r-tile-label">{sev}</div><div class="r-tile-value"{style}>'
                     f'{core.fmt_int(n)}</div><div class="r-tile-sub">{note}</div></div>')
    doc.add(f'<div class="r-tiles" style="--n:4">{"".join(tiles)}</div>')
    doc.note("Broken counts pages that didn't load or answered with an error. Blocked counts pages blocked by "
             "robots.txt.")


def grades(doc, data):
    if not data["grades"]:
        return
    doc.section("Grades by category", "Each area of the site, graded from the findings in it")
    cards = "".join(
        f'<div class="cat"><span class="cat-grade" style="{ta.grade_style(c["Grade"])}">{c["Grade"]}</span>'
        f'<div><div class="cat-name">{pr.esc(c["Category"])}</div>'
        f'<div class="cat-sub">{c["Score"]} / 100, {plural(c["Findings"], "finding")}</div></div></div>'
        for c in data["grades"])
    doc.add(f'<div class="cats">{cards}</div>')
    doc.note("The health score is the share of crawled pages with no Critical or High finding; Medium and Low "
             "findings are listed but don't lower it, and a site-wide Critical or High finding counts against the "
             "home page. Category grades start at 100 and each finding deducts 15 (Critical), 8 (High), 3 (Medium) "
             "or 1 (Low), whatever the number of pages it affects. A is 90 or more, B 80 to 89, C 70 to 79, D 60 to "
             "69 and F below 60.")


def findings(doc, data):
    items = data["findings"]
    doc.section("Findings", f"{plural(len(items), 'finding')}, by severity, then by how many pages each affects"
                if items else None, new_page=True)
    if not items:
        doc.card('<p class="r-text">Every check that ran passed.</p>')
        return
    overview = pd.DataFrame([{"Severity": severity_pill(f["severity"]), "Finding": f["title"],
                              "Category": f["category"], "Where": where_text(f)} for f in items])
    doc.table(overview, {"Severity": "html"}, max_rows=None, widths={"Severity": "11%", "Finding": "47%",
                                                                     "Where": "12%"})
    doc.heading("Each finding")
    for f in items:
        doc.add(finding_card(f))


def finding_card(f):
    examples = pd.DataFrame(f["examples"], columns=["URL", "Evidence"])
    if not examples["Evidence"].str.strip().any():
        examples = examples.drop(columns=["Evidence"])
    table = pr.table_html(examples, {"URL": "url"}, max_rows=None, widths={"URL": "46%"})
    more = ""
    if f["count"] > len(f["examples"]):
        more = (f'<p class="r-note">And {core.fmt_int(f["count"] - len(f["examples"]))} more, listed in the affected '
                "URLs spreadsheet.</p>")
    flow = " flow" if len(f["examples"]) > 4 else ""  # a long card may run onto the next page
    return (f'<div class="r-card tf-card{flow}"><div class="tf-head">{severity_pill(f["severity"])}'
            f'<span class="tf-title">{pr.esc(f["title"])}</span>'
            f'<span class="tf-where">{pr.esc(f["category"])}, {where_text(f)}</span></div>'
            f'<p class="tf-line"><b>What:</b> {pr.esc(f["what"])}</p>'
            f'<p class="tf-line"><b>Impact:</b> {pr.esc(f["impact"])}</p>'
            f'<p class="tf-label">Where and evidence ({core.fmt_int(f["count"])} affected)</p>{table}{more}</div>')


def working(doc, data):
    if not data["working"]:
        return
    doc.section("What's working", "Checks that ran on this crawl and found nothing")
    rows = "".join(f'<div class="status-line tw-row"><b>{pr.esc(cat)}</b>'
                   + "".join(f'<span class="tag ok">{pr.esc(t)}</span>' for t in titles) + "</div>"
                   for cat, titles in data["working"])
    doc.card(rows)


def confirm(doc, data):
    if not data["confirm"]:
        return
    doc.section("To confirm", "What this crawl can't settle on its own")
    doc.card("".join(f'<p class="tc-item"><b>{pr.esc(title)}.</b> {pr.esc(text)}</p>' for title, text in data["confirm"]))


# ---------------------------------------------------------------------------
# Speed, indexing and links, crawled pages: the screen's other tabs
# ---------------------------------------------------------------------------

RATING_TINT = {"Good": (ui.GOOD, ui.GOOD_SOFT), "Needs improvement": (ui.WARN, ui.WARN_SOFT), "Poor": (ui.BAD, ui.BAD_SOFT)}


def performance(doc, record):
    import tech_report  # here, not at the top: tech_report imports this file
    report_data = record.get("report") or {}
    pages = ta.report_pages(record)
    lh = ta.lighthouse_summary(report_data.get("lighthouse"))
    measured = not ta.timings_unmeasured(pages)
    timings = pd.DataFrame([{"URL": p.get("url"),
                             "Load time (s)": ((p.get("page_timing") or {}).get("duration_time") or 0) / 1000,
                             "First byte (s)": (((p.get("page_timing") or {}).get("waiting_time") or 0) / 1000)
                             if measured else None}
                            for p in pages if ta.is_html_ok(p) and (p.get("page_timing") or {}).get("duration_time")])
    if not lh and timings.empty:
        return
    doc.section("Speed", "How quickly the pages load")
    if lh:
        doc.heading("Lighthouse on the home page (mobile)")
        doc.note(lh.get("url"))
        doc.tiles([(k, "n/a" if v is None else str(v), "out of 100",
                    None if v is None else ("good" if v >= 90 else "warn" if v >= 50 else "bad"))
                   for k, v in lh["scores"].items()])
        rows = [("Largest Contentful Paint", ta.ms(lh.get("lcp")), lh.get("lcp"), 2500, 4000),
                ("Cumulative Layout Shift", "n/a" if lh.get("cls") is None else f"{lh['cls']:.2f}", lh.get("cls"),
                 0.1, 0.25),
                ("Total Blocking Time", "n/a" if lh.get("tbt") is None else f"{lh['tbt']:,.0f} ms", lh.get("tbt"),
                 200, 600),
                ("First Contentful Paint", ta.ms(lh.get("fcp")), lh.get("fcp"), 1800, 3000),
                ("Speed Index", ta.ms(lh.get("si")), lh.get("si"), 3400, 5800)]
        metrics = pd.DataFrame([{"Metric": name, "Value": shown,
                                 "Rating": rating_pill(tech_report.cwv_status(value, good, poor))}
                                for name, shown, value, good, poor in rows])
        doc.table(metrics, {"Rating": "html"}, widths={"Metric": "40%"})
    if timings.empty:
        return
    doc.heading("Load times across the crawled pages")
    doc.tiles([("Median load time", f"{timings['Load time (s)'].median():.1f} s", None, None),
               ("Slowest page", f"{timings['Load time (s)'].max():.1f} s", None, None),
               ("Median first byte", f"{timings['First byte (s)'].median():.2f} s" if measured else "n/a", None, None)])
    if measured:
        doc.note("Times from DataForSEO's crawler, which fetches each page from its servers. They show how quickly "
                 "the server sends the page, not how fast it looks to a visitor on a phone.")
    else:
        doc.note("DataForSEO returned 0 for time to first byte on every page of this crawl, which it does in With "
                 "resources crawls, so first byte isn't shown and these load times leave out the server's response. "
                 "They can look far faster than a visit really is.")
    # Bins from 0 to past the 3 second line, so the line and the bars share one even scale
    top = max(4, math.ceil(timings["Load time (s)"].max()))
    bars = alt.Chart(timings).mark_bar(color=ui.ACCENT, cornerRadiusEnd=3).encode(
        x=alt.X("Load time (s):Q", bin=alt.Bin(extent=[0, top], step=top / 20), title="Load time (seconds)",
                scale=alt.Scale(domain=[0, top]), axis=alt.Axis(values=list(range(top + 1)), format="d")),
        y=alt.Y("count():Q", title="Pages", axis=alt.Axis(tickMinStep=1, format=",d")))
    rule = alt.Chart(pd.DataFrame({"x": [3]})).mark_rule(color=ui.BAD_FILL, strokeDash=[4, 3],
                                                         strokeWidth=1.5).encode(x="x:Q")
    doc.chart((bars + rule).properties(height=190), "Pages by load time (red line: 3 seconds)")
    slowest = timings.sort_values("Load time (s)", ascending=False).head(10)
    if not measured:
        slowest = slowest.drop(columns=["First byte (s)"])
    doc.heading("Slowest pages")
    doc.table(slowest, {"URL": "url", "Load time (s)": "dec", "First byte (s)": "dec"}, widths={"URL": "64%"})


def rating_pill(rating):
    if rating not in RATING_TINT:
        return pr.esc(rating)
    color, background = RATING_TINT[rating]
    return pr.pill(rating, color, background)


def indexing_and_links(doc, record):
    import tech_report  # here, not at the top: tech_report imports this file
    report_data = record.get("report") or {}
    context = ta.context(record)
    broken = context["links"]["broken_links"]
    blocked = [i for i in report_data.get("non_indexable") or []
               if i and not ta.excluded(i.get("url"), context["view"]["exclude"])]
    chains = [c for c in report_data.get("redirects") or [] if c]
    if not (broken or blocked or chains):
        return
    doc.section("Indexing and links", "Broken links, pages kept out of search and redirect chains")
    if broken:
        template = context["template"]["broken_links"]
        rows = [{"Links to": target, "Status": row["status"], "Pages linking": len(row["pages"]),
                 "Where": tech_report.where_text({"target": target, "pages": row["pages"]}, context["html_count"],
                                                 template),
                 "Example page": sorted(row["pages"])[0] if row["pages"] else None}
                for target, row in ta.link_targets(broken).items()]
        df = pd.DataFrame(rows).sort_values(["Pages linking", "Links to"], ascending=[False, True])
        doc.heading(f"Broken links, by where they point ({plural(len(broken), 'link')})")
        doc.table(df, {"Links to": "url", "Pages linking": "int", "Example page": "url"},
                  widths={"Links to": "32%", "Example page": "30%"}, more_note="addresses")
    if blocked:
        df = pd.DataFrame([{"URL": i.get("url"), "Reason": ta.REASON_WORDS.get(
            i.get("reason"), str(i.get("reason") or "").replace("_", " "))} for i in blocked])
        doc.heading(f"Pages kept out of search ({core.fmt_int(len(blocked))})")
        doc.table(df, {"URL": "url"}, widths={"URL": "64%"}, more_note="pages")
    if chains:
        rows = []
        for c in chains:
            steps = [s for s in (c.get("chain") or []) if s]
            path = [steps[0].get("link_from") or steps[0].get("page_from")] if steps else []
            path += [s.get("link_to") or s.get("page_to") for s in steps]
            rows.append({"Chain": "  →  ".join(str(x) for x in path if x), "Hops": len(steps),
                         "Loop": "Yes" if c.get("is_redirect_loop") else "No"})
        doc.heading(f"Redirect chains ({core.fmt_int(len(chains))})")
        doc.table(pd.DataFrame(rows), {"Hops": "int"}, widths={"Chain": "78%"}, more_note="chains")


def crawled_pages(doc, record):
    import tech_report  # here, not at the top: tech_report imports this file
    pages = ta.report_pages(record)
    if not pages:
        return
    report_data = record.get("report") or {}
    findings_list, _ = ta.build_findings(record)
    issues = {}
    for f in findings_list:
        if not f.get("site"):
            for a in f["affected"]:
                issues[a["URL"]] = issues.get(a["URL"], 0) + 1
    not_indexed = ta.not_indexed_reasons(report_data)
    rows = [tech_report.page_row(p, issues.get(p.get("url"), 0), not_indexed) for p in pages]
    df = pd.DataFrame(rows).sort_values(["Issues", "URL"], ascending=[False, True])
    df = df[["URL", "Status", "Type", "Indexable", "Words", "Load time (s)", "Issues"]].rename(
        columns={"Load time (s)": "Load (s)", "Issues": "Findings"})
    doc.section("Crawled pages", "Pages with the most findings first", new_page=True)
    doc.table(df, {"URL": "url", "Status": "int", "Words": "int", "Load (s)": "dec", "Findings": "int"},
              widths={"URL": "44%"}, more_note="pages")


def file_name(record):
    return pr.file_name("technical-audit", (record.get("extra") or {}).get("domain"), record.get("created"))
