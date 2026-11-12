"""PDF report of a Rank tracker project: the latest check's numbers and what moved, then every tab of the screen one
after another (Keywords, History, Movers, Competing domains), built from the same data as rank_report.py. The
client's PDF (pdf_client.py) reuses these sections."""

import altair as alt
import pandas as pd

import clients as cl
import core
import pdf_report as pr
import rank_tracker as rt
import renderers
import ui

CHANGE_COLORS = {"Up": ui.GOOD, "New": ui.GOOD, "Down": ui.BAD, "Lost": ui.BAD}
MOVE_PILLS = [("Up", "up", ui.GOOD, ui.GOOD_SOFT), ("Down", "down", ui.BAD, ui.BAD_SOFT),
              ("New", "new", ui.ACCENT_HOVER, ui.ACCENT_SOFT), ("Lost", "lost", ui.WARN, ui.WARN_SOFT)]


def finished(checks):
    return [c for c in checks if c.get("status") == "finished"]


def check_day(check):
    """The day of a check, like 27 Oct 2026."""
    when = cl.check_date(check)
    return when.strftime("%d %b %Y").lstrip("0") if when else ""


def day_x(days, field="Checked"):
    """Days along the bottom: a tick at each point when there are a few, otherwise evenly spaced. Also used by the
    client report's trend charts."""
    days = sorted({pd.Timestamp(d) for d in days})
    if len(days) <= 8:
        axis = alt.Axis(format="%d %b", values=[d.isoformat() for d in days], labelOverlap=True)
    else:
        axis = alt.Axis(format="%d %b", tickCount=6, labelOverlap=True)
    return alt.X(f"{field}:T", title=None, axis=axis, scale=alt.Scale(padding=16))


def where_of(settings):
    return (settings.get("location") or {}).get("name") or settings.get("country")


def change_text(row, depth):
    if row["Status"] in ("Up", "Down"):
        return f"{row['Status']} {abs(row['Change'])}"
    if not row["Status"] and row.get("Position") is None:
        return f"Not in top {depth}"
    return row["Status"]


def change_html(text):
    first = text.split()[0] if text else ""
    color = CHANGE_COLORS.get(first)
    return f'<span style="color:{color};font-weight:600">{pr.esc(text)}</span>' if color else pr.esc(text)


def whole(value):
    return "" if value is None else str(int(value))


def build(project, checks):
    done = finished(checks)
    latest = done[-1] if done else None
    settings = (latest["extra"]["settings"] if latest else project) or {}
    domain = project.get("domain") or (latest or {}).get("extra", {}).get("domain") or ""
    where = where_of(settings)
    sub = ", ".join(str(x) for x in (f"Google, {where}" if where else None, settings.get("device"),
                                     f"top {settings.get('depth')}" if settings.get("depth") else None) if x)
    doc = pr.Report("Rank tracking", domain, prepared_for=pr.client_name(domain), subtitle=sub or None,
                    data_date=(latest or {}).get("finished") or (latest or {}).get("created"),
                    intro="Where the site ranks in Google for its tracked keywords, check after check, and what moved "
                          "since the check before.")
    if not done:
        doc.note("There's no finished rank check yet.")
        return doc
    body(doc, project, checks)
    return doc


