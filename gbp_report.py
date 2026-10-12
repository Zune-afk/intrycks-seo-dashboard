"""Screens for a finished Business Profile audit. Used by the Business Profile audit page and the Saved reports library."""

import html

import altair as alt
import pandas as pd
import streamlit as st

import core
import gbp_audit as gbp
import renderers
import tech_audit as ta
import ui
from tech_report import BADGE, tile


def fmt_day(value):
    when = gbp.parse_ts(value)
    return when.strftime("%d %b %Y") if when else ""


def render_report(record, ctx, how=None):
    if record.get("status") != "finished":
        ui.empty_state("This audit is still collecting reviews and posts",
                       "Open it from the Business Profile audit page to finish it.", icon="storefront")
        return
    profile = record["parts"]["profile"]
    extra = record.get("extra") or {}
    findings, passed = gbp.build_findings(record)
    score = ta.score(findings)
    letter = ta.grade(score)
    counts = {s: len([f for f in findings if f["severity"] == s]) for s in ta.SEVERITY_ORDER}
    rating = profile.get("rating") or {}
    position, rivals = gbp.comparison(record)
    where = gbp.maps_url(profile.get("cid")) or profile.get("check_url")

    # The listing, as Google shows it
    with ui.card(f"gbp-head-{ctx}"):
        cats = [profile.get("category")] + list(profile.get("additional_categories") or [])
        chips = "".join(f'<span class="tag saved">{html.escape(c)}</span>' for c in cats if c)
        claimed = ('<span class="tag ok">Claimed</span>' if profile.get("is_claimed")
                   else '<span class="tag live">Not claimed</span>' if profile.get("is_claimed") is False else "")
        title = html.escape(profile.get("title") or "")
        link = f'<a href="{html.escape(where, quote=True)}" target="_blank" rel="noopener">{title}</a>' if where else title
        facts = [html.escape(x) for x in (profile.get("address"), profile.get("phone"), profile.get("domain")) if x]
        st.markdown(f'<div class="gbp-name">{link}</div><div class="status-line">{chips}{claimed}</div>'
                    f'<div class="gbp-facts">{" · ".join(facts)}</div>', unsafe_allow_html=True)

    tiles = [tile("Profile score", f"{score}<span class='tile-grade' style='background:{ta.GRADE_COLOR[letter]};"
                                    f"color:{ui.text_on(ta.GRADE_COLOR[letter])}'>{letter}</span>",
                  f"{sum(ta.SEVERITY_WEIGHT[f['severity']] for f in findings)} points deducted")]
    for sev in ta.SEVERITY_ORDER:
        tiles.append(tile(sev, counts[sev], f"{ta.SEVERITY_WEIGHT[sev]} point{'s' if ta.SEVERITY_WEIGHT[sev] != 1 else ''} each",
                          ta.SEVERITY_COLOR[sev] if counts[sev] else None))
    tiles.append(tile("Rating", "n/a" if rating.get("value") is None else f"{rating['value']:.1f}",
                      f"{core.fmt_int(rating.get('votes_count'))} reviews"))
    tiles.append(tile("Photos", core.fmt_int(profile.get("total_photos")), "on the profile"))
    if extra.get("keyword"):
        tiles.append(tile("Map position", f"#{position}" if position else "20+", f"for \"{html.escape(extra['keyword'])}\""))
    st.markdown(f'<div class="tiles">{"".join(tiles)}</div>', unsafe_allow_html=True)

    with st.expander("How the profile score works"):
        st.markdown("The score follows the Intrycks audit rule: it starts at 100 and each finding deducts **15** for "
                    "Critical, **8** for High, **3** for Medium and **1** for Low, down to 0. Category grades use the "
                    "same rule within each category. A is 90 or more, B 80 to 89, C 70 to 79, D 60 to 69 and F below 60.")
    cats = gbp.category_scores(findings, passed)
    st.markdown('<div class="cats">' + "".join(
        f'<div class="cat"><span class="cat-grade" style="background:{ta.GRADE_COLOR[c["Grade"]]};'
        f'color:{ui.text_on(ta.GRADE_COLOR[c["Grade"]])}">{c["Grade"]}</span><div><div class="cat-name">'
        f'{html.escape(c["Category"])}</div><div class="cat-sub">{c["Score"]} / 100, {c["Findings"]} finding'
        f'{"s" if c["Findings"] != 1 else ""}</div></div></div>' for c in cats) + "</div>", unsafe_allow_html=True)

    tabs_card = ui.card(f"gbp-tabs-{ctx}")
    tabs_card.__enter__()
    tabs = st.tabs([f"Findings ({len(findings)})", f"What's working ({len(passed)})", f"Competitors ({len(rivals)})",
                    "Reviews", "Posts", "Profile details", "Needs confirmation"])
    with tabs[0]:
        findings_tab(record, ctx, findings)
    with tabs[1]:
        working_tab(passed)
    with tabs[2]:
        competitors_tab(record, ctx, profile, position, rivals)
    with tabs[3]:
        reviews_tab(record, ctx, profile)
    with tabs[4]:
        posts_tab(record, ctx)
    with tabs[5]:
        details_tab(profile)
    with tabs[6]:
        for title, text in gbp.needs_confirmation(record):
            st.markdown(f"**{title}.** {text}")
    tabs_card.__exit__(None, None, None)


