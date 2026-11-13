"""Screens for a local rank grid scan. Used by the Local rank grid page and the Saved reports library."""

import html
import math

import json

import altair as alt
import pandas as pd
import streamlit.components.v1 as components
from urllib.parse import quote
import streamlit as st

import core
import localgrid as lg
import ui


def point_cells(record, k):
    cells = []
    for p in lg.point_results(record, k):
        res = p["res"]
        if res is None:
            label, color, text, shown = "Waiting for result", ui.NEUTRAL_FILL, ui.INK, "..."
        elif res.get("error"):
            label, color, text, shown = "No data for this point", ui.LINE, ui.MUTED, "?"
        else:
            label, color, text = lg.band(res["rank"])
            shown = str(res["rank"]) if res["rank"] else "20+"
        cells.append({**p, "label": label, "color": color, "text_color": text, "shown": shown})
    return cells


# ---------------------------------------------------------------------------
# Map: Leaflet (bundled in static/leaflet) in its own frame, with a pin per grid point and the summary card.
# No WebGL, so it shows in every browser. Its styles are MAP_CSS below, not ui.py.
# ---------------------------------------------------------------------------

HTTPS = "https:" + "/" * 2
PIN = "M15 39C15 39 2 24.5 2 15a13 13 0 0 1 26 0c0 9.5-13 24-13 24z"
STAR = "M16 1.5l4.3 9.3 10.2 1.2-7.6 6.9 2.1 10.1L16 23.9l-9 5.1 2.1-10.1-7.6-6.9 10.2-1.2z"


LEAFLET_DIR = core.APP_DIR / "static" / "leaflet"


def tile_layers():
    """Map styles offered in the map's style switcher. The first one is shown by default."""
    osm_copy = f'&copy; <a href="{HTTPS}www.openstreetmap.org/copyright" target="_blank">OpenStreetMap</a> contributors'
    layers = []
    try:
        key = str(st.secrets["carto"]["key"]).strip()
    except Exception:
        key = ""
    if key and not key.startswith("paste "):
        layers.append({"name": "Voyager (CARTO)", "maxZoom": 20, "subdomains": "abcd",
                       "url": HTTPS + "{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png?key=" + quote(key),
                       "attr": osm_copy + f' &copy; <a href="{HTTPS}carto.com/attributions" target="_blank">CARTO</a>'})
    layers.append({"name": "Streets (OpenStreetMap)", "maxZoom": 19, "subdomains": "",
                   "url": HTTPS + "tile.openstreetmap.org/{z}/{x}/{y}.png", "attr": osm_copy})
    layers.append({"name": "Humanitarian (OSM France)", "maxZoom": 19, "subdomains": "abc",
                   "url": HTTPS + "{s}.tile.openstreetmap.fr/hot/{z}/{x}/{y}.png",
                   "attr": osm_copy + ", tiles by Humanitarian OpenStreetMap Team, hosted by OpenStreetMap France"})
    return layers


def pin_svg(color, text_color, label, star=False):
    size = "10px" if len(label) > 2 else "12px"
    if star:
        return (f'<div class="lgp lgp-star"><svg width="40" height="40" viewBox="0 0 32 32"><path d="{STAR}" fill="{color}" '
                f'stroke="{ui.WHITE}" stroke-width="1.6" stroke-linejoin="round"/></svg>'
                f'<span class="lgp-n" style="color:{text_color};top:15px;font-size:{size}">{html.escape(label)}</span></div>')
    return (f'<div class="lgp"><svg width="30" height="40" viewBox="0 0 30 40"><path d="{PIN}" fill="{color}" '
            f'stroke="{ui.WHITE}" stroke-width="2"/></svg>'
            f'<span class="lgp-n" style="color:{text_color};top:7px;font-size:{size}">{html.escape(label)}</span></div>')


