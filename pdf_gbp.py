"""PDF report of a Business Profile audit: the listing, the profile score and category grades, then every tab of the
screen one after another (Findings, What's working, Competitors, Reviews, Name, address and phone, Posts, Profile
details, Needs confirmation), built from the same data as gbp_report.py."""

import altair as alt
import pandas as pd

import core
import gbp_audit as gbp
import pdf_report as pr
import renderers
import tech_audit as ta
import ui

NAP_COLORS = {"Matches": ui.GOOD, "Differs": ui.BAD, "Not found": ui.FAINT}


def fmt_day(value):
    when = gbp.parse_ts(value)
    return when.strftime("%d %b %Y") if when else ""


def colored(color):
    return f' style="color:{color}"' if color else ""


def tiles_html(items):
    """Tiles like the engine's, with the value as HTML (a grade label beside the score, a severity colour). Items:
    (label, value HTML, sub text, value colour or None). Also used by the client report (pdf_client.py)."""
    cells = "".join(f'<div class="r-tile"><div class="r-tile-label">{pr.esc(label)}</div>'
                    f'<div class="r-tile-value"{colored(color)}>{value}</div>'
                    + (f'<div class="r-tile-sub">{pr.esc(sub)}</div>' if sub else "") + "</div>"
                    for label, value, sub, color in items)
    return f'<div class="r-tiles" style="--n:{len(items)}">{cells}</div>'


def severity_pill(severity):
    return pr.pill(severity, ta.SEVERITY_COLOR[severity], ta.SEVERITY_TINT[severity])


def grade_html(score):
    letter = ta.grade(score)
    return (f"{score} <span class='tile-grade' style='{ta.grade_style(letter)};vertical-align:middle'>{letter}</span>")


def cats_html(cats):
    return '<div class="cats">' + "".join(
        f'<div class="cat"><span class="cat-grade" style="{ta.grade_style(c["Grade"])}">{c["Grade"]}</span>'
        f'<div><div class="cat-name">{pr.esc(c["Category"])}</div><div class="cat-sub">{c["Score"]} / 100, '
        f'{c["Findings"]} finding{"s" if c["Findings"] != 1 else ""}</div></div></div>' for c in cats) + "</div>"


def count_bar(count, most):
    """A count with a small bar, like the screen's progress columns."""
    share = 0 if not most else max(0.0, min(1.0, count / most))
    return (f'<span class="r-bar"><span><i style="width:{share * 60:.1f}px"></i></span>'
            f"{core.fmt_int(count)}</span>")


def link(url, text="Open"):
    return f'<a href="{pr.esc(url)}" style="white-space:nowrap">{pr.esc(text)}</a>' if url else ""


def yes_no(value):
    return "Yes" if value is True else "No" if value is False else ""


def build(record):
    profile = record["parts"]["profile"]
    extra = record.get("extra") or {}
    name = profile.get("title") or (extra.get("business") or {}).get("name") or "Business Profile"
    domain = core.clean_domain(profile.get("domain") or "") or (extra.get("business") or {}).get("domain")
    doc = pr.Report("Business Profile audit", name,
                    prepared_for=(pr.client_name(domain) if domain else None) or name,
                    data_date=record.get("finished") or record.get("created"), subtitle=profile.get("address"),
                    intro="The Google Business Profile checked for gaps, its newest reviews and latest posts, the "
                          "competitors Google Maps shows around it, and its name, address and phone across the web.")
    if record.get("status") != "finished":
        doc.note("This audit was still collecting reviews and posts.")
        return doc
    findings, passed = gbp.build_findings(record)
    listed = gbp.map_listings(record)
    head(doc, record, profile, findings, passed, listed["position"])
    findings_part(doc, findings)
    working_part(doc, passed)
    competitors_part(doc, record, profile, listed)
    reviews_part(doc, record, profile)
    nap_part(doc, record, profile)
    posts_part(doc, record)
    details_part(doc, profile)
    confirm = gbp.needs_confirmation(record)
    if confirm:
        doc.section("Needs confirmation", "How these results were gathered, and what they leave out")
        doc.card("".join(f'<p class="r-text"><b style="color:{ui.INK}">{pr.esc(title)}.</b> {pr.esc(text)}</p>'
                         for title, text in confirm))
    return doc


