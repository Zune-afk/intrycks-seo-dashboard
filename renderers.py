"""Result views. Each page uses these, and so does the Saved reports library."""

import html

import altair as alt
import pandas as pd
import streamlit as st

import core
import keyword_engine as ke
import keyword_lists as kl
import ui

KD_DOMAIN = [b[2] for b in ui.KD_BANDS]
KD_RANGE = [b[3] for b in ui.KD_BANDS]
WHOLE_NUMBERS = alt.Axis(tickMinStep=1, format=",d")  # counts never show ticks like 0.5


INTENT_LETTERS = {"Informational": "I", "Navigational": "N", "Commercial": "C", "Transactional": "T"}


def _kd_style(value):
    label, _ = ui.kd_band(value)
    if not label:
        return ""
    return f"background-color: {ui.KD_TINT[label]}; color: #191B23; font-weight: 600"


def styled_keywords(export):
    """A keyword table as shown: intent as coloured letters, KD tinted by difficulty band."""
    view = export.copy()
    if "Intent" in view.columns:
        view["Intent"] = view["Intent"].apply(lambda xs: [INTENT_LETTERS.get(x, x[:1]) for x in (xs or [])])
    return view.style.map(_kd_style, subset=["KD"]) if "KD" in view.columns else view


def keyword_table(df, record, ctx, name, extra_columns=None, extra_config=None, height=None):
    """The standard keyword table: coloured intent chips, KD coloured by difficulty band, trend sparkline.
    Ticked rows can be checked in the SERP checker or added to a keyword list."""
    columns = ["Keyword", "Intent", "Volume", "Google volume", "KD", "CPC", "Competition", "Words", "YoY %", "Trend",
               "Top-page RDs", "SERP features"]
    if extra_columns:
        columns = columns[:2] + extra_columns + columns[2:]
    columns = [c for c in columns if c in df.columns]
    if "SERP features" in columns and not df.get("_serp_loaded", pd.Series([False])).any():
        columns.remove("SERP features")
    if "Google volume" in columns and df["Google volume"].isna().all():
        columns.remove("Google volume")  # only there when split volumes were loaded
    export = df[columns].reset_index(drop=True)
    key = f"{ctx}-{record['key']}-{core.slug(name)[:20]}"
    event = st.dataframe(styled_keywords(export), key=key, hide_index=True, column_config=keyword_config(extra_config),
                         width="stretch", height=height or "auto", on_select="rerun", selection_mode="multi-row")
    rows = event.selection.rows if event and event.selection else []
    keyword_actions(export.iloc[rows], record, key)
    return export


def keyword_config(extra_config=None):
    config = {
        "Keyword": st.column_config.TextColumn(width="large"),
        "Intent": st.column_config.MultiselectColumn(
            options=list(INTENT_LETTERS.values()), color=[ui.INTENT_COLORS[i] for i in INTENT_LETTERS], width="small",
            help="I informational, N navigational, C commercial, T transactional. Main intent first."),
        "Volume": st.column_config.NumberColumn(format="localized", help="Average monthly searches"),
        "Google volume": st.column_config.NumberColumn(
            format="localized", help="Google Ads' own figure, which gives every close variant of a keyword the whole "
                                     "group's searches"),
        "KD": st.column_config.NumberColumn("KD %", format="%d", width="small",
                                            help="Keyword difficulty, 0 to 100. Green very easy, yellow possible, red very hard."),
        "CPC": st.column_config.NumberColumn(format="$%.2f", width="small", help="Cost per click in Google Ads, USD"),
        "Competition": st.column_config.TextColumn("Comp.", width="small", help="Google Ads competition"),
        "Words": st.column_config.NumberColumn(format="%d", width="small"),
        "YoY %": st.column_config.NumberColumn(format="%+d%%", width="small",
                                               help="Search volume change compared with a year ago"),
        "Trend": st.column_config.LineChartColumn(width="small", help="Monthly searches over the last 12 months"),
        "Top-page RDs": st.column_config.NumberColumn(
            "Top RDs", format="localized", width="small",
            help="Average referring domains of the pages ranking now. Lower usually means easier to rank."),
        "SERP features": st.column_config.ListColumn(width="medium"),
    }
    if extra_config:
        config.update(extra_config)
    return config


