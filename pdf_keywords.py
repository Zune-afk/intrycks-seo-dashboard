"""PDF reports of the keyword views in renderers.py: Keyword research (the Keyword explorer), Keyword gap (the
Competitors page), and the older Domain overview, Top ranking keywords and Backlink summary reports in Saved reports.
build(record) picks the layout from the record's module; each shows what its screen shows, with the same rows."""

import html

import altair as alt
import pandas as pd

import core
import keyword_engine as ke
import pdf_report as pr
import renderers
import ui

KINDS = {"keywords": "Keyword research", "gap": "Keyword gap", "overview": "Domain overview",
         "ranked": "Top ranking keywords", "backlinks": "Backlink summary"}

CSS = f"""<style>
.pk-url {{font-size: 9px; color: {ui.MUTED}; overflow-wrap: anywhere; margin-top: 1px;}}
.pk-url a {{color: {ui.LINK};}}
.pk-kw {{color: {ui.INK}; font-weight: 500;}}
.pk-serp {{font-size: 9px; color: {ui.MUTED}; margin-top: 1px;}}
.pk-nw {{white-space: nowrap;}}
.r-table th {{white-space: nowrap;}}
.r-table td .r-pill {{margin: 0 1px 1px 0;}}
.seed {{break-inside: avoid; margin: 8px 0 4px 0;}}
.seed-stat {{padding: 6px 18px 14px 18px; min-width: 0;}}
</style>"""


# ---------------------------------------------------------------------------
# Shared pieces
# ---------------------------------------------------------------------------

def market(record):
    """(country, language) the report was run for: as saved with it, or worked out from the request."""
    country, language = renderers.record_market(record)
    task = (record.get("payload") or [{}])[0] or {}
    result = core.first_result(record)
    if not country:
        code = task.get("location_code") or result.get("location_code")
        country = next((name for name, c in core.COUNTRIES.items() if c["code"] == code), None)
    if not language:
        code = task.get("language_code") or result.get("language_code")
        language = next((name for name, c in core.LANGUAGES.items() if c == code), None)
    return country, language


def where_text(record):
    country, language = market(record)
    return ", ".join(x for x in ("Google", country, language) if x)


def target_of(record):
    result = core.first_result(record)
    task = (record.get("payload") or [{}])[0] or {}
    extra = record.get("extra") or {}
    return core.clean_domain(result.get("target") or task.get("target") or extra.get("domain")) or ""


def seed_html(row, context=""):
    """The seed keyword's strip, as ui.seed_strip draws it on screen."""
    yoy = row.get("YoY %")
    cpc = row.get("CPC")
    google = row.get("Google volume")
    stats = [
        ("Volume", f"<strong>{core.fmt_int(row.get('Volume'))}</strong>"
                   + (f"<small>Google Ads, grouped: {core.fmt_int(google)}</small>" if google is not None else "")),
        ("Keyword difficulty", f'<div class="row"><strong>{core.fmt_int(row.get("KD"))}</strong>'
                               f'{ui.kd_tag(row.get("KD"))}</div>'),
        ("CPC", f"<strong>{'n/a' if cpc is None else f'${cpc:,.2f}'}</strong>"),
        ("Intent", f'<div class="row">{ui.intent_chips(row.get("Intent") or [])}</div>'),
        ("Last 12 months", f'<div class="row">{ui.sparkline(row.get("Trend"), width=110)}'
                           f'<span>{"" if yoy is None else f"{yoy:+.0f}% YoY"}</span></div>'),
    ]
    body = "".join(f'<div class="seed-stat"><small>{label}</small>{value}</div>' for label, value in stats)
    ctx = f'<div class="seed-context">{html.escape(context)}</div>' if context else ""
    return (f'<div class="seed"><div class="seed-name">{html.escape(row.get("Keyword") or "")}'
            f'<span>seed keyword</span></div>{ctx}{body}</div>')


def link(url):
    url = str(url or "")
    if url.lower().startswith(("http:", "https:")):
        return f'<a href="{pr.esc(url)}">{pr.esc(url)}</a>'
    return pr.esc(url)


NA = pr.fmt_cell(None, "int")  # n/a, in the faint colour the engine uses


