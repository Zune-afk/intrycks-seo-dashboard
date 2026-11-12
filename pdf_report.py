"""Client-ready PDF reports in the dashboard's own look: white cards, the Inter font, the indigo accent, the same
charts (Altair, drawn to SVG with vl-convert) and the dashboard's own styles for signals, tags and grades.

A report is built as an HTML page (Report below) and printed to PDF by Microsoft Edge in headless mode, the browser
the desktop app already uses. Every tab of a screen is laid out one after another, tables are printed in full (up to a
limit) and buttons, tick boxes and filters are left out. Nothing in a report says what a search cost.

    doc = Report("Site audit", "kcfarmstand.com", prepared_for="KC Farm Stand", data_date=record["created"])
    doc.section("What stands out")
    doc.tiles([("Organic traffic", "1.2K", "a month", None)])
    pdf_bytes = doc.pdf()
"""

import base64
import html
import json
import math
import os
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from io import BytesIO
from pathlib import Path

import pandas as pd

import core
import ui

try:
    import vl_convert
except ImportError:  # setup.bat not run since vl-convert-python was added
    vl_convert = None

STATIC = core.APP_DIR / "static"
WIDTH = 680          # the printable width of an A4 page with these margins, in CSS pixels
HALF = 326           # one of two charts side by side
MAX_ROWS = 60        # rows printed per table; the CSV downloads have every row
EDGE_WAIT_MS = 8000  # time Edge gets for the page's own drawing before printing (nothing loads from the internet)


class PdfError(Exception):
    pass


def edge_path():
    for root in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        base = os.environ.get(root)
        path = Path(base or "") / "Microsoft" / "Edge" / "Application" / "msedge.exe"
        if base and path.exists():
            return path
    return None


def problem():
    """Why PDFs can't be made on this computer, or None."""
    if vl_convert is None:
        return "Run setup.bat once to switch on PDF reports."
    if edge_path() is None:
        return "PDF reports need Microsoft Edge, which isn't installed on this computer."
    return None


def data_uri(path, kind):
    return f"data:{kind};base64," + base64.b64encode(Path(path).read_bytes()).decode("ascii")


def esc(value):
    return html.escape("" if value is None else str(value))


def day_text(iso_value):
    try:
        return datetime.fromisoformat(str(iso_value)).strftime("%d %B %Y").lstrip("0")
    except (TypeError, ValueError):
        return None


def client_name(domain):
    """The client's name from Projects, for "Prepared for", or None when the domain isn't a client."""
    try:
        import rank_tracker as rt
        for project in rt.load_projects().values():
            if core.domain_matches(domain, project.get("domain")) or core.domain_matches(project.get("domain"), domain):
                return project.get("name")
    except Exception:
        return None
    return None


def file_name(kind, subject, iso_value=None):
    day = (str(iso_value or "")[:10]) or datetime.now().date().isoformat()
    return f"{core.slug(kind)}-{core.slug(subject or 'report')}-{day}.pdf"


# ---------------------------------------------------------------------------
# Charts
# ---------------------------------------------------------------------------

def chart_svg(chart, width=WIDTH, height=None):
    """An Altair chart as SVG, at a fixed width (screens use the container's width, paper needs a number)."""
    if vl_convert is None:
        raise PdfError(problem())
    props = {"width": width}
    if height:
        props["height"] = height
    try:
        spec = chart.properties(**props).to_dict()
    except Exception:
        spec = chart.to_dict()
    # Room on the left: the chart is measured without Inter, which prints a little wider, so long axis labels
    # would be cut off at the edge
    spec.setdefault("config", {})["padding"] = {"left": 28, "right": 6, "top": 6, "bottom": 2}
    # dates in the data (a month column of date objects) as text, which Vega reads as dates
    return vl_convert.vegalite_to_svg(json.loads(json.dumps(spec, default=str)))


# ---------------------------------------------------------------------------
# A map as a still picture: OpenStreetMap tiles put together here, with pins drawn over them
# ---------------------------------------------------------------------------

TILE = 256
TILE_URL = "https:" + "/" * 2 + "tile.openstreetmap.org/{z}/{x}/{y}.png"
TILE_HEADERS = {"User-Agent": "IntrycksSEO-dashboard/1.0 (PDF report)"}