def donut(parts, size=52, width=9):
    r = (size - width) / 2
    c = 2 * math.pi * r
    out, offset = [], 0.0
    for share, color in parts:
        if share <= 0:
            continue
        dash = c * share
        out.append(f'<circle r="{r:.2f}" cx="{size / 2}" cy="{size / 2}" fill="none" stroke="{color}" '
                   f'stroke-width="{width}" stroke-dasharray="{dash:.2f} {c - dash:.2f}" stroke-dashoffset="{-offset:.2f}" '
                   f'transform="rotate(-90 {size / 2} {size / 2})"/>')
        offset += dash
    if not out:
        out.append(f'<circle r="{r:.2f}" cx="{size / 2}" cy="{size / 2}" fill="none" stroke="{ui.LINE_SOFT}" stroke-width="{width}"/>')
    return f'<svg width="{size}" height="{size}" viewBox="0 0 {size} {size}">{"".join(out)}</svg>'


def summary_card(record, k):
    extra = record["extra"]
    biz = extra["business"]
    keyword = extra["keywords"][k]
    m = lg.metrics(record, k)
    ranks = [p["res"]["rank"] for p in lg.point_results(record, k) if p["res"] and not p["res"].get("error")]
    n = len(ranks) or 1
    parts, stats = [], []
    for name, lo, hi, color in lg.GROUPS:
        share = len([r for r in ranks if lo <= (r or lg.NOT_FOUND) <= hi]) / n
        parts.append((share, color))
        stats.append(f'<div class="lgc-stat"><span>{name} <i style="background:{color}"></i></span><b>{share * 100:.0f}%</b></div>')
    avg = "n/a" if m["atrp"] is None else f"{m['atrp']:.2f}"
    addr = f'<div class="lgc-addr">{html.escape(biz.get("address") or "")}</div>' if biz.get("address") else ""
    return (f'<div class="lgcard"><div class="lgc-name">{html.escape(biz.get("name") or "")}</div>{addr}'
            f'<div class="lgc-row"><div><div class="lgc-label">Avg. rank</div><div class="lgc-big">{avg}</div></div>'
            f'{donut(parts)}<div class="lgc-stats">{"".join(stats)}</div></div>'
            f'<div class="lgc-kw"><span>Keyword</span>{html.escape(keyword)}</div></div>')


def tip_html(cell, res, biz):
    head = (f"<b>Rank {cell['shown']}</b> here" if cell["shown"] not in ("20+", "...", "?") else
            ("<b>Not in the top 20</b> here" if cell["shown"] == "20+" else f"<b>{html.escape(cell['label'])}</b>"))
    rows = []
    items = (res or {}).get("items") or []
    match = lg.find_match(items, biz)[0]
    for item in items[:3]:
        mine = item is match
        rating = f" {item['rating']:.1f}&#9733;" if item.get("rating") else ""
        name = html.escape(item.get("name") or "")
        rows.append(f"<div>{item.get('rank')}. {'<b>' + name + '</b>' if mine else name}<span>{rating}</span></div>")
    where = f"<div class='lgp-where'>Row {cell['row'] + 1}, column {cell['col'] + 1}</div>"
    return head + where + "".join(rows)


def point_table(res, biz):
    """One grid point's Maps results as a table, the client's own listing marked (one listing at most)."""
    match = lg.find_match(res["items"], biz)[0]
    return pd.DataFrame([{"Rank": i.get("rank"), "Business": i.get("name"), "Rating": i.get("rating"),
                          "Reviews": i.get("reviews"), "Category": i.get("category"), "Website": i.get("domain"),
                          "Address": i.get("address"), "Yours": i is match} for i in res["items"]])