def number(value, fmt):
    """A number as text that doesn't wrap (CPC, change on last year), or n/a."""
    try:
        if value is None or pd.isna(value):
            return NA
        return f'<span class="pk-nw">{pr.esc(fmt.format(float(value)))}</span>'
    except (TypeError, ValueError):
        return NA


def money(value):
    return number(value, "${:,.2f}")


def change(value):
    return number(value, "{:+.0f}%")


def keyword_cell(row, url_column=None):
    """The keyword, with (for gap and ranking reports) its page and (when loaded) its SERP features under it, so
    the table fits the page's width."""
    out = f'<span class="pk-kw">{pr.esc(row["Keyword"])}</span>'
    if url_column and row.get(url_column):
        out += f'<div class="pk-url">{link(row[url_column])}</div>'
    if row.get("_serp_loaded") and row.get("SERP features"):
        out += f'<div class="pk-serp">SERP: {pr.esc(", ".join(row["SERP features"]))}</div>'
    return out


def keyword_frame(df, extra_columns=(), url_column=None, compact=False):
    """The screen's keyword table for paper: intent and KD as the screen's tinted labels, the trend as a small line,
    the page and SERP features under the keyword. extra_columns: (name on paper, column, kind). compact leaves out
    Words and Top RDs, to make room for the extra columns."""
    out = pd.DataFrame(index=df.index)
    out["Keyword"] = [keyword_cell(row, url_column) for _, row in df.iterrows()]
    out["Intent"] = df["Intent"].apply(pr.intent_pills)
    formats = {"Keyword": "html", "Intent": "html"}
    for name, column, kind in extra_columns:
        out[name] = df[column]
        formats[name] = kind
    out["Volume"] = df["Volume"]
    formats["Volume"] = "int"
    if "Google volume" in df.columns and df["Google volume"].notna().any():
        out["Google volume"] = df["Google volume"]
        formats["Google volume"] = "int"
    out["KD %"] = df["KD"].apply(pr.kd_pill)
    out["CPC"] = df["CPC"].apply(money)
    out["Comp."] = df["Competition"]
    if not compact:
        out["Words"] = df["Words"]
        formats["Words"] = "int"
    out["YoY %"] = df["YoY %"].apply(change)
    out["Trend"] = df["Trend"].apply(lambda t: ui.sparkline(t, width=54, height=16) or "")
    formats.update({"KD %": "html", "CPC": "html", "YoY %": "html", "Trend": "html"})
    if not compact and "Top-page RDs" in df.columns and df["Top-page RDs"].notna().any():
        out["Top RDs"] = df["Top-page RDs"]
        formats["Top RDs"] = "int"
    return out.reset_index(drop=True), formats


def keyword_table(doc, df, extra_columns=(), url_column=None):
    out, formats = keyword_frame(df, extra_columns, url_column, compact=bool(extra_columns))
    doc.table(out, formats, widths={"Keyword": "27%"}, more_note="keywords")


def difficulty_chart(df):
    bands = df["KD"].apply(lambda v: ui.kd_band(v)[0]).fillna("Unknown")
    counts = bands.value_counts().reindex(renderers.KD_DOMAIN, fill_value=0).reset_index()
    counts.columns = ["Difficulty", "Keywords"]
    return alt.Chart(counts).mark_bar(cornerRadiusEnd=4, size=16).encode(
        y=alt.Y("Difficulty:N", sort=renderers.KD_DOMAIN, title=None, axis=alt.Axis(labelOverlap=False, labelLimit=140)),
        x=alt.X("Keywords:Q", title="Keywords", axis=renderers.WHOLE_NUMBERS),
        color=alt.Color("Difficulty:N", scale=alt.Scale(domain=renderers.KD_DOMAIN, range=renderers.KD_RANGE),
                        legend=None),
    ).properties(height=alt.Step(26))


