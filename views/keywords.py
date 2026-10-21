import streamlit as st

import core
import keyword_engine as ke
import renderers
import ui

EXAMPLES = ["teeth whitening", "emergency dentist", "personal injury lawyer", "pallet racking", "asphalt paving"]

ke.init_filter_state()
st.session_state.kwf_questions = False  # the Questions filter was removed from the interface
st.session_state.setdefault("kw_report", "Matching terms")
st.session_state.setdefault("kw_sort", "Highest volume")
st.session_state.setdefault("kw_rows", 50)
st.session_state.setdefault("kw_split", True)

ui.page_header("Keyword explorer", section="Research",
               subtitle="Find keyword ideas from a seed keyword, then narrow them down with filters.")
m = core.market()


def clear_link(name):
    st.button("Clear", key=f"fclear_{name}", on_click=ke.clear_filter, args=(name,), type="tertiary",
              icon=":material/close:", disabled=not labels[name][1])


def use_example(text):
    st.session_state.kw_query = text


def current_settings():
    report = st.session_state.get("kw_report") or "Matching terms"
    raw = st.session_state.get("kw_query") or ""
    seeds = [s.strip() for s in raw.replace("\n", ",").split(",") if s.strip()]
    return {
        "report": report,
        "seeds": seeds,
        "sort": st.session_state.get("kw_sort") or "Highest volume",
        "rows": int(st.session_state.get("kw_rows") or 50),
        "hide_variants": bool(st.session_state.get("kw_variants")),
        "serp_info": bool(st.session_state.get("kw_serpinfo")),
        "split": bool(st.session_state.get("kw_split")),
        "country": m["country"],
        "language": m["language"],
    }


def run_search():
    settings = current_settings()
    spec = ke.current_spec()
    if not settings["seeds"]:
        st.session_state.error_kw = "Type a seed keyword first."
        st.session_state.pop("record_kw", None)
        return
    path, task, sent, local_only = ke.build_task(settings["report"], settings["seeds"], settings, spec, m)
    endpoint = ke.REPORTS[settings["report"]]["endpoint"]
    seed_label = ", ".join(settings["seeds"][:3]) if endpoint == "ideas" else settings["seeds"][0]
    core.execute("kw", "keywords", f"{settings['report']}: {seed_label} ({m['country']})", path, [task],
                 extra={"spec": spec, "settings": settings, "sent": sent, "local_only": local_only},
                 estimate=core.labs_estimate(settings["rows"]) * (2 if settings["split"] else 1))


# Search panel ------------------------------------------------------------------
with st.container(key="hero-kw"):
    with st.form("kw_form", border=False, enter_to_submit=True):
        with st.container(horizontal=True, vertical_alignment="bottom"):
            st.text_input("Seed keyword", key="kw_query", persist_state="session",
                         placeholder="Enter a seed keyword, like teeth whitening", label_visibility="collapsed")
            searched = st.form_submit_button("Search", type="primary", icon=":material/search:", width="content")
    with st.container(horizontal=True, vertical_alignment="center", horizontal_alignment="distribute"):
        st.segmented_control("Report", list(ke.REPORTS), key="kw_report", required=True,
                             label_visibility="collapsed", persist_state="session")
        with st.popover("Search options", icon=":material/tune:", width="content"):
            st.selectbox("Sort results by", list(ke.SORTS), key="kw_sort", persist_state="session",
                         help="Decides which keywords DataForSEO sends first.")
            st.slider("Keywords to load", 10, 200, step=10, key="kw_rows", persist_state="session",
                      help="You pay for each keyword returned, so start small.")
            st.checkbox("Hide close variants", key="kw_variants", persist_state="session",
                        help="Keeps one keyword from each group of near-identical ones, like plurals.")
            st.checkbox("Split grouped volumes (double cost)", key="kw_split", persist_state="session",
                        help="Google Ads gives every close variant of a keyword (painting interior, interior-painting) "
                             "the whole group's searches, so volumes look too high. This asks DataForSEO for each "
                             "keyword's own share, closer to Semrush and Ahrefs. It doubles the cost of a search "
                             "(50 keywords: $0.036 instead of $0.018).")
            st.checkbox("Load SERP features", key="kw_serpinfo", persist_state="session",
                        help="Adds a SERP features column. Turns on by itself when you filter by SERP features.")
    ui.hint(ke.REPORTS[st.session_state.get("kw_report") or "Matching terms"]["help"])