def body(doc, project, checks, title="Rankings"):
    """The rank tracking sections: the latest numbers, then Keywords, History, Movers and Competing domains."""
    done = finished(checks)
    latest = done[-1]
    previous = done[-2] if len(done) > 1 else None
    depth = int(latest["extra"]["settings"]["depth"])
    rows = rt.keyword_rows(project, checks)
    now = rt.check_summary(latest)
    common = rt.common_keywords(latest, previous) if previous else []
    now_same, before = (rt.check_summary(latest, common), rt.check_summary(previous, common)) if previous else (None, None)

    def delta(field, average=False):
        if not before or now_same[field] is None or before[field] is None:
            return None, None
        diff = now_same[field] - before[field]
        if average:
            diff = round(diff, 1)
            text = "no change" if not diff else f"{diff:+.1f}"
            tone = None if not diff else ("bad" if diff > 0 else "good")   # lower is better
        else:
            text = "no change" if not diff else f"{diff:+d}"
            tone = None if not diff else ("good" if diff > 0 else "bad")
        return f"{text} since {check_day(previous)}", tone

    sub = f"The latest check, on {check_day(latest)}" + (f", compared with the check on {check_day(previous)}"
                                                          if previous else "")
    doc.section(title, sub)
    avg_delta, avg_tone = delta("average", average=True)
    tiles = [("Average position", "n/a" if now["average"] is None else f"{now['average']:.1f}",
              avg_delta or f"not found counts as {depth + 1}", avg_tone)]
    for field, label in (("top3", "In the top 3"), ("top10", "In the top 10"), ("found", f"In the top {depth}")):
        text, tone = delta(field)
        tiles.append((label, f"{now[field]} of {now['checked']}", text, tone))
    doc.tiles(tiles)
    notes = [f"Average position covers all {now['checked']} keywords checked, and lower is better. A keyword not in "
             f"the top {depth} counts as {depth + 1}, so dropping out makes it worse, never better."]
    if now["average_found"] is not None:
        notes.append(f"Where the site shows up, it averages {now['average_found']:.1f}.")
    if previous and len(common) != now["checked"]:
        notes.append(f"The changes compare the {len(common)} keywords both checks looked up.")
    doc.note(" ".join(notes))
    if previous:
        moved = rt.movement_counts(rows)
        doc.add('<div class="status-line" style="margin:10px 0 0 0">'
                + "".join(pr.pill(f"{moved[key]} {word}", color, tint) for key, word, color, tint in MOVE_PILLS)
                + f"<span>since the check on {pr.esc(check_day(previous))}</span></div>")
    keywords_part(doc, rows, depth, latest)
    history_part(doc, done, latest)
    if previous:
        movers_part(doc, rows, depth)
    competitors_part(doc, latest)


def group_tiles(doc, latest):
    """How many keywords sit in each position group in the latest check."""
    depth = int(latest["extra"]["settings"]["depth"])
    found = [cl.bucket_of(rt.position(latest, kw)) for kw in latest["extra"]["keywords"] if rt.checked_ok(latest, kw)]
    tiles = [(f"Position {label}", core.fmt_int(found.count(label)), "keywords", None) for label, _, hi in cl.BUCKETS
             if hi is not None or depth > 20 or found.count(label)]  # nothing past 20 when only the top 20 is checked
    tiles.append((f"Not in the top {depth}", core.fmt_int(found.count(None)), "keywords", None))
    doc.tiles(tiles)


def keywords_part(doc, rows, depth, latest):
    doc.section(f"Keywords ({len(rows)})", "Where the site ranks for each keyword in the latest check")
    group_tiles(doc, latest)
    trend = []
    for r in rows:
        values = r.get("Trend") or []
        trend.append(ui.sparkline(values, width=56, height=18, label="Position over the checks", fill=False)
                     if len(values) > 1 else "")
    df = pd.DataFrame({
        "Keyword": [r["Keyword"] for r in rows],
        "Pos.": [whole(r.get("Position")) for r in rows],
        "Change": [change_html(change_text(r, depth)) for r in rows],
        "Best": [whole(r.get("Best")) for r in rows],
        "Trend": trend,
        "Ranking page": [r.get("URL") or "" for r in rows],
        "Snippet": [r.get("Snippet") or "" for r in rows],
        "Map pack": [r.get("Local pack") or "" for r in rows],
        "On the results page": [", ".join(r.get("Features") or []) for r in rows]})
    if not any(trend):
        df = df.drop(columns=["Trend"])
    doc.table(df, {"Change": "html", "Trend": "html", "Ranking page": "url"},
              widths={"Keyword": "17%", "Pos.": "5%", "Change": "12%", "Best": "5%", "Trend": "9%",
                      "Ranking page": "26%", "Snippet": "7%", "Map pack": "7%"}, more_note="keywords")
    doc.note(f"Positions are counted as Google counts them: a featured snippet is position 1 and the results below it "
             f"move down one. An empty position: not in the top {depth} results. Best: the best position in any check. "
             "Trend: the position over the checks, up is better. Snippet: the site holds the featured snippet. Map "
             "pack: the site also shows in the map pack.")
    errors = [r for r in rows if r.get("Error")]
    if errors:
        doc.note(f"{len(errors)} keyword{'s' if len(errors) != 1 else ''} couldn't be checked: "
                 + "; ".join(f"{r['Keyword']} ({r['Error']})" for r in errors[:3]))


