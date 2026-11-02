"""A client-ready PDF of a technical audit: the health score, category grades, every finding with what, where (full
URLs with evidence) and impact, what's working and what to confirm. Drawn with fpdf2 (in requirements.txt)."""

import logging
from datetime import datetime
from pathlib import Path

import core
import tech_audit as ta
import ui

try:
    from fpdf import FPDF
except ImportError:  # setup.bat not run since fpdf2 was added
    FPDF = None
logging.getLogger("fontTools").setLevel(logging.ERROR)  # it notes every font table it leaves out of the PDF

LOGO = Path(__file__).resolve().parent / "static" / "logo.png"
FONTS = [("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/segoeuib.ttf"),
         ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf")]
EXAMPLES = 8  # affected URLs listed per finding; the affected URLs download has every one
INTERNAL = {"Evidence details not loaded", "Data that didn't load"}  # notes for the team, not the client
PLAIN = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2026": "...", "\u00a0": " "})


def available():
    return FPDF is not None


def outline(record):
    """What the PDF says, as plain data: the cover numbers, the grades, the findings with their examples, what's
    working and what to confirm."""
    extra = record.get("extra") or {}
    settings = extra.get("settings") or {}
    pages = ta.report_pages(record)
    findings, passed = ta.build_findings(record)
    healthy, crawled = ta.page_health(findings, pages)
    working = {}
    for f in passed:
        working.setdefault(f["category"], []).append(f["title"])
    return {
        "domain": extra.get("domain", ""),
        "date": core.format_date(record.get("created")).split(",")[0],
        "scope": f"{core.fmt_int(len(pages))} pages crawled in {settings.get('mode', 'Standard')} mode",
        "health": ta.health(findings, pages), "healthy": healthy, "crawled": crawled,
        "counts": {s: len([f for f in findings if f["severity"] == s]) for s in ta.SEVERITY_ORDER},
        "grades": ta.category_scores(findings, passed),
        "findings": [{"severity": f["severity"], "title": f["title"], "category": f["category"], "what": f["what"],
                      "impact": f["impact"], "site": bool(f.get("site")), "count": len(f["affected"]),
                      "examples": [(a["URL"], a.get("Evidence") or "") for a in f["affected"][:EXAMPLES]]}
                     for f in findings],
        "working": [(cat, working[cat]) for cat in ta.CATEGORIES if cat in working],
        "confirm": [(title, text) for title, text in ta.needs_confirmation(record) if title not in INTERNAL],
    }


def rgb(value):
    return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))


class Report(FPDF if FPDF else object):
    def __init__(self, title):
        super().__init__(format="A4")
        self.title_line = title
        self.set_margins(16, 16, 16)
        self.set_auto_page_break(True, 18)
        self.family = "Helvetica"
        for regular, bold in FONTS:
            if Path(regular).exists() and Path(bold).exists():
                self.add_font("Body", "", regular)
                self.add_font("Body", "B", bold)
                self.family = "Body"
                break

    def say(self, text):
        text = str(text or "")
        if self.family == "Helvetica":  # the built-in font only has Latin-1 characters
            text = text.translate(PLAIN).encode("latin-1", "replace").decode("latin-1")
        return text

    def style(self, size, bold=False, color=ui.INK_2):
        self.set_font(self.family, "B" if bold else "", size)
        self.set_text_color(*rgb(color))

    def header(self):
        if self.page_no() > 1:
            self.style(8, color=ui.MUTED)
            self.cell(0, 6, self.say(self.title_line), new_x="LMARGIN", new_y="NEXT")
            self.set_draw_color(*rgb(ui.LINE))
            self.line(16, self.get_y(), self.w - 16, self.get_y())
            self.ln(4)

    def footer(self):
        self.set_y(-12)
        self.style(8, color=ui.FAINT)
        self.cell(0, 6, self.say(f"Prepared by Intrycks. Page {self.page_no()} of {{nb}}"), align="R")

    def heading(self, text, size=13):
        self.ln(3)
        self.style(size, bold=True, color=ui.INK)
        self.multi_cell(0, 7, self.say(text), new_x="LMARGIN", new_y="NEXT", align="L")
        self.ln(1)

    def para(self, text, size=9.5, color=ui.INK_2, bold=False, wrap="WORD"):
        self.style(size, bold=bold, color=color)
        self.multi_cell(0, 5, self.say(text), new_x="LMARGIN", new_y="NEXT", wrapmode=wrap, align="L")

    def pill(self, text, fill, ink, x=None, y=None):
        self.style(8, bold=True, color=ink)
        width = self.get_string_width(self.say(text)) + 5
        x = self.get_x() if x is None else x
        y = self.get_y() if y is None else y
        self.set_fill_color(*rgb(fill))
        self.rect(x, y + 0.5, width, 5, style="F", round_corners=True, corner_radius=1.5)
        self.set_xy(x, y)
        self.cell(width, 6, self.say(text), align="C")
        return width