if searched:
    run_search()

# Filter bar ------------------------------------------------------------------
spec = ke.current_spec()
labels = ke.filter_labels(spec)
active_keys = [name for name, (_, on) in labels.items() if on]

with ui.card("kw-filters"), st.container(horizontal=True, key="filterbar", vertical_alignment="center"):
    with st.popover("Presets", icon=":material/bolt:", key="pop_presets", on_change="rerun"):
        st.caption("One click sets a group of filters. It replaces the filters you have now.")
        for name, preset in ke.PRESETS.items():
            st.button(name, key=f"preset_{name}", on_click=ke.apply_preset, args=(name,), type="tertiary",
                      width="stretch")
            st.markdown(f'<p class="preset-help">{preset["help"]}</p>', unsafe_allow_html=True)
    with st.popover(labels["intent"][0], key="pop_intent", on_change="rerun"):
        st.pills("Search intent", ke.INTENTS, selection_mode="multi", key="kwf_intents", persist_state="session")
        st.checkbox("Count secondary intent too", key="kwf_secondary", persist_state="session",
                    help="Also match keywords where this is a secondary intent, not just the main one.")
        clear_link("intent")
    with st.popover(labels["volume"][0], key="pop_volume", on_change="rerun"):
        current = (spec["vol_min"], spec["vol_max"])
        for text, lo, hi in ke.VOLUME_PRESETS:
            st.button(text, key=f"fpreset_vol_{lo}", on_click=ke.set_range,
                      args=("kwf_vol_min", "kwf_vol_max", lo, hi, "pop_volume"), type="tertiary",
                      icon=":material/check:" if current == (lo, hi) else None)
        st.caption("Custom range")
        a, b2 = st.columns(2)
        a.number_input("Volume from", min_value=0, step=10, key="kwf_vol_min", placeholder="From",
                       label_visibility="collapsed", persist_state="session")
        b2.number_input("Volume to", min_value=0, step=10, key="kwf_vol_max", placeholder="To",
                        label_visibility="collapsed", persist_state="session")
        clear_link("volume")
    with st.popover(labels["kd"][0], key="pop_kd", on_change="rerun"):
        current = tuple(st.session_state.get("kwf_kd") or (0, 100))
        for lo, hi, name, color in reversed(ui.KD_BANDS):
            st.button(f"{name}, {lo} to {hi}%", key=f"fpreset_kd_{lo}", on_click=ke.set_kd, args=(lo, hi),
                      type="tertiary", icon=":material/check:" if current == (lo, hi) else None)
        st.caption("Custom range")
        st.slider("Keyword difficulty", 0, 100, key="kwf_kd", persist_state="session", label_visibility="collapsed")
        clear_link("kd")
    with st.popover(labels["cpc"][0], key="pop_cpc", on_change="rerun"):
        a, b2 = st.columns(2)
        a.number_input("CPC from ($)", min_value=0.0, step=0.5, format="%.2f", key="kwf_cpc_min", placeholder="From",
                       persist_state="session")
        b2.number_input("CPC to ($)", min_value=0.0, step=0.5, format="%.2f", key="kwf_cpc_max", placeholder="To",
                        persist_state="session")
        clear_link("cpc")
    with st.popover(labels["words"][0], key="pop_words", on_change="rerun"):
        st.slider("Word count", 1, 10, key="kwf_words", persist_state="session", help="10 means 10 or more words.")
        clear_link("words")
    with st.popover(labels["include"][0], key="pop_include", on_change="rerun"):
        st.text_input("Include words", key="kwf_include", placeholder="cost, price", persist_state="session",
                      help="Separate words or phrases with commas. Matches whole words only.")
        st.radio("Match", ["Any word", "All words"], horizontal=True, key="kwf_include_mode",
                 persist_state="session")
        clear_link("include")
    with st.popover(labels["exclude"][0], key="pop_exclude", on_change="rerun"):
        st.text_input("Exclude words", key="kwf_exclude", placeholder="free, jobs", persist_state="session",
                      help="Separate words or phrases with commas. Matches whole words only.")
        clear_link("exclude")
    with st.popover(labels["serp"][0], key="pop_serp", on_change="rerun"):
        st.multiselect("SERP features", list(ke.SERP_FILTER_OPTIONS), key="kwf_serp", placeholder="Pick features",
                       persist_state="session")
        st.radio("Keep keywords whose results page", ["Has any", "Has all", "Has none"], horizontal=True,
                 key="kwf_serp_mode", persist_state="session")
        clear_link("serp")
    with st.popover(labels["more"][0], key="pop_more", on_change="rerun"):
        st.pills("Google Ads competition", ["Low", "Medium", "High"], selection_mode="multi", key="kwf_comp",
                 persist_state="session")
        st.radio("Trend compared with last year", ["Any", "Growing", "Declining"], horizontal=True, key="kwf_trend",
                 persist_state="session")
        st.number_input("Top pages' referring domains, at most", min_value=0, step=5, key="kwf_rd_max",
                        placeholder="Any", persist_state="session",
                        help="Average referring domains of the pages ranking now. Lower usually means easier to rank.")
        st.checkbox("Hide keywords in another language", key="kwf_hide_lang", persist_state="session")
        clear_link("more")
    if active_keys or spec["questions"]:
        st.button("", key="kwf_clear", on_click=ke.reset_filters, type="tertiary", icon=":material/filter_alt_off:",
                  help="Clear all filters")

