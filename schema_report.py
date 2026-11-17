"""Screens for a Schema check, laid out like schema.org's validator: the page's code on the left, and on the right
"Detected", the types found with their errors, warnings and items. Picking a type lists its items; opening one shows
its properties as a tree, with any error or warning on the row it belongs to.
Used by the Schema checker page and the Saved reports library."""

import html

import pandas as pd
import streamlit as st

import schema_check as sc
import tech_audit as ta
import ui

LEVEL_COLOR = {sc.ERROR: ui.BAD, sc.WARNING: ui.WARN}
CODE_HEIGHT = 720


def schema_page(name):
    return "https:" + "/" * 2 + "schema.org/" + name


def plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def counts(items):
    issues = [i for it in items for i in it["issues"]]
    return (len([i for i in issues if i["Severity"] == sc.ERROR]),
            len([i for i in issues if i["Severity"] == sc.WARNING]))


def counts_html(errors, warnings, items=None):
    parts = [(plural(errors, "error"), "bad" if errors else ""), (plural(warnings, "warning"), "warn" if warnings else "")]
    if items is not None:
        parts.append((plural(items, "item"), ""))
    return "".join(f'<span class="sv-count {cls}">{html.escape(label)}</span>' for label, cls in parts)


def group_of(item):
    name = item["types"][0] if item["types"] else "No type"
    return name if item["vocab"] == "schema" else f"{name} (another vocabulary)"


def issue_path(issue):
    """Where an issue sits inside its item. Checks saved before the tree layout only kept the full label."""
    if "Path" in issue:
        return issue["Path"]
    where = issue.get("Where") or ""
    return where.split(" › ", 1)[1] if " › " in where else ""


def tree_rows(item):
    """The item's property tree. Checks saved before the tree layout kept flat rows; they're shown indented too."""
    if item.get("tree"):
        return item["tree"]
    rows = [{"depth": 0, "name": "@type", "value": ", ".join(item.get("types") or []), "path": ""}]
    for r in item.get("rows") or []:
        path = r.get("Property") or ""
        rows.append({"depth": path.count(" › "), "name": path.split(" › ")[-1], "value": r.get("Value") or "",
                     "path": path})
    return rows


def text(value):
    """Text for the screens' HTML, escaped and on one line. A line break or a blank line inside the HTML would
    end it early, and Streamlit would show the rest as Markdown (indented text becomes a code block)."""
    return html.escape(" ".join(str(value).split()))


def tree_html(item):
    """The property tree as a table: names indented by depth, values beside them, issues on their rows."""
    by_path = {}
    for issue in item["issues"]:
        by_path.setdefault(issue_path(issue), []).append(issue)
    out = []
    for row in tree_rows(item):
        found = by_path.pop(row["path"], []) if row.get("path") is not None else []
        level = sc.ERROR if any(i["Severity"] == sc.ERROR for i in found) else sc.WARNING if found else None
        notes = "".join(f'<div class="sv-msg {i["Severity"].lower()}">{text(i["Severity"])}: '
                        f'{text(i["Message"])}</div>' for i in found)
        cls = f' class="sv-{level.lower()}"' if level else ""
        out.append(f'<tr{cls}><td class="sv-k" style="padding-left:{12 + 22 * row["depth"]}px">{text(row["name"])}'
                   f'</td><td class="sv-v">{text(row["value"])}{notes}</td></tr>')
    for leftover in by_path.values():  # an issue whose row isn't in the tree (shouldn't happen): still shown
        for i in leftover:
            out.append(f'<tr class="sv-{i["Severity"].lower()}"><td class="sv-k">{text(issue_path(i) or "@type")}</td>'
                       f'<td class="sv-v"><div class="sv-msg {i["Severity"].lower()}">{text(i["Severity"])}: '
                       f'{text(i["Message"])}</div></td></tr>')
    return f'<table class="sv-tree">{"".join(out)}</table>'


def code_html(code, marked):
    """The page's code with line numbers, the marked lines highlighted and scrolled into view. Lines are counted
    the way the checker counts them, at each line break, whether the page ends its lines Windows style or not."""
    lines = code.replace("\r\n", "\n").replace("\r", " ").split("\n")
    if len(lines) > 1 and not lines[-1]:
        lines.pop()  # the line break that ends the last line doesn't start another
    first = min(marked) if marked else None
    rows = "".join(f'<tr id="L{n}"{" class=hl" if n in marked else ""}><td class="n">{n}</td>'
                   f'<td class="c">{html.escape(line) or " "}</td></tr>' for n, line in enumerate(lines, 1))
    scroll = (f"var el = document.getElementById('L{first}'); if (el) {{ el.scrollIntoView({{block: 'center'}}); }}"
              if first else "")
    return ("<!DOCTYPE html><html><head><meta charset='utf-8'><style>" + CODE_CSS +
            f"</style></head><body><div id='wrap'><table>{rows}</table></div><script>{scroll}</script></body></html>")


