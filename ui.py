"""Design tokens, styles and shared page pieces."""

import html

import streamlit as st

import core

# Design tokens (Semrush Intergalactic light theme) ------------------------------
INK = "#191B23"
MUTED = "#6C6E79"
LINE = "#E0E1E9"
SERP_BLUE = "#2BB3FF"      # chart blue
ACTION_BLUE = "#008FF8"
LINK = "#006DCA"
CANVAS = "#F4F5F9"

# Keyword difficulty in six bands, Semrush style. Colour carries meaning only.
KD_BANDS = [
    (0, 14, "Very easy", "#009F81"),
    (15, 29, "Easy", "#59DDAA"),
    (30, 49, "Possible", "#FDC23C"),
    (50, 69, "Difficult", "#FF8C43"),
    (70, 84, "Hard", "#FF4953"),
    (85, 100, "Very hard", "#D1002F"),
]
KD_TINT = {"Very easy": "#C7F5DD", "Easy": "#DBFEE8", "Possible": "#FFF3D9", "Difficult": "#FFE6D3",
           "Hard": "#FFD7DF", "Very hard": "#FFAEB5"}

INTENT_COLORS = {
    "Informational": "#2BB3FF",
    "Navigational": "#AB6CFE",
    "Commercial": "#FDC23C",
    "Transactional": "#59DDAA",
}

CARD = "background:#FFFFFF;border-radius:6px;box-shadow:0 0 1px 0 rgba(25,27,35,.16),0 1px 2px 0 rgba(25,27,35,.12);"