def world_px(lat, lng, zoom):
    scale = TILE * 2 ** zoom
    lat = max(min(lat, 85.0511), -85.0511)
    x = (lng + 180) / 360 * scale
    s = math.sin(math.radians(lat))
    y = (0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * scale
    return x, y


def fit_zoom(points, width, height, pad=(50, 50, 50, 50)):
    """The zoom (with a fraction) that just fits every point inside width x height, leaving pad (top, right,
    bottom, left)."""
    top, right, bottom, left = pad
    xs, ys = zip(*(world_px(lat, lng, 0) for lat, lng in points))
    span_x, span_y = max(xs) - min(xs), max(ys) - min(ys)
    fits = [math.log2((width - left - right) / span_x) if span_x else 18,
            math.log2((height - top - bottom) / span_y) if span_y else 18]
    return max(1.0, min(17.0, min(fits)))


TILE_DIR = core.LOCATION_DIR / "map_tiles"  # tiles kept for a month, so a report made again doesn't fetch them
TILE_DAYS = 30
_TILES = {"session": None}


def fetch_tile(z, x, y):
    import requests
    path = TILE_DIR / str(z) / str(x) / f"{y}.png"
    try:
        if (datetime.now().timestamp() - path.stat().st_mtime) < TILE_DAYS * 86400:
            return path.read_bytes()
    except OSError:
        pass
    if _TILES["session"] is None:  # one connection for every tile: a new one for each took over a second
        _TILES["session"] = requests.Session()
    reply = _TILES["session"].get(TILE_URL.format(z=z, x=x, y=y), headers=TILE_HEADERS, timeout=15)
    if reply.status_code != 200:
        raise OSError(f"tile {reply.status_code}")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(reply.content)
    except OSError:
        pass
    return reply.content


def static_map(points, pins, width=WIDTH, height=470, fetch=fetch_tile, overlay="", pad=(50, 50, 50, 50), ring=None):
    """A still map: points are (lat, lng); pins are (lat, lng, html, anchor_x, anchor_y) drawn over it; pad (top,
    right, bottom, left) keeps room for a card over the map. Tiles are fetched at twice the size and shown at half, so
    they print sharp. Returns the HTML, and whether every tile loaded."""
    from PIL import Image
    fit = fit_zoom(points, width, height, pad)
    zoom = int(round(fit + 1))   # tiles at about twice the detail the page shows, so they print sharp
    k = 2 ** (zoom - fit)        # image pixels per page pixel
    xs, ys = zip(*(world_px(lat, lng, zoom) for lat, lng in points))
    top_pad, right_pad, bottom_pad, left_pad = pad
    # the map's top left corner in world pixels, so the points sit in the middle of the room left by pad
    left = (min(xs) + max(xs)) / 2 - (left_pad + (width - left_pad - right_pad) / 2) * k
    top = (min(ys) + max(ys)) / 2 - (top_pad + (height - top_pad - bottom_pad) / 2) * k
    canvas = Image.new("RGB", (int(math.ceil(width * k)), int(math.ceil(height * k))), ui.LINE_SOFT)
    complete = True
    wanted = [(tx, ty) for tx in range(math.floor(left / TILE), math.floor((left + width * k) / TILE) + 1)
              for ty in range(math.floor(top / TILE), math.floor((top + height * k) / TILE) + 1) if 0 <= ty < 2 ** zoom]

    def get(spot):
        try:
            return spot, Image.open(BytesIO(fetch(zoom, spot[0] % 2 ** zoom, spot[1]))).convert("RGB")
        except Exception:
            return spot, None

    with ThreadPoolExecutor(max_workers=2) as pool:  # OpenStreetMap asks for no more than two at a time
        for (tx, ty), tile in pool.map(get, wanted):
            if tile is None:
                complete = False
                continue
            canvas.paste(tile, (int(round(tx * TILE - left)), int(round(ty * TILE - top))))
    out = BytesIO()
    canvas.save(out, "PNG", optimize=True)
    image = "data:image/png;base64," + base64.b64encode(out.getvalue()).decode("ascii")
    marks = []
    if ring:
        rx, ry = world_px(ring[0], ring[1], zoom)
        marks.append(f'<div class="map-ring" style="left:{(rx - left) / k - 22:.1f}px;top:{(ry - top) / k - 22:.1f}px">'
                     "</div>")
    for lat, lng, pin, ax, ay in pins:
        px, py = world_px(lat, lng, zoom)
        marks.append(f'<div class="map-pin" style="left:{(px - left) / k - ax:.1f}px;top:{(py - top) / k - ay:.1f}px">'
                     f"{pin}</div>")
    attribution = '<div class="map-attr">Map data &copy; OpenStreetMap contributors</div>'
    return (f'<div class="map" style="width:{width}px;height:{height}px;background-image:url({image})">'
            f'{"".join(marks)}{overlay}{attribution}</div>'), complete


# ---------------------------------------------------------------------------
# The report
# ---------------------------------------------------------------------------

PAGE_CSS = f"""
@page {{size: A4; margin: 15mm 14mm 17mm 14mm;
  @bottom-left {{content: "Intrycks"; font: 600 8.5px Inter, Arial, sans-serif; color: {ui.MUTED};}}
  @bottom-right {{content: "Page " counter(page) " of " counter(pages); font: 8.5px Inter, Arial, sans-serif;
    color: {ui.MUTED};}}}}
html, body {{background: {ui.WHITE}; margin: 0; padding: 0;}}
html {{font-size: 12.5px;}}  /* the dashboard's own styles are in rem: this sizes them for paper */
body {{font-family: {ui.FONT}; color: {ui.INK_2}; font-size: 11.5px; line-height: 1.5;
  -webkit-print-color-adjust: exact; print-color-adjust: exact; font-feature-settings: "cv11", "ss01";}}
.r-head {{display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid {ui.LINE_SOFT};
  padding-bottom: 12px; margin-bottom: 18px;}}
.r-head img {{height: 26px;}}
.r-kind {{font-size: 10px; font-weight: 600; color: {ui.ACCENT}; background: {ui.ACCENT_SOFT}; padding: 3px 10px;
  border-radius: 999px; letter-spacing: 0.02em;}}
.r-title {{font-size: 25px; font-weight: 650; color: {ui.INK}; letter-spacing: -0.025em; line-height: 1.2; margin: 0;
  overflow-wrap: anywhere;}}
.r-meta {{color: {ui.MUTED}; font-size: 11.5px; margin: 4px 0 0 0;}}
.r-meta b {{color: {ui.INK_3}; font-weight: 600;}}
.r-intro {{color: {ui.INK_3}; font-size: 11.5px; margin: 10px 0 0 0; max-width: 620px;}}
.r-section {{margin-top: 22px;}}
.r-section.new-page {{break-before: page; margin-top: 0;}}
.r-h2 {{font-size: 15px; font-weight: 650; color: {ui.INK}; letter-spacing: -0.015em; margin: 0 0 2px 0;
  break-after: avoid;}}
.r-sub {{color: {ui.MUTED}; font-size: 10.5px; margin: 0 0 10px 0; break-after: avoid;}}
.r-h3 {{font-size: 12px; font-weight: 650; color: {ui.INK}; margin: 14px 0 6px 0; break-after: avoid;}}
.r-card {{{ui.CARD} box-shadow: none; padding: 14px 16px; margin: 8px 0; break-inside: avoid;}}
.r-card.flow {{break-inside: auto;}}
.r-note {{color: {ui.MUTED}; font-size: 10px; margin: 6px 0 0 0;}}
.r-text {{margin: 6px 0;}}
.r-row {{display: flex; gap: 14px; break-inside: avoid;}}
.r-row > div {{flex: 1 1 0; min-width: 0;}}
.r-chart {{margin-top: 10px; break-inside: avoid;}}
.r-chart svg {{max-width: 100%; height: auto; display: block;}}
.r-chart-title {{font-size: 11.5px; font-weight: 600; color: {ui.INK}; margin: 0 0 4px 0;}}
.r-tiles {{display: grid; grid-template-columns: repeat(var(--n), 1fr); gap: 0; {ui.CARD} box-shadow: none;
  margin: 8px 0; break-inside: avoid; overflow: hidden;}}
.r-tile {{padding: 12px 16px; border-left: 1px solid {ui.LINE_SOFT};}}
.r-tile:first-child {{border-left: none;}}
.r-tile-label {{color: {ui.MUTED}; font-size: 10px; font-weight: 500;}}
.r-tile-value {{color: {ui.INK}; font-size: 21px; font-weight: 650; letter-spacing: -0.02em; line-height: 1.25;
  font-feature-settings: "tnum";}}
.r-tile-sub {{color: {ui.MUTED}; font-size: 9.5px;}}
.r-tile-sub.good {{color: {ui.GOOD};}} .r-tile-sub.bad {{color: {ui.BAD};}} .r-tile-sub.warn {{color: {ui.WARN};}}
table.r-table {{width: 100%; border-collapse: collapse; font-size: 10px; margin: 4px 0;}}
.r-table thead {{display: table-header-group;}}
.r-table th {{text-align: left; color: {ui.MUTED}; font-weight: 600; font-size: 9.5px; background: {ui.FILL};
  padding: 6px 8px; border-bottom: 1px solid {ui.LINE};}}
.r-table td {{padding: 5px 8px; border-bottom: 1px solid {ui.LINE_SOFT}; vertical-align: top; overflow-wrap: anywhere;}}
.r-table tr {{break-inside: avoid;}}
.r-table td.num, .r-table th.num {{text-align: right; font-feature-settings: "tnum"; white-space: nowrap;}}
.r-table tr.mine td {{background: {ui.ACCENT_SOFT}; font-weight: 600; color: {ui.INK};}}
.r-table a {{color: {ui.LINK}; text-decoration: none;}}
.r-bar {{display: inline-flex; align-items: center; gap: 6px; white-space: nowrap; justify-content: flex-end;}}
.r-bar span {{display: inline-flex; width: 60px; height: 6px; border-radius: 3px; background: {ui.LINE_SOFT};
  overflow: hidden;}}
.r-bar i {{display: block; height: 6px; border-radius: 3px; background: {ui.ACCENT};}}
.r-pill {{display: inline-block; padding: 1px 8px; border-radius: 999px; font-size: 9.5px; font-weight: 600;
  white-space: nowrap;}}
.r-facts {{font-size: 11px; border-collapse: collapse;}}
.r-facts td {{padding: 4px 16px 4px 0; vertical-align: top;}}
.r-facts td:first-child {{color: {ui.MUTED}; white-space: nowrap;}}
.map {{position: relative; background-size: 100% 100%; border-radius: 12px; overflow: hidden; margin: 6px 0;
  break-inside: avoid;}}
.map-pin {{position: absolute;}}
.map-ring {{position: absolute; width: 44px; height: 44px; border-radius: 50%; border: 3px solid {ui.ACCENT};
  background: {ui.CHART_WASH}; box-sizing: border-box;}}
.map-attr {{position: absolute; right: 0; bottom: 0; background: rgba(255, 255, 255, 0.85); font-size: 8px;
  color: {ui.INK_3}; padding: 1px 6px; border-top-left-radius: 6px;}}
.sig {{break-inside: avoid;}}
"""


class Report:
    """A report built from parts in order, then printed. Every method returns the report, so calls can chain."""

    def __init__(self, kind, title, prepared_for=None, data_date=None, intro=None, subtitle=None):
        self.kind, self.title = kind, title
        self.prepared_for, self.data_date, self.intro, self.subtitle = prepared_for, data_date, intro, subtitle
        self.parts = []

    # -- building blocks
    def add(self, raw):
        self.parts.append(raw)
        return self

    def section(self, title, sub=None, new_page=False):
        self.parts.append(f'<div class="r-section{" new-page" if new_page else ""}"><h2 class="r-h2">{esc(title)}</h2>'
                          + (f'<p class="r-sub">{esc(sub)}</p>' if sub else "") + "</div>")
        return self

    def heading(self, title):
        return self.add(f'<h3 class="r-h3">{esc(title)}</h3>')

    def text(self, text):
        return self.add(f'<p class="r-text">{esc(text)}</p>')

    def note(self, text):
        return self.add(f'<p class="r-note">{esc(text)}</p>') if text else self

    def tiles(self, items):
        """items: (label, value, sub, tone) with tone None, "good", "bad" or "warn"."""
        items = [i for i in items if i]
        if not items:
            return self
        cells = "".join(f'<div class="r-tile"><div class="r-tile-label">{esc(label)}</div>'
                        f'<div class="r-tile-value">{esc(value)}</div>'
                        + (f'<div class="r-tile-sub {tone or ""}">{esc(sub)}</div>' if sub else "") + "</div>"
                        for label, value, sub, tone in items)
        return self.add(f'<div class="r-tiles" style="--n:{len(items)}">{cells}</div>')

    def chart(self, chart, title=None, width=WIDTH, height=None):
        return self.add(self.chart_html(chart, title, width, height))

    def chart_html(self, chart, title=None, width=WIDTH, height=None):
        if chart is None:
            return ""
        head = f'<p class="r-chart-title">{esc(title)}</p>' if title else ""
        return f'<div class="r-chart">{head}{chart_svg(chart, width, height)}</div>'

    def row(self, blocks):
        """Blocks of HTML side by side (two charts, a chart and a table)."""
        blocks = [b for b in blocks if b]
        if blocks:
            self.add('<div class="r-row">' + "".join(f"<div>{b}</div>" for b in blocks) + "</div>")
        return self

    def card(self, inner, flow=False):
        return self.add(f'<div class="r-card{" flow" if flow else ""}">{inner}</div>') if inner else self

    def table(self, df, formats=None, max_rows=MAX_ROWS, mine=None, more_note="rows", widths=None):
        return self.add(table_html(df, formats, max_rows, mine, more_note, widths))

    def signals(self, signals, html_for):
        """Signal cards ("What stands out") with the dashboard's own markup."""
        if signals:
            self.add('<div class="r-card flow">' + "".join(html_for(s) for s in signals) + "</div>")
        return self

    def facts(self, pairs):
        rows = "".join(f"<tr><td>{esc(k)}</td><td>{esc(v)}</td></tr>" for k, v in pairs if v not in (None, ""))
        return self.add(f'<table class="r-facts">{rows}</table>') if rows else self

    # -- output
    def html(self):
        logo = data_uri(STATIC / "logo.png", "image/png")
        font = data_uri(STATIC / "fonts" / "Inter.woff2", "font/woff2")
        meta = []
        if self.subtitle:
            meta.append(esc(self.subtitle))
        if self.prepared_for:
            meta.append(f"Prepared for <b>{esc(self.prepared_for)}</b>")
        when = day_text(self.data_date)
        if when:
            meta.append(f"Data from {esc(when)}")
        intro = f'<p class="r-intro">{esc(self.intro)}</p>' if self.intro else ""
        head = (f'<div class="r-head"><img src="{logo}" alt="Intrycks"><span class="r-kind">{esc(self.kind)}</span></div>'
                f'<h1 class="r-title">{esc(self.title)}</h1><p class="r-meta">{" &nbsp;|&nbsp; ".join(meta)}</p>{intro}')
        site_css = ui.CSS.replace("<style>", "").replace("</style>", "")
        return (f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><title>{esc(self.kind)}: {esc(self.title)}"
                f"</title><style>@font-face {{font-family: Inter; src: url({font}) format('woff2'); font-weight: 100 900;}}"
                f"{site_css}{PAGE_CSS}</style></head><body>{head}{''.join(self.parts)}</body></html>")

    def pdf(self):
        return html_to_pdf(self.html())


def fmt_cell(value, kind):
    """One table cell's HTML for a column kind: text, int, money, pct, url, bar (0 to 100), html."""
    if kind == "html":
        return "" if value is None else str(value)
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return f'<span style="color:{ui.FAINT}">n/a</span>'
    if kind == "int":
        return core.fmt_int(value)
    if kind == "money":  # with cents, as the screen shows CPC
        return f"${float(value):,.2f}"
    if kind == "pct":
        return f"{float(value):.0f}%"
    if kind == "dec":
        return f"{float(value):.1f}"
    if kind == "url":
        return f'<a href="{esc(value)}">{esc(value)}</a>'
    if kind in ("bar", "score"):  # a share (0 to 100%) or a score out of 100, with a small bar
        share = max(0.0, min(100.0, float(value)))
        shown = f"{share:.0f}%" if kind == "bar" else f"{float(value):.0f}"
        return f'<span class="r-bar"><span><i style="width:{share * 0.6:.1f}px"></i></span>{shown}</span>'

    return esc(value)


NUMERIC = {"int", "money", "pct", "dec", "bar", "score"}


def table_html(df, formats=None, max_rows=MAX_ROWS, mine=None, more_note="rows", widths=None):
    """A full-width table. formats: {column: kind}; mine: a column of True/False marking the client's own rows (not
    printed); widths: {column: CSS width}."""
    if df is None or len(df) == 0:
        return ""
    formats, widths = formats or {}, widths or {}
    cols = [c for c in df.columns if c != mine]
    shown = df.head(max_rows) if max_rows else df
    head = "".join(f'<th class="{"num" if formats.get(c) in NUMERIC else ""}"'
                   + (f' style="width:{widths[c]}"' if c in widths else "") + f">{esc(c)}</th>" for c in cols)
    body = []
    for _, row in shown.iterrows():
        cls = ' class="mine"' if mine and bool(row.get(mine)) else ""
        body.append(f"<tr{cls}>" + "".join(
            f'<td class="{"num" if formats.get(c) in NUMERIC else ""}">{fmt_cell(row[c], formats.get(c))}</td>'
            for c in cols) + "</tr>")
    more = (f'<p class="r-note">The first {len(shown)} of {core.fmt_int(len(df))} {more_note} are shown.</p>'
            if len(shown) < len(df) else "")
    return f'<table class="r-table"><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table>{more}'


def pill(text, color, background):
    return f'<span class="r-pill" style="color:{color};background:{background}">{esc(text)}</span>'


def kd_pill(value):
    """Keyword difficulty as on screen: the number on its band's tint."""
    label, _ = ui.kd_band(value)
    if not label:
        return fmt_cell(None, "int")
    return pill(f"{float(value):.0f}", ui.INK, ui.KD_TINT[label])


def intent_pills(intents):
    letters = {"Informational": "I", "Navigational": "N", "Commercial": "C", "Transactional": "T"}
    out = []
    for name in intents or []:
        name = str(name).title()
        background, color = ui.INTENT_TINT.get(name, (ui.FILL, ui.INK_3))
        out.append(pill(letters.get(name, name[:1]), color, background))
    return " ".join(out)


def html_to_pdf(page_html, timeout=120):
    """Print an HTML page to PDF with Edge in headless mode, in a throwaway profile. Returns the PDF's bytes."""
    edge = edge_path()
    if edge is None:
        raise PdfError(problem())
    work = Path(tempfile.mkdtemp(prefix="intrycks-pdf-"))
    try:
        page, out = work / "report.html", work / "report.pdf"
        page.write_text(page_html, encoding="utf-8")
        try:
            subprocess.run([str(edge), "--headless", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
                            "--no-pdf-header-footer", f"--user-data-dir={work / 'profile'}",
                            f"--virtual-time-budget={EDGE_WAIT_MS}", "--run-all-compositor-stages-before-draw",
                            f"--print-to-pdf={out}", page.as_uri()],
                           capture_output=True, timeout=timeout, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired:
            raise PdfError("Making the PDF took too long. Try again.")
        if not out.exists() or out.stat().st_size == 0:
            raise PdfError("Edge didn't make the PDF. Try again, or restart the computer if it keeps happening.")
        return out.read_bytes()
    finally:
        shutil.rmtree(work, ignore_errors=True)


def download_button(build, file_name, key, label="Download PDF report", help_text=None):
    """A Streamlit button that makes the PDF only when it's pressed (it takes a few seconds), then downloads it."""
    import streamlit as st
    why = problem()
    if why:
        st.caption(why)
        return

    def make():
        try:
            return build().pdf()
        except PdfError as err:
            core.queue_toast(f"The PDF wasn't made. {err}", ":material/error:")
            return b""

    st.download_button(label, make, file_name=file_name, mime="application/pdf", key=key, on_click="ignore",
                       icon=":material/picture_as_pdf:",
                       help=help_text or "A client-ready PDF of this report in the Intrycks look, with every tab and "
                                         "full tables. Costs and internal notes aren't in it.")


def frame(rows):
    return pd.DataFrame(rows)
