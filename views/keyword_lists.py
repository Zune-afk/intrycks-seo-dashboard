import pandas as pd
import streamlit as st

import core
import keyword_lists as kl
import renderers
import ui

ui.page_header("Keyword lists", section="Library", show_market=False,
               subtitle="Keywords you've picked from any report, kept by list. Opening, editing and exporting a list is free.")

lists = kl.load()
if not lists:
    ui.empty_state(
        icon="playlist_add", title="No keyword lists yet",
        text="Tick keywords in any keyword table, then press Add to keyword list. One list per client or topic works well.",
        steps=[
            ("Pick keywords", "Tick rows in Keyword explorer, a keyword gap, or the Keywords tab of a site audit."),
            ("Add them to a list", "Start a new list or add to one you have. Keywords already there get the newer numbers."),
            ("Use the list", "Check any keyword in the SERP checker, or download the list as a CSV."),
        ])
    st.page_link("views/keywords.py", label="Go to Keyword explorer", icon=":material/arrow_forward:")
    st.stop()


def remove_picked(name, rows):
    removed = kl.remove(name, rows)
    core.queue_toast(f"Removed {removed} from {name}.", ":material/playlist_remove:")


def rename_list(old):
    try:
        st.session_state.kl_pick = kl.rename(old, st.session_state.get("kl_newname"))
        st.session_state.pop("kl_newname", None)
    except ValueError as err:
        core.queue_toast(str(err), ":material/error:")


def delete_list(name):
    kl.delete(name)
    st.session_state.pop("kl_pick", None)
    st.session_state.pop("kl_sure", None)
    core.queue_toast(f"Deleted the list {name}.", ":material/delete:")


names = sorted(lists, key=str.lower)
if st.session_state.get("kl_pick") not in names:
    st.session_state.kl_pick = names[0]
top, manage = st.columns([4, 1.2], vertical_alignment="bottom")
name = top.selectbox("Keyword list", names, key="kl_pick",
                     format_func=lambda n: f"{n} ({core.fmt_int(len(lists[n]['keywords']))} keyword"
                                           f"{'' if len(lists[n]['keywords']) == 1 else 's'})")
with manage.popover("Manage list", icon=":material/settings:", width="stretch"):
    st.text_input("New name", key="kl_newname", placeholder=name)
    st.button("Rename", key="kl_rename", on_click=rename_list, args=(name,), icon=":material/edit:")
    st.divider()
    sure = st.checkbox("Yes, delete this list", key="kl_sure")
    st.button("Delete list", key="kl_delete", on_click=delete_list, args=(name,), disabled=not sure,
              icon=":material/delete:")

rows = lists[name]["keywords"]
if not rows:
    ui.empty_state("This list is empty", "Tick keywords in any keyword table and add them to this list.",
                   icon="playlist_add")
    st.stop()

df = pd.DataFrame(rows)
for col in kl.FIELDS + ["Country", "Language", "Data", "Source", "Added"]:
    if col not in df.columns:
        df[col] = None
volume = pd.to_numeric(df["Volume"], errors="coerce")
kd = pd.to_numeric(df["KD"], errors="coerce")
with st.container(key="kpis-kl"):
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Keywords", core.fmt_int(len(df)))
    k2.metric("Total monthly volume", core.fmt_compact(volume.sum()))
    k3.metric("Average KD", "n/a" if kd.dropna().empty else f"{kd.mean():.0f}",
              help=None if kd.dropna().empty else f"{ui.kd_band(kd.mean())[0]} on average")
    k4.metric("Last changed", core.format_date(lists[name].get("updated")).split(",")[0])

with ui.card("kl-table"):
    sandbox = int((df["Data"] == "Sandbox").sum())
    if sandbox:
        st.caption(f"{sandbox} of these keywords came from Sandbox sample data, so their numbers are made up.")
    split = int(df["Google volume"].notna().sum())
    if split and split < len(df):
        older = len(df) - split
        st.caption(f"{older} of these keywords {'was' if older == 1 else 'were'} added without split volumes, so "
                   f"{'its' if older == 1 else 'their'} Volume is Google Ads' grouped figure, which counts every close "
                   f"variant's searches. Add {'it' if older == 1 else 'them'} again from a new search to update it.")
    columns = [c for c in kl.FIELDS + ["Country", "Data", "Source", "Added"] if c != "Google volume" or split]
    export = df[columns]
    config = renderers.keyword_config({
        "Country": st.column_config.TextColumn(width="medium"),
        "Data": st.column_config.TextColumn(width="small", help="Live data, or made-up Sandbox sample data"),
        "Source": st.column_config.TextColumn("From", width="medium", help="The report the keyword was added from"),
        "Added": st.column_config.TextColumn(width="small"),
    })
    event = st.dataframe(renderers.styled_keywords(export), key=f"kl-{core.slug(name)}", hide_index=True,
                         column_config=config, width="stretch", height=ui.table_height(len(export), 560),
                         on_select="rerun", selection_mode="multi-row")
    picked = df.iloc[event.selection.rows if event and event.selection else []]  # all fields, shown or not
    with st.container(horizontal=True, vertical_alignment="center"):
        if picked.empty:
            st.caption("Tick keywords to check one in the SERP checker or take them out of the list.")
        else:
            st.markdown(f"**{len(picked)} selected**", width="content")
            if len(picked) == 1:
                one = picked.iloc[0]
                st.button("Check in SERP checker", key="kl_serp", icon=":material/travel_explore:",
                          on_click=renderers.open_in_serp, args=(one["Keyword"], one["Country"], one["Language"], None))
            st.button(f"Remove {len(picked)} from list", key="kl_remove", icon=":material/playlist_remove:",
                      on_click=remove_picked, args=(name, picked.to_dict("records")))
        ui.download(export, {"key": "list-" + core.slug(name)}, "kl", f"keyword-list-{name}")
