"""PDF report of a Site audit: the headline numbers, What stands out, then every tab of the screen one after another
(Traffic, Keywords, Pages, Competitors, Backlinks, Technology), built from the same data as site_audit.py."""

from datetime import date

import altair as alt
import pandas as pd

import core
import pdf_competitors
import pdf_report as pr
import renderers
import site_audit as sa
import ui

SIGNAL_ORDER = {"Risk": 0, "Watch": 1, "Opportunity": 2, "Strength": 3, "Note": 4}


def build(record):
    extra = record.get("extra") or {}
    domain = extra.get("domain", "")
    selected = extra.get("modules") or []
    where = ", ".join(v for v in (extra.get("country"), extra.get("language")) if v)
    doc = pr.Report("Site audit", domain, prepared_for=pr.client_name(domain), data_date=record.get("created"),
                    subtitle=f"Google, {where}" if where else None,
                    intro="Search visibility, keywords, pages, competitors, backlinks and technology for the site, "
                          "from DataForSEO's Google data.")
    headline(doc, record)
    older = sa.older_sections(record)
    if older:
        doc.note("Some sections come from an earlier date: " + ", ".join(f"{label} ({sa.short_day(d)})"
                                                                         for label, d in older) + ".")
    signals = sorted(sa.compute_signals(record), key=lambda s: SIGNAL_ORDER.get(s["kind"], 9))
    if signals:
        doc.section("What stands out", "Plain statements of what the data shows, most important first")
        doc.signals(signals, sa.signal_html)
    traffic(doc, record)
    if "keywords" in selected:
        keywords(doc, record, domain)
    if "pages" in selected:
        pages(doc, record, domain)
    if "competitors" in selected:
        wrapper = {"key": record["key"] + "-comp", "module": "competitors",
                   "result": sa.part(record, "competitors") or [],
                   "extra": {"target": domain, "scope": "Country", "country": extra.get("country")}}
        pdf_competitors.section(doc, wrapper, "Competitors")
    if any(m in selected for m in ("backlinks", "refdomains", "linkgrowth")):
        backlinks(doc, record, selected)
    if "tech" in selected:
        technology(doc, record)
    return doc


def headline(doc, record):
    org = sa.organic_now(record)
    hist = sa.history_frame(record)
    bl = sa.first(sa.part(record, "backlinks"))
    links = sa.link_health(record)

    def change(col):
        return sa.change_text(hist, col) if len(hist) >= 2 else None

    def tone(text):
        return None if not text else ("bad" if str(text).startswith("-") else "good")

    top3 = (org.get("pos_1") or 0) + (org.get("pos_2_3") or 0)
    top10 = top3 + (org.get("pos_4_10") or 0)
    last = [("Est. monthly organic traffic", core.fmt_compact(org.get("etv")), change("Traffic"), tone(change("Traffic"))),
            ("Ranking keywords", core.fmt_int(org.get("count")), change("Keywords"), tone(change("Keywords"))),
            ("Keywords in top 10", core.fmt_int(top10), f"{core.fmt_int(top3)} in the top 3", None)]
    if bl:
        clean = None if links["clean"] is None else f"{core.fmt_int(links['clean'])} without spam"
        last.append(("Referring domains", core.fmt_int(bl.get("referring_domains")), clean, None))
    else:
        last.append(("Traffic value per month", core.fmt_money(org.get("estimated_paid_traffic_cost")),
                     "as Google Ads clicks", None))
    doc.tiles(last)