CSS = """
<style>
html, body, [class*="st-"] {font-feature-settings: "cv11", "ss01";}
[data-testid="stAppViewContainer"], [data-testid="stMain"] {background: #F4F5F9;}
[data-testid="stHeader"] {background: transparent;}
[data-testid="stMainBlockContainer"] {padding: 1.4rem 2rem 3rem 2rem; max-width: 1440px;}
h1, h2, h3, h4 {color: #191B23; letter-spacing: -0.01em;}

/* Sidebar: dark navigation around a light work area, like Semrush's and Ahrefs' dark bars.
   Colours are Intergalactic's invert tokens: #191B23 background, #2B2E38 raised and active,
   #A9ABB6 and #C4C7CF hint text, #8ECDFF links, rgba(255,255,255,.1) hover. Base colours are in config.toml. */
[data-testid="stSidebar"] {border-right: none;}
[data-testid="stSidebarHeader"] {padding-bottom: 10px;}
[data-testid="stSidebarCollapseButton"] [data-testid="stIconMaterial"] {color: #A9ABB6;}
[data-testid="stNavSectionHeader"] {text-transform: uppercase; letter-spacing: 0.08em; font-size: 0.68rem; color: #8A8E9B; font-weight: 600; margin-top: 6px;}
[data-testid="stNavSectionHeader"] p {color: #8A8E9B;}
[data-testid="stSidebarNavLink"] {border-radius: 6px; margin: 1px 0; padding-top: 7px; padding-bottom: 7px;}
[data-testid="stSidebarNavLink"] p {color: #A9ABB6; font-weight: 500;}
[data-testid="stSidebarNavLink"] [data-testid="stIconMaterial"] {color: #8A8E9B;}
[data-testid="stSidebarNavLink"]:hover {background: rgba(255,255,255,.1);}
[data-testid="stSidebarNavLink"]:hover p, [data-testid="stSidebarNavLink"]:hover [data-testid="stIconMaterial"] {color: #FFFFFF;}
[data-testid="stSidebarNavLink"][aria-current="page"] {background: #2B2E38; box-shadow: inset 3px 0 0 #008FF8;}
[data-testid="stSidebarNavLink"][aria-current="page"] p {color: #FFFFFF; font-weight: 600;}
[data-testid="stSidebarNavLink"][aria-current="page"] [data-testid="stIconMaterial"] {color: #8ECDFF;}
[data-testid="stSidebarNavSeparator"] {border-color: #2B2E38;}
.st-key-side-balance-card, .side-card {background: #2B2E38; border-radius: 8px; padding: 10px 14px 16px 14px; margin-top: 8px; gap: 0.1rem;}
[data-testid="stMarkdownContainer"] p.side-label, .side-label {font-size: 0.68rem; color: #A9ABB6; margin: 0 0 4px 0; text-transform: uppercase; letter-spacing: 0.08em; font-weight: 600;}
.side-balance {font-size: 1.6rem; font-weight: 700; color: #FFFFFF; line-height: 1.15; font-feature-settings: "tnum";}
.side-balance.low {color: #FDC23C;}
[data-testid="stMarkdownContainer"] p.side-note, .side-note {font-size: 0.76rem; color: #A9ABB6; line-height: 1.45; margin: 2px 0 0 0;}
[data-testid="stMarkdownContainer"] p.side-note.warn, .side-note.warn {color: #FDC23C;}
.side-mode {padding: 8px 10px; border-radius: 6px; font-size: 0.76rem; line-height: 1.45; margin-top: 8px; background: rgba(255,255,255,.05); color: rgba(255,255,255,.8); border-left: 3px solid #2BB3FF;}
.side-mode.live {border-left-color: #FF642D;}
[data-testid="stSidebar"] button[data-testid="stBaseButton-tertiary"] {color: #8ECDFF; min-height: 1.5rem;}
[data-testid="stSidebar"] button[data-testid="stBaseButton-tertiary"]:hover {color: #FFFFFF;}

/* Page header */
.crumbs {font-size: 0.8rem; color: #6C6E79; margin: 0 0 2px 0;}
.crumbs b {color: #484A54; font-weight: 500;}
.crumbs i {font-style: normal; color: #A9ABB6; margin: 0 6px;}
[data-testid="stMarkdownContainer"] p.page-sub, .page-sub {color: #6C6E79; font-size: 0.93rem; margin: -0.5rem 0 0.9rem 0; max-width: 120ch;}

/* Cards: any container keyed card-*, hero-*, kpis-* */
[class*="st-key-card"], [class*="st-key-hero"], [class*="st-key-kpis"] {""" + "{CARD}" + """ padding: 16px 20px;}
[class*="st-key-hero"] {padding: 18px 20px 14px 20px;}
[class*="st-key-hero"] [data-testid="stTextInput"] input {font-size: 1rem; min-height: 2.6rem;}
[class*="st-key-hero"] [data-testid="stFormSubmitButton"] button {min-height: 2.6rem; font-weight: 600; background: #FF642D; border-color: #FF642D; color: #FFFFFF;}
[class*="st-key-hero"] [data-testid="stFormSubmitButton"] button:hover {background: #C33909; border-color: #C33909;}
[class*="st-key-hero"] [data-testid="stFormSubmitButton"] button:disabled {background: #FFDCA2; border-color: #FFDCA2;}
.card-title {font-size: 1rem; font-weight: 700; color: #191B23; margin: 0 0 2px 0;}
.card-sub {font-size: 0.8rem; color: #6C6E79; margin: 0 0 8px 0;}

/* Inputs: white with a grey border, like Semrush */
[data-testid="stMain"] [data-baseweb="input"], [data-testid="stMain"] [data-baseweb="base-input"],
[data-testid="stMain"] input, [data-testid="stMain"] textarea,
[data-testid="stMain"] [data-baseweb="select"] > div {background-color: #FFFFFF !important;}
[data-testid="stPopoverBody"] [data-baseweb="input"], [data-testid="stPopoverBody"] input,
[data-testid="stPopoverBody"] [data-baseweb="select"] > div {background-color: #FFFFFF !important;}

/* Buttons */
button[data-testid="stBaseButton-secondary"], [data-testid="stPopover"] button {background: #FFFFFF; border: 1px solid #C4C7CF; color: #191B23; min-height: 2.15rem;}
button[data-testid="stBaseButton-secondary"]:hover, [data-testid="stPopover"] button:hover {background: #F4F5F9; border-color: #A9ABB6; color: #191B23;}
button[data-testid="stBaseButton-tertiary"] {color: #006DCA;}
button[data-testid="stBaseButton-tertiary"]:hover {color: #044792;}

/* Filter bar */
.st-key-filterbar {gap: 0.4rem; flex-wrap: wrap;}
/* Filter buttons always size to their full label (Semrush: don't truncate filter names); they wrap instead */
.st-key-filterbar > div {flex: 0 0 auto !important; width: max-content !important; min-width: max-content !important; max-width: none !important;}
.st-key-filterbar [data-testid="stPopover"], .st-key-filterbar [data-testid="stPopover"] > div,
.st-key-filterbar [data-testid="stPopoverButton"] {width: max-content !important; min-width: 80px; max-width: none !important;}
.st-key-filterbar [data-testid="stPopoverButton"] [data-testid="stMarkdownContainer"] {overflow: visible !important; text-overflow: clip !important; max-width: none !important;}
.st-key-examples > div {flex: 0 0 auto !important; width: max-content !important; max-width: none !important;}
.st-key-examples [data-testid="stMarkdownContainer"] {overflow: visible !important; text-overflow: clip !important; max-width: none !important;}
.st-key-filterbar [data-testid="stPopover"] button {padding-left: 0.65rem; padding-right: 0.5rem; min-height: 2rem;}
.st-key-filterbar [data-testid="stPopover"] button p {font-size: 0.86rem; font-weight: 500;}
[class*="st-key-groups-"] [data-testid="stButtonGroup"] button {min-height: 1.75rem; padding: 0 0.6rem;}
[class*="st-key-groups-"] [data-testid="stButtonGroup"] button p {font-size: 0.8rem;}

/* Tabs, expanders, metrics, tables */
[data-baseweb="tab-list"] {gap: 1.2rem; border-bottom: 1px solid #E0E1E9;}
[data-baseweb="tab"] p {font-weight: 600; font-size: 0.93rem; color: #6C6E79;}
[data-baseweb="tab"][aria-selected="true"] p {color: #191B23;}
[data-testid="stExpander"] details {background: #FFFFFF; border: 1px solid #E0E1E9; border-radius: 6px;}
[data-testid="stExpander"] summary:hover {background: #F4F5F9;}
[data-testid="stMetricLabel"] p {color: #484A54; font-size: 0.86rem; font-weight: 500;}
[class*="st-key-kpis"] [data-testid="stColumn"] + [data-testid="stColumn"] {border-left: 1px solid #E0E1E9; padding-left: 24px;}
[data-testid="stMetricDelta"] {font-size: 0.86rem;}
[data-testid="stMetricValue"] {font-feature-settings: "tnum";}
[data-testid="stDataFrame"] {border-radius: 6px;}

/* Status, tags, stats */
.status-line {display: flex; flex-wrap: wrap; align-items: center; gap: 8px; color: #6C6E79; font-size: 0.86rem; margin: 0.1rem 0 0.7rem 0;}
.tag {display: inline-block; padding: 1px 8px; border-radius: 4px; font-size: 0.76rem; font-weight: 600; line-height: 1.6;}
.tag.live {background: #FFF3D9; color: #C33909;}
.tag.saved {background: #F4F5F9; color: #484A54; border: 1px solid #E0E1E9;}
.tag.sandbox {background: #E9F7FF; color: #006DCA;}
.tag.ok {background: #DBFEE8; color: #007C65;}
.kd-tag {display: inline-block; padding: 1px 7px; border-radius: 4px; font-size: 0.76rem; font-weight: 600;}
.hint, [data-testid="stMarkdownContainer"] p.hint {color: #6C6E79; font-size: 0.84rem; margin: 0.15rem 0 0 0;}
.statline {display: flex; flex-wrap: wrap; align-items: baseline; gap: 6px 28px; font-size: 0.86rem; color: #6C6E79; padding: 2px 0;}
.statline b {color: #191B23; font-size: 1.15rem; font-weight: 700; margin-right: 5px; font-feature-settings: "tnum";}
.estimate {background: #F4F5F9; border-radius: 6px; padding: 10px 14px; font-size: 0.88rem; margin-top: 6px;}

/* Seed keyword overview */
.seed {display: flex; flex-wrap: wrap; align-items: stretch; gap: 0; """ + "{CARD}" + """ margin: 2px 0 14px 0; overflow: hidden;}
.seed-name {flex-basis: 100%; font-weight: 700; font-size: 1.05rem; padding: 14px 20px 6px 20px;}
.seed-name span {font-weight: 400; color: #6C6E79; font-size: 0.82rem; margin-left: 8px;}
.seed-context {flex-basis: 100%; color: #6C6E79; font-size: 0.86rem; padding: 0 20px 8px 20px; margin-top: -4px;}
.seed-stat {display: flex; flex-direction: column; gap: 4px; padding: 6px 22px 16px 20px; border-right: 1px solid #E0E1E9; min-width: 120px;}
.seed-stat:last-child {border-right: none;}
.seed-stat small {color: #6C6E79; font-size: 0.8rem; font-weight: 500;}
.seed-stat strong {font-size: 1.6rem; font-weight: 700; line-height: 1.15; font-feature-settings: "tnum";}
.seed-stat .row {display: flex; align-items: center; gap: 8px; flex-wrap: wrap;}
.chip {display: inline-block; padding: 1px 8px; border-radius: 4px; font-size: 0.78rem; font-weight: 600; margin-right: 2px;}

/* Empty states (Semrush "Empty page": icon, title, description, action) */
[class*="st-key-card-empty"] h4, .st-key-card-empty-kw h4 {display: flex; align-items: center; gap: 10px; margin: 0 0 2px 0;}
[class*="st-key-card-empty"] h4 > span[data-heading-text] {display: inline-flex; align-items: center; gap: 10px;}
[class*="st-key-card-empty"] h4 span[role="img"] {vertical-align: middle; color: #008FF8; background: #E9F7FF; border-radius: 10px; padding: 7px; font-size: 1.5rem; line-height: 1; margin-right: 4px;}
[class*="st-key-card-empty"] [data-testid="stHeaderActionElements"] {display: none;}
[class*="st-key-card-empty"] p {color: #6C6E79;}
[class*="st-key-fclear"] button p {font-size: 0.82rem;}
[class*="st-key-fpreset"] button {width: 100%; justify-content: flex-start; min-height: 1.9rem; padding-left: 0.3rem;}
[class*="st-key-fpreset"] button > div {justify-content: flex-start; width: 100%;}
[class*="st-key-fpreset"] button p {color: #191B23; font-weight: 500; font-feature-settings: "tnum";}
[class*="st-key-fpreset"] {margin-bottom: -0.7rem;}
.empty {""" + "{CARD}" + """ padding: 22px 24px;}
.empty h4 {margin: 0 0 4px 0; font-size: 1.05rem;}
.empty p {color: #6C6E79; margin: 0;}
.steps {display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 16px; margin: 14px 0 10px 0;}
.step {border-top: 3px solid #008FF8; padding-top: 10px;}
.step b {display: block; margin-bottom: 2px;}
.step span {color: #6C6E79; font-size: 0.88rem;}

/* SERP preview (Google colours on purpose) */
.serp-list {max-width: 760px;}
.serp-result {display: flex; gap: 14px; padding: 12px 14px 12px 10px; border-left: 3px solid transparent; border-radius: 4px;}
.serp-result.mine {background: #FDF7C8; border-left-color: #FDC23C;}
.serp-rank {font-weight: 600; color: #6C6E79; min-width: 30px; text-align: right; padding-top: 3px;}
.serp-crumb {font-size: 0.82rem; color: #3C4043; overflow-wrap: anywhere;}
.serp-result a.serp-title, .serp-title {display: inline-block; font-size: 1.1rem; color: #1A0DAB !important; text-decoration: none !important; line-height: 1.35; margin: 2px 0;}
.serp-result a.serp-title:hover {text-decoration: underline !important;}
.serp-desc {font-size: 0.9rem; color: #4D5156; line-height: 1.55;}

/* Site audit signals */
.sig {display: flex; gap: 12px; align-items: flex-start; padding: 10px 0; border-bottom: 1px solid #F0F0F4;}
.sig-tag {flex: 0 0 92px; text-align: center; font-size: 0.74rem; font-weight: 700; padding: 3px 0; border-radius: 4px;}
.sig-title {font-weight: 600; line-height: 1.35;}
.sig-detail {color: #6C6E79; font-size: 0.85rem; margin-top: 2px; overflow-wrap: anywhere;}

/* Technical audit tiles and grades */
.tiles {display: grid; grid-template-columns: repeat(auto-fit, minmax(112px, 1fr)); gap: 12px; margin: 6px 0 14px 0;}
.tile {""" + "{CARD}" + """ padding: 12px 14px;}
.tile-label {color: #6C6E79; font-size: 0.8rem; font-weight: 500;}
.tile-value {font-size: 1.7rem; font-weight: 700; line-height: 1.2; display: flex; align-items: center; gap: 10px; font-feature-settings: "tnum";}
.tile-grade {display: inline-block; color: #FFFFFF; font-size: 1rem; padding: 1px 9px; border-radius: 4px;}
.tile-sub {color: #6C6E79; font-size: 0.75rem; margin-top: 2px;}
.cats {display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 10px; margin: 0 0 16px 0;}
.cat {display: flex; gap: 10px; align-items: center; """ + "{CARD}" + """ padding: 9px 12px;}
.cat-grade {color: #FFFFFF; font-weight: 700; width: 30px; height: 30px; border-radius: 6px; display: flex; align-items: center; justify-content: center; flex: 0 0 30px;}
.cat-name {font-weight: 600; font-size: 0.88rem; line-height: 1.2;}
.cat-sub {color: #6C6E79; font-size: 0.76rem;}

/* Presets menu */
[class*="st-key-preset_"] button {width: 100%; justify-content: flex-start; padding-left: 0.2rem;}
[class*="st-key-preset_"] button > div {justify-content: flex-start; width: 100%;}
[class*="st-key-preset_"] button p {font-weight: 600; color: #006DCA; text-align: left;}
[data-testid="stMarkdownContainer"] p.preset-help {font-size: 0.8rem; color: #6C6E79; margin: -0.85rem 0 0.35rem 0.2rem;}

/* Local rank grid */
[class*="st-key-hero"] [data-testid="stBaseButton-primary"] {background: #FF642D; border-color: #FF642D; color: #FFFFFF; font-weight: 600;}
[class*="st-key-hero"] [data-testid="stBaseButton-primary"]:hover {background: #C33909; border-color: #C33909;}
[class*="st-key-hero"] [data-testid="stBaseButton-primary"]:disabled {background: #FFDCA2; border-color: #FFDCA2;}
.lg-grid {display: grid; gap: 10px; justify-content: center; padding: 18px 0 8px 0;}
.lg-cell {border-radius: 50%; display: flex; align-items: center; justify-content: center; font-weight: 700; font-size: 0.9rem; box-shadow: 0 0 0 2px #FFFFFF, 0 1px 3px rgba(25,27,35,.25); font-feature-settings: "tnum";}
.lg-cell.lg-home {box-shadow: 0 0 0 2px #FFFFFF, 0 0 0 5px #191B23;}
.lg-legend {display: flex; flex-wrap: wrap; justify-content: center; gap: 6px 18px; font-size: 0.82rem; color: #484A54; margin: 8px 0 2px 0;}
.lg-key {display: inline-flex; align-items: center; gap: 6px;}
.lg-key i {width: 12px; height: 12px; border-radius: 50%; display: inline-block;}
.lg-note {text-align: center; color: #6C6E79; font-size: 0.8rem; margin-top: 4px;}
.lgmap {position: relative; overflow: hidden; border-radius: 6px; background: #E9EDF2; border: 1px solid #E0E1E9;}
.lgmap img {position: absolute; max-width: none; user-select: none; pointer-events: none;}
.lgp {position: absolute; width: 30px; height: 40px; transform: translate(-50%, -100%); z-index: 2; cursor: default;}
.lgp svg {display: block; filter: drop-shadow(0 1px 1.5px rgba(0,0,0,.35));}
.lgp-star {width: 40px; height: 40px; transform: translate(-50%, -50%);}
.lgp-n {position: absolute; left: 0; width: 100%; text-align: center; font-weight: 700; line-height: 1; font-feature-settings: "tnum"; pointer-events: none;}
.lgp:hover {z-index: 30;}
.lgp-tip {display: none; position: absolute; bottom: 44px; left: 50%; transform: translateX(-50%); width: 230px; background: #FFFFFF; color: #191B23; border-radius: 6px; padding: 8px 10px; font-size: 12px; line-height: 1.45; box-shadow: 0 4px 14px rgba(25,27,35,.22); text-align: left; white-space: normal;}
.lgp-star .lgp-tip {bottom: 42px;}
.lgp-tip div span {color: #6C6E79; margin-left: 4px;}
.lgp-where {color: #6C6E79; margin-bottom: 4px;}
.lgp:hover .lgp-tip {display: block;}
.lgbiz {position: absolute; width: 46px; height: 46px; transform: translate(-50%, -50%); border-radius: 50%; background: rgba(0,109,202,.12); border: 3px solid #006DCA; box-shadow: 0 0 0 2px #FFFFFF; z-index: 1;}
.lgcard {position: absolute; top: 14px; left: 14px; z-index: 20; width: 300px; background: #FFFFFF; border-radius: 8px; padding: 12px 14px 10px 14px; box-shadow: 0 2px 10px rgba(25,27,35,.18);}
.lgc-name {font-weight: 700; color: #006DCA; font-size: 0.98rem; line-height: 1.25;}
.lgc-addr {color: #6C6E79; font-size: 0.76rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; margin-top: 1px;}
.lgc-row {display: flex; align-items: center; gap: 12px; margin: 10px 0 8px 0;}
.lgc-label {color: #6C6E79; font-size: 0.76rem;}
.lgc-big {font-size: 1.55rem; font-weight: 700; line-height: 1.1; font-feature-settings: "tnum";}
.lgc-stats {display: flex; gap: 10px;}
.lgc-stat {display: flex; flex-direction: column; font-size: 0.72rem; color: #6C6E79;}
.lgc-stat i {display: inline-block; width: 7px; height: 7px; border-radius: 50%; margin-left: 2px; vertical-align: middle;}
.lgc-stat b {color: #191B23; font-size: 0.95rem; font-feature-settings: "tnum";}
.lgc-kw {border-top: 1px solid #E0E1E9; padding-top: 7px; font-size: 0.86rem;}
.lgc-kw span {display: block; color: #6C6E79; font-size: 0.72rem;}
.lgattr {position: absolute; right: 0; bottom: 0; z-index: 20; font-size: 10px; color: #484A54; background: rgba(255,255,255,.8); padding: 1px 5px;}

@media (prefers-reduced-motion: reduce) {* {transition: none !important; animation: none !important;}}
</style>
"""
CSS = CSS.replace("{CARD}", CARD)