def intent_chart(df):
    intents = df["_intent"].fillna("unknown").str.title().value_counts().reset_index()
    intents.columns = ["Intent", "Keywords"]
    domain = ke.INTENTS + ["Unknown"]
    return alt.Chart(intents).mark_bar(cornerRadiusEnd=4, size=16).encode(
        y=alt.Y("Intent:N", sort=domain, title=None, axis=alt.Axis(labelOverlap=False, labelLimit=140)),
        x=alt.X("Keywords:Q", title="Keywords", axis=renderers.WHOLE_NUMBERS),
        color=alt.Color("Intent:N", legend=None, scale=alt.Scale(
            domain=domain, range=[ui.INTENT_COLORS[i] for i in ke.INTENTS] + [ui.FAINT])),
    ).properties(height=alt.Step(26))


def filters_text(spec, serp_applied=True):
    """The filters a keyword table was narrowed by, in words, or None. The SERP features filter can't apply to
    keywords loaded without SERP data, so it's left out then."""
    if not spec:
        return None
    parts = [label for name, (label, on) in ke.filter_labels(spec).items()
             if on and name != "more" and (serp_applied or name != "serp")]
    if spec.get("competition"):
        parts.append("Competition: " + ", ".join(c.title() for c in spec["competition"]))
    if spec.get("trend", "Any") != "Any":
        parts.append(f"Trend: {spec['trend'].lower()}")
    if spec.get("rd_max") is not None:
        parts.append(f"Top-page referring domains: at most {core.fmt_int(spec['rd_max'])}")
    if spec.get("hide_lang"):
        parts.append("Other languages left out")
    return "; ".join(parts) or None


# ---------------------------------------------------------------------------
# Keyword research
# ---------------------------------------------------------------------------

def keywords(doc, record, spec=None, groups_picked=None):
    result = core.first_result(record)
    settings = (record.get("extra") or {}).get("settings") or {}
    rows = [ke.keyword_row(i) for i in (result.get("items") or []) if i]
    if result.get("seed_keyword_data"):
        country, language = market(record)
        where = ", ".join(x for x in (country, language) if x)
        doc.add(seed_html(ke.keyword_row(result["seed_keyword_data"]), f"Database: {where}" if where else ""))
    if not rows:
        doc.note("No keywords matched this search.")
        return
    df_all = pd.DataFrame(rows).drop_duplicates(subset="Keyword").reset_index(drop=True)
    df, notes = (ke.apply_spec(df_all, spec) if spec is not None else (df_all, []))
    groups = ke.keyword_groups(df_all, settings.get("seeds") or [])
    picked = [g for g in (groups_picked or []) if g in groups]
    if picked:
        df = df[df["Keyword"].fillna("").str.lower().str.contains(ke.words_pattern([groups[p] for p in picked]),
                                                                    regex=True)]
    sort = settings.get("sort")
    if sort in ke.SORT_COLUMNS and not df.empty:
        col, ascending = ke.SORT_COLUMNS[sort]
        df = df.sort_values(col, ascending=ascending, na_position="last")

    vols = pd.to_numeric(df["Volume"], errors="coerce")
    kd = pd.to_numeric(df["KD"], errors="coerce")
    avg_kd = None if kd.dropna().empty else kd.mean()
    doc.section("Keywords", f"Sorted by {sort[0].lower() + sort[1:]}" if sort else None)
    doc.tiles([("Keywords", core.fmt_int(len(df)), f"of {core.fmt_int(len(df_all))} loaded", None),
               ("Total volume", core.fmt_compact(vols.sum()), "searches a month", None),
               ("Average KD", "n/a" if avg_kd is None else f"{avg_kd:.0f}",
                ui.kd_band(avg_kd)[0] if avg_kd is not None else None, None),
               ("In the database", core.fmt_compact(result.get("total_count")), "keywords for this search", None)])
    narrowed = filters_text(spec, serp_applied=not notes)
    if narrowed:
        doc.note(f"Filtered by {narrowed}.")
    if picked:
        doc.note("Keyword groups: " + ", ".join(picked) + ".")
    if df_all["Google volume"].notna().any():
        doc.note(renderers.SPLIT_NOTE)
    if df.empty:
        doc.note("None of the loaded keywords pass these filters.")
        return
    keyword_table(doc, df)
    doc.row([doc.chart_html(difficulty_chart(df), "How hard these keywords are", pr.HALF),
             doc.chart_html(intent_chart(df), "Main search intent", pr.HALF)])
    doc.note("KD: keyword difficulty, 0 to 100. Intent: I informational, N navigational, C commercial, "
             "T transactional, main intent first. Trend: monthly searches over the last 12 months.")