def traffic(doc, record):
    org = sa.organic_now(record)
    hist = sa.history_frame(record)
    doc.section("Traffic", "Estimated visits a month from Google's organic results in this market")
    if not org:
        doc.note("DataForSEO has no ranking data for this domain in this market.")
        return
    if not hist.empty:
        area = alt.Chart(hist).mark_area(line={"color": ui.ACCENT, "strokeWidth": 2}, color=ui.area_fill()).encode(
            x=alt.X("Month:T", title=None, axis=alt.Axis(format="%b '%y", tickCount="month")),
            y=alt.Y("Traffic:Q", title="Visits a month"))
        long = hist.melt(id_vars="Month", value_vars=["Keywords", "Top 10"], var_name="Series", value_name="Count")
        lines = alt.Chart(long).mark_line(point=True).encode(
            x=alt.X("Month:T", title=None, axis=alt.Axis(format="%b '%y", tickCount="month")),
            y=alt.Y("Count:Q", title="Keywords"),
            color=alt.Color("Series:N", scale=alt.Scale(domain=["Keywords", "Top 10"], range=ui.CHART[:2]),
                            legend=alt.Legend(orient="top", title=None)))
        doc.row([doc.chart_html(area.properties(height=200), "Estimated organic traffic", pr.HALF),
                 doc.chart_html(lines.properties(height=200), "Ranking keywords", pr.HALF)])
        doc.note(sa.history_note(record))
    movement = (f"Since DataForSEO's last update: {core.fmt_int(org.get('is_new'))} new keywords, "
                f"{core.fmt_int(org.get('is_up'))} up, {core.fmt_int(org.get('is_down'))} down and "
                f"{core.fmt_int(org.get('is_lost'))} lost.")
    doc.text(movement)
    dist = pd.DataFrame([{"Position": label, "Keywords": org.get(field) or 0} for label, field in core.POSITION_BUCKETS])
    dist["Zone"] = ["Top 3", "Top 3", "Page 1"] + ["Page 2 and beyond"] * (len(dist) - 3)
    chart = alt.Chart(dist).mark_bar(cornerRadiusEnd=4, size=22).encode(
        x=alt.X("Position:N", sort=None, title="Google position", axis=alt.Axis(labelAngle=0)),
        y=alt.Y("Keywords:Q", title="Keywords", axis=renderers.WHOLE_NUMBERS),
        color=alt.Color("Zone:N", scale=alt.Scale(domain=["Top 3", "Page 1", "Page 2 and beyond"],
                                                  range=[ui.ACCENT, ui.ACCENT_TINT, ui.LINE]),
                        legend=alt.Legend(orient="top-right", title=None, direction="horizontal")))
    doc.chart(chart.properties(height=200), "Where the domain's keywords rank")


