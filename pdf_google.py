"""The client PDF's Search Console and Analytics (GA4) sections, from the numbers kept for the client (nothing is
fetched). Built from the same sums as the client's Search Console and Analytics tabs (google_report.py)."""

import altair as alt
import pandas as pd

import core
import ga4
import google_data as gd
import gsc
import pdf_rank
import pdf_report as pr
import ui

TOP_QUERIES = 15
TOP_PAGES = 10


def tone(change, invert=False):
    if not change:
        return None
    return ("good" if change < 0 else "bad") if invert else ("good" if change > 0 else "bad")


def change_sub(now, before, kind="int"):
    import google_report as gr  # here: it imports the screens
    text = gr.change_text(now, before, kind)
    return (f"{text} on the period before" if text else "No change on the period before"), \
        tone(None if now is None or before is None else now - before, invert=(kind == "position"))


def day_chart(df, field):
    base = alt.Chart(df).encode(x=pdf_rank.day_x(df["Date"], "Date"),
                                y=alt.Y(f"{field}:Q", title=None, axis=alt.Axis(
                                    labelExpr="datum.value == 0 ? '0' : format(datum.value, '~s')")))
    return (base.mark_area(color=ui.area_fill()) + base.mark_line(color=ui.ACCENT, strokeWidth=2)).properties(height=150)


def percent(value):
    return core.NA if value is None else f"{value * 100:.1f}%"


def search_console(doc, client, days):
    conn = gd.connection(client).get("gsc")
    kept = gd.load(client["id"]).get("gsc") or {}
    daily = kept.get("daily") or {}
    end = gsc.period_end(daily, kept.get("incomplete"))
    if not conn or not end:
        return
    import google_report as gr
    both = gsc.compare(daily, end, days)
    (start, stop), (pstart, pstop) = both["dates"]
    now, before = both["current"], both["previous"]
    doc.section("Google Search Console", f"Google web search, {gr.span_text(start, stop)} compared with "
                                         f"{gr.span_text(pstart, pstop)}")
    items = []
    for label, value, field, kind in [("Clicks", core.fmt_int(now["clicks"]), "clicks", "int"),
                                      ("Impressions", core.fmt_int(now["impressions"]), "impressions", "int"),
                                      ("CTR", percent(now["ctr"]), "ctr", "rate"),
                                      ("Average position", gr.position_text(now["position"]), "position", "position")]:
        sub, t = change_sub(now[field], before[field], kind)
        items.append((label, value, sub, t))
    doc.tiles(items)
    df = pd.DataFrame([{"Date": pd.Timestamp(k), "Clicks": v[0], "Impressions": v[1]}
                       for k, v in daily.items() if str(start) <= k <= str(stop)])
    if len(df) > 1:
        doc.row([doc.chart_html(day_chart(df, "Clicks"), "Clicks by day", pr.HALF),
                 doc.chart_html(day_chart(df, "Impressions"), "Impressions by day", pr.HALF)])
    table = (kept.get("tables") or {}).get(str(days))
    if not table:
        return
    rows = gsc.rows_table(table["queries"], table["queries_before"])
    if rows:
        doc.heading("Top queries")
        doc.table(pd.DataFrame([{"Query": r["Query"], "Clicks": r["Clicks"], "Change": r["Clicks change"],
                                 "Impressions": r["Impressions"], "CTR": percent(r["CTR"]),
                                 "Position": r["Position"]} for r in rows]),
                  {"Clicks": "int", "Change": "int", "Impressions": "int", "Position": "dec"},
                  max_rows=TOP_QUERIES, more_note="queries", widths={"Query": "40%"})
        clicks, _ = gsc.listed(table["queries"])
        hidden = max(now["clicks"] - clicks, 0)
        doc.note(f"Google lists searches made by enough people: {percent(gsc.ctr(hidden, now['clicks']))} of the "
                 "clicks came from searches it doesn't list.")
    pages = gsc.rows_table(table["pages"], table["pages_before"], name="Page")
    if pages:
        doc.heading("Top pages")
        doc.table(pd.DataFrame([{"Page": r["Page"], "Clicks": r["Clicks"], "Change": r["Clicks change"],
                                 "Impressions": r["Impressions"], "Position": r["Position"]} for r in pages]),
                  {"Page": "url", "Clicks": "int", "Change": "int", "Impressions": "int", "Position": "dec"},
                  max_rows=TOP_PAGES, more_note="pages", widths={"Page": "50%"})
    near = gsc.striking(table["queries"])
    if near:
        lo, hi = gsc.STRIKING
        doc.heading("Close to page one")
        doc.table(pd.DataFrame([{"Query": r[0], "Position": r[3], "Impressions": r[2], "Clicks": r[1]}
                                for r in near]),
                  {"Position": "dec", "Impressions": "int", "Clicks": "int"}, max_rows=TOP_PAGES,
                  more_note="queries", widths={"Query": "50%"})
        doc.note(f"Queries at positions {lo} to {hi} with at least {gsc.STRIKING_IMPRESSIONS} impressions, the most "
                 "impressions first.")


def analytics(doc, client, days):
    conn = gd.connection(client).get("ga4")
    kept = gd.load(client["id"]).get("ga4") or {}
    table = (kept.get("tables") or {}).get(str(days))
    spans = ga4.daily_periods(kept.get("daily"), days)
    if not conn or not table or not spans:
        return
    import google_report as gr
    (start, stop), (pstart, pstop) = spans
    doc.section("Organic traffic (Google Analytics)",
                f"Organic search visits (Google, Bing and other search engines), {gr.span_text(start, stop)} "
                f"compared with {gr.span_text(pstart, pstop)}")
    h = ga4.headline(table)
    now, before = h["current"], h["previous"]
    items = []
    fields = [("Organic sessions", core.fmt_int(now["sessions"]), "sessions", "int"),
              ("Organic users", core.fmt_int(now["users"]), "users", "int"),
              ("Engagement rate", percent(now["engagement"]), "engagement", "rate"),
              ("Key events", core.fmt_int(now["key_events"]), "key_events", "int")]
    if now["revenue"] or before["revenue"]:
        fields.append(("Revenue", gr.money_text(now["revenue"], kept.get("currency")), "revenue", "money"))
    for label, value, field, kind in fields:
        sub, t = change_sub(now[field], before[field], kind)
        items.append((label, value, sub, t))
    doc.tiles(items)
    df = pd.DataFrame([{"Date": pd.Timestamp(k), "Sessions": v["o"][0]}
                       for k, v in kept["daily"].items() if str(start) <= k <= str(stop)])
    if len(df) > 1:
        doc.chart(day_chart(df, "Sessions"), "Organic sessions by day")
    doc.note(f"Organic search brought {percent(now['share'])} of all the site's sessions in the period.")
    rows = [r for r in ga4.page_rows(table) if (r["Landing page"] or "").startswith("/")]
    if rows:
        doc.heading("Top organic landing pages")
        doc.table(pd.DataFrame([{"Landing page": r["Landing page"], "Sessions": r["Sessions"],
                                 "Change": r["Sessions change"], "Engagement rate": percent(r["Engagement rate"]),
                                 "Key events": r["Key events"]} for r in rows]),
                  {"Sessions": "int", "Change": "int", "Key events": "int"}, max_rows=TOP_QUERIES,
                  more_note="landing pages", widths={"Landing page": "46%"})
    doc.note("Key events are the actions the site counts as results in Google Analytics, like a form sent or a "
             "call. They count from the day each was set up.")
