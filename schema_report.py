"""Screens for a Schema check. Used by the Schema checker page and the Saved reports library."""

import html

import pandas as pd
import streamlit as st

import schema_check as sc
import tech_audit as ta
import ui
from tech_report import tile

LEVEL_COLOR = {sc.ERROR: ta.SEVERITY_COLOR["High"], sc.WARNING: ta.SEVERITY_COLOR["Medium"]}
LEVEL_BADGE = {sc.ERROR: "red", sc.WARNING: "orange"}


def schema_page(name):
    return "https:" + "/" * 2 + "schema.org/" + name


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

    tiles = [tile("Schema items", s["items"], ", ".join(f"{n} {f}" for f, n in s["formats"].items() if n) or "none found"),
             tile("Types", len(s["types"]), f"{len(s['all_types'])} counting nested items"),
             tile("Errors", s["errors"], "don't follow schema.org", LEVEL_COLOR[sc.ERROR] if s["errors"] else None),
             tile("Warnings", s["warnings"], "worth a look", LEVEL_COLOR[sc.WARNING] if s["warnings"] else None)]
    st.markdown(f'<div class="tiles">{"".join(tiles)}</div>', unsafe_allow_html=True)

    if not items and not record.get("page_issues"):
        ui.empty_state("No structured data found", "The page's code has no JSON-LD, Microdata or RDFa. Structured data "
                       "added by JavaScript after the page loads isn't in the code, so it can't be seen here.",
                       icon="data_object")
        return
    issues = [i for it in items for i in it["issues"]] + (record.get("page_issues") or [])
    tabs_card = ui.card(f"schema-tabs-{ctx}")
    tabs_card.__enter__()
    tabs = st.tabs([f"Items ({len(items)})", f"Errors and warnings ({len(issues)})", f"Types ({len(s['all_types'])})",
                    "About this check"])
    with tabs[0]:
        items_tab(record, ctx, items)
    with tabs[1]:
        issues_tab(record, ctx, issues)
    with tabs[2]:
        types_tab(record, ctx, items)
    with tabs[3]:
        about_tab(record)
    tabs_card.__exit__(None, None, None)


def counts(item):
    return (len([i for i in item["issues"] if i["Severity"] == sc.ERROR]),
            len([i for i in item["issues"] if i["Severity"] == sc.WARNING]))


def items_tab(record, ctx, items):
    if not items:
        st.caption("No item could be read. See Errors and warnings.")
        return
    table = pd.DataFrame([{"#": it["n"], "Format": it["format"], "Type": ", ".join(it["types"]),
                           "Nested items": sorted(set(it["nested"])), "Line": it["line"],
                           "Errors": counts(it)[0], "Warnings": counts(it)[1],
                           "Checked": "Yes" if it["vocab"] == "schema" else "Not schema.org"} for it in items])
    st.dataframe(table, hide_index=True, width="stretch", key=f"{ctx}-{record['key']}-schemaitems",
                 height=min(42 + 35 * len(table), 420),
                 column_config={"#": st.column_config.NumberColumn(width="small"),
                                "Nested items": st.column_config.ListColumn(width="large"),
                                "Line": st.column_config.NumberColumn(width="small", help="Line in the page's code"),
                                "Errors": st.column_config.NumberColumn(width="small"),
                                "Warnings": st.column_config.NumberColumn(width="small")})
    st.markdown("**Each item**")
    for it in items:
        errors, warnings = counts(it)
        badges = (f":red-badge[{errors} error{'s' if errors != 1 else ''}] " if errors else "") + (
            f":orange-badge[{warnings} warning{'s' if warnings != 1 else ''}] " if warnings else "") + (
            ":green-badge[No issues] " if it["vocab"] == "schema" and not errors and not warnings else "") + (
            ":gray-badge[Not schema.org] " if it["vocab"] != "schema" else "")
        with st.expander(f"{badges}{it['n']}. {', '.join(it['types'])} ({it['format']}, line {it['line']})"):
            if it["vocab"] == "other":
                st.caption("This item uses another vocabulary, not schema.org, so it isn't checked.")
            if it["issues"]:
                issue_table(pd.DataFrame(it["issues"]), f"{ctx}-{record['key']}-schemaiss-{it['n']}")
            if it["rows"]:
                st.dataframe(pd.DataFrame(it["rows"]), hide_index=True, width="stretch",
                             key=f"{ctx}-{record['key']}-schemarows-{it['n']}", height=min(42 + 35 * len(it["rows"]), 420),
                             column_config={"Property": st.column_config.TextColumn(width="medium"),
                                            "Value": st.column_config.TextColumn(width="large")})
            else:
                st.caption("No properties.")
            if it.get("code"):
                st.code(it["code"], language="json", height=min(40 + 20 * it["code"].count("\n"), 360))


def issue_table(df, key, tallest=420):
    styled = df.style.map(lambda v: f"color: {LEVEL_COLOR[v]}; font-weight: 600" if v in LEVEL_COLOR else "",
                          subset=["Severity"])
    st.dataframe(styled, hide_index=True, width="stretch", key=key, height=min(42 + 35 * len(df), tallest),
                 column_config={"Severity": st.column_config.TextColumn(width="small"),
                                "Where": st.column_config.TextColumn(width="medium"),
                                "Message": st.column_config.TextColumn(width="large")})


def issues_tab(record, ctx, issues):
    if not issues:
        st.markdown(":green-badge[No issues] Every type, property and value follows schema.org's definitions.")
        return
    order = {sc.ERROR: 0, sc.WARNING: 1}
    df = pd.DataFrame(sorted(issues, key=lambda i: order[i["Severity"]]))
    st.caption("Errors: terms schema.org doesn't have, properties used on a type they don't belong to, and code that "
               "can't be read. Warnings: values not written the way schema.org expects, items of a type the property "
               "doesn't expect, and pending, retired or replaced terms.")
    issue_table(df, f"{ctx}-{record['key']}-schemaissues", tallest=640)
    ui.download(df, record, f"{ctx}-schemaissues", f"schema-issues-{(record.get('extra') or {}).get('url') or 'code'}",
                label="Download errors and warnings")


def types_tab(record, ctx, items):
    rows = {}
    for it in items:
        if it["vocab"] != "schema":
            continue
        for t in it["types"]:
            rows.setdefault(t, {"Top level": 0, "Nested": 0})["Top level"] += 1
        for t in it["nested"]:
            rows.setdefault(t, {"Top level": 0, "Nested": 0})["Nested"] += 1
    if not rows:
        st.caption("No schema.org types on this page.")
        return
    known = sc.vocab()["types"]
    df = pd.DataFrame([{"Type": t, **n, "On schema.org": schema_page(t) if t in known else None}
                       for t, n in sorted(rows.items(), key=lambda kv: (-kv[1]["Top level"], kv[0]))])
    st.dataframe(df, hide_index=True, width="stretch", key=f"{ctx}-{record['key']}-schematypes",
                 column_config={"On schema.org": st.column_config.LinkColumn(display_text="Definition", width="small",
                                                                             help="Empty: not a schema.org type")})


def about_tab(record):
    extra = record.get("extra") or {}
    st.markdown(f"**Rules.** Checked against schema.org {extra.get('vocab')}, schema.org's own list of types, "
                "properties and allowed values: every type and property is a schema.org term, each property belongs "
                "to the type it's used on, nested items are of a type the property expects, and dates, times, numbers, "
                "true or false values and set values (like Monday or InStock) are written the way schema.org expects.")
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