def keywords(doc, record, domain):
    terms = sa.brand_terms(record)[0]
    kw = sa.keywords_frame(record, domain, terms)
    doc.section("Keywords", "The keywords bringing the most estimated traffic")
    if kw.empty:
        doc.note("DataForSEO has no ranking keywords for this domain in this market.")
        return
    branded = int(kw["Branded"].sum())
    share = kw.loc[kw["Branded"], "_etv"].sum() / kw["_etv"].sum() * 100 if kw["_etv"].sum() else 0
    doc.text(f"{len(kw)} top keywords. {branded} {'is' if branded == 1 else 'are'} branded (searches for the "
             "business by name), bringing "
             f"{share:.0f}% of their estimated traffic."
             + (f" Brand terms: {', '.join(terms)}." if terms else ""))
    table = pd.DataFrame({
        "Keyword": kw["Keyword"], "Intent": kw["Intent"].apply(pr.intent_pills), "Pos.": kw["Position"],
        "Visits": kw["Est. traffic"], "Volume": kw["Volume"], "KD": kw["KD"].apply(pr.kd_pill), "CPC": kw["CPC"],
        "Ranking page": kw["Ranking URL"]})
    doc.table(table, {"Intent": "html", "Pos.": "int", "Visits": "int", "Volume": "int", "KD": "html", "CPC": "money",
                      "Ranking page": "url"},
              widths={"Keyword": "22%", "Ranking page": "34%"}, more_note="keywords")
    bands = pd.cut(kw["Position"], bins=[0, 3, 10, 20, 50, 100], labels=["1-3", "4-10", "11-20", "21-50", "51-100"])
    counts = bands.value_counts().reindex(["1-3", "4-10", "11-20", "21-50", "51-100"], fill_value=0).reset_index()
    counts.columns = ["Position", "Keywords"]
    bars = alt.Chart(counts).mark_bar(color=ui.ACCENT, cornerRadiusEnd=4, size=24).encode(
        x=alt.X("Position:N", sort=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("Keywords:Q", axis=renderers.WHOLE_NUMBERS))
    doc.row([doc.chart_html(intent_chart(kw), "Main search intent", pr.HALF),
             doc.chart_html(bars.properties(height=170), "Where these keywords rank", pr.HALF)])


def intent_chart(kw):
    intents = kw["_intent"].fillna("unknown").str.title().value_counts().reset_index()
    intents.columns = ["Intent", "Keywords"]
    domain = renderers.ke.INTENTS + ["Unknown"]
    return alt.Chart(intents).mark_bar(cornerRadiusEnd=4, size=16).encode(
        y=alt.Y("Intent:N", sort=domain, title=None, axis=alt.Axis(labelOverlap=False, labelLimit=140)),
        x=alt.X("Keywords:Q", title="Keywords", axis=renderers.WHOLE_NUMBERS),
        color=alt.Color("Intent:N", legend=None, scale=alt.Scale(
            domain=domain, range=[ui.INTENT_COLORS[i] for i in renderers.ke.INTENTS] + [ui.FAINT]))
    ).properties(height=alt.Step(30))


def pages(doc, record, domain):
    df = sa.pages_frame(record, domain)
    doc.section("Pages", "The pages earning the most estimated organic traffic. Share is of these pages' combined "
                         "traffic.")
    if df.empty:
        doc.note("DataForSEO has no ranking pages for this domain in this market.")
        return
    doc.table(df[["Page", "Visits", "Share", "Keywords", "Top 3", "Top 10"]],
              {"Page": "url", "Visits": "int", "Share": "bar", "Keywords": "int", "Top 3": "int", "Top 10": "int"},
              widths={"Page": "44%"}, more_note="pages")


def distribution(data, top=8):
    if not data:
        return None
    df = pd.DataFrame([{"Name": str(k) or "(none)", "Links": v or 0} for k, v in data.items()])
    df = df[df["Links"] > 0].sort_values("Links", ascending=False).head(top)
    if df.empty:
        return None
    return alt.Chart(df).mark_bar(color=ui.ACCENT, cornerRadiusEnd=4, size=12).encode(
        y=alt.Y("Name:N", sort="-x", title=None, axis=alt.Axis(labelLimit=120)), x=alt.X("Links:Q", title=None)
    ).properties(height=alt.Step(20))


def backlinks(doc, record, selected):
    bl = sa.first(sa.part(record, "backlinks"))
    links = sa.link_health(record)
    doc.section("Backlinks", "The sites linking to this one, from DataForSEO's link index")
    if bl:
        rds = bl.get("referring_domains") or 0
        nofollow = bl.get("referring_domains_nofollow") or 0
        doc.tiles([
            ("Domain rank", core.fmt_int(bl.get("rank")), "out of 100", None),
            ("Referring domains", core.fmt_int(rds),
             None if links["clean"] is None else f"{core.fmt_int(links['clean'])} without spam", None),
            ("Backlinks", core.fmt_compact(bl.get("backlinks")),
             f"{core.fmt_int(bl.get('broken_backlinks'))} to broken pages", None),
            ("Followed linking domains", "n/a" if not rds else sa.share_text(rds - nofollow, rds),
             f"spam score {core.fmt_int(bl.get('backlinks_spam_score'))} of 100", None)])
    growth = sa.growth_frame(record)
    if not growth.empty:
        start = sa.first_with(growth.assign(Any=growth["New"] + growth["Lost"] + growth["Referring domains"]), "Any")
        since = (start if start is not None else growth.iloc[0])["Month"]
        growth = growth.assign(Label=[m.strftime("%b '%y") for m in growth["Month"]])
        long = pd.concat([
            pd.DataFrame({"Label": growth["Label"], "Change": "Gained", "Shown": growth["New"]}),
            pd.DataFrame({"Label": growth["Label"], "Change": "Lost", "Shown": -growth["Lost"]})])
        chart = alt.Chart(long).mark_bar(cornerRadiusEnd=3, size=12).encode(
            x=alt.X("Label:N", sort=list(growth["Label"]), title=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y("Shown:Q", title="Linking domains"),
            color=alt.Color("Change:N", scale=alt.Scale(domain=["Gained", "Lost"], range=[ui.GOOD_FILL, ui.BAD_FILL]),
                            legend=alt.Legend(orient="top", title=None)))
        doc.chart(chart.properties(height=190), f"Linking domains gained and lost each month, since {since:%b %Y}")
    if bl:
        charts = [(bl.get("referring_links_types"), "Link types"),
                  (bl.get("referring_links_tld"), "Top linking TLDs"),
                  (bl.get("referring_links_countries"), "Top linking countries"),
                  (bl.get("referring_links_attributes"), "Link attributes"),
                  (bl.get("referring_links_platform_types"), "Linking site types")]
        blocks = [doc.chart_html(distribution(data), title, pr.HALF) for data, title in charts if distribution(data)]
        for i in range(0, len(blocks), 2):
            doc.row(blocks[i:i + 2])
    if "refdomains" in selected:
        domains_part = sa.first(sa.part(record, "refdomains", "domains"))
        doms = domains_part.get("items") or []
        anchors = sa.first(sa.part(record, "refdomains", "anchors")).get("items") or []
        total = domains_part.get("total_count")
        df = pd.DataFrame([{"Domain": i.get("domain"), "Rank": i.get("rank"), "Spam score": i.get("backlinks_spam_score"),
                            "Backlinks": i.get("backlinks"), "First seen": str(i.get("first_seen") or "")[:10]}
                           for i in doms if i])
        if not df.empty:
            doc.heading("Strongest linking sites")
            doc.table(df, {"Rank": "score", "Spam score": "int", "Backlinks": "int"}, widths={"Domain": "36%"},
                      more_note="linking sites")
            doc.note(f"Rank: DataForSEO's rank of the linking site, 0 to 100. Spam score: 0 to 100, {sa.SPAM_SCORE} "
                     "or more counts as spam.")
        df = pd.DataFrame([{"Anchor": i.get("anchor") or "(empty)", "Linking domains": i.get("referring_domains"),
                            "Share": min(100.0, (i.get("referring_domains") or 0) / total * 100) if total else None,
                            "Backlinks": i.get("backlinks")} for i in anchors if i])
        if not df.empty:
            doc.heading("Most used anchor text")
            doc.table(df, {"Linking domains": "int", "Share": "bar", "Backlinks": "int"}, widths={"Anchor": "44%"},
                      more_note="anchors")
            doc.note((f"Share is of the {core.fmt_int(total)} linking domains. " if total else "")
                     + "A site can link with more than one anchor, so the rows don't add up to the total.")


def technology(doc, record):
    tech = sa.first(sa.part(record, "tech", "tech"))
    whois = sa.whois_item(record)
    doc.section("Technology", "What the site is built with, and facts about the domain")
    groups = sa.tech_groups(tech.get("technologies"))
    chips = "".join(f'<div class="status-line"><b style="min-width:150px;color:{ui.INK}">{pr.esc(group)}</b>'
                    + "".join(f'<span class="tag saved">{pr.esc(name)}</span>' for name in tools) + "</div>"
                    for group, tools in groups.items())
    created = sa.parse_dt(whois.get("created_datetime"))
    expires = sa.parse_dt(whois.get("expiration_datetime"))
    facts = [
        ("Site title", tech.get("title")),
        ("Meta description", tech.get("description")),
        ("Country", sa.COUNTRY_NAMES.get((tech.get("country_iso_code") or "").upper(), tech.get("country_iso_code"))),
        ("Language", sa.LANGUAGE_NAMES.get((tech.get("language_code") or "").lower(),
                                           (tech.get("language_code") or "").upper() or None)),
        ("Registrar", whois.get("registrar")),
        ("Registered", f"{created:%d %b %Y} ({sa.age_text(created.date())})" if created else None),
        ("Expires", f"{expires:%d %b %Y} (in {(expires.date() - date.today()).days} days)" if expires else None)]
    rows = "".join(f"<tr><td>{pr.esc(k)}</td><td>{pr.esc(v)}</td></tr>" for k, v in facts if v)
    doc.row([f'<p class="r-chart-title">Technology found on the site</p>'
             + (chips or '<p class="r-note">DataForSEO found no technology data for this domain.</p>'),
             f'<p class="r-chart-title">Domain facts</p><table class="r-facts">{rows}</table>' if rows else ""])


def file_name(record):
    return pr.file_name("site-audit", (record.get("extra") or {}).get("domain"), record.get("created"))
