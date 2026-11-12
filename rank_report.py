"""Screens for rank tracking: a project's latest check, what moved, history and competing domains.
Used by the Rank tracker page and the Saved reports library."""

import altair as alt
import pandas as pd
import streamlit as st

import core
import rank_tracker as rt
import renderers
import ui

CHANGE_COLORS = {"Up": ui.GOOD, "New": ui.GOOD, "Down": ui.BAD, "Lost": ui.BAD}


def change_text(row, depth):
    if row["Status"] in ("Up", "Down"):
        return f"{row['Status']} {abs(row['Change'])}"
    if not row["Status"] and row.get("Position") is None:
        return f"Not in top {depth}"
    return row["Status"]


def render_report(project, checks, ctx):
    done = [c for c in checks if c.get("status") == "finished"]
    if not done:
        return
    latest = done[-1]
    previous = done[-2] if len(done) > 1 else None
    depth = int(latest["extra"]["settings"]["depth"])
    rows = rt.keyword_rows(project, checks)
    now = rt.check_summary(latest)
    # Changes compare the keywords both checks looked up, so adding or removing keywords isn't a gain or a loss
    common = rt.common_keywords(latest, previous) if previous else []
    now_same, before = (rt.check_summary(latest, common), rt.check_summary(previous, common)) if previous else (None, None)
    moved = rt.movement_counts(rows)
    import pdf_rank, pdf_report  # loaded only when a report is shown
    pdf_report.download_button(lambda: pdf_rank.build(project, checks), pdf_rank.file_name(project, checks),
                               key=f"pdf-{ctx}-{latest['key']}",
                               help_text="A client-ready PDF of these rankings: the latest numbers, every keyword, the "
                                         "history, movers and competing domains, in the Intrycks look. Costs aren't in "
                                         "it.")

    def delta(field, average=False):
        if not before or now_same[field] is None or before[field] is None:
            return None
        diff = now_same[field] - before[field]
        if average:
            diff = round(diff, 1)
            return "no change" if not diff else f"{diff:+.1f}"
        return "no change" if not diff else f"{diff:+d}"

    like_for_like = (f" The change compares the {len(common)} keywords both checks looked up."
                     if previous and len(common) != now["checked"] else "")
    where = "" if now["average_found"] is None else \
        f" Where the site shows up, it averages {now['average_found']:.1f}."
    with st.container(key=f"kpis-rank-{ctx}"):
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Average position", "n/a" if now["average"] is None else f"{now['average']:.1f}",
                  delta=delta("average", average=True), delta_color="inverse",
                  help=f"Across all {now['checked']} keywords checked, lower is better. A keyword not in the top "
                       f"{depth} counts as {depth + 1}, so dropping out makes it worse, never better.{where}"
                       + like_for_like)
        c2.metric("In the top 3", f"{now['top3']} of {now['checked']}", delta=delta("top3"),
                  help=like_for_like.strip() or None)
        c3.metric("In the top 10", f"{now['top10']} of {now['checked']}", delta=delta("top10"),
                  help=like_for_like.strip() or None)
        c4.metric(f"In the top {depth}", f"{now['found']} of {now['checked']}", delta=delta("found"),
                  help=f"Keywords where the site shows up anywhere in the first {depth} results." + like_for_like)
    if previous:
        with st.container(horizontal=True, key=f"moves-{ctx}", vertical_alignment="center"):
            st.badge(f"{moved['Up']} up", color="green", icon=":material/arrow_upward:")
            st.badge(f"{moved['Down']} down", color="red", icon=":material/arrow_downward:")
            st.badge(f"{moved['New']} new", color="blue", icon=":material/fiber_new:")
            st.badge(f"{moved['Lost']} lost", color="orange", icon=":material/remove:")
            st.caption(f"Since the check on {core.format_date(previous.get('finished') or previous.get('created'))}")

    tabs_card = ui.card(f"rank-tabs-{ctx}")
    tabs_card.__enter__()
    tabs = st.tabs([f"Keywords ({len(rows)})", f"History ({len(done)})", "Movers", "Competing domains"])
    with tabs[0]:
        keywords_tab(rows, depth, latest, ctx)
    with tabs[1]:
        history_tab(done, ctx)
    with tabs[2]:
        movers_tab(rows, depth, previous)
    with tabs[3]:
        competitors_tab(latest, project, ctx)
    tabs_card.__exit__(None, None, None)