def findings_tab(record, ctx, findings):
    if not findings:
        ui.empty_state("No findings", "Every check that ran passed. See What's working for the full list.", icon="storefront")
        return
    table = pd.DataFrame([{"Severity": [f["severity"]], "Finding": f["title"], "Category": f["category"],
                           "Evidence": f["affected"][0]["Evidence"] if len(f["affected"]) == 1 else f"{len(f['affected'])} reviews"}
                          for f in findings])
    st.dataframe(table, hide_index=True, width="stretch", key=f"{ctx}-{record['key']}-gbpfind",
                 column_config={"Severity": st.column_config.MultiselectColumn(
                     options=ta.SEVERITY_ORDER, color=[ta.SEVERITY_COLOR[x] for x in ta.SEVERITY_ORDER], width="small"),
                     "Finding": st.column_config.TextColumn(width="large")},
                 height=min(42 + 35 * len(table), 460))
    name = (record["parts"]["profile"].get("title") or "business")
    plan = pd.DataFrame([{"Severity": f["severity"], "Finding": f["title"], "Category": f["category"],
                          "What": f["what"], "Impact": f["impact"], "Where": a["URL"], "Evidence": a["Evidence"]}
                         for f in findings for a in f["affected"]])
    ui.download(plan, record, f"{ctx}-gbpplan", f"profile-findings-{name}", label="Download findings")
    st.markdown("**Finding details**")
    for f in findings:
        n = len(f["affected"])
        with st.expander(f":{BADGE[f['severity']]}-badge[{f['severity']}] {f['title']}"):
            st.markdown(f"**What:** {f['what']}")
            st.markdown(f"**Impact:** {f['impact']}")
            st.markdown(f"**Where and evidence** ({core.fmt_int(n)})")
            st.dataframe(pd.DataFrame(f["affected"]), hide_index=True, width="stretch",
                         key=f"{ctx}-{record['key']}-gbpf-{f['id']}",
                         column_config={"URL": st.column_config.LinkColumn("Where", width="medium"),
                                        "Evidence": st.column_config.TextColumn(width="large")})


def working_tab(passed):
    if not passed:
        st.caption("No checks passed, or there wasn't data to run them.")
        return
    st.caption("Checks that ran on this profile and found nothing.")
    by_cat = {}
    for f in passed:
        by_cat.setdefault(f["category"], []).append(f["title"])
    for cat in gbp.CATEGORIES:
        if cat in by_cat:
            chips = "".join(f'<span class="tag ok">{html.escape(t)}</span>' for t in by_cat[cat])
            st.markdown(f'<div class="status-line"><b style="min-width:150px;color:#1B2733">{cat}</b>{chips}</div>',
                        unsafe_allow_html=True)