def build(record):
    """The PDF, as bytes."""
    data = outline(record)
    pdf = Report(f"Technical SEO audit: {data['domain']}, {data['date']}")
    pdf.add_page()
    if LOGO.exists():
        pdf.image(str(LOGO), x=16, y=14, h=8)
    pdf.set_y(30)
    pdf.style(22, bold=True, color=ui.INK)
    pdf.cell(0, 10, pdf.say("Technical SEO audit"), new_x="LMARGIN", new_y="NEXT")
    pdf.style(13, bold=True, color=ui.ACCENT)
    pdf.cell(0, 8, pdf.say(data["domain"]), new_x="LMARGIN", new_y="NEXT")
    pdf.para(f"{data['date']}: {data['scope']}.", color=ui.MUTED)
    pdf.ln(5)

    # Health score and the four severities
    top = pdf.get_y()
    pdf.set_fill_color(*rgb(ui.ACCENT_SOFT))
    pdf.rect(16, top, 70, 34, style="F", round_corners=True, corner_radius=3)
    pdf.set_xy(21, top + 3)
    pdf.style(9, color=ui.MUTED)
    pdf.cell(60, 5, pdf.say("Health score"))
    pdf.set_xy(21, top + 9)
    pdf.style(28, bold=True, color=ui.INK)
    score = "n/a" if data["health"] is None else str(data["health"])
    pdf.cell(pdf.get_string_width(score) + 3, 13, score)
    if data["health"] is not None:
        background, text = ta.GRADE_STYLE[ta.grade(data["health"])]
        pdf.pill(ta.grade(data["health"]), background, text, y=top + 13)
    pdf.set_xy(21, top + 23)
    pdf.style(8, color=ui.INK_3)
    pdf.multi_cell(60, 4, pdf.say(f"{core.fmt_int(data['healthy'])} of {core.fmt_int(data['crawled'])} pages with "
                                  "no Critical or High finding"), align="L")
    x = 92
    for sev in ta.SEVERITY_ORDER:
        pdf.set_fill_color(*rgb(ta.SEVERITY_TINT[sev]))
        pdf.rect(x, top, 24, 34, style="F", round_corners=True, corner_radius=3)
        pdf.set_xy(x + 3, top + 3)
        pdf.style(9, color=ta.SEVERITY_COLOR[sev])
        pdf.cell(20, 5, pdf.say(sev))
        pdf.set_xy(x + 3, top + 10)
        pdf.style(20, bold=True, color=ta.SEVERITY_COLOR[sev])
        pdf.cell(20, 10, str(data["counts"][sev]))
        pdf.set_xy(x + 3, top + 23)
        pdf.style(7, color=ui.INK_3)
        note = "lower the score" if sev in ("Critical", "High") else "listed, not scored"
        pdf.multi_cell(20, 3.5, pdf.say(note), align="L")
        x += 26
    pdf.set_y(top + 40)

    pdf.heading("Grades by category")
    for row in data["grades"]:
        y = pdf.get_y()
        background, text = ta.GRADE_STYLE[row["Grade"]]
        pdf.pill(row["Grade"], background, text, x=16, y=y)
        pdf.set_xy(26, y)
        pdf.style(9.5, bold=True, color=ui.INK)
        pdf.cell(80, 6, pdf.say(row["Category"]))
        pdf.style(9, color=ui.MUTED)
        plural = "s" if row["Findings"] != 1 else ""
        pdf.cell(0, 6, pdf.say(f"{row['Score']} / 100, {row['Findings']} finding{plural}"), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)
    pdf.para("The health score is the share of crawled pages with no Critical or High finding. Category grades start "
             "at 100 and each finding deducts 15 (Critical), 8 (High), 3 (Medium) or 1 (Low), whatever the number of "
             "pages it affects. A is 90 or more, B 80 to 89, C 70 to 79, D 60 to 69 and F below 60.", size=8.5,
             color=ui.MUTED)

    pdf.add_page()
    pdf.heading("Findings", size=16)
    if not data["findings"]:
        pdf.para("Every check that ran passed.")
    for f in data["findings"]:
        if pdf.get_y() > pdf.h - 60:
            pdf.add_page()
        pdf.ln(2)
        y = pdf.get_y()
        width = pdf.pill(f["severity"], ta.SEVERITY_TINT[f["severity"]], ta.SEVERITY_COLOR[f["severity"]], x=16, y=y)
        pdf.set_xy(18 + width, y)
        pdf.style(11, bold=True, color=ui.INK)
        where = "site-wide" if f["site"] else f"{core.fmt_int(f['count'])} page{'s' if f['count'] != 1 else ''}"
        pdf.multi_cell(0, 6, pdf.say(f"{f['title']} ({where})"), new_x="LMARGIN", new_y="NEXT", align="L")
        pdf.para(f"What: {f['what']}")
        pdf.para(f"Impact: {f['impact']}")
        pdf.style(9, bold=True, color=ui.INK)
        pdf.cell(0, 6, pdf.say("Where"), new_x="LMARGIN", new_y="NEXT")
        for url, evidence in f["examples"]:
            pdf.para(url, size=8.5, color=ui.ACCENT_HOVER, wrap="CHAR")
            if evidence:
                pdf.set_x(20)
                pdf.style(8.5, color=ui.INK_3)
                pdf.multi_cell(0, 4.5, pdf.say(evidence), new_x="LMARGIN", new_y="NEXT", align="L")
        if f["count"] > len(f["examples"]):
            pdf.para(f"And {core.fmt_int(f['count'] - len(f['examples']))} more, listed in the affected URLs "
                     "spreadsheet.", size=8.5, color=ui.MUTED)
        pdf.set_draw_color(*rgb(ui.LINE_SOFT))
        pdf.line(16, pdf.get_y() + 2, pdf.w - 16, pdf.get_y() + 2)
        pdf.ln(3)

    if data["working"]:
        pdf.add_page()
        pdf.heading("What's working", size=16)
        pdf.para("Checks that ran on this crawl and found nothing.", color=ui.MUTED)
        for cat, titles in data["working"]:
            pdf.ln(1)
            pdf.para(cat, bold=True, color=ui.INK)
            pdf.para(", ".join(titles), size=9)
    if data["confirm"]:
        pdf.heading("To confirm", size=16)
        for title, text in data["confirm"]:
            pdf.para(title, bold=True, color=ui.INK)
            pdf.para(text, size=9)
            pdf.ln(1)
    return bytes(pdf.output())


def file_name(record):
    created = record.get("created") or datetime.now().isoformat()
    return f"technical-audit-{core.slug((record.get('extra') or {}).get('domain', ''))}-{created[:10]}.pdf"
