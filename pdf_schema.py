"""PDF report of a Schema check, laid out like the screen (schema_report.py) and schema.org's validator: what was
detected (the types, with their errors, warnings and items), anything on the page that couldn't be read, then each
item with its properties as a tree, issues on the rows they belong to, and the item's own lines of the page's code
when they're short. Every error and warning is listed once more at the end, then how the check works."""

import pandas as pd

import core
import pdf_report as pr
import schema_check as sc
import schema_report as srep
import ui

CODE_LINES = 40        # an item's code is printed under it when it's at most this many lines
CODE_CHARS = 1500      # and characters (minified JSON-LD can be one very long line)
TREE_ROWS = 300        # property rows printed per item (a shop's product group can have tens of thousands)
ISSUE_ROWS = 300       # rows of the closing list of errors and warnings

CSS = f"""<style>
.ps-row {{display: flex; justify-content: space-between; align-items: baseline; gap: 12px; padding: 7px 0;
  border-top: 1px solid {ui.LINE_SOFT};}}
.ps-row:first-of-type {{border-top: none;}}
.ps-row b {{color: {ui.INK}; font-weight: 600;}}
.ps-item {{break-inside: auto;}}
.ps-item .sv-head {{margin: 0 0 4px 0;}}
.ps-item .sv-title {{font-size: 15px;}}
.ps-cap {{color: {ui.MUTED}; font-size: 10px; margin: 0 0 6px 0; overflow-wrap: anywhere;}}
.ps-code {{font: 9px/1.5 Consolas, Menlo, monospace; color: {ui.INK}; background: {ui.FILL};
  border: 1px solid {ui.LINE_SOFT}; border-radius: 8px; padding: 8px 10px; margin: 8px 0 0 0; white-space: pre-wrap;
  overflow-wrap: anywhere;}}
.ps-code i {{color: {ui.FAINT}; font-style: normal; display: inline-block; min-width: 26px;}}
.sv-tree tr {{break-inside: avoid;}}
.sv-tree td {{padding: 4px 10px;}}
.sv-tree {{font-size: 10.5px;}}
.sv-msg {{font-size: 10px;}}
</style>"""


def host(url):
    return core.clean_domain(url) if url else ""


def code_lines(code):
    """The page's code as lines, counted the way the checker counts them (as schema_report.code_html does)."""
    return code.replace("\r\n", "\n").replace("\r", " ").split("\n")


def item_code(code, item):
    """The item's own lines of the page's code, numbered, when they're short enough for paper. "" otherwise (the
    caption says which line it's on) and for checks saved before the code was kept."""
    if not code or not item.get("line"):
        return ""
    lines = code_lines(code)
    first, last = item["line"], min(item.get("end") or item["line"], len(lines))
    picked = lines[first - 1:last]
    if not picked or len(picked) > CODE_LINES or sum(len(line) for line in picked) > CODE_CHARS:
        return ""
    return ('<div class="ps-code">' + "<br>".join(f"<i>{n}</i>{pr.esc(line)}" for n, line in enumerate(picked, first))
            + "</div>")


def item_tree(item):
    """The item's property tree as on screen, up to TREE_ROWS rows, with a note when it's cut short. The issues on
    rows left out are still in the closing list."""
    rows = srep.tree_rows(item)
    if len(rows) <= TREE_ROWS:
        return srep.tree_html(item)
    kept = rows[:TREE_ROWS]
    paths = {r.get("path") for r in kept}
    shown = {**item, "tree": kept, "issues": [i for i in item["issues"] if srep.issue_path(i) in paths]}
    left = len(item["issues"]) - len(shown["issues"])
    return (srep.tree_html(shown) + f'<p class="r-note">The first {core.fmt_int(TREE_ROWS)} of '
            f'{core.fmt_int(len(rows))} property rows are shown'
            + (f"; {pr.esc(srep.plural(left, 'more issue'))} in the rows left out are in the list of every error "
               "and warning" if left else "") + ".</p>")