# ---------------------------------------------------------------------------
# Keyword gap
# ---------------------------------------------------------------------------

def gap(doc, record):
    result = core.first_result(record)
    extra = record.get("extra") or {}
    rows, ads = renderers.gap_rows(record)
    competitor = extra.get("competitor", "the competitor")
    client = extra.get("client", "the client")
    doc.section("Keywords the competitor wins", f"Keywords {competitor} ranks for in Google's organic results and "
                                                f"{client} doesn't rank for at all")
    if ads:
        doc.note(f"Left out: {ads} keyword{'s' if ads != 1 else ''} where {competitor} only had a Google ad.")
    if not rows:
        doc.note(f"{competitor} doesn't rank for anything {client} is missing in this market.")
        return
    df = pd.DataFrame(rows)
    vols = pd.to_numeric(df["Volume"], errors="coerce")
    kd = pd.to_numeric(df["KD"], errors="coerce")
    doc.tiles([("Gap keywords", core.fmt_int(result.get("total_count")), f"{core.fmt_int(len(df))} listed here", None),
               ("Search volume", core.fmt_compact(vols.sum()), "a month, across the listed keywords", None),
               ("Their visits", core.fmt_compact(df["Their traffic"].sum()), f"a month to {competitor}", None),
               ("Average KD", "n/a" if kd.dropna().empty else f"{kd.mean():.0f}",
                ui.kd_band(kd.mean())[0] if not kd.dropna().empty else None, None)])
    keyword_table(doc, df, [("Their pos.", "Their position", "int"), ("Their visits", "Their traffic", "int")],
                  url_column="Their URL")
    doc.note(f"Their pos.: {competitor}'s Google position, with its ranking page under the keyword. Their visits: "
             "the monthly visits the keyword sends them. KD: keyword difficulty, 0 to 100.")


# ---------------------------------------------------------------------------
# Domain overview, ranking keywords, backlinks
# ---------------------------------------------------------------------------

def overview(doc, record):
    result = core.first_result(record)
    items = [i for i in (result.get("items") or []) if i]
    organic = ((items[0].get("metrics") or {}).get("organic") or {}) if items else {}
    if not organic:
        doc.note("DataForSEO has no ranking data for this domain in this market.")
        return
    top3 = (organic.get("pos_1") or 0) + (organic.get("pos_2_3") or 0)
    top10 = top3 + (organic.get("pos_4_10") or 0)
    doc.tiles([("Est. monthly organic traffic", core.fmt_compact(organic.get("etv")), "visits a month", None),
               ("Ranking keywords", core.fmt_int(organic.get("count")), f"{core.fmt_int(top10)} in the top 10", None),
               ("Keywords in top 10", core.fmt_int(top10), f"{core.fmt_int(top3)} in the top 3", None),
               ("Traffic value per month", core.fmt_money(organic.get("estimated_paid_traffic_cost")),
                "as Google Ads clicks", None)])
    doc.text(f"Keyword movement since DataForSEO's last update: {core.fmt_int(organic.get('is_new'))} new, "
             f"{core.fmt_int(organic.get('is_up'))} up, {core.fmt_int(organic.get('is_down'))} down and "
             f"{core.fmt_int(organic.get('is_lost'))} lost.")
    dist = pd.DataFrame([{"Position": label, "Keywords": organic.get(field) or 0}
                         for label, field in core.POSITION_BUCKETS])
    dist["Zone"] = ["Top 3", "Top 3", "Page 1"] + ["Page 2 and beyond"] * (len(dist) - 3)
    chart = alt.Chart(dist).mark_bar(cornerRadiusEnd=4, size=22).encode(
        x=alt.X("Position:N", sort=None, title="Google position", axis=alt.Axis(labelAngle=0)),
        y=alt.Y("Keywords:Q", title="Keywords", axis=renderers.WHOLE_NUMBERS),
        color=alt.Color("Zone:N", scale=alt.Scale(domain=["Top 3", "Page 1", "Page 2 and beyond"],
                                                  range=[ui.ACCENT, ui.ACCENT_TINT, ui.LINE]),
                        legend=alt.Legend(orient="top-right", title=None, direction="horizontal")))
    doc.chart(chart.properties(height=220), "Where the domain's keywords rank")


