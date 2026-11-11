"""Design tokens, styles, the chart theme and shared page pieces.

The look: a white, quiet base with one indigo accent, cool slate greys for text and lines, white cards with a fine
border, and status colours (good, warning, bad) that only ever mean good, warning or bad. Every colour lives here;
.streamlit/config.toml repeats the few Streamlit needs for its own widgets.
"""

import html
import math

import altair as alt
import streamlit as st

import core

# Design tokens -------------------------------------------------------------------
INK = "#0F172A"          # headings and big numbers
INK_2 = "#334155"        # body text
INK_3 = "#475569"        # secondary text
MUTED = "#64748B"        # labels and captions
FAINT = "#94A3B8"        # placeholders and empty values
LINE = "#E2E8F0"         # borders
LINE_SOFT = "#EEF2F6"    # dividers and chart grid lines
FILL = "#F8FAFC"         # quiet fills: table heads, hover, notes
CANVAS = "#F7F8FB"       # the page behind the cards
WHITE = "#FFFFFF"

ACCENT = "#4F46E5"       # indigo: buttons, links, the active page, the first chart series
ACCENT_HOVER = "#4338CA"
ACCENT_SOFT = "#EEF2FF"  # tinted backgrounds: the active page, highlighted rows
ACCENT_TINT = "#E0E7FF"
LINK = ACCENT_HOVER

GOOD, GOOD_SOFT, GOOD_FILL = "#047857", "#ECFDF5", "#10B981"
WARN, WARN_SOFT, WARN_FILL = "#B45309", "#FFFBEB", "#F59E0B"
BAD, BAD_SOFT, BAD_FILL = "#B91C1C", "#FEF2F2", "#EF4444"
ORANGE_FILL = "#F97316"

# Chart series, in this order and never cycled: checked with the dataviz validator on white (8 slots: lightness band,
# chroma floor, colour-blind separation of neighbours and normal-vision floor all pass; slots 3 to 5 are under 3:1
# against white, so charts using them keep labels, tooltips or a table).
CHART = ["#4F46E5", "#EB6834", "#1BAF7A", "#EDA100", "#E87BA4", "#008300", "#2A78D6", "#E34948"]
CHART_WASH = "rgba(79, 70, 229, 0.10)"   # the area under the accent line
ROW_HIGHLIGHT = f"background-color: {ACCENT_SOFT}; font-weight: 600"   # "this is the client" rows in tables

# Keyword difficulty in six bands, from easy (green) to very hard (deep red). Colour carries meaning only.
KD_BANDS = [
    (0, 14, "Very easy", "#059669"),
    (15, 29, "Easy", "#34D399"),
    (30, 49, "Possible", "#F59E0B"),
    (50, 69, "Difficult", "#F97316"),
    (70, 84, "Hard", "#EF4444"),
    (85, 100, "Very hard", "#B91C1C"),
]
KD_TINT = {"Very easy": "#D1FAE5", "Easy": "#ECFDF5", "Possible": "#FEF3C7", "Difficult": "#FFEDD5",
           "Hard": "#FEE2E2", "Very hard": "#FECACA"}

INTENT_COLORS = {
    "Informational": "#0EA5E9",
    "Navigational": "#8B5CF6",
    "Commercial": "#F59E0B",
    "Transactional": "#10B981",
}
# The same intents as labels: a soft tint with dark text of the same colour
INTENT_TINT = {"Informational": ("#E0F2FE", "#075985"), "Navigational": ("#EDE9FE", "#5B21B6"),
               "Commercial": ("#FEF3C7", "#92400E"), "Transactional": ("#D1FAE5", "#065F46")}

FONT = "Inter, Segoe UI, Arial, sans-serif"
SHADOW = "0 1px 2px rgba(15, 23, 42, 0.04), 0 1px 3px rgba(15, 23, 42, 0.04)"
CARD = f"background:{WHITE};border:1px solid #E6E9F0;border-radius:14px;box-shadow:{SHADOW};"


# Charts ----------------------------------------------------------------------------
# One theme for every chart: hairline grid on the value axis only, no frame, muted axis text, 2px lines, slim bars
# with rounded ends. Charts are drawn with theme=None (see altair()), so Streamlit's own chart theme stays out of it.
@alt.theme.register("intrycks", enable=True)
def chart_theme():
    axis = {"labelColor": MUTED, "labelFontSize": 11, "labelFont": FONT, "titleColor": MUTED, "titleFontSize": 11,
            "titleFont": FONT, "titleFontWeight": 500, "gridColor": LINE_SOFT, "gridWidth": 1, "domain": False,
            "ticks": False, "labelPadding": 8, "titlePadding": 10}
    return alt.theme.ThemeConfig({"config": {
        "background": "transparent",
        "font": FONT,
        "padding": {"left": 2, "right": 6, "top": 6, "bottom": 2},
        "view": {"stroke": None},
        "axis": axis,
        "axisX": {"grid": False, "domain": True, "domainColor": LINE, "labelAngle": 0},
        "axisY": {"grid": True},
        "legend": {"labelColor": INK_3, "labelFontSize": 12, "labelFont": FONT, "titleColor": MUTED, "titleFontSize": 11,
                   "symbolType": "circle", "symbolSize": 70, "symbolStrokeWidth": 0, "orient": "top", "direction": "horizontal",
                   "columnPadding": 16},
        "title": {"color": INK, "fontSize": 14, "fontWeight": 600, "font": FONT, "anchor": "start", "offset": 14},
        "range": {"category": CHART},
        "line": {"strokeWidth": 2, "strokeCap": "round", "strokeJoin": "round", "interpolate": "monotone"},
        "area": {"interpolate": "monotone"},
        "point": {"size": 56, "filled": True, "stroke": WHITE, "strokeWidth": 2},
        "bar": {"cornerRadiusEnd": 4},
        "rule": {"color": LINE},
    }})