# ---------------------------------------------------------------------------
# Ticked keywords: check one in the SERP checker, or add them to a keyword list
# ---------------------------------------------------------------------------

NEW_LIST = "Start a new list"


def record_market(record):
    """The country and language a report was run for, when it says."""
    extra = record.get("extra") or {}
    settings = extra.get("settings") or {}
    return settings.get("country") or extra.get("country"), settings.get("language") or extra.get("language")


def open_in_serp(keyword, country, language, highlight):
    """Get the SERP checker ready for a keyword, in the market its numbers came from. Nothing runs until Check."""
    st.session_state.serp_kw = keyword
    st.session_state.serp_city = ""
    if country in core.COUNTRIES:
        st.session_state.country = country
    if language in core.LANGUAGES:
        st.session_state.language = language
    if highlight:
        st.session_state.serp_hl = highlight
    st.session_state.pop("record_serp", None)
    st.session_state.pop("error_serp", None)
    st.session_state.goto_page = "views/serp.py"
    core.queue_toast(f'"{keyword}" is ready in the SERP checker. Press Check to see the results.', ":material/travel_explore:")


def add_to_list(rows, record, key):
    target = st.session_state.get(f"{key}-list")
    name = st.session_state.get(f"{key}-newname") if target == NEW_LIST else target
    country, language = record_market(record)
    try:
        added, updated = kl.add(name, rows, country, language, "Live" if record.get("mode") == "live" else "Sandbox",
                                record.get("label") or "")
    except ValueError as err:
        core.queue_toast(str(err), ":material/error:")
        return
    name = kl.clean_name(name)
    note = f"Added {added} to {name}" + (f", updated {updated} already there" if updated else "") + "."
    core.queue_toast(note, ":material/playlist_add_check:")
    st.session_state[f"{key}-list"] = name  # the list just used is picked next time
    st.session_state.pop(f"{key}-newname", None)
    st.session_state[f"{key}-pop"] = False


def keyword_actions(picked, record, key):
    """The bar under a keyword table for the ticked rows."""
    if picked.empty:
        st.caption("Tick keywords to check one in the SERP checker or add them to a keyword list.")
        return
    n = len(picked)
    country, language = record_market(record)
    extra = record.get("extra") or {}
    highlight = extra.get("client") or (extra.get("domain") if record.get("module") == "site_audit" else None)
    with st.container(horizontal=True, vertical_alignment="center", key=f"kwact-{key}"):
        st.markdown(f"**{n} selected**", width="content")
        if n == 1:
            keyword = picked.iloc[0]["Keyword"]
            st.button("Check in SERP checker", key=f"{key}-serp", icon=":material/travel_explore:",
                      on_click=open_in_serp, args=(keyword, country, language, highlight))
        with st.popover("Add to keyword list", icon=":material/playlist_add:", key=f"{key}-pop", on_change="rerun"):
            lists = kl.names()
            target = st.selectbox("Keyword list", [NEW_LIST] + lists, index=1 if lists else 0, key=f"{key}-list")
            if target == NEW_LIST:
                st.text_input("Name of the new list", key=f"{key}-newname", placeholder="Like: Client Dental, blog ideas")
            st.button(f"Add {n} keyword{'s' if n != 1 else ''}", key=f"{key}-add", type="primary",
                      icon=":material/playlist_add:", on_click=add_to_list,
                      args=(picked.to_dict("records"), record, key))


def difficulty_chart(df, key):
    bands = df["KD"].apply(lambda v: ui.kd_band(v)[0]).fillna("Unknown")
    counts = bands.value_counts().reindex(KD_DOMAIN, fill_value=0).reset_index()
    counts.columns = ["Difficulty", "Keywords"]
    chart = alt.Chart(counts).mark_bar(cornerRadiusEnd=3).encode(
        y=alt.Y("Difficulty:N", sort=KD_DOMAIN, title=None, axis=alt.Axis(labelOverlap=False, labelLimit=140)),
        x=alt.X("Keywords:Q", title="Keywords", axis=WHOLE_NUMBERS),
        color=alt.Color("Difficulty:N", scale=alt.Scale(domain=KD_DOMAIN, range=KD_RANGE), legend=None),
        tooltip=["Difficulty", "Keywords"],
    ).properties(title="How hard these keywords are", height=alt.Step(30))
    st.altair_chart(chart, width="stretch", key=key)


