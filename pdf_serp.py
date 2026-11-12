"""PDF report of a SERP check: the search, where the highlighted site ranks, the results as Google showed them (the
screen's result cards), the features on the page, the local pack, People also ask, related searches and the domains
with more than one result. The same rows as renderers.render_serp."""

import pandas as pd

import core
import pdf_report as pr
import renderers


def search_of(record):
    """(keyword, where, device) of the search, from the request and the label it was saved under."""
    result = core.first_result(record)
    task = (record.get("payload") or [{}])[0] or {}
    keyword = task.get("keyword") or result.get("keyword") or ""
    device = (task.get("device") or "desktop").lower()
    label = record.get("label") or ""
    where = None
    head, tail = f"{keyword} in ", f" ({device})"
    if keyword and label.startswith(head) and label.endswith(tail):
        where = label[len(head):-len(tail)]
    if not where:
        code = task.get("location_code") or result.get("location_code")
        where = next((name for name, c in core.COUNTRIES.items() if c["code"] == code), None)
    return keyword, where, device


def page_of(item):
    """A listing's address as a link. Google sometimes lists a result behind its own redirect (google.com/goto),
    which hides the page: the address Google shows above the title is given instead. Anything that isn't a web
    address (a javascript: one) is plain text."""
    url = str(item.get("url") or "")
    if core.GOOGLE_REDIRECT.match(url):
        return pr.esc(item.get("breadcrumb") or item.get("domain") or "")
    if url.lower().startswith(("http:", "https:")):
        return f'<a href="{pr.esc(url)}">{pr.esc(url)}</a>'
    return pr.esc(url)


def best_spot(listings, highlight):
    """The highlighted site's best spot, counted as Google counts it, or None."""
    mine = [(pos, i) for pos, i in listings if core.domain_matches(i.get("domain"), highlight)]
    if not mine:
        return None
    pos, item = mine[0]
    return f"#{pos}" + (" (featured snippet)" if item.get("type") == "featured_snippet" else "")


def build(record, highlight=None):
    result = core.first_result(record)
    items = core.fix_listings(result.get("items"))  # the real site of each result, not Google's redirect
    if highlight is None:
        highlight = (record.get("extra") or {}).get("highlight", "")
    highlight = core.clean_domain(highlight)
    keyword, where, device = search_of(record)
    doc = pr.Report("SERP check", f'"{keyword}"' if keyword else "Google results",
                    prepared_for=pr.client_name(highlight) if highlight else None, data_date=record.get("created"),
                    subtitle=", ".join(x for x in (f"Google, {where}" if where else "Google", device.title()) if x),
                    intro="Google's results page for this search, as a searcher there saw it.")
    if not items:
        doc.note("Google returned no results for this search.")
        return doc
    organic = [i for i in items if i.get("type") == "organic"]
    listings = core.web_listings(items)
    snippet = any(i.get("type") == "featured_snippet" for _, i in listings)
    features = result.get("item_types") or sorted({i.get("type") for i in items if i.get("type")})
    others = [f for f in features if f != "organic"]

    tiles = [("Organic results checked", core.fmt_int(len(organic)), None, None),
             ("Google's result count", core.fmt_compact(result.get("se_results_count")), None, None),
             ("Search features", core.fmt_int(len(others)), "besides the organic results", None)]
    if highlight:
        spot = best_spot(listings, highlight)
        tiles.append((f"Best spot for {highlight}", spot or "Not in results",
                      "as Google counts it" if spot else f"of the {len(listings)} listings checked", None))
    doc.tiles(tiles)
    chips = "".join(f'<span class="tag saved">{pr.esc(core.SERP_FEATURE_NAMES.get(f, f.replace("_", " ").capitalize()))}'
                    "</span>" for f in others)
    if chips:
        doc.add(f'<div class="status-line"><span>On this results page:</span>{chips}</div>')

    doc.section("Organic results", ". ".join(
        [f"{len(organic)} results, as Google showed them"]
        + (["The featured snippet counts as position 1, as Google counts it"] if snippet else [])
        + ([f"Results from {highlight} are highlighted"] if highlight else [])) + ".")
    cards = "".join(renderers.serp_card(i, highlight, pos) for pos, i in listings)
    doc.add(f'<div class="r-card flow"><div class="serp-list">{cards}</div></div>')

    local = [i for i in items if i.get("type") == "local_pack"]
    paa = [q for i in items if i.get("type") == "people_also_ask" for q in (i.get("items") or []) if q]
    related = [r for i in items if i.get("type") == "related_searches" for r in (i.get("items") or []) if r]
    domains = pd.Series([i.get("domain") for _, i in listings if i.get("domain")], dtype=object).value_counts()
    repeat = domains[domains > 1]
    if local or paa or related or len(repeat):
        doc.section("More on this results page")
    if local:
        doc.heading("Local pack")
        df = pd.DataFrame([{
            "Business": i.get("title"), "Rating": (i.get("rating") or {}).get("value"),
            "Reviews": (i.get("rating") or {}).get("votes_count"), "Website": i.get("domain") or "Not given",
            "Mine": bool(highlight) and core.domain_matches(i.get("domain"), highlight)} for i in local])
        doc.table(df, {"Rating": "dec", "Reviews": "int"}, mine="Mine", widths={"Business": "40%"},
                  more_note="businesses")
    lists = []
    if paa:
        lists.append('<p class="r-chart-title">People also ask</p><ul class="pdf-list">'
                     + "".join(f"<li>{pr.esc(q.get('title'))}</li>" for q in paa if q.get("title")) + "</ul>")
    if related:
        lists.append('<p class="r-chart-title">Related searches</p><ul class="pdf-list">'
                     + "".join(f"<li>{pr.esc(r)}</li>" for r in related) + "</ul>")
    if lists:
        doc.add("<style>.pdf-list {margin: 4px 0 0 0; padding-left: 18px;} .pdf-list li {margin: 2px 0;}</style>")
        doc.row([f'<div class="r-card">{block}</div>' for block in lists])
    if len(repeat):
        doc.heading("Domains with more than one result")
        doc.table(pd.DataFrame({"Domain": repeat.index, "Results": repeat.values}), {"Results": "int"},
                  widths={"Domain": "70%"}, more_note="domains")

    doc.section("The results as a table", "Each listing's page", new_page=len(listings) > 12)
    table = pd.DataFrame([{
        "Position": pos, "Result": "Featured snippet" if i.get("type") == "featured_snippet" else "Organic",
        "Domain": i.get("domain"), "Page": page_of(i),
        "Mine": bool(highlight) and core.domain_matches(i.get("domain"), highlight)} for pos, i in listings])
    doc.table(table, {"Position": "int", "Page": "html"}, mine="Mine", widths={"Position": "9%", "Result": "15%",
                                                                            "Domain": "22%"}, more_note="results")
    return doc


def file_name(record):
    keyword = search_of(record)[0]
    return pr.file_name("serp-check", keyword, record.get("created"))