# The page code panel's own frame; its colours are ui.py's tokens, written as {NAME}
CODE_CSS = ui.fill_tokens(
    "html, body {margin: 0; height: 100%; background: {WHITE};}"
    "#wrap {height: 100%; overflow: auto; font: 12px/1.6 Consolas, Menlo, monospace; color: {INK};}"
    "table {border-collapse: collapse;} td {white-space: pre; vertical-align: top;}"
    "td.n {color: {FAINT}; text-align: right; padding: 0 10px 0 8px; user-select: none; position: sticky;"
    " left: 0; background: {FILL};}"
    "td.c {padding: 0 12px 0 8px;} tr.hl td.c {background: {ACCENT_SOFT};} tr.hl td.n {background: {ACCENT}; color: {WHITE};}")


def item_lines(items):
    return {n for it in items for n in range(it.get("line") or 0, (it.get("end") or it.get("line") or 0) + 1) if n}


def short_id(nid):
    """A short handle for an item's @id, like #schema-371799, to tell items of one type apart at a glance."""
    if "#" in nid and nid.split("#", 1)[1]:
        return "#" + nid.split("#", 1)[1]
    tail = nid.rstrip("/").rsplit("/", 1)[-1]
    return tail[:60] or nid[:60]


def render_report(record, ctx, how=None):
    extra = record.get("extra") or {}
    items = record.get("items") or []
    s = sc.summary(record)
    where = extra.get("url")
    with ui.card(f"schema-head-{ctx}"):
        title = (f'<a href="{html.escape(where, quote=True)}" target="_blank" rel="noopener">{html.escape(where)}</a>'
                 if where else "Pasted code")
        if where and extra.get("requested") and extra["requested"].rstrip("/") != where.rstrip("/"):
            title += f' <span class="tag saved">redirected from {html.escape(extra["requested"])}</span>'
        chips = "".join(f'<span class="tag saved">{f} {n}</span>' for f, n in s["formats"].items() if n)
        st.markdown(f'<div class="gbp-name">{title}</div><div class="status-line">{chips}'
                    f'<span>Checked against schema.org {html.escape(str(extra.get("vocab") or ""))}</span></div>',
                    unsafe_allow_html=True)
        import pdf_report, pdf_schema  # here, not at the top: pdf_schema imports this module
        pdf_report.download_button(lambda: pdf_schema.build(record), pdf_schema.file_name(record),
                                   key=f"pdf-{ctx}-{record['key']}",
                                   help_text="A client-ready PDF of this check, in the Intrycks look: every item with "
                                             "its properties, errors and warnings.")

    groups = {}
    for it in items:
        groups.setdefault(group_of(it), []).append(it)
    groups = dict(sorted(groups.items(), key=lambda kv: kv[0].lower()))
    view_key, pick_key = f"schema-view-{ctx}-{record['key']}", f"schema-pick-{ctx}-{record['key']}"
    view = st.session_state.get(view_key)
    if view not in groups:
        view = None
    shown = groups.get(view) or []
    pick = st.session_state.get(pick_key)
    picked = [it for it in shown if f"item-{it['n']}" == pick] or shown

    code = sc.page_code(record)
    if code:
        left, right = st.columns([1, 1.12], gap="medium")
    else:
        left, right = None, st.container()
    with right:
        if view is None:
            detected(record, ctx, s, groups, view_key, pick_key)
        else:
            type_view(record, ctx, view, shown, picked, view_key, pick_key)
    if left is not None:
        with left:
            st.markdown('<p class="sv-label">Page code</p>', unsafe_allow_html=True)
            st.iframe(code_html(code, item_lines(picked) if view else set()), height=CODE_HEIGHT)

    issues = [{**i, "Where": i.get("Where") or ""} for it in items for i in it["issues"]] + (record.get("page_issues") or [])
    if issues:
        with st.expander(f"All errors and warnings ({len(issues)})"):
            order = {sc.ERROR: 0, sc.WARNING: 1}
            df = pd.DataFrame([{"Severity": i["Severity"], "Where": i["Where"], "Message": i["Message"]}
                               for i in sorted(issues, key=lambda i: order[i["Severity"]])])
            styled = df.style.map(lambda v: f"color: {LEVEL_COLOR[v]}; font-weight: 600" if v in LEVEL_COLOR else "",
                                  subset=["Severity"])
            st.dataframe(styled, hide_index=True, width="stretch", key=f"{ctx}-{record['key']}-schemaissues",
                         height=ui.table_height(len(df), 640),
                         column_config={"Severity": st.column_config.TextColumn(width="small"),
                                        "Where": st.column_config.TextColumn(width="medium"),
                                        "Message": st.column_config.TextColumn(width="large")})
            ui.download(df, record, f"{ctx}-schemaissues",
                        f"schema-issues-{extra.get('url') or 'code'}", label="Download errors and warnings")
    with st.expander("About this check"):
        about(record)