def intent_chart(df, key):
    intents = df["_intent"].fillna("unknown").str.title().value_counts().reset_index()
    intents.columns = ["Intent", "Keywords"]
    domain = ke.INTENTS + ["Unknown"]
    chart = alt.Chart(intents).mark_bar(cornerRadiusEnd=3).encode(
        y=alt.Y("Intent:N", sort=domain, title=None, axis=alt.Axis(labelOverlap=False, labelLimit=140)),
        x=alt.X("Keywords:Q", title="Keywords", axis=WHOLE_NUMBERS),
        color=alt.Color("Intent:N", scale=alt.Scale(domain=domain,
                                                    range=[ui.INTENT_COLORS[i] for i in ke.INTENTS] + ["#A7B1BF"]),
                        legend=None),
        tooltip=["Intent", "Keywords"],
    ).properties(title="Main search intent", height=alt.Step(30))
    st.altair_chart(chart, width="stretch", key=key)


# ---------------------------------------------------------------------------
# Keyword research
# ---------------------------------------------------------------------------

def seed_overview(seed_data, context=""):
    ui.seed_strip(ke.keyword_row(seed_data), context=context)


SPLIT_NOTE = ("Volume is split by keyword: Google Ads gives close variants (like painting interior and "
              "interior-painting) the whole group's searches, so DataForSEO shares each group out using browsing "
              "data, closer to how Semrush and Ahrefs count. Google volume is Google Ads' own grouped figure.")


def render_keywords(record, ctx, spec=None, how=None):
    result = core.first_result(record)
    extra = record.get("extra") or {}
    settings = extra.get("settings") or {}
    rows = [ke.keyword_row(i) for i in (result.get("items") or []) if i]

    if result.get("seed_keyword_data"):
        where = ", ".join(x for x in (settings.get("country"), settings.get("language")) if x)
        seed_overview(result["seed_keyword_data"], context=f"Database: {where}" if where else "")

    if not rows:
        ui.empty_state("No keywords matched",
                       "Loosen a filter, try a broader seed keyword, or switch to another report type.")
        return
    df_all = pd.DataFrame(rows).drop_duplicates(subset="Keyword").reset_index(drop=True)

    notes = []
    df = df_all
    if spec is not None:
        df, notes = ke.apply_spec(df_all, spec)

    groups = ke.keyword_groups(df_all, settings.get("seeds") or [])
    sort = settings.get("sort")

    results_card = ui.card(f"kwres-{ctx}")
    results_card.__enter__()
    picked = []
    if groups:
        with st.container(key=f"groups-{ctx}"):
            picked = st.pills("Keyword groups", list(groups), selection_mode="multi",
                              key=f"kwgroups-{ctx}-{record['key']}",
                              help="Words shared by several of the loaded keywords. Pick some to narrow the table.")
    if picked:
        df = df[df["Keyword"].fillna("").str.lower().str.contains(
            ke.words_pattern([groups[p] for p in picked]), regex=True)]
    if sort in ke.SORT_COLUMNS and not df.empty:
        col, ascending = ke.SORT_COLUMNS[sort]
        df = df.sort_values(col, ascending=ascending, na_position="last")

    with st.container():
        vols = pd.to_numeric(df["Volume"], errors="coerce")
        kd = pd.to_numeric(df["KD"], errors="coerce")
        avg_kd = None if kd.dropna().empty else kd.mean()
        line, dl = st.columns([5, 1.1], vertical_alignment="center")
        with line:
            avg_text = "n/a" if avg_kd is None else f"{avg_kd:.0f}"
            ui.statline([
                (f"{len(df):,}", f"of {len(df_all):,} shown"),
                (core.fmt_compact(vols.sum()), "total volume"),
                (avg_text, "avg KD" + (f" ({ui.kd_band(avg_kd)[0].lower()})" if avg_kd is not None else "")),
                (core.fmt_compact(result.get("total_count")), "in database"),
            ])
        if df_all["Google volume"].notna().any():
            st.caption(SPLIT_NOTE)
        for note in notes:
            st.caption(note)
        if df.empty:
            st.info("None of the loaded keywords pass the current filters. Loosen one, or search again "
                    "to pull matching keywords from DataForSEO's full database.", icon=":material/filter_alt_off:")
            results_card.__exit__(None, None, None)
            return
        view = keyword_table(df, record, ctx, record.get("label", "keywords"),
                             height=min(42 + 35 * len(df), 560))
        with dl:
            ui.download(view, record, ctx, record.get("label", "keywords"))
    results_card.__exit__(None, None, None)

    left, right = st.columns(2, gap="medium")
    with left, ui.card(f"kdchart-{ctx}"):
        difficulty_chart(df, key=f"{ctx}-{record['key']}-kdchart")
    with right, ui.card(f"intentchart-{ctx}"):
        intent_chart(df, key=f"{ctx}-{record['key']}-intentchart")