MAP_CSS = """
html, body {margin: 0; padding: 0; height: 100%; font-family: Inter, "Segoe UI", Arial, sans-serif; color: {INK};}
#map {position: absolute; inset: 0; background: {LINE_SOFT}; border-radius: {RADIUS_CARD};}
.leaflet-container {font-family: Inter, "Segoe UI", Arial, sans-serif;}
.lgp {position: relative; width: 30px; height: 40px;}
.lgp svg {display: block; filter: drop-shadow(0 1px 1.5px rgba(0,0,0,.35));}
.lgp-star {width: 40px; height: 40px;}
.lgp-n {position: absolute; left: 0; width: 100%; text-align: center; font-weight: 700; line-height: 1; pointer-events: none;}
.leaflet-tooltip.lg-tip {width: 230px; white-space: normal; font-size: 12px; line-height: 1.5; color: {INK}; border: 1px solid {LINE};
  border-radius: {RADIUS_CTRL}; padding: 9px 11px; box-shadow: {SHADOW_POP};}
.lg-tip div span {color: {MUTED}; margin-left: 4px;}
.lgp-where {color: {MUTED}; margin-bottom: 4px;}
.lgcard {width: 300px; background: {WHITE}; border: 1px solid {LINE}; border-radius: {RADIUS_CARD}; padding: 14px 16px 12px 16px;
  box-shadow: {SHADOW_POP}; cursor: default;}
.lgc-name {font-weight: 600; color: {INK}; font-size: 15px; line-height: 1.25; letter-spacing: -0.01em;}
.lgc-addr {color: {MUTED}; font-size: 11px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; margin-top: 1px;}
.lgc-row {display: flex; align-items: center; gap: 12px; margin: 10px 0 8px 0;}
.lgc-label {color: {MUTED}; font-size: 11px;}
.lgc-big {font-size: 23px; font-weight: 600; line-height: 1.1; letter-spacing: -0.02em;}
.lgc-stats {display: flex; gap: 10px;}
.lgc-stat {display: flex; flex-direction: column; font-size: 11px; color: {MUTED};}
.lgc-stat i {display: inline-block; width: 7px; height: 7px; border-radius: 50%; margin-left: 2px; vertical-align: middle;}
.lgc-stat b {color: {INK}; font-size: 14px;}
.lgc-kw {border-top: 1px solid {LINE_SOFT}; padding-top: 8px; font-size: 13px;}
.lgc-kw span {display: block; color: {MUTED}; font-size: 11px;}
.lg-fit a {font-size: 12px; font-weight: 600; width: auto !important; padding: 0 8px; color: {INK};}
.leaflet-control-layers-expanded {font-size: 12px; border-radius: {RADIUS_CTRL};}
.leaflet-control-layers {border-radius: {RADIUS_CTRL};}
.leaflet-bar {border-radius: {RADIUS_CTRL} !important; overflow: hidden;}
.leaflet-control-layers-toggle {background-image: none !important; width: auto !important; height: auto !important;
  padding: 6px 9px; font-size: 12px; font-weight: 600; color: {INK} !important; text-decoration: none; line-height: 1.2;}
.leaflet-control-layers-toggle::after {content: "Map style";}
"""
# Colours, corners and the popover shadow are ui.py's tokens, written as {NAME} (as in ui.CSS)
MAP_CSS = ui.fill_tokens(MAP_CSS)