def inject_css():
    st.markdown(CSS, unsafe_allow_html=True)


def kd_band(kd):
    if kd is None:
        return None, None
    try:
        kd = float(kd)
    except (TypeError, ValueError):
        return None, None
    for lo, hi, label, color in KD_BANDS:
        if lo <= kd <= hi:
            return label, color
    return KD_BANDS[-1][2], KD_BANDS[-1][3]





def text_on(color):
    r, g, b = (int(color.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
    return "#191B23" if (0.299 * r + 0.587 * g + 0.114 * b) > 150 else "#FFFFFF"


def kd_tag(kd):
    label, color = kd_band(kd)
    if not label:
        return ""
    return f'<span class="kd-tag" style="background:{color};color:{text_on(color)}">{label}</span>'


# Page pieces -----------------------------------------------------------------

def market_picker():
    m = core.market()
    # No flag emoji in the label: Windows shows flags as plain letters ("us").
    with st.popover(f"{m['country']}, {m['language']}", icon=":material/public:", width="stretch",
                    help="Country and language for every search in this dashboard"):
        st.selectbox("Country", list(core.COUNTRIES), key="country", persist_state="session")
        st.selectbox("Language", list(core.LANGUAGES), key="language", persist_state="session")
        st.caption("Keyword, competitor and domain data is country level. "
                   "The SERP checker can also search a single city.")


def page_header(title, subtitle, show_market=True, section=None):
    left, right = st.columns([5, 1.45], vertical_alignment="bottom")
    with left:
        if section:
            st.markdown(f'<p class="crumbs">Intrycks SEO<i>›</i>{html.escape(section)}<i>›</i><b>{html.escape(title)}</b></p>',
                        unsafe_allow_html=True)
        st.title(title, anchor=False)
    if show_market:
        with right:
            market_picker()
    st.markdown(f'<p class="page-sub">{html.escape(subtitle)}</p>', unsafe_allow_html=True)


def status_line(record, how, extra_text=""):
    if how == "live":
        tag = '<span class="tag live">Live data</span>'
        text = f"Searched {core.format_date(record.get('created'))}. Cost ${float(record.get('cost') or 0):.4f}. Saved to your library."
    elif how == "saved":
        tag = '<span class="tag saved">Saved copy</span>'
        text = (f"From {core.format_date(record.get('created'))}. No credit used. "
                "Turn on Fetch fresh data in the sidebar to update it.")
    else:
        tag = '<span class="tag sandbox">Sandbox sample</span>'
        text = "Made-up data for learning the screens. No credit used."
    if extra_text:
        text = f"<b style='color:#1B2733;font-weight:600'>{html.escape(extra_text)}.</b> {text}"
    st.markdown(f'<div class="status-line">{tag}<span>{text}</span></div>', unsafe_allow_html=True)


def show_error(slot):
    message = st.session_state.get(f"error_{slot}")
    if message:
        st.error(message, icon=":material/error:")


def empty_state(title, text, steps=None, icon="insights"):
    key = "empty-" + core.slug(title)[:30]
    with st.container(key=f"card-{key}"):
        st.markdown(f"#### :material/{icon}: {title}")
        st.markdown(f'<p style="margin:0">{html.escape(text)}</p>', unsafe_allow_html=True)
        if steps:
            st.markdown('<div class="steps">' + "".join(
                f'<div class="step"><b>{html.escape(a)}</b><span>{html.escape(b)}</span></div>' for a, b in steps
            ) + "</div>", unsafe_allow_html=True)


def hint(text):
    st.markdown(f'<p class="hint">{html.escape(text)}</p>', unsafe_allow_html=True)


def download(df, record, ctx, name_hint, label="Download CSV"):
    st.download_button(
        label,
        core.csv_bytes(df),
        file_name=f"{core.slug(name_hint)}.csv",
        mime="text/csv",
        key=f"dl-{ctx}-{record['key']}-{core.slug(name_hint)[:20]}",
        on_click="ignore",
        icon=":material/download:",
    )


def sparkline(values, width=132, height=30, color=SERP_BLUE):
    values = [v for v in (values or []) if v is not None]
    if len(values) < 2:
        return ""
    lo, hi = min(values), max(values)
    span = (hi - lo) or 1
    step = width / (len(values) - 1)
    points = " ".join(f"{i * step:.1f},{height - 3 - (v - lo) / span * (height - 6):.1f}" for i, v in enumerate(values))
    return (f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" '
            f'aria-label="Search volume over the last 12 months"><polyline points="{points}" fill="none" '
            f'stroke="{color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/></svg>')


def intent_chips(intents):
    return "".join(f'<span class="chip" style="background:{INTENT_COLORS.get(i, "#C4C7CF")};'
                   f'color:{text_on(INTENT_COLORS.get(i, "#C4C7CF"))}">{html.escape(i)}</span>'
                   for i in intents) or "n/a"


def card(key):
    """A white Semrush-style card. Use as: with ui.card("name"): ..."""
    return st.container(key=f"card-{key}")


def card_title(title, sub=None):
    st.markdown(f'<p class="card-title">{html.escape(title)}</p>' +
                (f'<p class="card-sub">{html.escape(sub)}</p>' if sub else ""), unsafe_allow_html=True)


def seed_strip(row, context=""):
    yoy = row.get("YoY %")
    yoy_text = "" if yoy is None else f"{yoy:+.0f}% YoY"
    cpc = row.get("CPC")
    stats = [
        ("Volume", f"<strong>{core.fmt_int(row.get('Volume'))}</strong>"),
        ("Keyword difficulty", f'<div class="row"><strong>{core.fmt_int(row.get("KD"))}</strong>{kd_tag(row.get("KD"))}</div>'),
        ("CPC", f"<strong>{'n/a' if cpc is None else f'${cpc:,.2f}'}</strong>"),
        ("Intent", f'<div class="row">{intent_chips(row.get("Intent") or [])}</div>'),
        ("Last 12 months", f'<div class="row">{sparkline(row.get("Trend"))}<span>{yoy_text}</span></div>'),
    ]
    body = "".join(f'<div class="seed-stat"><small>{label}</small>{value}</div>' for label, value in stats)
    ctx = f'<div class="seed-context">{html.escape(context)}</div>' if context else ""
    st.markdown(f'<div class="seed"><div class="seed-name">{html.escape(row.get("Keyword") or "")}'
                f'<span>your seed keyword</span></div>{ctx}{body}</div>', unsafe_allow_html=True)


def statline(items):
    st.markdown('<div class="statline">' + "".join(f"<span><b>{v}</b>{html.escape(k)}</span>" for v, k in items)
                + "</div>", unsafe_allow_html=True)