def build(record):
    extra = record.get("extra") or {}
    items = record.get("items") or []
    s = sc.summary(record)
    url = extra.get("url")
    doc = pr.Report("Schema check", url or "Pasted code", prepared_for=pr.client_name(host(url)) if url else None,
                    data_date=record.get("created"),
                    subtitle=f"Checked against schema.org {extra.get('vocab')}" if extra.get("vocab") else None,
                    intro="The structured data in the page's code (JSON-LD, Microdata and RDFa): each item, its "
                          "properties, and anything that doesn't follow schema.org's rules.")
    doc.add(CSS)
    chips = "".join(f'<span class="tag saved">{pr.esc(f)} {n}</span>' for f, n in s["formats"].items() if n)
    moved = url and extra.get("requested") and extra["requested"].rstrip("/") != url.rstrip("/")
    if moved:
        chips += f'<span class="tag saved">redirected from {pr.esc(extra["requested"])}</span>'
    if chips:
        doc.add(f'<div class="status-line"><span>Found:</span>{chips}</div>')
    groups = {}
    for it in items:
        groups.setdefault(srep.group_of(it), []).append(it)
    groups = dict(sorted(groups.items(), key=lambda kv: kv[0].lower()))
    doc.tiles([("Items", core.fmt_int(s["items"]), "of structured data", None),
               ("Types", core.fmt_int(len(groups)), None, None),
               ("Errors", core.fmt_int(s["errors"]), "break schema.org's rules", "bad" if s["errors"] else None),
               ("Warnings", core.fmt_int(s["warnings"]), "values schema.org reads differently",
                "warn" if s["warnings"] else None)])

    doc.section("Detected", "The types found on the page, A to Z, with their errors, warnings and items. Items linked "
                            "from another item, like the website a page belongs to, are shown inside it, as "
                            "schema.org's validator does.")
    problems = record.get("page_issues") or []
    if problems:
        doc.add('<div class="sv-problems"><b>Couldn\'t be read</b>' + "".join(
            f'<div class="sv-msg {p["Severity"].lower()}">{srep.text(p["Where"])}: {srep.text(p["Message"])}</div>'
            for p in problems) + "</div>")
    if not groups:
        doc.card('<p class="r-text"><b>No structured data found.</b> The page\'s code has no JSON-LD, Microdata or '
                 "RDFa. Structured data added by JavaScript after the page loads isn't in the code, so it can't be "
                 "seen here.</p>")
    else:
        doc.card("".join(f'<div class="ps-row"><b>{srep.text(name)}</b><span>'
                         f'{srep.counts_html(*srep.counts(members), len(members))}</span></div>'
                         for name, members in groups.items()))

    code = sc.page_code(record)
    printed = set()  # code shared by several items (one JSON-LD block with a @graph) is printed once
    if groups:
        doc.section("The items", "Each item's properties as a tree, with any error or warning on the row it belongs "
                                 "to, and the item's code when it's short")
    for name, members in groups.items():
        known = name in sc.vocab()["types"]
        link = f'<a class="sv-def" href="{srep.schema_page(name)}">Definition on schema.org</a>' if known else ""
        if len(members) > 1:
            doc.add(f'<div class="r-section"><div class="sv-head"><span class="sv-title">{srep.text(name)} '
                    f'({len(members)})</span>{link}</div></div>')
        for k, it in enumerate(members, 1):
            errors, warnings = srep.counts([it])
            label = (f"{name} {k}" if len(members) > 1 else name) + (f" · {srep.short_id(it['id'])}" if it.get("id")
                                                                       else "")
            where = (f"{it['format']}, line {it['line']} of the page's code"
                     + (f". ID: {it['id']}" if it.get("id") else "")
                     + (". Another vocabulary, so it isn't checked against schema.org." if it["vocab"] != "schema"
                        else ""))
            span = (it.get("line"), it.get("end"))
            excerpt = "" if span in printed else item_code(code, it)
            if excerpt:
                printed.add(span)
            doc.add(f'<div class="r-card ps-item"><div class="sv-head"><span class="sv-title">{srep.text(label)}'
                    f'</span><span>{srep.counts_html(errors, warnings)}</span></div>'
                    f'<p class="ps-cap">{srep.text(where)}{" &nbsp;" + link if link and len(members) == 1 else ""}'
                    f'</p>{item_tree(it)}{excerpt}</div>')

    issues = [{**i, "Where": i.get("Where") or ""} for it in items for i in it["issues"]] + problems
    if issues:
        order = {sc.ERROR: 0, sc.WARNING: 1}
        tone = {sc.ERROR: (ui.BAD, ui.BAD_SOFT), sc.WARNING: (ui.WARN, ui.WARN_SOFT)}
        df = pd.DataFrame([{"Severity": pr.pill(i["Severity"], *tone[i["Severity"]]), "Where": i["Where"],
                            "Message": i["Message"]} for i in sorted(issues, key=lambda i: order[i["Severity"]])])
        doc.section(f"All errors and warnings ({len(issues)})", "Errors first", new_page=True)
        doc.table(df, {"Severity": "html"}, max_rows=ISSUE_ROWS, widths={"Severity": "11%", "Where": "34%"},
                  more_note="errors and warnings")

    doc.section("About this check")
    doc.facts(about(record))
    return doc