def competitors_tab(record, ctx, profile, position, rivals):
    keyword = (record.get("extra") or {}).get("keyword")
    if record["parts"].get("maps") is None:
        st.caption("Competitors weren't compared for this audit. See Needs confirmation.")
        return
    st.caption(f'The businesses Google Maps shows for "{keyword}" at the client\'s own location (zoom {gbp.MAP_ZOOM}z), '
               "compared with the client. The client is highlighted.")
    hours, _ = gbp.timetable(profile)
    rating = profile.get("rating") or {}
    you = {"Position": position, "Business": profile.get("title"), "Rating": rating.get("value"),
           "Reviews": rating.get("votes_count"), "Photos": profile.get("total_photos"),
           "Categories": 1 + len(profile.get("additional_categories") or []), "Primary category": profile.get("category"),
           "Claimed": profile.get("is_claimed"), "Website": profile.get("domain"), "Hours listed": any(hours.values()),
           "Maps": gbp.maps_url(profile.get("cid"))}
    df = pd.DataFrame([{**you, "Yours": True}] + [{**r, "Yours": False} for r in rivals])
    df = df.sort_values("Position", na_position="last", kind="stable").reset_index(drop=True)
    styled = df.style.apply(lambda r: ["background-color: #E9F7FF; font-weight: 600" if r["Yours"] else "" for _ in r], axis=1)
    st.dataframe(styled, hide_index=True, width="stretch", key=f"{ctx}-{record['key']}-gbpcomp",
                 column_order=["Position", "Business", "Rating", "Reviews", "Photos", "Categories", "Primary category",
                               "Claimed", "Hours listed", "Website", "Maps"],
                 column_config={"Position": st.column_config.NumberColumn("Pos.", format="%d", width="small"),
                                "Rating": st.column_config.NumberColumn(format="%.1f", width="small"),
                                "Reviews": st.column_config.NumberColumn(format="localized", width="small"),
                                "Photos": st.column_config.NumberColumn(format="localized", width="small"),
                                "Categories": st.column_config.NumberColumn(width="small"),
                                "Maps": st.column_config.LinkColumn("Maps", display_text="Open", width="small")})
    a, b, c = st.columns(3)
    a.metric("Competitors' median rating", "n/a" if gbp.median_of(rivals, "Rating") is None else f"{gbp.median_of(rivals, 'Rating'):.1f}")
    b.metric("Competitors' median reviews", core.fmt_int(gbp.median_of(rivals, "Reviews")))
    c.metric("Competitors' median photos", core.fmt_int(gbp.median_of(rivals, "Photos")))
    ui.download(df.drop(columns=["Yours"]), record, f"{ctx}-gbpcomp", f"profile-competitors-{profile.get('title') or ''}",
                label="Download comparison")