def head(doc, record, profile, findings, passed, position):
    extra = record.get("extra") or {}
    rating = profile.get("rating") or {}
    where = gbp.maps_url(profile.get("cid")) or profile.get("check_url")
    cats = [profile.get("category")] + list(profile.get("additional_categories") or [])
    chips = "".join(f'<span class="tag saved">{pr.esc(c)}</span>' for c in cats if c)
    claimed = ('<span class="tag ok">Claimed</span>' if profile.get("is_claimed")
               else '<span class="tag live">Not claimed</span>' if profile.get("is_claimed") is False else "")
    title = pr.esc(profile.get("title") or "")
    facts = [pr.esc(x) for x in (profile.get("address"), profile.get("phone"), profile.get("domain")) if x]
    doc.card(f'<div class="gbp-name">{link(where, profile.get("title") or "") if where else title}</div>'
             f'<div class="status-line" style="margin:4px 0 6px 0">{chips}{claimed}</div>'
             f'<div class="gbp-facts">{" &middot; ".join(facts)}</div>')

    score = ta.score(findings)
    counts = {s: len([f for f in findings if f["severity"] == s]) for s in ta.SEVERITY_ORDER}
    first = [("Profile score", grade_html(score),
              f"{sum(ta.SEVERITY_WEIGHT[f['severity']] for f in findings)} points deducted", None),
             ("Rating", "n/a" if rating.get("value") is None else f"{rating['value']:.1f}",
              f"{core.fmt_int(rating.get('votes_count'))} reviews", None),
             ("Photos", core.fmt_int(profile.get("total_photos")), "on the profile", None)]
    if extra.get("keyword"):
        first.append(("Map position", f"#{position}" if position else "20+", f'for "{extra["keyword"]}"', None))
    doc.add(tiles_html(first))
    doc.add(tiles_html([(sev, str(counts[sev]),
                         f"{ta.SEVERITY_WEIGHT[sev]} point{'s' if ta.SEVERITY_WEIGHT[sev] != 1 else ''} each",
                         ta.SEVERITY_COLOR[sev] if counts[sev] else None) for sev in ta.SEVERITY_ORDER]))
    cats = gbp.category_scores(findings, passed)
    if cats:
        doc.add(cats_html(cats))
    doc.note("The profile score starts at 100 and each finding deducts 15 for Critical, 8 for High, 3 for Medium and "
             "1 for Low, down to 0. Category grades use the same rule within each category. A is 90 or more, B 80 to "
             "89, C 70 to 79, D 60 to 69 and F below 60.")


def findings_part(doc, findings):
    doc.section(f"Findings ({len(findings)})", "What the audit found on the profile, most severe first")
    if not findings:
        doc.note("No findings: every check that ran passed. See What's working for the full list.")
        return
    table = pd.DataFrame([{
        "Severity": severity_pill(f["severity"]), "Finding": f["title"], "Category": f["category"],
        "Evidence": f["affected"][0]["Evidence"] if len(f["affected"]) == 1 else
        f"{len(f['affected'])} {'listings' if f['category'] == 'Name, address and phone' else 'reviews'}"}
        for f in findings])
    doc.table(table, {"Severity": "html"}, widths={"Severity": "11%", "Finding": "34%", "Category": "17%"},
              more_note="findings")
    doc.heading("Finding details")
    for f in findings:
        affected = pd.DataFrame([{"Where": a.get("URL"), "Evidence": a.get("Evidence")} for a in f["affected"]])
        doc.card(f'<p class="r-text" style="margin-top:0">{severity_pill(f["severity"])} '
                 f'<b style="color:{ui.INK}">{pr.esc(f["title"])}</b></p>'
                 f'<p class="r-text"><b>What:</b> {pr.esc(f["what"])}</p>'
                 f'<p class="r-text"><b>Impact:</b> {pr.esc(f["impact"])}</p>'
                 f'<p class="r-text"><b>Where and evidence</b> ({core.fmt_int(len(f["affected"]))})</p>'
                 + pr.table_html(affected, {"Where": "url"}, widths={"Where": "42%"}, more_note="places"),
                 flow=len(f["affected"]) > 8)