def history_frame(done):
    return pd.DataFrame([{"Checked": pd.to_datetime(c.get("finished") or c.get("created")),
                          "Date": core.format_date(c.get("finished") or c.get("created")), **rt.check_summary(c)}
                         for c in done])


BUCKET_CHECKS = 30  # checks drawn in the position group chart; a daily check would crowd it


def buckets_chart(checks):
    """How many tracked keywords sat in each position group, check by check (as on the client's Trends tab)."""
    import clients_report  # here, not at the top: it imports the screens
    rows = []
    for c in finished(checks)[-BUCKET_CHECKS:]:
        day = cl.check_date(c)
        for kw in c["extra"]["keywords"]:
            label = cl.bucket_of(rt.position(c, kw)) if kw in (c.get("results") or {}) else None
            rows.append({"Date": day.isoformat() if day else None, "Group": label or "Not ranking"})
    dates = sorted({r["Date"] for r in rows if r["Date"]})
    if len(dates) < 2:
        return None
    df = pd.DataFrame(rows).groupby(["Date", "Group"]).size().reset_index(name="Keywords")
    df["Day"] = [pd.Timestamp(d).strftime("%d %b") for d in df["Date"]]
    order = [b[0] for b in cl.BUCKETS] + ["Not ranking"]
    df["Order"] = df["Group"].map({g: n for n, g in enumerate(order)})
    return alt.Chart(df).mark_bar(size=max(4, min(22, int(400 / len(dates)))), stroke=ui.WHITE, strokeWidth=2,
                                  cornerRadius=3).encode(
        x=alt.X("Day:O", title=None, sort=[pd.Timestamp(d).strftime("%d %b") for d in dates],
                axis=alt.Axis(labelAngle=0, labelOverlap=True)),
        y=alt.Y("Keywords:Q", title="Keywords", axis=alt.Axis(tickMinStep=1, format=",d")),
        color=alt.Color("Group:N", scale=alt.Scale(domain=order, range=clients_report.BUCKET_COLORS),
                        legend=alt.Legend(orient="top", title=None)),
        order=alt.Order("Order:Q")).properties(height=200)