def ranked(doc, record):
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
        doc.note("DataForSEO has no ranking keywords for this domain in this market.")
        return
    df = pd.DataFrame(rows)
    doc.tiles([("Ranking keywords", core.fmt_int(result.get("total_count")), f"{core.fmt_int(len(df))} listed here",
                None),
               ("Est. visits", core.fmt_compact(df["Est. traffic"].sum()), "a month from the listed keywords", None),
               ("In the top 10", core.fmt_int(int((pd.to_numeric(df["Position"], errors="coerce") <= 10).sum())),
                "of the listed keywords", None)])
    keyword_table(doc, df, [("Pos.", "Position", "int"), ("Visits", "Est. traffic", "int")], url_column="Ranking URL")
    doc.note("Pos.: the domain's Google position, with its ranking page under the keyword. Visits: estimated monthly "
             "visits from the keyword. KD: keyword difficulty, 0 to 100.")


def backlinks(doc, record):
    result = core.first_result(record)
    if not result:
        doc.note("DataForSEO has no backlink data for this domain.")
        return
    doc.tiles([("Domain rank", core.fmt_int(result.get("rank")), "out of 100", None),
               ("Referring domains", core.fmt_int(result.get("referring_domains")),
                f"{core.fmt_int(result.get('referring_main_domains'))} unique main domains", None),
               ("Backlinks", core.fmt_compact(result.get("backlinks")),
                f"{core.fmt_int(result.get('broken_backlinks'))} of them broken", None),
               ("Spam score", core.fmt_int(result.get("backlinks_spam_score")), "0 to 100, higher is spammier", None)])
    doc.note("Domain rank: DataForSEO's authority score on a 0 to 100 scale.")


# ---------------------------------------------------------------------------
# The report
# ---------------------------------------------------------------------------

def subject(record):
    """What the report is about, for its title and file name."""
    module = record.get("module")
    extra = record.get("extra") or {}
    if module == "keywords":
        seeds = (extra.get("settings") or {}).get("seeds") or []
        seed = core.first_result(record).get("seed_keyword")
        return ", ".join(seeds) or seed or record.get("label") or "Keyword research"
    if module == "gap":
        return f"{extra.get('competitor', 'Competitor')} vs {extra.get('client', 'client')}"
    return target_of(record) or record.get("label") or KINDS.get(module, "Report")


def build(record, spec=None, groups=None):
    """spec and groups: the filters and keyword groups the screen's table was narrowed by (Keyword research only)."""
    module = record.get("module")
    extra = record.get("extra") or {}
    kind = KINDS.get(module, "Keyword report")
    client = extra.get("client") if module == "gap" else target_of(record) if module != "keywords" else None
    title = subject(record)
    if module == "keywords":
        report = (extra.get("settings") or {}).get("report")
        sub = ", ".join(x for x in (report, where_text(record)) if x)
        intro = "Keyword ideas with their monthly searches, difficulty, intent and cost per click, from DataForSEO."
    elif module == "gap":
        sub, intro = where_text(record), None
    else:
        sub = where_text(record) if module != "backlinks" else "DataForSEO's link index"
        intro = None
    doc = pr.Report(kind, f'"{title}"' if module == "keywords" else title, prepared_for=pr.client_name(client) if client
                    else None, data_date=record.get("created"), subtitle=sub, intro=intro)
    doc.add(CSS)
    if module == "keywords":
        keywords(doc, record, spec, groups)
    elif module == "gap":
        gap(doc, record)
    elif module == "overview":
        overview(doc, record)
    elif module == "ranked":
        ranked(doc, record)
    elif module == "backlinks":
        backlinks(doc, record)
    return doc


def file_name(record):
    return pr.file_name(KINDS.get(record.get("module"), "keywords"), subject(record), record.get("created"))