# ---------------------------------------------------------------------------
# SERP
# ---------------------------------------------------------------------------

def serp_card(item, highlight, position):
    url = item.get("url") or ""
    title = html.escape(item.get("title") or item.get("featured_title") or url or "(no title)")
    crumb = html.escape(item.get("breadcrumb") or item.get("domain") or "")
    if item.get("type") == "featured_snippet":
        crumb = '<span class="tag saved">Featured snippet</span> ' + crumb
    desc = html.escape(item.get("description") or "")
    rank = position or ""
    mine = " mine" if highlight and core.domain_matches(item.get("domain"), highlight) else ""
    if url.lower().startswith(("http:", "https:")):
        title_html = f'<a class="serp-title" href="{html.escape(url, quote=True)}" target="_blank" rel="noopener">{title}</a>'
    else:
        title_html = f'<span class="serp-title">{title}</span>'
    return (f'<div class="serp-result{mine}"><div class="serp-rank">{rank}</div><div>'
            f'<div class="serp-crumb">{crumb}</div>{title_html}<div class="serp-desc">{desc}</div></div></div>')


def render_serp(record, ctx, highlight=None, how=None):
    result = core.first_result(record)
    items = [i for i in (result.get("items") or []) if i]
    if not items:
        ui.empty_state("Google returned no results", "Try a broader keyword or a different location.")
        return
    if highlight is None:
        highlight = (record.get("extra") or {}).get("highlight", "")
    organic = [i for i in items if i.get("type") == "organic"]
    listings = core.web_listings(items)  # featured snippet and organic results, numbered as Google counts them
    snippet = any(i.get("type") == "featured_snippet" for _, i in listings)
    features = result.get("item_types") or sorted({i.get("type") for i in items if i.get("type")})

    with st.container(key=f"kpis-{ctx}"):
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Organic results checked", core.fmt_int(len(organic)))
        c2.metric("Google's result count", core.fmt_compact(result.get("se_results_count")))
        c3.metric("Search features", core.fmt_int(len([f for f in features if f != "organic"])))
        if highlight:
            mine = [(pos, i) for pos, i in listings if core.domain_matches(i.get("domain"), highlight)]
            c4.metric(f"Best spot for {core.clean_domain(highlight)}",
                      (f"#{mine[0][0]}" + (" (featured snippet)" if mine[0][1].get("type") == "featured_snippet" else ""))
                      if mine else "Not in results",
                      help="Counted as Google counts it: a featured snippet is position 1 and the results below it "
                           "move down one.")
        else:
            c4.metric("Your domain", "n/a", help="Add a domain under Highlight to see where it ranks")

    chips = "".join(f'<span class="tag saved">{html.escape(core.SERP_FEATURE_NAMES.get(f, f.replace("_", " ").capitalize()))}</span>'
                    for f in features if f != "organic")
    if chips:
        st.markdown(f'<div class="status-line"><span>On this results page:</span>{chips}</div>', unsafe_allow_html=True)

    left, right = st.columns([3, 2], gap="medium")
    with left, ui.card(f"serp-organic-{ctx}"):
        ui.card_title("Organic results", f"{len(organic)} results, as Google showed them"
                      + (". The featured snippet counts as position 1, as Google counts it." if snippet else ""))
        cards = "".join(serp_card(i, highlight, pos) for pos, i in listings)
        st.markdown(f'<div class="serp-list">{cards}</div>', unsafe_allow_html=True)
    with right:
        local = [i for i in items if i.get("type") == "local_pack"]
        if local:
            with ui.card(f"serp-local-{ctx}"):
                st.markdown("**Local pack**")
                st.dataframe(pd.DataFrame([{
                    "Business": i.get("title"),
                    "Rating": (i.get("rating") or {}).get("value"),
                    "Reviews": (i.get("rating") or {}).get("votes_count"),
                    "Website": i.get("domain"),
                } for i in local]), hide_index=True, width="stretch", key=f"{ctx}-{record['key']}-local")
        paa = [q for i in items if i.get("type") == "people_also_ask" for q in (i.get("items") or []) if q]
        if paa:
            with ui.card(f"serp-paa-{ctx}"):
                st.markdown("**People also ask**")
                st.markdown("\n".join(f"- {q.get('title')}" for q in paa if q.get("title")))
        related = [r for i in items if i.get("type") == "related_searches" for r in (i.get("items") or []) if r]
        if related:
            with ui.card(f"serp-related-{ctx}"):
                st.markdown("**Related searches**")
                st.markdown("\n".join(f"- {r}" for r in related))
        domains = pd.Series([i.get("domain") for _, i in listings if i.get("domain")]).value_counts().reset_index()
        if not domains.empty:
            domains.columns = ["Domain", "Results"]
            repeat = domains[domains["Results"] > 1]
            if not repeat.empty:
                with ui.card(f"serp-repeat-{ctx}"):
                    st.markdown("**Domains with more than one result**")
                    st.dataframe(repeat, hide_index=True, width="stretch", key=f"{ctx}-{record['key']}-repeat")

    table = pd.DataFrame([{
        "Position": pos, "Result": "Featured snippet" if i.get("type") == "featured_snippet" else "Organic",
        "Domain": i.get("domain"), "Title": i.get("title") or i.get("featured_title"),
        "URL": i.get("url"), "Description": i.get("description"),
    } for pos, i in listings])
    with ui.card(f"serp-table-{ctx}"), st.expander("Organic results as a table"):
        st.dataframe(table, hide_index=True, width="stretch", key=f"{ctx}-{record['key']}-serptable",
                     column_config={"URL": st.column_config.LinkColumn()})
        ui.download(table, record, ctx, record.get("label", "serp"))