def about(record):
    """How the check works, as on the screen's "About this check"."""
    extra = record.get("extra") or {}
    facts = [
        ("Rules", f"Checked against schema.org {extra.get('vocab')}, schema.org's own list of types, properties and "
                  "allowed values: every type and property is a schema.org term, each property belongs to the type "
                  "it's used on, nested items are of a type the property expects, and dates, times, numbers, true or "
                  "false values and set values (like Monday or InStock) are written the way schema.org expects."),
        ("Linked items", "JSON-LD items that share an @id are one item, and an item another one links to by its @id "
                         "is shown inside it, as schema.org's validator does. So a page's website, organisation and "
                         "logo show inside the product or article that links to them, not as separate items."),
        ("Text instead of an item", "Schema.org accepts plain text where it expects an item, like an author written "
                                    "as a name, so that isn't flagged."),
        ("What's read", ("The page's code as the site sent it. " if extra.get("source") == "page"
                         else "Code supplied directly, before it went live. ")
         + "Structured data added by JavaScript after the page loads isn't in that code, so it isn't seen."),
    ]
    if extra.get("other_rdfa"):
        n = extra["other_rdfa"]
        facts.append(("Other vocabularies", f"{n} RDFa item{'s' if n != 1 else ''} from vocabularies other than "
                                            "schema.org were left out."))
    facts.append(("Google", "Google's rich results ask for more than schema.org does (certain properties on certain "
                            "types). Those requirements aren't part of this check."))
    return facts


def file_name(record):
    url = (record.get("extra") or {}).get("url")
    subject = (host(url) + "-" + url.split("/", 3)[-1] if url and url.count("/") >= 3 else host(url)) or "pasted-code"
    return pr.file_name("schema-check", subject, record.get("created"))


def build_site(record):
    """PDF of a site check: the types across the site, then every page checked with its types and issues."""
    import schema_site
    extra = record.get("extra") or {}
    s = schema_site.summary(record)
    home = extra.get("home") or ""
    doc = pr.Report("Schema across the site", home, prepared_for=pr.client_name(host(home)),
                    data_date=record.get("created"), subtitle=extra.get("scope"),
                    intro=f"The structured data on {s['pages']} pages, found from {extra.get('how') or 'the site'}.")
    doc.tiles([("Pages checked", core.fmt_int(s["read"]), f"{s['unread']} couldn't be read" if s["unread"] else None,
                None),
               ("With structured data", f"{s['with_schema']} of {s['read']}", None, None),
               ("Schema types", core.fmt_int(len(s["types"])), None, None),
               ("Errors", core.fmt_int(s["errors"]), None, "bad" if s["errors"] else None),
               ("Warnings", core.fmt_int(s["warnings"]), None, "warn" if s["warnings"] else None)])
    types = schema_site.type_rows(record)
    doc.section("Schema types across the site", "Each type and how many pages use it, as an item of its own or "
                                                "inside another item")
    if types:
        doc.table(pd.DataFrame([{"Type": r["Type"], "Pages": r["Pages"], "Share of pages": r["Share"],
                                 "Top level": r["Top level"]} for r in types]),
                  {"Pages": "int", "Share of pages": "bar", "Top level": "int"}, more_note="types")
    else:
        doc.note("None of the pages checked has structured data.")
    doc.section("Pages", "Every page checked, with its schema types, errors and warnings")
    doc.table(pd.DataFrame(schema_site.page_rows(record)),
              {"Page": "url", "Items": "int", "Errors": "int", "Warnings": "int"},
              widths={"Page": "38%"}, max_rows=None, more_note="pages")
    return doc


def site_file_name(record):
    return pr.file_name("schema-site", host((record.get("extra") or {}).get("home")), record.get("created"))
