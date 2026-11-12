"""Competitor screens: the competitors found, the sites left out and why, and tracking them for a client.

Used by the Competitors page, the Projects page (a client's Competitors tab), the Site audit and Saved reports.
The finding and scoring is in competitor_engine.py.
"""

import pandas as pd
import streamlit as st

import clients as cl
import competitor_engine as ce
import core
import renderers
import ui

MATCH_HELP = ("How closely the two sites' Google keywords line up: the keywords they share, measured against how "
              "many each site ranks for. A giant site scores low however many keywords it shares.")
VISIBILITY_HELP = ("Where they rank across these searches: first place scores 100%, tenth 10%, page two 5%. "
                   "Averaged over every search, so 100% means first for all of them.")


def clients_for(domain):
    """Projects clients whose domain is this one, by id."""
    return {pid: c for pid, c in cl.load().items() if domain and core.domain_matches(c["domain"], domain)}


def track(pid, domains):
    try:
        _, new = cl.add_competitors(pid, domains)
    except ValueError as err:
        core.queue_toast(str(err), ":material/error:")
        return
    name = cl.load()[pid]["name"]
    if new:
        core.queue_toast(f"{name} now tracks {', '.join(new)}. Their numbers fill in at the next refresh.",
                         ":material/group_add:")
    else:
        core.queue_toast(f"{name} already tracks {'that site' if len(domains) == 1 else 'those sites'}.",
                         ":material/info:")


def track_bar(picked, target, key, client_pid=None):
    """The bar under the tables for the ticked sites: track them as a client's competitors on the Projects page."""
    if not picked:
        return
    n = len(picked)
    with st.container(horizontal=True, vertical_alignment="center", key=f"compact-{key}"):
        st.markdown(f"**{n} selected**", width="content")
        if client_pid:
            client = cl.load().get(client_pid)
            if client:
                st.button(f"Track {'it' if n == 1 else 'them'} for {client['name']}", key=f"{key}-track",
                          type="primary", icon=":material/group_add:", on_click=track, args=(client_pid, picked),
                          help=f"Their domain rank, links, traffic and keywords show next to the client's, up to "
                               f"{cl.MAX_COMPETITORS} competitors.")
            return
        everyone = cl.load()
        if not everyone:
            st.caption("Add the client on the Projects page to track competitors for it.")
            return
        matching = list(clients_for(target))
        with st.popover("Track for a client", icon=":material/group_add:", key=f"{key}-pop"):
            ids = list(everyone)
            pid = st.selectbox("Client", ids, index=ids.index(matching[0]) if matching else 0, key=f"{key}-client",
                               format_func=lambda i: f"{everyone[i]['name']} ({everyone[i]['domain']})")
            have = everyone[pid].get("competitors") or []
            st.caption(f"Tracks {len(have)} of {cl.MAX_COMPETITORS}" + (f": {', '.join(have)}." if have else "."))
            st.button(f"Track {n} for {everyone[pid]['name']}", key=f"{key}-track", type="primary",
                      icon=":material/group_add:", on_click=track, args=(pid, picked))


def table(df, key, config, selectable, height_most=520):
    event = st.dataframe(df, hide_index=True, width="stretch", column_config=config, key=key,
                         height=ui.table_height(len(df), height_most),
                         on_select="rerun" if selectable else "ignore", selection_mode="multi-row")
    if selectable and event and event.selection and event.selection.rows:
        return [df.iloc[i][df.columns[0]] for i in event.selection.rows]
    return []


def left_out(rows, key, selectable, columns):
    """The sites left out, with the reason, in a closed expander. Returns the ticked ones."""
    if not rows:
        return []
    kinds = sorted({r["why"].split(":")[0] for r in rows})
    with st.expander(f"Left out ({len(rows)}): " + ", ".join(k[0].lower() + k[1:] for k in kinds[:3])
                     + (" and more" if len(kinds) > 3 else "")):
        st.caption("Not counted as competitors, for the reason given. Tick one to compare or track it anyway.")
        df = pd.DataFrame([{"Site": r["domain"], "Why it's left out": r["why"], **columns(r)} for r in rows])
        return table(df, key, {"Site": st.column_config.TextColumn(width="medium"),
                               "Why it's left out": st.column_config.TextColumn(width="large"),
                               "Shared keywords": st.column_config.NumberColumn(format="localized"),
                               "Their keywords": st.column_config.NumberColumn(format="localized"),
                               "Visibility": st.column_config.NumberColumn(format="%.0f%%")}, selectable, 360)