# ---------------------------------------------------------------------------
# Competitors and gap
# ---------------------------------------------------------------------------

OLD_COPY = ("This copy was saved before competitors and gaps were limited to Google's organic results, so its numbers "
            "may also count Google Ads. Run it again for organic results only.")


def organic_only(record):
    """True when the request asked DataForSEO for organic results only, False for copies saved before that,
    None when the request isn't kept with the record (as in a site audit section)."""
    payload = record.get("payload") or []
    if not payload or not isinstance(payload[0], dict):
        return None
    return payload[0].get("item_types") == ["organic"]


def gap_rows(record):
    """(rows, ads): the gap keywords, and how many were left out because the competitor only had a Google ad for
    them. Requests ask for organic results only, so ads only turn up in copies saved before that."""
    rows, ads = [], 0
    for item in core.first_result(record).get("items") or []:
        if not item:
            continue
        theirs = item.get("first_domain_serp_element") or {}
        if theirs.get("type") not in (None, "organic"):
            ads += 1
            continue
        row = ke.keyword_row(item)
        row["Their position"] = theirs.get("rank_group")
        row["Their traffic"] = round(theirs.get("etv") or 0)
        row["Their URL"] = theirs.get("url")
        rows.append(row)
    return rows, ads


def competitor_frame(record):
    result = core.first_result(record)
    target = core.clean_domain(result.get("target") or (record.get("extra") or {}).get("target"))
    rows = []
    for item in result.get("items") or []:
        if not item or core.domain_matches(item.get("domain"), target):
            continue
        full = (item.get("full_domain_metrics") or {}).get("organic") or {}
        avg = item.get("avg_position")
        rows.append({
            "Competitor": item.get("domain"),
            "Shared keywords": item.get("intersections") or 0,
            "Avg position on shared": round(avg, 1) if isinstance(avg, (int, float)) else None,
            "Their keywords": full.get("count"),
            "Their est. traffic": round(full.get("etv") or 0),
        })
    return pd.DataFrame(rows)