def altair(chart, key, **kwargs):
    """Draw an Altair chart in the dashboard's own chart theme, full width."""
    st.altair_chart(chart, theme=None, width="stretch", key=key, **kwargs)


def area_fill(color=ACCENT):
    """A soft wash under a line: the series colour fading from about 18% at the line to nothing at the base."""
    r, g, b = (int(color.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
    return alt.Gradient(gradient="linear", x1=1, x2=1, y1=1, y2=0,
                        stops=[alt.GradientStop(color=f"rgba({r}, {g}, {b}, 0)", offset=0),
                               alt.GradientStop(color=f"rgba({r}, {g}, {b}, 0.18)", offset=1)])


CSS = """
<style>
html, body, [class*="st-"] {font-feature-settings: "cv11", "ss01";}
[data-testid="stAppViewContainer"], [data-testid="stMain"] {background: #F7F8FB;}
[data-testid="stHeader"] {background: transparent;}
[data-testid="stMainBlockContainer"] {padding: 1.6rem 2.25rem 3.5rem 2.25rem; max-width: 1480px;}
h1, h2, h3, h4 {color: #0F172A; letter-spacing: -0.015em;}
[data-testid="stMain"] h1 {font-size: 1.75rem; font-weight: 650; letter-spacing: -0.025em;}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {color: #64748B;}
a {color: #4338CA;}
hr {border-color: #EEF2F6 !important;}

/* Sidebar: white, with the active page tinted in the accent */
[data-testid="stSidebar"] {background: #FFFFFF; border-right: 1px solid #EEF2F6;}
[data-testid="stSidebarHeader"] {padding: 1.1rem 1rem 0.6rem 1.15rem;}
[data-testid="stSidebarCollapseButton"] [data-testid="stIconMaterial"] {color: #94A3B8;}
[data-testid="stNavSectionHeader"] {text-transform: uppercase; letter-spacing: 0.09em; font-size: 0.66rem; color: #94A3B8;
  font-weight: 600; margin-top: 12px; padding-left: 4px;}
[data-testid="stNavSectionHeader"] p {color: #94A3B8;}
[data-testid="stSidebarNavLink"] {border-radius: 10px; margin: 1px 0; padding-top: 7px; padding-bottom: 7px;}
[data-testid="stSidebarNavLink"] p {color: #475569; font-weight: 500;}
[data-testid="stSidebarNavLink"] [data-testid="stIconMaterial"] {color: #94A3B8;}
[data-testid="stSidebarNavLink"]:hover {background: #F8FAFC;}
[data-testid="stSidebarNavLink"]:hover p, [data-testid="stSidebarNavLink"]:hover [data-testid="stIconMaterial"] {color: #0F172A;}
[data-testid="stSidebarNavLink"][aria-current="page"] {background: #EEF2FF;}
[data-testid="stSidebarNavLink"][aria-current="page"] p {color: #4338CA; font-weight: 600;}
[data-testid="stSidebarNavLink"][aria-current="page"] [data-testid="stIconMaterial"] {color: #4F46E5;}
[data-testid="stSidebarNavSeparator"] {border-color: #EEF2F6;}
.st-key-side-balance-card, .side-card {background: #F8FAFC; border: 1px solid #EEF2F6; border-radius: 12px;
  padding: 12px 14px 14px 14px; margin-top: 10px; gap: 0.1rem;}
[data-testid="stMarkdownContainer"] p.side-label, .side-label {font-size: 0.66rem; color: #64748B; margin: 0 0 4px 0;
  text-transform: uppercase; letter-spacing: 0.09em; font-weight: 600;}
.side-balance {font-size: 1.5rem; font-weight: 650; color: #0F172A; line-height: 1.15; letter-spacing: -0.02em;}
.side-balance.low {color: #B45309;}
[data-testid="stMarkdownContainer"] p.side-note, .side-note {font-size: 0.76rem; color: #64748B; line-height: 1.45; margin: 2px 0 0 0;}
[data-testid="stMarkdownContainer"] p.side-note.warn, .side-note.warn {color: #B45309;}
.side-mode {padding: 9px 11px; border-radius: 10px; font-size: 0.76rem; line-height: 1.45; margin-top: 8px;
  background: #EEF2FF; color: #3730A3; border: 1px solid #E0E7FF;}
.side-mode.live {background: #FFF7ED; color: #9A3412; border-color: #FED7AA;}
[data-testid="stSidebar"] button[data-testid="stBaseButton-tertiary"] {color: #4F46E5; min-height: 1.5rem;}
[data-testid="stSidebar"] button[data-testid="stBaseButton-tertiary"]:hover {color: #3730A3;}
/* Usage details: a link under the usage note (the note has no closing margin, so Streamlit pulls this up 1rem) */
.st-key-side_usage {margin-top: 1.4rem;}
.st-key-side_usage button, .st-key-side_usage button:hover {background: transparent !important; border: none !important;
  box-shadow: none !important; padding: 0 !important; min-height: 1.4rem !important;}
.st-key-side_usage button p, .st-key-side_usage button [data-testid="stIconMaterial"] {color: #4F46E5 !important;
  font-size: 0.8rem; font-weight: 600;}
.st-key-side_usage button:hover p {color: #3730A3 !important;}

/* Page header */
.crumbs {font-size: 0.78rem; color: #94A3B8; margin: 0 0 4px 0; letter-spacing: 0.01em;}
.crumbs b {color: #475569; font-weight: 500;}
.crumbs i {font-style: normal; color: #CBD5E1; margin: 0 7px;}
[data-testid="stMarkdownContainer"] p.page-sub, .page-sub {color: #64748B; font-size: 0.93rem; margin: -0.45rem 0 1.1rem 0;
  max-width: 110ch; line-height: 1.55;}

/* Cards: any container keyed card-*, hero-*, kpis-* */
[class*="st-key-card"], [class*="st-key-hero"], [class*="st-key-kpis"] {""" + "{CARD}" + """ padding: 18px 22px;}
[class*="st-key-hero"] {padding: 20px 22px 16px 22px;}
[class*="st-key-hero"] [data-testid="stTextInput"] input {font-size: 0.98rem; min-height: 2.75rem;}
[class*="st-key-hero"] [data-testid="stFormSubmitButton"] button {min-height: 2.75rem; padding-left: 1.1rem; padding-right: 1.2rem;}
.card-title {font-size: 1rem; font-weight: 650; color: #0F172A; margin: 0 0 2px 0; letter-spacing: -0.01em;}
.card-sub {font-size: 0.82rem; color: #64748B; margin: 0 0 10px 0; line-height: 1.5;}

/* Inputs: white, fine border, an accent ring on focus */
[data-testid="stMain"] [data-baseweb="input"], [data-testid="stMain"] [data-baseweb="base-input"],
[data-testid="stMain"] input, [data-testid="stMain"] textarea,
[data-testid="stMain"] [data-baseweb="select"] > div {background-color: #FFFFFF !important;}
[data-testid="stPopoverBody"] [data-baseweb="input"], [data-testid="stPopoverBody"] input,
[data-testid="stPopoverBody"] [data-baseweb="select"] > div {background-color: #FFFFFF !important;}
[data-testid="stMain"] [data-baseweb="input"]:focus-within, [data-testid="stMain"] [data-baseweb="textarea"]:focus-within,
[data-testid="stPopoverBody"] [data-baseweb="input"]:focus-within {box-shadow: 0 0 0 3px rgba(79, 70, 229, 0.14);}
input::placeholder, textarea::placeholder {color: #94A3B8 !important;}

/* Buttons: indigo for the main action, white with a fine border for the rest */
button[data-testid="stBaseButton-primary"], button[data-testid="stBaseButton-primaryFormSubmit"] {background: #4F46E5;
  border: 1px solid #4F46E5; color: #FFFFFF; font-weight: 600; box-shadow: 0 1px 2px rgba(79, 70, 229, 0.25);}
button[data-testid="stBaseButton-primary"]:hover, button[data-testid="stBaseButton-primaryFormSubmit"]:hover {background: #4338CA;
  border-color: #4338CA; color: #FFFFFF;}
button[data-testid="stBaseButton-primary"]:disabled, button[data-testid="stBaseButton-primaryFormSubmit"]:disabled {background: #C7D2FE;
  border-color: #C7D2FE; color: #FFFFFF; box-shadow: none;}
button[data-testid="stBaseButton-secondary"], button[data-testid="stBaseButton-secondaryFormSubmit"],
[data-testid="stPopover"] button:not([kind="primary"]) {background: #FFFFFF; border: 1px solid #E2E8F0; color: #1E293B;
  min-height: 2.2rem; box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);}
button[data-testid="stBaseButton-secondary"]:hover, button[data-testid="stBaseButton-secondaryFormSubmit"]:hover,
[data-testid="stPopover"] button:not([kind="primary"]):hover {background: #F8FAFC; border-color: #CBD5E1; color: #0F172A;}
[data-testid="stPopover"] button[kind="primary"] {background: #4F46E5; border: 1px solid #4F46E5; color: #FFFFFF;
  font-weight: 600; box-shadow: 0 1px 2px rgba(79, 70, 229, 0.25);}
[data-testid="stPopover"] button[kind="primary"]:hover {background: #4338CA; border-color: #4338CA;}
[data-testid="stPopover"] button[kind="primary"] p, [data-testid="stPopover"] button[kind="primary"] [data-testid="stIconMaterial"] {color: #FFFFFF;}
button[data-testid="stBaseButton-tertiary"] {color: #4F46E5;}
button[data-testid="stBaseButton-tertiary"]:hover {color: #3730A3;}
[data-testid="stDownloadButton"] button {background: #FFFFFF; border: 1px solid #E2E8F0; color: #1E293B;}
[data-testid="stPopoverBody"] {border: 1px solid #E6E9F0; border-radius: 14px;
  box-shadow: 0 12px 32px rgba(15, 23, 42, 0.12), 0 2px 6px rgba(15, 23, 42, 0.06);}

/* Switches (segmented controls): a soft grey track with the chosen option raised in white */
[data-testid="stButtonGroup"] [role="radiogroup"]:has(> button[data-variant="segmented_control"]) {background: #F1F5F9;
  border-radius: 11px; padding: 3px; gap: 2px; width: fit-content; max-width: 100%;}
[data-testid="stSidebar"] [data-testid="stButtonGroup"] [role="radiogroup"]:has(> button[data-variant="segmented_control"]) {width: 100%;}
[data-testid="stSidebar"] button[data-variant="segmented_control"] {flex: 1 1 0;}
button[data-variant="segmented_control"] {border: none !important; border-radius: 8px !important; background: transparent !important;
  color: #475569; margin: 0 !important; box-shadow: none; min-height: 2rem;}
button[data-variant="segmented_control"] p {font-weight: 500; color: #475569;}
button[data-variant="segmented_control"]:hover {background: rgba(255, 255, 255, 0.6) !important;}
button[data-variant="segmented_control"]:hover p {color: #0F172A;}
button[data-variant="segmented_control"][aria-checked="true"] {background: #FFFFFF !important;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.10), 0 0 0 1px rgba(15, 23, 42, 0.05);}
button[data-variant="segmented_control"][aria-checked="true"] p {font-weight: 600; color: #0F172A;}

/* Filter bar */
.st-key-filterbar {gap: 0.45rem; flex-wrap: wrap;}
/* Filter buttons always size to their full label (they wrap rather than cut a filter's name) */
.st-key-filterbar > div {flex: 0 0 auto !important; width: max-content !important; min-width: max-content !important; max-width: none !important;}
.st-key-filterbar [data-testid="stPopover"], .st-key-filterbar [data-testid="stPopover"] > div,
.st-key-filterbar [data-testid="stPopoverButton"] {width: max-content !important; min-width: 80px; max-width: none !important;}
.st-key-filterbar [data-testid="stPopoverButton"] [data-testid="stMarkdownContainer"] {overflow: visible !important; text-overflow: clip !important; max-width: none !important;}
.st-key-examples > div {flex: 0 0 auto !important; width: max-content !important; max-width: none !important;}
.st-key-examples [data-testid="stMarkdownContainer"] {overflow: visible !important; text-overflow: clip !important; max-width: none !important;}
.st-key-examples button {border-radius: 999px !important; background: #F8FAFC !important;}
.st-key-filterbar [data-testid="stPopover"] button {padding-left: 0.75rem; padding-right: 0.55rem; min-height: 2.05rem; border-radius: 999px;}
.st-key-filterbar [data-testid="stPopover"] button p {font-size: 0.85rem; font-weight: 500;}
[class*="st-key-groups-"] [data-testid="stButtonGroup"] button {min-height: 1.75rem; padding: 0 0.65rem;}
[class*="st-key-groups-"] [data-testid="stButtonGroup"] button p {font-size: 0.8rem;}

/* Tabs, expanders, metrics, tables */
[data-baseweb="tab-list"] {gap: 1.5rem; border-bottom: 1px solid #EEF2F6;}
[data-baseweb="tab"] p {font-weight: 500; font-size: 0.92rem; color: #64748B;}
[data-baseweb="tab"]:hover p {color: #0F172A;}
[data-baseweb="tab"][aria-selected="true"] p {color: #0F172A; font-weight: 600;}
[data-baseweb="tab-highlight"] {background-color: #4F46E5 !important; height: 2px !important; border-radius: 2px;}
[data-testid="stExpander"] details {background: #FFFFFF; border: 1px solid #E6E9F0; border-radius: 12px;}
[data-testid="stExpander"] summary {border-radius: 12px;}
[data-testid="stExpander"] summary:hover {background: #F8FAFC;}
[data-testid="stExpander"] summary p {font-weight: 500; color: #1E293B;}
[data-testid="stMetricLabel"] p {color: #64748B; font-size: 0.82rem; font-weight: 500;}
[data-testid="stMetricValue"] {letter-spacing: -0.02em; color: #0F172A;}
[class*="st-key-kpis"] [data-testid="stColumn"] + [data-testid="stColumn"] {border-left: 1px solid #EEF2F6; padding-left: 24px;}
/* Changes as soft pills in their own colour: green up, red down */
[data-testid="stMetricDelta"] {display: inline-flex; width: fit-content; align-items: center; padding: 1px 8px 1px 5px;
  border-radius: 999px; font-size: 0.76rem; font-weight: 600; background: color-mix(in srgb, currentColor 10%, transparent);}
[data-testid="stMetricDelta"] svg {width: 0.9rem; height: 0.9rem;}
[data-testid="stDataFrame"] {border-radius: 12px; overflow: hidden;}
[data-testid="stAlert"] {border-radius: 12px;}

/* Status, tags, stats */
.status-line {display: flex; flex-wrap: wrap; align-items: center; gap: 8px; color: #64748B; font-size: 0.85rem; margin: 0.15rem 0 0.8rem 0;}
.tag {display: inline-block; padding: 2px 9px; border-radius: 999px; font-size: 0.72rem; font-weight: 600; line-height: 1.55;
  letter-spacing: 0.01em;}
.tag.live {background: #FFF7ED; color: #C2410C;}
.tag.saved {background: #F8FAFC; color: #475569; box-shadow: inset 0 0 0 1px #E2E8F0;}
.tag.sandbox {background: #EEF2FF; color: #4338CA;}
.tag.ok {background: #ECFDF5; color: #047857;}
.kd-tag {display: inline-block; padding: 2px 8px; border-radius: 6px; font-size: 0.74rem; font-weight: 600;}
.hint, [data-testid="stMarkdownContainer"] p.hint {color: #64748B; font-size: 0.83rem; margin: 0.2rem 0 0 0; line-height: 1.5;}
.statline {display: flex; flex-wrap: wrap; align-items: baseline; gap: 6px 30px; font-size: 0.85rem; color: #64748B; padding: 2px 0;}
.statline b {color: #0F172A; font-size: 1.2rem; font-weight: 650; margin-right: 6px; letter-spacing: -0.01em;}
.estimate {background: #F8FAFC; border: 1px solid #EEF2F6; border-radius: 10px; padding: 10px 14px; font-size: 0.86rem;
  margin-top: 8px; color: #334155;}
.estimate b {color: #0F172A;}

/* Seed keyword overview */
.seed {display: flex; flex-wrap: wrap; align-items: stretch; gap: 0; """ + "{CARD}" + """ margin: 2px 0 16px 0; overflow: hidden;}
.seed-name {flex-basis: 100%; font-weight: 650; font-size: 1.1rem; padding: 16px 22px 6px 22px; color: #0F172A; letter-spacing: -0.01em;}
.seed-name span {font-weight: 500; color: #4338CA; background: #EEF2FF; font-size: 0.72rem; margin-left: 10px; padding: 2px 8px;
  border-radius: 999px; vertical-align: 2px; letter-spacing: 0.01em;}
.seed-context {flex-basis: 100%; color: #64748B; font-size: 0.85rem; padding: 0 22px 10px 22px; margin-top: -2px;}
.seed-stat {display: flex; flex-direction: column; gap: 4px; padding: 8px 24px 18px 22px; border-right: 1px solid #EEF2F6; min-width: 124px;}
.seed-stat:last-child {border-right: none;}
.seed-stat small {color: #64748B; font-size: 0.78rem; font-weight: 500;}
.seed-stat strong {font-size: 1.6rem; font-weight: 650; line-height: 1.15; color: #0F172A; letter-spacing: -0.02em;}
.seed-stat .row {display: flex; align-items: center; gap: 8px; flex-wrap: wrap;}
.seed-stat .row span {color: #64748B; font-size: 0.82rem;}
.chip {display: inline-block; padding: 2px 9px; border-radius: 999px; font-size: 0.74rem; font-weight: 600; margin-right: 3px;}

/* Empty states: icon, title, description, the steps */
[class*="st-key-card-empty"] h4, .st-key-card-empty-kw h4 {display: flex; align-items: center; gap: 12px; margin: 0 0 4px 0; font-weight: 650;}
[class*="st-key-card-empty"] h4 > span[data-heading-text] {display: inline-flex; align-items: center; gap: 12px;}
[class*="st-key-card-empty"] h4 span[role="img"] {vertical-align: middle; color: #4F46E5; background: #EEF2FF; border-radius: 12px;
  padding: 8px; font-size: 1.45rem; line-height: 1; margin-right: 4px;}
[class*="st-key-card-empty"] [data-testid="stHeaderActionElements"] {display: none;}
[class*="st-key-card-empty"] p {color: #64748B;}
[class*="st-key-fclear"] button p {font-size: 0.82rem;}
[class*="st-key-fpreset"] button {width: 100%; justify-content: flex-start; min-height: 1.9rem; padding-left: 0.3rem;}
[class*="st-key-fpreset"] button > div {justify-content: flex-start; width: 100%;}
[class*="st-key-fpreset"] button p {color: #0F172A; font-weight: 500;}
[class*="st-key-fpreset"] {margin-bottom: -0.7rem;}
.empty {""" + "{CARD}" + """ padding: 22px 24px;}
.empty h4 {margin: 0 0 4px 0; font-size: 1.05rem;}
.empty p {color: #64748B; margin: 0;}
.steps {display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 14px; margin: 16px 0 6px 0;}
.step {background: #F8FAFC; border: 1px solid #EEF2F6; border-radius: 12px; padding: 14px 16px; position: relative;}
.step::before {content: ""; position: absolute; left: -1px; top: 16px; width: 3px; height: 17px; border-radius: 0 3px 3px 0; background: #4F46E5;}
.step b {display: block; margin-bottom: 3px; color: #0F172A; font-weight: 600;}
.step span {color: #64748B; font-size: 0.86rem; line-height: 1.5;}

/* SERP preview (Google's own colours, on purpose) */
.serp-list {max-width: 780px;}
.serp-result {display: flex; gap: 14px; padding: 12px 14px 12px 10px; border-left: 3px solid transparent; border-radius: 10px;}
.serp-result.mine {background: #EEF2FF; border-left-color: #4F46E5;}
.serp-rank {font-weight: 600; color: #64748B; min-width: 30px; text-align: right; padding-top: 3px;}
.serp-crumb {font-size: 0.82rem; color: #3C4043; overflow-wrap: anywhere;}
.serp-result a.serp-title, .serp-title {display: inline-block; font-size: 1.1rem; color: #1A0DAB !important; text-decoration: none !important; line-height: 1.35; margin: 2px 0;}
.serp-result a.serp-title:hover {text-decoration: underline !important;}
.serp-desc {font-size: 0.9rem; color: #4D5156; line-height: 1.55;}

/* Site audit signals */
.sig {display: flex; gap: 14px; align-items: flex-start; padding: 12px 0; border-bottom: 1px solid #EEF2F6;}
.sig:last-child {border-bottom: none;}
.sig-tag {flex: 0 0 96px; text-align: center; font-size: 0.72rem; font-weight: 600; padding: 3px 0; border-radius: 999px; letter-spacing: 0.01em;}
.sig-title {font-weight: 600; line-height: 1.4; color: #0F172A;}
.sig-detail {color: #64748B; font-size: 0.85rem; margin-top: 2px; overflow-wrap: anywhere; line-height: 1.5;}

/* Score tiles and grades */
.tiles {display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 12px; margin: 6px 0 16px 0;}
.tile {""" + "{CARD}" + """ padding: 14px 16px 13px 16px;}
.tile-label {color: #64748B; font-size: 0.78rem; font-weight: 500;}
.tile-value {font-size: 1.65rem; font-weight: 650; line-height: 1.25; display: flex; align-items: center; gap: 10px; color: #0F172A;
  letter-spacing: -0.02em; margin-top: 2px;}
.tile-grade {display: inline-block; font-size: 0.85rem; padding: 1px 9px; border-radius: 999px; letter-spacing: 0;
  box-shadow: inset 0 0 0 1px rgba(15, 23, 42, 0.05);}
.tile-sub {color: #94A3B8; font-size: 0.74rem; margin-top: 3px;}
.cats {display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 10px; margin: 0 0 18px 0;}
.cat {display: flex; gap: 12px; align-items: center; """ + "{CARD}" + """ padding: 10px 12px;}
.cat-grade {box-shadow: inset 0 0 0 1px rgba(15, 23, 42, 0.05); font-weight: 700; width: 32px; height: 32px; border-radius: 9px; display: flex; align-items: center; justify-content: center; flex: 0 0 32px;}
.cat-name {font-weight: 600; font-size: 0.87rem; line-height: 1.25; color: #0F172A;}
.cat-sub {color: #64748B; font-size: 0.75rem;}

/* Presets menu */
[class*="st-key-preset_"] button {width: 100%; justify-content: flex-start; padding-left: 0.2rem;}
[class*="st-key-preset_"] button > div {justify-content: flex-start; width: 100%;}
[class*="st-key-preset_"] button p {font-weight: 600; color: #4338CA; text-align: left;}
[data-testid="stMarkdownContainer"] p.preset-help {font-size: 0.8rem; color: #64748B; margin: -0.85rem 0 0.35rem 0.2rem;}

/* Business Profile audit */
.gbp-name {font-size: 1.2rem; font-weight: 650; margin: 0 0 4px 0; color: #0F172A; letter-spacing: -0.01em;}
.gbp-name a {color: #0F172A; text-decoration: none;}
.gbp-name a:hover {color: #4338CA;}
.gbp-facts {color: #64748B; font-size: 0.86rem;}

/* Schema checker, laid out like schema.org's validator */
.sv-head {display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 6px 16px; margin: 2px 0 12px 0;}
.sv-title {font-size: 1.4rem; font-weight: 650; color: #0F172A; letter-spacing: -0.02em;}
.sv-count {font-size: 0.74rem; font-weight: 600; letter-spacing: 0.05em; text-transform: uppercase; color: #475569; margin-left: 16px;}
.sv-count.bad {color: #B91C1C;}
.sv-count.warn {color: #B45309;}
.sv-label {font-size: 0.74rem; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase; color: #64748B; margin: 0 0 6px 0;}
.sv-def {font-size: 0.86rem; color: #4338CA; text-decoration: none; margin-left: 12px;}
.sv-problems {background: #FEF2F2; border: 1px solid #FECACA; border-radius: 12px; padding: 12px 16px; margin: 0 0 12px 0; font-size: 0.86rem;}
[class*="st-key-card-schemarow"] {padding: 10px 16px !important;}
[class*="st-key-card-schemarow"] button p {font-weight: 650; color: #0F172A; font-size: 1rem;}
.sv-tree {width: 100%; border-collapse: collapse; font-size: 0.86rem; margin-top: 4px;}
.sv-tree td {border-top: 1px solid #EEF2F6; padding: 7px 10px; vertical-align: top;}
.sv-tree td.sv-k {font-weight: 600; color: #0F172A; width: 42%;}
.sv-tree td.sv-v {color: #475569; overflow-wrap: anywhere; font-feature-settings: "calt" 0;}  /* shows 592x1024 as written */
.sv-tree tr.sv-error {background: #FEF2F2;}
.sv-tree tr.sv-warning {background: #FFFBEB;}
.sv-msg {font-size: 0.82rem; font-weight: 500; margin-top: 3px;}
.sv-msg.error {color: #B91C1C;}
.sv-msg.warning {color: #B45309;}

/* Projects: one card per client */
[class*="st-key-card-pj-"] {padding: 14px 22px 12px 22px !important; gap: 0.35rem;}
[class*="st-key-card-pj-"]:hover {border-color: #D9DEE8; box-shadow: 0 4px 16px rgba(15, 23, 42, 0.06);}
[class*="st-key-card-pj-"] [class*="st-key-pjname"] button p {font-size: 1.08rem; font-weight: 650; color: #0F172A; letter-spacing: -0.01em;}
[class*="st-key-card-pj-"] [class*="st-key-pjname"] button:hover p {color: #4338CA;}
.pj-domain {color: #64748B; font-size: 0.85rem;}
.pj-grid {display: grid; grid-template-columns: 1.15fr 0.85fr 1fr 1.05fr 1fr 1.3fr; border-top: 1px solid #EEF2F6; padding-top: 12px;
  margin-bottom: 1rem;}  /* Streamlit pulls the next element up 1rem to cancel a paragraph margin this block lacks */
.pj-cell {padding: 0 16px; border-left: 1px solid #EEF2F6; min-width: 0;}
.pj-cell:first-child {border-left: none; padding-left: 0;}
.pj-label {font-size: 0.78rem; color: #64748B; margin-bottom: 4px; font-weight: 500;}
.pj-big {font-size: 1.5rem; font-weight: 650; color: #0F172A; line-height: 1.3; letter-spacing: -0.02em; display: flex;
  align-items: center; flex-wrap: wrap; gap: 0 2px;}
.pj-big small {font-size: 0.72rem; font-weight: 600; margin-left: 6px; padding: 1px 7px; border-radius: 999px; letter-spacing: 0;}
.pj-up {color: #047857;} small.pj-up {background: #ECFDF5;}
.pj-down {color: #B91C1C;} small.pj-down {background: #FEF2F2;}
.pj-none {color: #CBD5E1;}
.pj-sub {color: #64748B; font-size: 0.76rem; margin-top: 2px;}
/* The health score as a ring: --p is the score, --c the band's colour */
.pj-badge {width: 50px; height: 50px; border-radius: 50%; display: inline-grid; place-items: center; font-size: 1rem; font-weight: 700;
  color: #0F172A; letter-spacing: -0.02em;
  background: radial-gradient(closest-side, #FFFFFF 80%, transparent 82% 100%), conic-gradient(var(--c) calc(var(--p) * 1%), #EEF2F6 0);}
.pj-rows {margin-top: 8px; font-size: 0.78rem; color: #475569;}
.pj-rows div {display: flex; justify-content: space-between; gap: 8px; padding: 1.5px 0;}
.pj-rows b {font-weight: 600; color: #0F172A; font-feature-settings: "tnum";}
.pj-rows small {font-size: 0.7rem; font-weight: 600; margin-left: 4px;}
.pj-empty {color: #94A3B8; font-size: 0.8rem; margin-top: 6px;}
.pj-spark {margin-top: 8px;}
@media (max-width: 1100px) {.pj-grid {grid-template-columns: 1fr 1fr 1fr; row-gap: 14px;} .pj-cell:nth-child(4) {border-left: none; padding-left: 0;}}
@media (max-width: 640px) {.pj-grid {grid-template-columns: 1fr 1fr;} .pj-cell:nth-child(odd) {border-left: none; padding-left: 0;}
  .pj-cell:nth-child(4) {border-left: 1px solid #EEF2F6; padding-left: 16px;}}

/* Local rank grid */
.lg-grid {display: grid; gap: 10px; justify-content: center; padding: 18px 0 8px 0;}
.lg-cell {border-radius: 50%; display: flex; align-items: center; justify-content: center; font-weight: 700; font-size: 0.9rem;
  box-shadow: 0 0 0 2px #FFFFFF, 0 1px 3px rgba(15, 23, 42, 0.22); font-feature-settings: "tnum";}
.lg-cell.lg-home {box-shadow: 0 0 0 2px #FFFFFF, 0 0 0 5px #4F46E5;}
.lg-legend {display: flex; flex-wrap: wrap; justify-content: center; gap: 6px 18px; font-size: 0.82rem; color: #475569; margin: 8px 0 2px 0;}
.lg-key {display: inline-flex; align-items: center; gap: 6px;}
.lg-key i {width: 10px; height: 10px; border-radius: 50%; display: inline-block;}
.lg-note {text-align: center; color: #64748B; font-size: 0.8rem; margin-top: 4px;}
/* The map's own styles (pins, tooltips, summary card) are MAP_CSS in lg_report.py, inside the map's frame. */

@media (prefers-reduced-motion: reduce) {* {transition: none !important; animation: none !important;}}
</style>
"""
CSS = CSS.replace("{CARD}", CARD)


def inject_css():
    st.markdown(CSS, unsafe_allow_html=True)


# Streamlit draws table rows 31px high at this app's 14px text size (the header row too)
TABLE_ROW = 31


def table_height(rows, most):
    """A table's height that fits its rows exactly (no empty band under the last row), up to `most` pixels."""
    return min(3 + TABLE_ROW * (rows + 1), most)


def kd_band(kd):
    """KD's band and colour. The number is rounded first, as it's shown (an average of 14.4 shows as 14, Very easy;
    14.6 as 15, Easy), so the label always matches the number on screen. A missing KD has no band."""
    if kd is None:
        return None, None
    try:
        kd = float(kd)
    except (TypeError, ValueError):
        return None, None
    if math.isnan(kd):
        return None, None
    kd = min(100, max(0, round(kd)))
    for lo, hi, label, color in KD_BANDS:
        if lo <= kd <= hi:
            return label, color
    return KD_BANDS[-1][2], KD_BANDS[-1][3]


def kd_tag(kd):
    label, color = kd_band(kd)
    if not label:
        return ""
    return f'<span class="kd-tag" style="background:{KD_TINT[label]};color:{INK}">{label}</span>'


# Page pieces -----------------------------------------------------------------

def market_picker():
    m = core.market()
    # No flag emoji: Windows shows flags as plain letters ("us").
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
            st.markdown(f'<p class="crumbs">Intrycks SEO<i>/</i>{html.escape(section)}<i>/</i><b>{html.escape(title)}</b></p>',
                        unsafe_allow_html=True)
        st.title(title, anchor=False)
    if show_market:
        with right:
            market_picker()
    st.markdown(f'<p class="page-sub">{html.escape(subtitle)}</p>', unsafe_allow_html=True)


def without_costs(table):
    """A table without its Cost or Charged column in a client demo."""
    if core.show_costs():
        return table
    return table.drop(columns=[c for c in ("Cost", "Charged") if c in table.columns])


def status_line(record, how, extra_text=""):
    if how == "live":
        tag = '<span class="tag live">Live data</span>'
        text = f"Searched {core.format_date(record.get('created'))}. Cost ${float(record.get('cost') or 0):.4f}. Saved to your library."
    elif how == "free" or (how == "saved" and record.get("mode") == "free"):
        tag = '<span class="tag ok">Free check</span>'
        pasted = (record.get("extra") or {}).get("source") == "code"
        text = (f"Checked {core.format_date(record.get('created'))}. "
                + ("Pasted code" if pasted else "Read straight from the page") + ", no credit used. "
                + ("Saved to your library." if how == "free" else "Check the page again for an up to date result."))
    elif how == "saved":
        tag = '<span class="tag saved">Saved copy</span>'
        text = (f"From {core.format_date(record.get('created'))}."
                + ("" if core.PRESENTER else " No credit used. Turn on Fetch fresh data in the sidebar to update it."))
    else:
        tag = '<span class="tag sandbox">Sandbox sample</span>'
        text = "Made-up data for learning the screens. No credit used."
    if extra_text:
        text = f"<b style='color:{INK};font-weight:600'>{html.escape(extra_text)}.</b> {text}"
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


def sparkline(values, width=132, height=30, color=ACCENT, label="Search volume over the last 12 months", fill=True):
    """A small trend line, with a soft wash under it."""
    values = [v for v in (values or []) if v is not None]
    if len(values) < 2:
        return ""
    lo, hi = min(values), max(values)
    span = (hi - lo) or 1
    step = width / (len(values) - 1)
    pts = [(i * step, height - 3 - (v - lo) / span * (height - 6)) for i, v in enumerate(values)]
    points = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    area = (f'<polygon points="0,{height} {points} {width},{height}" fill="{color}" fill-opacity="0.08"/>' if fill else "")
    end_x, end_y = pts[-1]
    return (f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" overflow="visible" '
            f'aria-label="{html.escape(label, quote=True)}">{area}<polyline points="{points}" fill="none" '
            f'stroke="{color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>'
            f'<circle cx="{end_x:.1f}" cy="{end_y:.1f}" r="3" fill="{color}" stroke="{WHITE}" stroke-width="1.5"/></svg>')


def intent_chips(intents):
    return "".join(f'<span class="chip" style="background:{INTENT_TINT.get(i, (FILL, INK_3))[0]};'
                   f'color:{INTENT_TINT.get(i, (FILL, INK_3))[1]}">{html.escape(i)}</span>'
                   for i in intents) or "n/a"


def card(key):
    """A white card. Use as: with ui.card("name"): ..."""
    return st.container(key=f"card-{key}")


def card_title(title, sub=None):
    st.markdown(f'<p class="card-title">{html.escape(title)}</p>' +
                (f'<p class="card-sub">{html.escape(sub)}</p>' if sub else ""), unsafe_allow_html=True)


def seed_strip(row, context=""):
    yoy = row.get("YoY %")
    yoy_text = "" if yoy is None else f"{yoy:+.0f}% YoY"
    cpc = row.get("CPC")
    google = row.get("Google volume")
    stats = [
        ("Volume", f"<strong>{core.fmt_int(row.get('Volume'))}</strong>"
                   + (f"<small>Google Ads, grouped: {core.fmt_int(google)}</small>" if google is not None else "")),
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
