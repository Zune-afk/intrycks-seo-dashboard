"""PDF report of a Local rank grid scan: for each keyword, the scores, the map with a pin per grid point and the
summary card (as on screen, as a still picture), the grid, the local competitors and the history."""

import altair as alt
import pandas as pd

import core
import lg_report
import localgrid as lg
import pdf_report as pr
import ui

MAP_HEIGHT = 470
ROOM = (46, 30, 34, 30)  # top, right, bottom, left: room around the grid for the pins (they point down)


def map_css():
    """The live map's styles for the pins, without the rules for its own frame."""
    keep = [line for line in lg_report.MAP_CSS.strip().splitlines()
            if not line.startswith(("html, body", "#map", ".leaflet", ".lg-fit"))]
    return "<style>" + "\n".join(keep) + "</style>"


def map_block(record, k, fetch=pr.fetch_tile):
    biz = record["extra"]["business"]
    cells = lg_report.point_cells(record, k)
    pins = []
    for c in cells:
        star = c["shown"] == "1"
        pins.append((c["lat"], c["lng"], lg_report.pin_svg(c["color"], c["text_color"], c["shown"], star=star),
                     20 if star else 15, 20 if star else 40))
    points = [(c["lat"], c["lng"]) for c in cells]
    ring = (biz["lat"], biz["lng"]) if biz.get("lat") is not None else None
    # The summary card isn't laid over the map as it is on screen: its numbers are in the tiles above, and on paper
    # the grid needs the whole width to keep its pins apart
    block, complete = pr.static_map(points, pins, height=MAP_HEIGHT, fetch=fetch, pad=ROOM, ring=ring)
    note = "" if complete else '<p class="r-note">Some map tiles couldn\'t load, so parts of the map are blank.</p>'
    return block + lg_report.legend_html() + note


def build(record, fetch=pr.fetch_tile):
    extra = record.get("extra") or {}
    biz = extra.get("business") or {}
    settings = extra.get("settings") or {}
    keywords = extra.get("keywords") or []
    unit = settings.get("unit", "")
    radius = (settings.get("size", 1) - 1) / 2 * float(settings.get("spacing") or 0)
    doc = pr.Report("Local rank grid", biz.get("name") or "Local rank grid",
                    prepared_for=pr.client_name(biz.get("domain") or "") or None,
                    data_date=record.get("finished") or record.get("created"),
                    subtitle=biz.get("address"),
                    intro=f"Where the business ranks in Google Maps across a {settings.get('size')}x{settings.get('size')} "
                          f"grid of points, {settings.get('spacing', 0):g} {unit} apart ({radius:g} {unit} radius), "
                          f"searched as a {settings.get('device', 'phone')} at zoom {settings.get('zoom')}z."
                          + (" " + lg.scan_layout_text(record) if lg.scan_layout_text(record) else ""))
    doc.add(map_css())
    for k, keyword in enumerate(keywords):
        keyword_part(doc, record, k, keyword, new_page=k > 0, fetch=fetch)
    return doc


def keyword_part(doc, record, k, keyword, new_page, fetch):
    extra = record["extra"]
    biz, settings = extra["business"], extra["settings"]
    m = lg.metrics(record, k)
    prev = None
    if record.get("mode") == "live":
        earlier = [h for h in lg.history(biz, keyword, settings["size"])
                   if (h["when"] or "") < (record.get("finished") or record.get("created") or "")
                   and h["record"]["key"] != record["key"]]
        prev = earlier[-1] if earlier else None

    def change(cur, old, fmt):
        if cur is None or old is None:
            return None
        return "no change since the last scan" if abs(cur - old) < 1e-9 else fmt(cur - old)

    def tone(cur, old, lower_better=False):
        if cur is None or old is None or abs(cur - old) < 1e-9:
            return None
        better = cur < old if lower_better else cur > old
        return "good" if better else "bad"

    doc.section(f'"{keyword}"', "Google Maps positions for this search at each grid point", new_page=new_page)
    doc.tiles([
        ("SoLV (share of local voice)", "n/a" if m["solv"] is None else f"{m['solv']:.0f}%",
         change(m["solv"], prev and prev["solv"], lambda d: f"{d:+.0f} pts vs last scan")
         or "share of points in the top 3", tone(m["solv"], prev and prev["solv"])),
        ("ATRP (avg total rank)", lg_report.fmt_rank(m["atrp"]),
         change(m["atrp"], prev and prev["atrp"], lambda d: f"{d:+.1f} vs last scan")
         or f"misses count as {lg.NOT_FOUND}", tone(m["atrp"], prev and prev["atrp"], True)),
        ("ARP (avg rank where found)", lg_report.fmt_rank(m["arp"]),
         change(m["arp"], prev and prev["arp"], lambda d: f"{d:+.1f} vs last scan"),
         tone(m["arp"], prev and prev["arp"], True)),
        ("Found in", f"{m['found']} of {m['measured']}", f"{m['top3']} in the top 3, {m['top10']} in the top 10", None)])
    if m["measured"] and not m["found"]:
        doc.note(f"{biz.get('name')} wasn't found in the top {lg.DEPTH} at any point.")
    if m["measured"] < m["points"]:
        doc.note(f"{m['points'] - m['measured']} points returned no data.")
    doc.add(map_block(record, k, fetch))
    doc.heading("The grid")
    doc.card(lg_report.grid_html(record, k, cell=40))
    comp = lg.competitors(record, k)
    if not comp.empty:
        doc.heading("Local competitors")
        doc.note(f"Every business that appeared in the top {lg.DEPTH} at any grid point, ranked by share of local "
                 "voice. The highlighted row is this business.")
        n = m["measured"] or 1
        view = comp[["Business", "SoLV %", "ATRP", "Avg rank", "Points found", "Rating", "Reviews", "Category",
                     "Yours"]].head(25).copy()
        view["Points found"] = view["Points found"].apply(lambda v: f"{int(v)} of {n}")
        doc.table(view, {"SoLV %": "bar", "ATRP": "dec", "Avg rank": "dec", "Rating": "dec", "Reviews": "int"},
                  mine="Yours", widths={"Business": "26%"}, more_note="businesses")
    hist = lg.history(biz, keyword, settings["size"]) if record.get("mode") == "live" else []
    if len(hist) >= 2:
        df = pd.DataFrame([{"Scan": core.format_date(h["when"]), "When": str(h["when"]), "SoLV %": h["solv"],
                            "ATRP": h["atrp"], "ARP": h["arp"], "Found": f"{h['found']} of {h['measured']}"}
                           for h in hist])
        solv = alt.Chart(df).mark_line(point=True, color=ui.ACCENT).encode(
            x=alt.X("When:T", title=None), y=alt.Y("SoLV %:Q", scale=alt.Scale(domain=[0, 100])))
        atrp = alt.Chart(df).mark_line(point=True, color=ui.CHART[1]).encode(
            x=alt.X("When:T", title=None), y=alt.Y("ATRP:Q", scale=alt.Scale(reverse=True, domain=[1, lg.NOT_FOUND])))
        doc.heading("History")
        doc.row([doc.chart_html(solv.properties(height=180), "Share of local voice", pr.HALF),
                 doc.chart_html(atrp.properties(height=180), "Average total rank (lower is better)", pr.HALF)])
        doc.table(df.drop(columns=["When"]), {"SoLV %": "pct", "ATRP": "dec", "ARP": "dec"}, more_note="scans")


def file_name(record):
    extra = record.get("extra") or {}
    return pr.file_name("local-grid", (extra.get("business") or {}).get("name"), record.get("created"))