def history_part(doc, done, latest):
    depth = int(latest["extra"]["settings"]["depth"])
    hist = history_frame(done)
    doc.section(f"History ({len(done)})", "Every check of these keywords, newest first")
    if len(hist) >= 2:
        if hist["checked"].nunique() > 1:
            doc.note("Keywords were added or removed between checks, so where the number of keywords changes, the "
                     "averages cover different keywords.")
        x = day_x(hist["Checked"])
        avg = alt.Chart(hist.dropna(subset=["average"])).mark_line(point=True, color=ui.ACCENT).encode(
            x=x, y=alt.Y("average:Q", title="Average position",
                                                      scale=alt.Scale(reverse=True, zero=False)))
        long = hist.melt(id_vars=["Checked", "Date"], value_vars=["top3", "top10"], var_name="Group",
                         value_name="Keywords")
        long["Group"] = long["Group"].map({"top3": "Top 3", "top10": "Top 10"})
        tops = alt.Chart(long).mark_line(point=True).encode(
            x=x, y=alt.Y("Keywords:Q", axis=renderers.WHOLE_NUMBERS),
            color=alt.Color("Group:N", scale=alt.Scale(domain=["Top 3", "Top 10"], range=ui.CHART[:2]),
                            legend=alt.Legend(orient="top", title=None)))
        doc.row([doc.chart_html(avg.properties(height=190),
                                f"Average position (lower is better; not found counts as {depth + 1})", pr.HALF),
                 doc.chart_html(tops.properties(height=190), "Keywords in the top 3 and top 10", pr.HALF)])
        groups = buckets_chart(done)
        if groups is not None:
            doc.chart(groups, "Tracked keywords by position group")
            if len(done) > BUCKET_CHECKS:
                doc.note(f"The last {BUCKET_CHECKS} checks are shown.")
    else:
        doc.note("The trend appears from the second check on.")
    table = hist.drop(columns=["Checked"]).rename(columns={"checked": "Keywords", "found": "Found", "top3": "Top 3",
                                                           "top10": "Top 10", "average": "Average position",
                                                           "average_found": "Average where found"})
    doc.table(table.iloc[::-1], {"Keywords": "int", "Found": "int", "Top 3": "int", "Top 10": "int",
                                 "Average position": "dec", "Average where found": "dec"}, more_note="checks")
    doc.note(f"Average position: every keyword checked, not found counts as {depth + 1}. Average where found: only "
             "the keywords where the site shows up.")


def movers_part(doc, rows, depth):
    doc.section("Movers", "The biggest gains and drops since the check before")
    up = sorted([r for r in rows if r["Status"] == "Up"], key=lambda r: -r["Change"])
    down = sorted([r for r in rows if r["Status"] == "Down"], key=lambda r: r["Change"])
    left = '<p class="r-chart-title">Biggest gains</p>' + (
        pr.table_html(pd.DataFrame([{"Keyword": r["Keyword"], "Now": r["Position"], "Places up": r["Change"]}
                                    for r in up]), {"Now": "int", "Places up": "int"}, more_note="keywords")
        if up else '<p class="r-note">No keyword moved up.</p>')
    new = [r["Keyword"] for r in rows if r["Status"] == "New"]
    if new:
        left += f'<p class="r-text"><b>New in the top {depth}:</b> {pr.esc(", ".join(new))}</p>'
    right = '<p class="r-chart-title">Biggest drops</p>' + (
        pr.table_html(pd.DataFrame([{"Keyword": r["Keyword"], "Now": r["Position"], "Places down": -r["Change"]}
                                    for r in down]), {"Now": "int", "Places down": "int"}, more_note="keywords")
        if down else '<p class="r-note">No keyword moved down.</p>')
    lost = [r["Keyword"] for r in rows if r["Status"] == "Lost"]
    if lost:
        right += f'<p class="r-text"><b>Dropped out of the top {depth}:</b> {pr.esc(", ".join(lost))}</p>'
    doc.row([left, right])


def count_bar(count, most):
    share = 0 if not most else max(0.0, min(1.0, count / most))
    return (f'<span class="r-bar"><span><i style="width:{share * 60:.1f}px"></i></span>'
            f"{core.fmt_int(count)}</span>")


def competitors_part(doc, latest):
    doc.section("Competing domains", "The domains that show up most in the top 10 for these keywords, in the latest "
                                     "check")
    rows = rt.competitors(latest, latest["extra"]["domain"])
    if not rows:
        doc.note("No other domains in the top 10 for these keywords.")
        return
    most = len(latest["extra"]["keywords"])
    df = pd.DataFrame(rows)
    df["Keywords in top 10"] = df["Keywords in top 10"].apply(lambda n: count_bar(n, most))
    doc.table(df, {"Keywords in top 10": "html", "Average position": "dec", "Best position": "int"},
              widths={"Domain": "40%"}, more_note="domains")


def file_name(project, checks=()):
    done = finished(checks)
    when = (done[-1].get("finished") or done[-1].get("created")) if done else None
    return pr.file_name("rank-tracking", project.get("domain"), when)