def overlap_view(found, record, ctx, selectable, intro):
    target, client = found["target"], found["client_keywords"]
    where = "across the five markets" if found["markets"] > 1 else "in this country"
    if client and client < ce.THIN:
        st.info(f"{target} ranks for only {ce.plural(client, 'keyword')} {where}, so shared keywords say little about "
                "who competes with it. Try Keywords you choose, with the services or topics the client wants to rank "
                "for, or Local.", icon=":material/info:")
    picked = []
    if found["kept"]:
        best = max(r["match"] for r in found["kept"]) or 1
        df = pd.DataFrame([{
            "Competitor": r["domain"], "Match": round(r["match"], 2), "Shared keywords": r["shared"],
            "Of the client's": round(r["share_of_client"]), "Their top 20": r["top20"] if r["top20_known"] else None,
            "Their keywords": r["theirs"], "Their traffic": round(r["traffic"])} for r in found["kept"]])
        st.caption(f"{intro} {ce.plural(len(df), 'competitor')}, closest match first. {target} ranks for "
                   f"{core.fmt_int(client)}{' or more' if found['estimated'] else ''} keywords {where}.")
        picked += table(df, f"{ctx}-{record['key']}-kept", {
            "Competitor": st.column_config.TextColumn(width="medium"),
            "Match": st.column_config.ProgressColumn(min_value=0, max_value=best, format="%.1f%%", help=MATCH_HELP),
            "Shared keywords": st.column_config.NumberColumn(format="localized",
                                                             help="Google keywords both sites rank for (organic)"),
            "Of the client's": st.column_config.NumberColumn(format="%d%%",
                                                             help="Shared keywords as a share of all the client's"),
            "Their top 20": st.column_config.NumberColumn(format="localized",
                                                          help="Shared keywords where they're on Google's first two pages"),
            "Their keywords": st.column_config.NumberColumn(format="localized", help="Every keyword they rank for"),
            "Their traffic": st.column_config.NumberColumn(format="localized", help="Estimated monthly organic visits"),
        }, selectable)
        ui.download(df, record, ctx, f"competitors-{target}")
    else:
        st.caption(intro)
        ui.empty_state("No close competitors found",
                       "Every site that shares keywords with this one is a directory, a giant site or a weak match. "
                       "They're listed below. Try Keywords you choose, or Local.", icon="group_off")
    picked += left_out(found["left"], f"{ctx}-{record['key']}-left", selectable,
                       lambda r: {"Shared keywords": r["shared"], "Their keywords": r["theirs"]})
    return target, picked


def visibility_view(found, record, ctx, selectable, intro):
    target, n, me = found["target"], found["searches"], found["client"]
    if not n:
        st.caption(intro)
        ui.empty_state("No results to compare", "None of the searches came back. Try again, or check the keywords.",
                       icon="search_off")
        return target, []
    mine = (f"{target}: in the top 10 for {me['top10']} of {ce.plural(n, 'search', 'searches')}, "
            f"visibility {me['visibility']:.0f}%")
    if found["pack_known"]:
        mine += f", in the map pack for {me['pack']}" if me["pack"] else ", not in the map pack"
    picked = []
    if found["kept"]:
        best = max(r["visibility"] for r in found["kept"]) or 1
        rows = [{"Competitor": r["domain"], "Visibility": round(r["visibility"], 1), "Top 10": r["top10"],
                 "Top 20": r["top20"], "Avg position": round(r["avg_position"], 1) if r["avg_position"] else None,
                 "Best": r["best"], **({"Map pack": r["pack"]} if found["pack_known"] else {}),
                 "Ranks for": sorted(set(r["keywords"]))} for r in found["kept"]]
        df = pd.DataFrame(rows)
        for col in ("Avg position", "Best"):  # blank, not the word None, for a business seen only in the map pack
            df[col] = pd.to_numeric(df[col], errors="coerce")
        st.caption(f"{intro} {mine}. {ce.plural(len(df), 'competitor')}, most visible first.")
        picked += table(df, f"{ctx}-{record['key']}-vis", {
            "Competitor": st.column_config.TextColumn(width="medium"),
            "Visibility": st.column_config.ProgressColumn(min_value=0, max_value=best, format="%.0f%%",
                                                          help=VISIBILITY_HELP),
            "Top 10": st.column_config.NumberColumn(help="Searches where they're on the first page"),
            "Top 20": st.column_config.NumberColumn(help="Searches where they're on the first two pages"),
            "Avg position": st.column_config.NumberColumn(format="%.1f", help="Where they usually rank, when they do"),
            "Best": st.column_config.NumberColumn(help="Their best position"),
            "Map pack": st.column_config.NumberColumn(help="Searches where they're in Google's map pack"),
            "Ranks for": st.column_config.ListColumn(width="large"),
        }, selectable)
        ui.download(df, record, ctx, f"competitors-{target}")
    else:
        st.caption(f"{intro} {mine}.")
        ui.empty_state("No competitors in these results",
                       "Every site that showed up is a directory or a one-off. They're listed below.", icon="group_off")
    if found["pack_only"]:
        with st.expander(f"Map pack businesses without a website ({len(found['pack_only'])})"):
            st.dataframe(pd.DataFrame([{"Business": name, "Map pack": count} for name, count in found["pack_only"]]),
                         hide_index=True, width="stretch", key=f"{ctx}-{record['key']}-packonly",
                         height=ui.table_height(len(found["pack_only"]), 320))
    picked += left_out(found["left"], f"{ctx}-{record['key']}-left", selectable,
                       lambda r: {"Top 10": r["top10"], "Visibility": round(r["visibility"], 1)})
    return target, picked


def render(record, ctx, how=None, selectable=False, client_pid=None):
    """Any competitor record. Returns the ticked sites, after offering to track them for a client."""
    if record.get("created"):  # a search of its own (a Site audit's competitors are in the audit's own PDF)
        import pdf_competitors, pdf_report  # here, not at the top: only needed once a result is shown
        pdf_report.download_button(lambda: pdf_competitors.build(record), pdf_competitors.file_name(record),
                                   key=f"pdf-{ctx}-{record['key']}",
                                   help_text="A client-ready PDF of these competitors, in the Intrycks look, with the "
                                             "sites left out and why. Costs aren't in it.")
    for problem in record.get("problems") or []:
        st.caption(f"One market didn't load: {problem}")
    if record.get("module") == "competitors" and renderers.organic_only(record) is False:
        st.caption(renderers.OLD_COPY)
    found = ce.analyse(record)
    view = overlap_view if ce.kind_of(record) == "overlap" else visibility_view
    target, picked = view(found, record, ctx, selectable, ce.describe(record))
    if selectable:
        track_bar(picked, target, f"{ctx}-{record['key']}", client_pid)
    return picked


def render_saved(record, ctx, how=None):
    """For Saved reports: the same tables, to read and tick."""
    render(record, ctx, how, selectable=True)