def keywords_tab(rows, depth, latest, ctx):
    df = pd.DataFrame(rows)
    for col in ("Best", "URL", "Trend", "Snippet", "Local pack", "Features", "Error"):
        if col not in df.columns:
            df[col] = None
    df["Change"] = [change_text(r, depth) for r in rows]
    # Blank cells, not the word None, where a keyword doesn't rank
    for col in ("Position", "Best"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    for col in ("URL", "Snippet", "Local pack"):
        df[col] = df[col].fillna("")
    df["Features"] = df["Features"].apply(lambda v: v if isinstance(v, list) else [])
    view = df[["Keyword", "Position", "Change", "Best", "Trend", "URL", "Snippet", "Local pack", "Features"]]
    styled = view.style.map(lambda v: f"color: {CHANGE_COLORS[v.split()[0]]}; font-weight: 600"
                            if isinstance(v, str) and v and v.split()[0] in CHANGE_COLORS else "", subset=["Change"])
    st.dataframe(styled, hide_index=True, width="stretch", key=f"{ctx}-{latest['key']}-rankkw",
                 height=ui.table_height(len(view), 560),
                 column_config={
                     "Keyword": st.column_config.TextColumn(width="medium"),
                     "Position": st.column_config.NumberColumn(
                         "Pos.", format="%d", width="small",
                         help=f"Counted as Google counts it: a featured snippet is position 1 and the results below it "
                              f"move down one. Empty: not in the top {depth} results"),
                     "Change": st.column_config.TextColumn(width="small", help="Since the check before"),
                     "Best": st.column_config.NumberColumn(format="%d", width="small", help="Best position in any check"),
                     "Trend": st.column_config.LineChartColumn(width="small", y_min=0, y_max=depth,
                                                               help="Position over the checks. Up is better."),
                     "URL": st.column_config.LinkColumn("Ranking page", width="medium"),
                     "Snippet": st.column_config.TextColumn("Featured snippet", width="small",
                                                            help="The site holds the featured snippet, counted as position 1"),
                     "Local pack": st.column_config.TextColumn(width="small", help="The site also shows in the map pack"),
                     "Features": st.column_config.ListColumn("On the results page", width="medium"),
                 })
    errors = [r for r in rows if r.get("Error")]
    if errors:
        st.caption(f"{len(errors)} keyword{'s' if len(errors) != 1 else ''} couldn't be checked: "
                   + "; ".join(f"{r['Keyword']} ({r['Error']})" for r in errors[:3]))
    ui.download(view.drop(columns=["Trend"]), latest, f"{ctx}-rankkw", f"rankings-{latest['extra']['domain']}",
                label="Download positions")


def history_tab(done, ctx):
    hist = pd.DataFrame([{"Checked": pd.to_datetime(c.get("finished") or c.get("created")),
                          "Date": core.format_date(c.get("finished") or c.get("created")), **rt.check_summary(c),
                          "Cost": float(c.get("cost") or 0)} for c in done])
    hist = ui.without_costs(hist)
    depth = int(done[-1]["extra"]["settings"]["depth"])
    if len(hist) < 2:
        st.caption("The trend appears from the second check on. Run a check every week, and each one adds a point here.")
    else:
        if hist["checked"].nunique() > 1:
            st.caption("Keywords were added or removed between checks, so where the number of keywords changes, the "
                       "averages cover different keywords.")
        left, right = st.columns(2, gap="large")
        with left:
            ui.altair(alt.Chart(hist.dropna(subset=["average"])).mark_line(point=True, color=ui.ACCENT).encode(
                x=alt.X("Checked:T", title=None), y=alt.Y("average:Q", title="Average position",
                                                          scale=alt.Scale(reverse=True, zero=False)),
                tooltip=["Date", alt.Tooltip("average:Q", title="Average position", format=".1f")]).properties(
                title=f"Average position (lower is better; not found counts as {depth + 1})", height=220),
                f"{ctx}-rankavg")
        with right:
            long = hist.melt(id_vars=["Checked", "Date"], value_vars=["top3", "top10"], var_name="Group", value_name="Keywords")
            long["Group"] = long["Group"].map({"top3": "Top 3", "top10": "Top 10"})
            ui.altair(alt.Chart(long).mark_line(point=True).encode(
                x=alt.X("Checked:T", title=None), y=alt.Y("Keywords:Q", axis=renderers.WHOLE_NUMBERS),
                color=alt.Color("Group:N", scale=alt.Scale(domain=["Top 3", "Top 10"], range=ui.CHART[:2]),
                                legend=alt.Legend(orient="top", title=None)),
                tooltip=["Date", "Group", "Keywords"]).properties(title="Keywords in the top 3 and top 10", height=220),
                f"{ctx}-ranktops")
    table = hist.drop(columns=["Checked"]).rename(columns={"checked": "Keywords", "found": "Found", "top3": "Top 3",
                                                           "top10": "Top 10", "average": "Average position",
                                                           "average_found": "Average where found"})
    st.dataframe(table.iloc[::-1], hide_index=True, width="stretch", key=f"{ctx}-rankhist",
                 column_config={"Average position": st.column_config.NumberColumn(
                                    format="%.1f", help=f"Every keyword checked; not found counts as {depth + 1}"),
                                "Average where found": st.column_config.NumberColumn(
                                    format="%.1f", help="Only the keywords where the site shows up, as Ahrefs counts it"),
                                "Cost": st.column_config.NumberColumn(format="$%.4f")})


def movers_tab(rows, depth, previous):
    if not previous:
        st.caption("Movers appear once there are two checks to compare.")
        return
    up = sorted([r for r in rows if r["Status"] == "Up"], key=lambda r: -r["Change"])
    down = sorted([r for r in rows if r["Status"] == "Down"], key=lambda r: r["Change"])
    left, right = st.columns(2, gap="large")
    with left:
        st.markdown("**Biggest gains**")
        if up:
            st.dataframe(pd.DataFrame([{"Keyword": r["Keyword"], "Now": r["Position"], "Places up": r["Change"]} for r in up]),
                         hide_index=True, width="stretch")
        else:
            st.caption("No keyword moved up.")
        new = [r["Keyword"] for r in rows if r["Status"] == "New"]
        if new:
            st.markdown(f"**New in the top {depth}:** " + ", ".join(new))
    with right:
        st.markdown("**Biggest drops**")
        if down:
            st.dataframe(pd.DataFrame([{"Keyword": r["Keyword"], "Now": r["Position"], "Places down": -r["Change"]} for r in down]),
                         hide_index=True, width="stretch")
        else:
            st.caption("No keyword moved down.")
        lost = [r["Keyword"] for r in rows if r["Status"] == "Lost"]
        if lost:
            st.markdown(f"**Dropped out of the top {depth}:** " + ", ".join(lost))


def competitors_tab(latest, project, ctx):
    rows = rt.competitors(latest, latest["extra"]["domain"])
    if not rows:
        st.caption("No other domains in the top 10 for these keywords.")
        return
    st.caption("The domains that show up most in the top 10 for this project's keywords, in the latest check.")
    df = pd.DataFrame(rows)
    st.dataframe(df, hide_index=True, width="stretch", key=f"{ctx}-{latest['key']}-rankcomp",
                 column_config={"Keywords in top 10": st.column_config.ProgressColumn(
                     min_value=0, max_value=len(latest["extra"]["keywords"]), format="%d"),
                     "Average position": st.column_config.NumberColumn(format="%.1f")})
    ui.download(df, latest, f"{ctx}-rankcomp", f"competing-domains-{latest['extra']['domain']}",
                label="Download competing domains")


def render_check(record, ctx, how=None):
    """One saved check on its own, for the Saved reports library."""
    if record.get("status") != "finished":
        ui.empty_state("This check is still collecting results", "Open it from the Rank tracker page.", icon="trending_up")
        return
    project = {"id": record.get("project"), "name": record.get("label"), "domain": record["extra"]["domain"],
               "keywords": record["extra"]["keywords"]}
    render_report(project, [record], ctx)