def render_competitors(record, ctx, how=None, selectable=False):
    df = competitor_frame(record)
    if df.empty:
        ui.empty_state("No competitors found", "The domain may be too new or too small for this market. "
                                                "Try another country, or check the spelling.")
        return None
    top = int(df["Shared keywords"].max() or 1)
    config = {
        "Competitor": st.column_config.TextColumn(width="medium"),
        "Shared keywords": st.column_config.ProgressColumn(
            min_value=0, max_value=top, format="%d", help="Keywords both domains rank for in Google's organic results"),
        "Avg position on shared": st.column_config.NumberColumn(format="%.1f"),
        "Their keywords": st.column_config.NumberColumn(format="localized"),
        "Their est. traffic": st.column_config.NumberColumn(format="localized", help="Estimated monthly organic visits"),
    }
    if organic_only(record) is False:
        st.caption(OLD_COPY)
    event = st.dataframe(df, hide_index=True, width="stretch", column_config=config,
                         key=f"{ctx}-{record['key']}-comp",
                         on_select="rerun" if selectable else "ignore",
                         selection_mode="single-row")
    ui.download(df, record, ctx, record.get("label", "competitors"))
    if selectable and event and event.selection and event.selection.rows:
        return df.iloc[event.selection.rows[0]]["Competitor"]
    return None


def render_gap(record, ctx, how=None):
    result = core.first_result(record)
    extra = record.get("extra") or {}
    rows, ads = gap_rows(record)
    competitor = extra.get("competitor", "the competitor")
    if organic_only(record) is False:
        st.caption(OLD_COPY)
    if ads:
        st.caption(f"Left out: {ads} keyword{'s' if ads != 1 else ''} where {competitor} only had a Google ad.")
    if not rows:
        ui.empty_state("No gap keywords", "This competitor doesn't rank for anything the client is missing in this market.")
        return
    df = pd.DataFrame(rows)
    st.caption(f"Keywords {competitor} ranks for in Google's organic results and "
               f"{extra.get('client', 'your client')} doesn't. {core.fmt_int(result.get('total_count'))} in total.")
    view = keyword_table(df, record, ctx, record.get("label", "gap"),
                         extra_columns=["Their position", "Their traffic", "Their URL"],
                         extra_config={
                             "Their position": st.column_config.NumberColumn("Their pos.", format="%d", width="small",
                                                                             help="The competitor's Google position"),
                             "Their traffic": st.column_config.NumberColumn("Their visits", format="localized", width="small",
                                                                            help="Monthly visits this keyword sends the competitor"),
                             "Their URL": st.column_config.LinkColumn("Their page", width="medium"),
                         })
    ui.download(view, record, ctx, record.get("label", "keyword-gap"))


# ---------------------------------------------------------------------------
# Domain overview
# ---------------------------------------------------------------------------

def render_overview(record, ctx, how=None, show_kpis=True):
    result = core.first_result(record)
    items = [i for i in (result.get("items") or []) if i]
    organic = ((items[0].get("metrics") or {}).get("organic") or {}) if items else {}
    if not organic:
        ui.empty_state("No ranking data for this domain",
                       "Check the spelling, or try another country in the market picker.")
        return
    top3 = (organic.get("pos_1") or 0) + (organic.get("pos_2_3") or 0)
    top10 = top3 + (organic.get("pos_4_10") or 0)
    if show_kpis:
        with st.container(key=f"kpis-{ctx}"):
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Est. monthly organic traffic", core.fmt_compact(organic.get("etv")))
            c2.metric("Ranking keywords", core.fmt_int(organic.get("count")),
                      help=f"{core.fmt_int(top3)} in the top 3 and {core.fmt_int(top10)} in the top 10")
            c3.metric("Keywords in top 10", core.fmt_int(top10), help=f"{core.fmt_int(top3)} of them in the top 3")
            c4.metric("Traffic value per month", core.fmt_money(organic.get("estimated_paid_traffic_cost")),
                      help="What this organic traffic would cost as Google Ads clicks")
    with st.container(horizontal=True, key=f"movement-{ctx}", vertical_alignment="center"):
        st.badge(f"{core.fmt_int(organic.get('is_new'))} new", color="blue", icon=":material/fiber_new:")
        st.badge(f"{core.fmt_int(organic.get('is_up'))} up", color="green", icon=":material/arrow_upward:")
        st.badge(f"{core.fmt_int(organic.get('is_down'))} down", color="orange", icon=":material/arrow_downward:")
        st.badge(f"{core.fmt_int(organic.get('is_lost'))} lost", color="red", icon=":material/remove:")
        st.caption("Keyword movement since DataForSEO's last update")
    position_chart(organic, f"{ctx}-{record['key']}-dist")