def reviews_tab(record, ctx, profile):
    rs = gbp.review_stats(record)
    if not rs["collected"]:
        st.caption("The reviews didn't load for this audit. See Needs confirmation.")
        return
    with st.container(key=f"kpis-gbprev-{ctx}"):
        a, b, c, d = st.columns(4)
        a.metric("Reply rate", "n/a" if rs["reply_rate"] is None else f"{rs['reply_rate']:.0f}%",
                 help=f"{rs['replied']} of the newest {rs['sampled']} reviews have a reply")
        b.metric("Median reply time", "n/a" if rs["median_reply_days"] is None else f"{rs['median_reply_days']:.0f} days")
        c.metric("Newest review", "n/a" if rs["newest_days"] is None else f"{rs['newest_days']} days ago")
        d.metric("Reviews in the last 90 days", f"{rs['last_90']} of {rs['sampled']}",
                 help="Among the newest reviews checked")
    dist = profile.get("rating_distribution") or {}
    if dist:
        bars = pd.DataFrame([{"Stars": f"{s} star{'s' if s != '1' else ''}", "Reviews": dist.get(s) or 0}
                             for s in ("5", "4", "3", "2", "1")])
        chart = alt.Chart(bars).mark_bar(color=ui.SERP_BLUE, cornerRadiusEnd=3).encode(
            y=alt.Y("Stars:N", sort=None, title=None), x=alt.X("Reviews:Q", title=None, axis=renderers.WHOLE_NUMBERS),
            tooltip=["Stars", alt.Tooltip("Reviews:Q", format=",")])
        st.altair_chart(chart.properties(title="All reviews by star rating", height=alt.Step(26)), width="stretch",
                        key=f"{ctx}-{record['key']}-gbpdist")
    reviews = (record["parts"]["reviews"] or {}).get("items") or []
    if not reviews:
        st.caption("Google returned no reviews for this profile.")
        return
    df = pd.DataFrame([{"Date": fmt_day(r.get("timestamp")), "Stars": gbp.stars(r),
                        "Replied": "Yes" if r.get("owner_answer") else "No", "Reviewer": r.get("profile_name"),
                        "Review": (r.get("review_text") or "").strip(), "Link": r.get("review_url")} for r in reviews])
    st.markdown(f"**The newest {len(df)} reviews**")
    st.dataframe(df, hide_index=True, width="stretch", key=f"{ctx}-{record['key']}-gbprevs",
                 column_config={"Stars": st.column_config.NumberColumn(format="%d", width="small"),
                                "Replied": st.column_config.TextColumn(width="small"),
                                "Review": st.column_config.TextColumn(width="large"),
                                "Link": st.column_config.LinkColumn(display_text="Open", width="small")},
                 height=min(42 + 35 * len(df), 420))
    ui.download(df, record, f"{ctx}-gbprevs", f"reviews-{profile.get('title') or ''}", label="Download reviews")


def posts_tab(record, ctx):
    ps = gbp.post_stats(record)
    if not ps["collected"]:
        st.caption("The posts didn't load for this audit. See Needs confirmation.")
        return
    posts = (record["parts"]["posts"] or {}).get("items") or []
    if not posts:
        st.caption("Google shows no posts on this profile.")
        return
    st.caption(f"Latest post {ps['latest_days']} days ago. {ps['last_90']} of these {ps['count']} posts are from the last 90 days.")
    df = pd.DataFrame([{"Date": fmt_day(p.get("timestamp")), "Post": (p.get("post_text") or "").strip(),
                        "Link": p.get("url")} for p in posts])
    st.dataframe(df, hide_index=True, width="stretch", key=f"{ctx}-{record['key']}-gbpposts",
                 column_config={"Post": st.column_config.TextColumn(width="large"),
                                "Link": st.column_config.LinkColumn(display_text="Open", width="small")})


def details_tab(profile):
    left, right = st.columns([1, 1.4], gap="large")
    with left:
        st.markdown("**Opening hours**")
        hours, status = gbp.timetable(profile)
        rows = []
        for day in gbp.DAYS:
            spans = hours.get(day) or []
            text = ", ".join(f"{s['open']['hour']:02d}:{s['open']['minute']:02d} to {s['close']['hour']:02d}:{s['close']['minute']:02d}"
                             for s in spans if s and s.get("open") and s.get("close"))
            rows.append({"Day": day.title(), "Hours": text or "Closed or not listed"})
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        if status:
            st.caption(f"Status on Google: {str(status).replace('_', ' ')}.")
    with right:
        description = (profile.get("description") or "").strip()
        st.markdown("**Description**")
        st.markdown(html.escape(description) if description else "_No description._")
        attrs = (profile.get("attributes") or {}).get("available_attributes") or {}
        names = [a.replace("_", " ") for group in attrs.values() for a in (group or [])]
        if names:
            st.markdown("**Attributes listed**")
            st.markdown("".join(f'<span class="tag saved">{html.escape(n)}</span> ' for n in names), unsafe_allow_html=True)
        topics = profile.get("place_topics") or {}
        if topics:
            st.markdown("**What reviewers mention most**")
            top = sorted(topics.items(), key=lambda kv: -(kv[1] or 0))[:12]
            st.markdown("".join(f'<span class="tag saved">{html.escape(str(k))} {core.fmt_int(v)}</span> ' for k, v in top),
                        unsafe_allow_html=True)