def set_view(view_key, pick_key, value):
    st.session_state[view_key] = value
    st.session_state.pop(pick_key, None)


def detected(record, ctx, s, groups, view_key, pick_key):
    st.markdown(f'<div class="sv-head"><span class="sv-title">Detected</span>'
                f'<span>{counts_html(s["errors"], s["warnings"], s["items"])}</span></div>', unsafe_allow_html=True)
    problems = record.get("page_issues") or []
    if problems:
        st.markdown('<div class="sv-problems"><b>Couldn\'t be read</b>' + "".join(
            f'<div class="sv-msg {p["Severity"].lower()}">{text(p["Where"])}: {text(p["Message"])}</div>'
            for p in problems) + "</div>", unsafe_allow_html=True)
    if not groups:
        ui.empty_state("No structured data found", "The page's code has no JSON-LD, Microdata or RDFa. Structured data "
                       "added by JavaScript after the page loads isn't in the code, so it can't be seen here.",
                       icon="data_object")
        return
    for i, (name, members) in enumerate(groups.items()):
        errors, warnings = counts(members)
        with st.container(key=f"card-schemarow-{ctx}-{i}", horizontal=True, vertical_alignment="center",
                          horizontal_alignment="distribute"):
            st.button(name, key=f"{ctx}-{record['key']}-group-{i}", type="tertiary", icon=":material/chevron_right:",
                      on_click=set_view, args=(view_key, pick_key, name))
            st.markdown(counts_html(errors, warnings, len(members)), unsafe_allow_html=True, width="content")
    st.caption("Open a type to see its items. Items linked from another item, like the website a page belongs to, "
               "are shown inside it, as schema.org's validator does.")


def type_view(record, ctx, name, shown, picked, view_key, pick_key):
    with st.container(horizontal=True, vertical_alignment="center"):
        st.button("Detected", key=f"{ctx}-{record['key']}-back", type="tertiary", icon=":material/arrow_back:",
                  on_click=set_view, args=(view_key, pick_key, None))
    known = name in sc.vocab()["types"]
    link = (f' <a class="sv-def" href="{schema_page(name)}" target="_blank" rel="noopener">Definition on schema.org</a>'
            if known else "")
    st.markdown(f'<div class="sv-head"><span class="sv-title">{text(name)}</span>{link}</div>', unsafe_allow_html=True)
    if len(shown) > 1:
        options = ["all"] + [f"item-{it['n']}" for it in shown]
        labels = {"all": f"All ({len(shown)})", **{f"item-{it['n']}": f"{name} {k}" + (f": {short_id(it['id'])}" if it.get("id") else "")
                                                   for k, it in enumerate(shown, 1)}}
        st.selectbox("Items", options, key=pick_key, format_func=labels.get, label_visibility="collapsed")
    for it in picked:
        errors, warnings = counts([it])
        badges = (f":red-badge[{plural(errors, 'error')}] " if errors else ":green-badge[0 errors] ") + (
            f":orange-badge[{plural(warnings, 'warning')}]" if warnings else ":green-badge[0 warnings]")
        title = f"**{name}**" + (f" · {short_id(it['id'])}" if it.get("id") else "") + f"  {badges}"
        with st.expander(title, expanded=len(picked) == 1):
            st.caption(f"{it['format']}, line {it['line']} of the page's code"
                       + (f". ID: {it['id']}" if it.get("id") else "")
                       + (". Another vocabulary, so it isn't checked against schema.org." if it["vocab"] != "schema" else ""))
            st.markdown(tree_html(it), unsafe_allow_html=True)


def about(record):
    extra = record.get("extra") or {}
    st.markdown(f"**Rules.** Checked against schema.org {extra.get('vocab')}, schema.org's own list of types, "
                "properties and allowed values: every type and property is a schema.org term, each property belongs "
                "to the type it's used on, nested items are of a type the property expects, and dates, times, numbers, "
                "true or false values and set values (like Monday or InStock) are written the way schema.org expects.")
    st.markdown("**Linked items.** JSON-LD items that share an @id are one item, and an item another one links to "
                "by its @id is shown inside it, as schema.org's validator does. So a page's website, organisation and "
                "logo show inside the product or article that links to them, not as separate items.")
    st.markdown("**Text instead of an item.** Schema.org accepts plain text where it expects an item, like an author "
                "written as a name, so that isn't flagged.")
    st.markdown("**What's read.** " + ("The page's code as the site sent it, read straight from this computer. "
                                       if extra.get("source") == "page" else "The code that was pasted. ")
                + "Structured data added by JavaScript after the page loads isn't in that code, so it isn't seen.")
    if extra.get("other_rdfa"):
        n = extra["other_rdfa"]
        st.markdown(f"**Other vocabularies.** {n} RDFa item{'s' if n != 1 else ''} from vocabularies other than "
                    "schema.org (Wikipedia, for one, tags its own markup this way) were left out.")
    st.markdown("**Google.** Google's rich results ask for more than schema.org does (certain properties on certain "
                "types). Those requirements aren't part of this check.")