def position_chart(organic, key):
    dist = pd.DataFrame([{"Position": label, "Keywords": organic.get(field) or 0}
                         for label, field in core.POSITION_BUCKETS])
    dist["Zone"] = ["Top 3", "Top 3", "Page 1"] + ["Page 2 and beyond"] * 9
    st.markdown("**Where the domain's keywords rank**")
    chart = alt.Chart(dist).mark_bar(cornerRadiusEnd=3).encode(
        x=alt.X("Position:N", sort=None, title="Google position", axis=alt.Axis(labelAngle=0)),
        y=alt.Y("Keywords:Q", title="Keywords", axis=WHOLE_NUMBERS),
        color=alt.Color("Zone:N", scale=alt.Scale(domain=["Top 3", "Page 1", "Page 2 and beyond"],
                                                  range=["#008FF8", "#2BB3FF", "#C4C7CF"]),
                        legend=alt.Legend(orient="top-right", title=None, direction="horizontal")),
        tooltip=["Position", "Keywords"],
    ).properties(height=300)
    st.altair_chart(chart, width="stretch", key=key)


def render_ranked(record, ctx, how=None):
    result = core.first_result(record)
    rows = []
    for item in result.get("items") or []:
        if not item:
            continue
        row = ke.keyword_row({"keyword_data": item.get("keyword_data") or {}})
        serp = (item.get("ranked_serp_element") or {}).get("serp_item") or {}
        row["Position"] = serp.get("rank_group")
        row["Est. traffic"] = round(serp.get("etv") or 0)
        row["Ranking URL"] = serp.get("url")
        rows.append(row)
    if not rows:
        ui.empty_state("No ranking keywords", "DataForSEO has no ranking keywords for this domain in this market.")
        return
    df = pd.DataFrame(rows)
    view = keyword_table(df, record, ctx, record.get("label", "top-keywords"),
                         extra_columns=["Position", "Est. traffic", "Ranking URL"],
                         extra_config={
                             "Position": st.column_config.NumberColumn("Pos.", format="%d", width="small",
                                                                       help="Google position"),
                             "Est. traffic": st.column_config.NumberColumn("Visits", format="localized", width="small",
                                                                           help="Estimated monthly visits from this keyword"),
                             "Ranking URL": st.column_config.LinkColumn("Ranking page", width="medium"),
                         })
    ui.download(view, record, ctx, record.get("label", "top-keywords"))


def render_backlinks(record, ctx, how=None):
    result = core.first_result(record)
    if not result:
        ui.empty_state("No backlink data", "DataForSEO has no backlink data for this domain.")
        return
    with st.container(key=f"kpis-bl-{ctx}"):
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Domain rank", core.fmt_int(result.get("rank")),
                  help="DataForSEO's authority score on a 0 to 100 scale")
        c2.metric("Referring domains", core.fmt_int(result.get("referring_domains")),
                  help=f"{core.fmt_int(result.get('referring_main_domains'))} unique main domains")
        c3.metric("Backlinks", core.fmt_compact(result.get("backlinks")),
                  help=f"{core.fmt_int(result.get('broken_backlinks'))} of them broken")
        c4.metric("Spam score", core.fmt_int(result.get("backlinks_spam_score")),
                  help="0 to 100. Higher means more spammy links")


RENDERERS = {
    "keywords": ("Keyword research", render_keywords),
    "serp": ("SERP check", render_serp),
    "competitors": ("Competitors", render_competitors),
    "gap": ("Keyword gap", render_gap),
    "overview": ("Domain overview", render_overview),
    "ranked": ("Top ranking keywords", render_ranked),
    "backlinks": ("Backlink summary", render_backlinks),
}