MAP_JS = """
var D = __DATA__;
var map = L.map('map', {zoomControl: false, scrollWheelZoom: true, zoomSnap: 0.25, zoomDelta: 1, wheelPxPerZoomLevel: 90});
map.attributionControl.setPrefix(D.prefix);
L.control.zoom({position: 'topright'}).addTo(map);
var styles = {};
D.tiles.forEach(function (t, i) {
  var opts = {maxZoom: t.maxZoom, attribution: t.attr};
  if (t.subdomains) { opts.subdomains = t.subdomains; }
  var layer = L.tileLayer(t.url, opts);
  layer.on('tileerror', function (e) {
    var img = e.tile, tries = img._lgTries || 0, url = img.getAttribute('src');
    if (tries < 4 && url) {
      img._lgTries = tries + 1;
      setTimeout(function () { img.setAttribute('src', url); }, 800 * (tries + 1));
    }
  });
  styles[t.name] = layer;
  if (i === 0) { layer.addTo(map); }
});
if (D.tiles.length > 1) { L.control.layers(styles, null, {position: 'topright', collapsed: true}).addTo(map); }
if (D.biz) {
  L.circleMarker([D.biz.lat, D.biz.lng], {radius: 22, color: '{ACCENT}', weight: 3, fillColor: '{ACCENT}',
    fillOpacity: 0.12, interactive: false}).addTo(map);
}
var pts = [];
D.pins.forEach(function (p) {
  var icon = L.divIcon({className: '', html: p.html, iconSize: p.star ? [40, 40] : [30, 40],
    iconAnchor: p.star ? [20, 20] : [15, 40], tooltipAnchor: [0, p.star ? -18 : -38]});
  L.marker([p.lat, p.lng], {icon: icon, keyboard: false, riseOnHover: true})
    .bindTooltip(p.tip, {direction: 'top', className: 'lg-tip', opacity: 1}).addTo(map);
  pts.push([p.lat, p.lng]);
});
var bounds = L.latLngBounds(pts);
function fit() { map.fitBounds(bounds, {paddingTopLeft: [D.card ? 340 : 50, 60], paddingBottomRight: [60, 30]}); }
fit();
if (D.card) {
  var Card = L.Control.extend({onAdd: function () {
    var d = L.DomUtil.create('div', 'lg-card-holder'); d.innerHTML = D.card;
    L.DomEvent.disableClickPropagation(d); L.DomEvent.disableScrollPropagation(d); return d; }});
  new Card({position: 'topleft'}).addTo(map);
}
var Fit = L.Control.extend({onAdd: function () {
  var d = L.DomUtil.create('div', 'leaflet-bar lg-fit'), a = L.DomUtil.create('a', '', d);
  a.href = '#'; a.title = 'Show the whole grid'; a.innerHTML = 'Fit grid';
  L.DomEvent.on(a, 'click', function (e) { L.DomEvent.preventDefault(e); fit(); });
  L.DomEvent.disableClickPropagation(d); return d; }});
new Fit({position: 'topright'}).addTo(map);
"""
MAP_JS = ui.fill_tokens(MAP_JS)


def map_html(record, k, height=600, card=True):
    """Interactive Leaflet map: drag to pan, scroll or +/- to zoom. Tiles retry if they fail to load."""
    extra = record["extra"]
    biz = extra["business"]
    preview = record.get("key") == "preview"
    pins = []
    for c in point_cells(record, k):
        if preview:
            pins.append({"lat": c["lat"], "lng": c["lng"], "star": False, "html": pin_svg(ui.ACCENT, ui.WHITE, ""),
                         "tip": f"<b>Grid point</b><div class='lgp-where'>Row {c['row'] + 1}, column {c['col'] + 1}. "
                                f"{c['lat']}, {c['lng']}</div>"})
            continue
        star = c["shown"] == "1"
        pins.append({"lat": c["lat"], "lng": c["lng"], "star": star,
                     "html": pin_svg(c["color"], c["text_color"], c["shown"], star=star),
                     "tip": tip_html(c, c["res"], biz)})
    data = {"pins": pins, "tiles": tile_layers(), "card": summary_card(record, k) if card else None,
            "prefix": f'<a href="{HTTPS}leafletjs.com" target="_blank">Leaflet</a>',
            "biz": {"lat": biz["lat"], "lng": biz["lng"]} if biz.get("lat") is not None else None}
    payload = json.dumps(data).replace("</", "<\\/")
    js = (LEAFLET_DIR / "leaflet.js").read_text(encoding="utf-8")
    css = (LEAFLET_DIR / "leaflet.css").read_text(encoding="utf-8")
    font = "@font-face {font-family: Inter; src: url('/app/static/fonts/Inter.woff2') format('woff2'); font-weight: 100 900;}"
    return (f"<!DOCTYPE html><html><head><meta charset='utf-8'><style>{css}{font}{MAP_CSS}</style></head>"
            f"<body><div id='map'></div><script>{js}</script><script>{MAP_JS.replace('__DATA__', payload)}</script>"
            f"</body></html>")


def show_map(record, k, height=600, card=True):
    components.html(map_html(record, k, height, card), height=height)