# Highlight filters that are on, the way Ahrefs does.
if active_keys:
    selectors = ", ".join(f".st-key-pop_{k} button" for k in active_keys)
    st.markdown(f"<style>{selectors} {{background: {ui.ACCENT_SOFT} !important; border-color: {ui.ACCENT} !important;}}"
                f"{', '.join(f'.st-key-pop_{k} button p' for k in active_keys)} {{color: {ui.ACCENT_HOVER}; font-weight: 600;}}</style>",
                unsafe_allow_html=True)

# Results -----------------------------------------------------------------------
ui.show_error("kw")
record = st.session_state.get("record_kw")
settings = current_settings()

if not record:
    st.markdown("")
    with ui.card("empty-kw"):
        st.markdown("#### :material/manage_search: Start with a seed keyword")
        st.markdown('<p class="page-sub" style="margin:0">Type a keyword above and press Search, or try one of these. '
                    "Filters you set first are sent with the search, so you only pay for keywords that match.</p>",
                    unsafe_allow_html=True)
        with st.container(horizontal=True, key="examples"):
            for ex in EXAMPLES:
                st.button(ex, key=f"ex_{ex}", on_click=use_example, args=(ex,))
        st.markdown(
            '<div class="steps">'
            '<div class="step"><b>1. Pick a report</b><span>Matching terms, Exact match, Related searches or Topic ideas.</span></div>'
            '<div class="step"><b>2. Set filters</b><span>Intent, volume, KD and more, or start from a preset like Quick wins.</span></div>'
            '<div class="step"><b>3. Refine for free</b><span>After a search, changing filters updates the table instantly at no cost.</span></div>'
            "</div>", unsafe_allow_html=True)
else:
    extra = record.get("extra") or {}
    how = st.session_state.get("how_kw", record.get("mode"))
    ui.status_line(record, how, extra_text=record.get("label", ""))
    changed_filters = extra.get("spec") is not None and extra.get("spec") != spec
    changed_settings = extra.get("settings") is not None and extra.get("settings") != settings
    if changed_filters or changed_settings:
        with ui.card("changed"):
            n1, n2 = st.columns([5, 1.3], vertical_alignment="center")
            if changed_filters:
                n1.markdown(":material/info: **Filters changed.** The table is filtered from the keywords already "
                            "loaded. Search again to pull matches from DataForSEO's full database.")
            else:
                n1.markdown(":material/info: **Search settings changed.** Search again to use them.")
            if n2.button("Search again", key="kw_again", type="primary", width="stretch", icon=":material/refresh:"):
                run_search()
                st.rerun()
    if extra.get("local_only"):
        st.caption("Applied to the loaded keywords only: " + ", ".join(extra["local_only"]) +
                   ". DataForSEO takes up to 8 filter rules per search, and word count isn't available "
                   "for Related searches.")
    renderers.render_keywords(record, "kw", spec=spec, how=how)