def working_part(doc, passed):
    doc.section(f"What's working ({len(passed)})", "Checks that ran on this profile and found nothing")
    if not passed:
        doc.note("No checks passed, or there wasn't data to run them.")
        return
    by_cat = {}
    for f in passed:
        by_cat.setdefault(f["category"], []).append(f["title"])
    doc.card("".join(f'<div class="status-line"><b style="min-width:150px;color:{ui.INK}">{pr.esc(cat)}</b>'
                     + "".join(f'<span class="tag ok">{pr.esc(t)}</span>' for t in by_cat[cat]) + "</div>"
                     for cat in gbp.CATEGORIES if cat in by_cat))


def competitors_part(doc, record, profile, listed):
    keyword = (record.get("extra") or {}).get("keyword")
    rivals, related, position = listed["rivals"], listed["related"], listed["position"]
    doc.section(f"Competitors ({len(rivals)})",
                f'The businesses Google Maps shows for "{keyword}" at the business\'s own location (zoom '
                f"{gbp.MAP_ZOOM}z), compared with it. This business is highlighted." if keyword else None)
    if record["parts"].get("maps") is None:
        doc.note("Competitors weren't compared for this audit. See Needs confirmation.")
        return
    hours, _ = gbp.timetable(profile)
    rating = profile.get("rating") or {}
    you = {"Position": position, "Business": profile.get("title"), "Rating": rating.get("value"),
           "Reviews": rating.get("votes_count"), "Photos": profile.get("total_photos"),
           "Categories": 1 + len(profile.get("additional_categories") or []), "Primary category": profile.get("category"),
           "Claimed": profile.get("is_claimed"), "Website": profile.get("domain"), "Hours listed": any(hours.values()),
           "Maps": gbp.maps_url(profile.get("cid"))}
    df = pd.DataFrame([{**you, "Yours": True}] + [{**r, "Yours": False} for r in rivals])
    df = df.sort_values("Position", na_position="last", kind="stable").reset_index(drop=True)
    view = pd.DataFrame({
        "Pos.": df["Position"], "Business": df["Business"], "Rating": df["Rating"], "Reviews": df["Reviews"],
        "Photos": df["Photos"], "Categories": df["Categories"], "Primary category": df["Primary category"],
        "Claimed": df["Claimed"].apply(yes_no), "Hours listed": df["Hours listed"].apply(yes_no),
        "Website": df["Website"].fillna(""), "Maps": df["Maps"].apply(link), "Yours": df["Yours"]})
    doc.table(view, {"Pos.": "int", "Rating": "dec", "Reviews": "int", "Photos": "int", "Categories": "int",
                     "Maps": "html"}, mine="Yours", widths={"Pos.": "5%", "Business": "19%", "Website": "19%"},
              more_note="businesses")
    median = gbp.median_of(rivals, "Rating")
    doc.tiles([("Competitors' median rating", "n/a" if median is None else f"{median:.1f}", None, None),
               ("Competitors' median reviews", core.fmt_int(gbp.median_of(rivals, "Reviews")), None, None),
               ("Competitors' median photos", core.fmt_int(gbp.median_of(rivals, "Photos")), None, None)])
    if related:
        doc.heading("Other listings with the business's website")
        doc.note("Separate Google listings that link to the same website, like a practitioner's own listing or another "
                 "branch. They aren't this business's listing, so they aren't its map position, and they aren't counted "
                 "as competitors.")
        doc.table(pd.DataFrame([{"Pos.": r.get("Position"), "Business": r.get("Business"), "Website": r.get("Website"),
                                 "Maps": link(r.get("Maps"))} for r in related]),
                  {"Pos.": "int", "Maps": "html"}, more_note="listings")
    rows, shared = gbp.competitor_categories(record)
    if rows:
        doc.heading(f"The top {len(rows)} competitors' categories")
        mine = [profile.get("category")] + list(profile.get("additional_categories") or [])
        doc.text("This profile lists: " + ", ".join(c for c in mine if c) + ". "
                 + ("Listed by at least 2 of them and not by this profile: "
                    + ", ".join(f"{c} ({n} of {len(rows)})" for c, n in shared) + "." if shared else
                    "No category is listed by 2 or more of them and missing here."))
        doc.table(pd.DataFrame([{"Pos.": r["Position"], "Business": r["Business"],
                                 "Primary category": r["Primary category"],
                                 "Additional categories": ", ".join(r["Additional categories"]),
                                 "Not on this profile": ", ".join(r["Not on this profile"])} for r in rows]),
                  {"Pos.": "int"}, widths={"Pos.": "6%", "Business": "20%"}, more_note="competitors")