def grid_html(record, k, cell=44):
    cells = {(c["row"], c["col"]): c for c in point_cells(record, k)}
    size = record["extra"]["settings"]["size"]
    mid = (size - 1) / 2
    biz = record["extra"]["business"]
    centred = not record["extra"]["settings"].get("center")
    out = []
    for r in range(size):
        for col in range(size):
            c = cells.get((r, col))
            if c is None:  # left out of this scan on the map
                out.append(f'<div class="lg-cell lg-gap" title="Row {r + 1}, column {col + 1}: left out of this scan" '
                           f'style="width:{cell}px;height:{cell}px"></div>')
                continue
            # the ring marks the business's own spot, so not on a point that was dragged away from it
            ring = " lg-home" if centred and r == mid and col == mid and not c.get("moved") else ""
            moved = ", moved on the map" if c.get("moved") else ""
            out.append(f'<div class="lg-cell{ring}" title="Row {r + 1}, column {col + 1}{moved}: {html.escape(c["label"])}" '
                       f'style="background:{c["color"]};color:{c["text_color"]};width:{cell}px;height:{cell}px">{c["shown"]}</div>')
    legend = "".join(f'<span class="lg-key"><i style="background:{color}"></i>{label}</span>'
                     for _, _, label, color, _ in lg.BANDS)
    note = (f'<div class="lg-note">The ringed point is {html.escape(biz.get("name") or "the business")}\'s location.</div>'
            if centred else "")
    return (f'<div class="lg-grid" style="grid-template-columns:repeat({size},{cell}px)">{"".join(out)}</div>'
            f'<div class="lg-legend">{legend}</div>{note}')


def legend_html():
    return '<div class="lg-legend">' + "".join(
        f'<span class="lg-key"><i style="background:{color}"></i>{label}</span>' for _, _, label, color, _ in lg.BANDS) + "</div>"


def fmt_rank(value):
    return "n/a" if value is None else f"{value:.1f}"