def render_site(record, ctx, how=None):
    """A check of a site's pages: what's used where, then any page's full check below the table."""
    import schema_site  # here, not at the top: it imports schema_check, which this module also uses
    extra = record.get("extra") or {}
    s = schema_site.summary(record)
    home = extra.get("home") or ""
    with ui.card(f"schema-site-head-{ctx}"):
        st.markdown(f'<div class="gbp-name"><a href="{html.escape(home, quote=True)}" target="_blank" rel="noopener">'
                    f'{html.escape(home)}</a></div><div class="status-line"><span class="tag saved">'
                    f'{html.escape(extra.get("scope") or "")}</span><span>{s["pages"]} different pages, from '
                    f'{html.escape(extra.get("how") or "")}'
                    + (f" (the first {extra['tried']} of {extra['found']} addresses)"
                       if (extra.get("found") or 0) > (extra.get("tried") or extra.get("found") or 0) else "")
                    + "</span></div>", unsafe_allow_html=True)
        import pdf_report, pdf_schema  # here, not at the top: pdf_schema imports this module
        pdf_report.download_button(lambda: pdf_schema.build_site(record), pdf_schema.site_file_name(record),
                                   key=f"pdf-{ctx}-{record['key']}",
                                   help_text="A client-ready PDF: the schema types across the site and every page "
                                             "checked, in the Intrycks look.")
    with st.container(key=f"kpis-schema-site-{ctx}"):
        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Pages checked", s["read"], help=f"{s['unread']} couldn't be read" if s["unread"] else None)
        c2.metric("With structured data", f"{s['with_schema']} of {s['read']}")
        c3.metric("Schema types", len(s["types"]), help="Types used as items of their own on at least one page")
        c4.metric("Errors", s["errors"])
        c5.metric("Warnings", s["warnings"])

    types = schema_site.type_rows(record)
    with ui.card(f"schema-site-types-{ctx}"):
        ui.card_title("Schema types across the site", "Each type and the pages using it, as an item of its own or "
                                                      "inside another item (an Organization inside a WebSite, say).")
        if types:
            table = pd.DataFrame([{**{k: v for k, v in r.items() if k != "On"},
                                   "Pages using it": ", ".join(u.split("/", 3)[-1] or "home" for u in r["On"][:4])
                                   + (f" and {len(r['On']) - 4} more" if len(r["On"]) > 4 else "")} for r in types])
            st.dataframe(table, hide_index=True, width="stretch", key=f"schema-site-types-{ctx}-{record['key']}",
                         height=ui.table_height(len(table), 420),
                         column_config={"Share": st.column_config.ProgressColumn("Share of pages", min_value=0,
                                                                                 max_value=100, format="%.0f%%"),
                                        "Top level": st.column_config.NumberColumn(
                                            help="Pages where it's an item of its own, not only inside another"),
                                        "Pages using it": st.column_config.TextColumn(width="large")})
            ui.download(table, record, f"{ctx}-types", "schema-types")
        else:
            st.caption("None of the pages checked has structured data.")

    rows = schema_site.page_rows(record)
    with ui.card(f"schema-site-pages-{ctx}"):
        ui.card_title("Pages", "Tick a page to open its full check below.")
        table = pd.DataFrame(rows)
        event = st.dataframe(table, hide_index=True, width="stretch", key=f"schema-site-pages-{ctx}-{record['key']}",
                             on_select="rerun", selection_mode="single-row", height=ui.table_height(len(table), 520),
                             column_config={"Page": st.column_config.LinkColumn(width="large"),
                                            "Types": st.column_config.TextColumn(width="medium"),
                                            "Note": st.column_config.TextColumn(width="medium")})
        ui.download(table, record, f"{ctx}-pages", "schema-pages")
    picked = event.selection.rows if event and event.selection else []
    if picked:
        page = (record.get("pages") or [])[picked[0]]
        full = schema_site.page_record(page)
        if full:
            st.subheader(page["url"], anchor=False)
            render_report(full, f"{ctx}-page")
        elif page.get("error"):
            st.info(f"{page['url']} couldn't be read. {page['error']}", icon=":material/info:")