def stars_chart(dist):
    bars = pd.DataFrame([{"Stars": f"{s} star{'s' if s != '1' else ''}", "Reviews": dist.get(s) or 0}
                         for s in ("5", "4", "3", "2", "1")])
    return alt.Chart(bars).mark_bar(color=ui.ACCENT, cornerRadiusEnd=4, size=14).encode(
        y=alt.Y("Stars:N", sort=None, title=None), x=alt.X("Reviews:Q", title=None, axis=renderers.WHOLE_NUMBERS)
    ).properties(height=alt.Step(26))


def reviews_part(doc, record, profile):
    doc.section("Reviews", "Reply rate, how recent the reviews are, and what they mention")
    rs = gbp.review_stats(record)
    if not rs["collected"]:
        doc.note("The reviews didn't load for this audit. See Needs confirmation.")
        return
    doc.tiles([("Reply rate", "n/a" if rs["reply_rate"] is None else f"{rs['reply_rate']:.0f}%",
                f"{rs['replied']} of the newest {rs['sampled']} reviews have a reply", None),
               ("Newest review", "n/a" if rs["newest_days"] is None else f"{rs['newest_days']} days ago", None, None),
               ("Reviews in the last 90 days", f"{rs['last_90']} of {rs['sampled']}", "among the newest reviews checked",
                None)])
    rm = gbp.review_mentions(record)
    if rm["written"]:
        doc.heading("The city and the service in reviews")
        doc.tiles([("Name the city", f"{rm['place']} of {rm['written']}" if rm["places"] else "n/a",
                    "reviews with text that mention " + (" or ".join(rm["places"]) or "the city (not on the profile)"),
                    None),
                   ("Name the service", f"{rm['service']} of {rm['written']}" if rm["services"] else "n/a",
                    "reviews with text that mention " + (" or ".join(rm["services"]) or "the service"), None)])
        terms = pd.DataFrame([{"Words": t, "Kind": kind, "Reviews": count_bar(n, max(rm["written"], 1))}
                              for t, kind, n in rm["terms"]])
        if not terms.empty:
            doc.table(terms, {"Reviews": "html"}, widths={"Words": "50%"}, more_note="words")
    dist = profile.get("rating_distribution") or {}
    if dist:
        doc.chart(stars_chart(dist), "All reviews by star rating", width=pr.HALF)
    reviews = (record["parts"]["reviews"] or {}).get("items") or []
    if not reviews:
        doc.note("Google returned no reviews for this profile.")
        return
    df = pd.DataFrame([{"Date": fmt_day(r.get("timestamp")), "Stars": gbp.stars(r),
                        "Replied": "Yes" if r.get("owner_answer") else "No", "Reviewer": r.get("profile_name"),
                        "Mentions": ", ".join(found), "Review": (r.get("review_text") or "").strip(),
                        "Link": link(r.get("review_url"))}
                       for r, found in zip(reviews, rm["found"])])
    doc.heading(f"The newest {len(df)} reviews")
    doc.table(df, {"Stars": "int", "Link": "html"},
              widths={"Date": "11%", "Stars": "6%", "Replied": "8%", "Reviewer": "13%", "Mentions": "12%", "Link": "6%"},
              more_note="reviews")