def render_scan(record, ctx, how=None):
    extra = record.get("extra") or {}
    keywords = extra.get("keywords") or []
    if not keywords:
        ui.empty_state("This scan has no keywords", "Run a new scan from the Local rank grid page.", icon="grid_on")
        return
    biz = extra["business"]
    settings = extra["settings"]
    k = 0
    if len(keywords) > 1:
        choice = st.segmented_control("Keyword", keywords, default=keywords[0], required=True,
                                      key=f"{ctx}-{record['key']}-kw")
        k = keywords.index(choice)
    keyword = keywords[k]
    m = lg.metrics(record, k)

    prev = None
    if record.get("mode") == "live":
        earlier = [h for h in lg.history(biz, keyword, settings["size"])
                   if (h["when"] or "") < (record.get("finished") or record.get("created") or "") and h["record"]["key"] != record["key"]]
        prev = earlier[-1] if earlier else None

    def delta(cur, old, fmt, lower_is_better=False):
        if cur is None or old is None:
            return None
        diff = cur - old
        if abs(diff) < 1e-9:
            return "no change"
        return fmt(diff)

    unit = settings["unit"]
    radius = (settings["size"] - 1) / 2 * float(settings["spacing"])
    st.markdown(
        f'<div class="status-line"><b style="color:{ui.INK}">{html.escape(biz.get("name") or "")}</b>'
        f'<span>for "{html.escape(keyword)}". {settings["size"]}x{settings["size"]} grid, '
        f'{settings["spacing"]:g} {unit} apart ({radius:g} {unit} radius), zoom {settings["zoom"]}z, {settings["device"]}.</span></div>',
        unsafe_allow_html=True)
    import pdf_local_grid, pdf_report  # here, not at the top: they import this module
    pdf_report.download_button(lambda: pdf_local_grid.build(record), pdf_local_grid.file_name(record),
                               key=f"pdf-{ctx}-{record['key']}",
                               help_text="A client-ready PDF of this scan: every keyword's scores, map, grid, local "
                                         "competitors and history, in the Intrycks look.")
    with st.container(key=f"kpis-lg-{ctx}"):
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("SoLV (share of local voice)", "n/a" if m["solv"] is None else f"{m['solv']:.0f}%",
                  delta=delta(m["solv"], prev and prev["solv"], lambda d: f"{d:+.0f} pts vs last scan"),
                  help="Share of grid points where the business is in the top 3 of Google Maps")
        c2.metric("ATRP (avg total rank)", fmt_rank(m["atrp"]),
                  delta=delta(m["atrp"], prev and prev["atrp"], lambda d: f"{d:+.1f} vs last scan"),
                  delta_color="inverse",
                  help=f"Average rank across every point, counting points where it isn't in the top {lg.DEPTH} as {lg.NOT_FOUND}")
        c3.metric("ARP (avg rank where found)", fmt_rank(m["arp"]),
                  delta=delta(m["arp"], prev and prev["arp"], lambda d: f"{d:+.1f} vs last scan"),
                  delta_color="inverse", help="Average rank across the points where the business appears in the top 20")
        c4.metric("Found in", f"{m['found']} of {m['measured']} points",
                  help=f"{m['top3']} points in the top 3 and {m['top10']} in the top 10")
    if lg.scan_layout_text(record):
        st.caption(lg.scan_layout_text(record))
    if m["measured"] and not m["found"]:
        st.warning(f"{biz.get('name')} wasn't found in the top {lg.DEPTH} at any point. Check the keyword, or that the "
                   "right listing was picked.", icon=":material/search_off:")
    elif m["matched_by"] and m["matched_by"] != ["Google listing id"]:
        st.caption("Matched by " + " and ".join(m["matched_by"]) + ". Matching by Google listing id is the most precise.")
    if m["measured"] < m["points"]:
        st.caption(f"{m['points'] - m['measured']} points have no result yet or returned no data.")

    tabs = st.tabs(["Map", "Grid", "Competitors", "Point details", "History"])
    with tabs[0]:
        st.caption("Drag to move the map, scroll or use + and - to zoom, and hover over a pin to see who ranks there. "
                   "Fit grid brings the whole grid back into view.")
        show_map(record, k)
        st.markdown(legend_html(), unsafe_allow_html=True)
    with tabs[1]:
        st.markdown(grid_html(record, k), unsafe_allow_html=True)
    with tabs[2]:
        comp = lg.competitors(record, k)
        if comp.empty:
            st.caption("No results to compare yet.")
        else:
            st.caption(f"Every business that appeared in the top {lg.DEPTH} at any grid point, ranked by share of local voice. "
                       "Your business is highlighted.")
            n = m["measured"] or 1
            view = comp[["Business", "SoLV %", "ATRP", "Avg rank", "Points found", "Rating", "Reviews", "Category",
                         "Website", "Yours"]].head(25)
            styled = view.style.apply(lambda r: [ui.ROW_HIGHLIGHT if r["Yours"] else ""
                                                 for _ in r], axis=1)
            st.dataframe(styled, hide_index=True, width="stretch", key=f"{ctx}-{record['key']}-{k}-comp",
                         column_order=["Business", "SoLV %", "ATRP", "Avg rank", "Points found", "Rating", "Reviews",
                                       "Category", "Website"],
                         column_config={
                             "Business": st.column_config.TextColumn(width="medium"),
                             "SoLV %": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%d%%",
                                                                      help="Share of points in the top 3"),
                             "ATRP": st.column_config.NumberColumn(format="%.1f", help="Average rank counting misses as 21"),
                             "Avg rank": st.column_config.NumberColumn(format="%.1f", help="Average rank where it appears"),
                             "Points found": st.column_config.NumberColumn(format=f"%d of {n}"),
                             "Rating": st.column_config.NumberColumn(format="%.1f"),
                             "Reviews": st.column_config.NumberColumn(format="localized"),
                         })
            ui.download(view.drop(columns=["Yours"]), record, f"{ctx}-{k}-comp", f"local-competitors-{core.slug(keyword)}",
                        label="Download competitors")
    with tabs[3]:
        cells = point_cells(record, k)
        labels = {f"Row {c['row'] + 1}, column {c['col'] + 1}: {c['shown'] if c['shown'] not in ('...', '?') else c['label'].lower()}"
                  : (c["row"], c["col"]) for c in cells}
        names = list(labels)
        choice = st.selectbox("Grid point", names, index=int((len(names) - 1) / 2), key=f"{ctx}-{record['key']}-{k}-pt")
        r, c = labels[choice]
        res = record["results"].get(lg.tag_for(record["scan_id"], k, r, c))
        point = next(p for p in extra["points"] if p["row"] == r and p["col"] == c)
        st.caption(f"Google Maps results for \"{keyword}\" searched at {point['lat']}, {point['lng']}.")
        if not res or res.get("error") or not res.get("items"):
            st.info("No results for this point." if res else "This point's result hasn't arrived yet.")
        else:
            rows = point_table(res, biz)
            styled = rows.style.apply(lambda row: [ui.ROW_HIGHLIGHT if row["Yours"] else ""
                                                   for _ in row], axis=1)
            st.dataframe(styled, hide_index=True, width="stretch", key=f"{ctx}-{record['key']}-{k}-{r}-{c}-pt",
                         column_order=["Rank", "Business", "Rating", "Reviews", "Category", "Website", "Address"],
                         column_config={"Rank": st.column_config.NumberColumn(width="small"),
                                        "Rating": st.column_config.NumberColumn(format="%.1f", width="small"),
                                        "Reviews": st.column_config.NumberColumn(format="localized", width="small")})
    with tabs[4]:
        hist = lg.history(biz, keyword, settings["size"]) if record.get("mode") == "live" else []
        if len(hist) < 2:
            st.caption("History builds up as you scan this business and keyword again with the same grid size. "
                       "Each scan is saved, so the trend appears from the second scan on.")
        else:
            df = pd.DataFrame([{"Scan": core.format_date(h["when"]), "When": pd.to_datetime(h["when"]),
                                "SoLV %": h["solv"], "ATRP": h["atrp"], "ARP": h["arp"],
                                "Found": f"{h['found']} of {h['measured']}"} for h in hist])
            left, right = st.columns(2, gap="large")
            with left:
                ui.altair(alt.Chart(df).mark_line(point=True, color=ui.ACCENT).encode(
                    x=alt.X("When:T", title=None), y=alt.Y("SoLV %:Q", scale=alt.Scale(domain=[0, 100])),
                    tooltip=["Scan", "SoLV %"]).properties(title="Share of local voice", height=220),
                    f"{ctx}-{record['key']}-{k}-h1")
            with right:
                ui.altair(alt.Chart(df).mark_line(point=True, color=ui.CHART[1]).encode(
                    x=alt.X("When:T", title=None), y=alt.Y("ATRP:Q", scale=alt.Scale(reverse=True, domain=[1, lg.NOT_FOUND])),
                    tooltip=["Scan", "ATRP"]).properties(title="Average total rank (lower is better)", height=220),
                    f"{ctx}-{record['key']}-{k}-h2")
            st.dataframe(df.drop(columns=["When"]), hide_index=True, width="stretch", key=f"{ctx}-{record['key']}-{k}-ht",
                         column_config={"SoLV %": st.column_config.NumberColumn(format="%.0f%%"),
                                        "ATRP": st.column_config.NumberColumn(format="%.1f"),
                                        "ARP": st.column_config.NumberColumn(format="%.1f")})

    pts = pd.DataFrame([{"Keyword": keyword, "Row": c["row"] + 1, "Column": c["col"] + 1, "Latitude": c["lat"],
                         "Longitude": c["lng"], "Rank": (c["res"] or {}).get("rank") if c["res"] else None}
                        for c in lg.point_results(record, k)])
    ui.download(pts, record, f"{ctx}-{k}-pts", f"local-grid-{core.slug(biz.get('name'))}-{core.slug(keyword)}",
                label="Download grid points")