def nap_part(doc, record, profile):
    doc.section("Name, address, phone", "The website and directory listings compared with the profile")
    part = record["parts"].get("nap")
    if not (record.get("extra") or {}).get("nap"):
        doc.note("This audit was run without the name, address and phone check.")
        return
    if not part:
        doc.note("The name, address and phone check didn't run. See Needs confirmation.")
        return
    doc.text(f"The profile says: {profile.get('title') or ''}, {profile.get('address') or 'no address'}, "
             f"{profile.get('phone') or 'no phone'}.")
    pages = part.get("pages") or []
    if not pages:
        doc.note("There was nothing to compare: no website on the profile, and no directory listing found.")
        return
    doc.note(f'The website and the directory listings Google showed for "{part["query"]}".')

    def shown(value):
        color = NAP_COLORS.get(value)
        return f'<span style="color:{color};font-weight:600">{pr.esc(value)}</span>' if color else pr.esc(value)

    seen = {True: "Shown", False: "Not found"}
    df = pd.DataFrame([{
        "Source": p["source"], "Page": p["url"],
        "Name": seen.get(p.get("name"), "") if p["read"] else "",
        "Address": shown((p.get("address") or "") if p["read"] else "Not read"),
        "Phone": shown((p.get("phone") or "") if p["read"] else "Not read"),
        "Numbers on the page": ", ".join(f'<span style="white-space:nowrap">{pr.esc(n)}</span>'
                                         for n in p.get("phones") or []),
        "Note": f"Address shown: {p['address_seen']}" if p.get("address_seen") else p.get("why") or ""} for p in pages])
    doc.table(df, {"Page": "url", "Address": "html", "Phone": "html", "Numbers on the page": "html"},
              widths={"Source": "11%", "Page": "25%", "Name": "7%", "Address": "9%", "Phone": "9%",
                      "Numbers on the page": "15%"},
              more_note="pages")
    doc.note("Matches: the page shows the same street address or number. Differs: it shows another one. Not found: it "
             "shows none. Not read: the site blocked or failed the automated read.")


def posts_part(doc, record):
    doc.section("Posts", "The latest posts on the profile")
    ps = gbp.post_stats(record)
    if not ps["collected"]:
        doc.note("The posts didn't load for this audit. See Needs confirmation.")
        return
    posts = (record["parts"]["posts"] or {}).get("items") or []
    if not posts:
        doc.note("Google shows no posts on this profile.")
        return
    doc.text(f"Latest post {ps['latest_days']} days ago. {ps['last_90']} of these {ps['count']} posts are from the "
             "last 90 days.")
    doc.table(pd.DataFrame([{"Date": fmt_day(p.get("timestamp")), "Post": (p.get("post_text") or "").strip(),
                             "Link": link(p.get("url"))} for p in posts]),
              {"Link": "html"}, widths={"Date": "12%", "Link": "8%"}, more_note="posts")


def details_part(doc, profile):
    doc.section("Profile details", "Opening hours, description, attributes and what reviewers mention")
    hours, status = gbp.timetable(profile)
    rows = []
    for day in gbp.DAYS:
        spans = hours.get(day) or []
        text = ", ".join(f"{s['open']['hour']:02d}:{s['open']['minute']:02d} to {s['close']['hour']:02d}:"
                         f"{s['close']['minute']:02d}" for s in spans if s and s.get("open") and s.get("close"))
        rows.append({"Day": day.title(), "Hours": text or "Closed or not listed"})
    left = ('<p class="r-chart-title">Opening hours</p>' + pr.table_html(pd.DataFrame(rows))
            + (f'<p class="r-note">Status on Google: {pr.esc(str(status).replace("_", " "))}.</p>' if status else ""))
    description = (profile.get("description") or "").strip()
    right = ('<p class="r-chart-title">Description</p>'
             + (f'<p class="r-text">{pr.esc(description)}</p>' if description else '<p class="r-note">No description.</p>'))
    attrs = (profile.get("attributes") or {}).get("available_attributes") or {}
    names = [a.replace("_", " ") for group in attrs.values() for a in (group or [])]
    if names:
        right += ('<p class="r-chart-title" style="margin-top:12px">Attributes listed</p><div class="status-line">'
                  + "".join(f'<span class="tag saved">{pr.esc(n)}</span>' for n in names) + "</div>")
    topics = profile.get("place_topics") or {}
    if topics:
        top = sorted(topics.items(), key=lambda kv: -(kv[1] or 0))[:12]
        right += ('<p class="r-chart-title" style="margin-top:12px">What reviewers mention most</p>'
                  '<div class="status-line">' + "".join(f'<span class="tag saved">{pr.esc(k)} {core.fmt_int(v)}</span>'
                                                        for k, v in top) + "</div>")
    doc.row([left, right])


def file_name(record):
    profile = (record.get("parts") or {}).get("profile") or {}
    name = profile.get("title") or ((record.get("extra") or {}).get("business") or {}).get("name")
    return pr.file_name("business-profile-audit", name, record.get("created"))
