"""Design tokens, styles, the chart theme and shared page pieces.

The look: a white, quiet base with one indigo accent, cool slate greys for text and lines, white cards with a fine
border, and status colours (good, warning, bad) that only ever mean good, warning or bad. Every colour lives here;
.streamlit/config.toml repeats the few Streamlit needs for its own widgets.
"""

import html
import math
import re

import altair as alt
import streamlit as st

import core

# Design tokens -------------------------------------------------------------------
# "Quiet Ledger" (November 2026, docs/DESIGN_BLUEPRINT.md): white paper, hairlines, grey labels, dark numbers. Indigo
# only on what can be acted on (the main button, links, the selected tab, focus) and the first chart series; depth from
# 1px lines, never shadows, except menus that float above the page. Three font weights: 400, 500 and 600.
INK = "#0F172A"          # headings and big numbers
INK_2 = "#334155"        # body text
INK_3 = "#475569"        # secondary text
MUTED = "#64748B"        # labels and captions
FAINT = "#94A3B8"        # placeholders and empty values
LINE = "#E5E8EE"         # borders: cards, inputs, tables, buttons
LINE_SOFT = "#F0F2F5"    # dividers inside cards and chart grid lines
FILL = "#F7F8FA"         # quiet fills: table heads, hover
CANVAS = "#FAFBFC"       # the page behind the cards: nearly white
WHITE = "#FFFFFF"

ACCENT = "#4F46E5"       # indigo: the main button, links, the selected tab, focus, the first chart series
ACCENT_HOVER = "#4338CA"
ACCENT_SOFT = "#EEF2FF"  # only the client's own row in tables and its result in the SERP preview
ACCENT_TINT = "#E0E7FF"
LINK = ACCENT_HOVER
ACCENT_PRESS = "#3730A3"     # pressed and hovered links and tertiary buttons, the Sandbox note's text
ACCENT_DISABLED = "#C7D2FE"  # a primary button that can't be pressed yet
INK_CONTROL = "#1E293B"      # text on secondary buttons and expanders
LINE_STRONG = "#CBD2DC"      # a card's or button's border on hover
CARD_LINE = LINE              # card borders
CARD_HOVER = LINE_STRONG      # a project card's border on hover
FILL_2 = "#F1F3F6"           # the active page in the sidebar, the segmented switch track, neutral tags
LIVE_TEXT, LIVE_INK, LIVE_SOFT, LIVE_LINE = "#C2410C", "#9A3412", "#FFF7ED", "#FED7AA"  # Live: this costs money
BAD_LINE = "#FECACA"         # the border of a red problem box

GOOD, GOOD_SOFT, GOOD_FILL = "#047857", "#ECFDF5", "#10B981"
WARN, WARN_SOFT, WARN_FILL = "#B45309", "#FFFBEB", "#F59E0B"
BAD, BAD_SOFT, BAD_FILL = "#B91C1C", "#FEF2F2", "#EF4444"
ORANGE_FILL = "#F97316"
GOOD_STRONG = "#059669"      # the best band: health 91 and up, map ranks 1 to 3
NEUTRAL_FILL = "#CBD5E1"     # no data yet: not crawled, waiting, not in the top 20 on the map card
ACCENT_LIGHT = "#A5B4FC"     # the accent's lighter step: page 1 beside the top 3 in position charts
# Five steps of indigo, darkest first, for the Projects position groups (#1-3 to #21+)
BUCKET_RAMP = ["#312E81", "#4F46E5", "#7C83F0", "#9EA6F6", NEUTRAL_FILL]
# Technical audit severity: the label's text and its soft tint
SEVERITY_COLOR = {"Critical": "#B91C1C", "High": "#C2410C", "Medium": "#B45309", "Low": "#475569"}
SEVERITY_TINT = {"Critical": "#FEE2E2", "High": "#FFEDD5", "Medium": "#FEF3C7", "Low": FILL_2}
# Grades A to F: (tint, text)
GRADE_STYLE = {"A": ("#D1FAE5", "#065F46"), "B": ("#DCFCE7", "#166534"), "C": ("#FEF3C7", "#92400E"),
               "D": ("#FFEDD5", "#9A3412"), "F": ("#FEE2E2", "#991B1B")}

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
SHADOW = "none"                                  # cards are flat
SHADOW_POP = "0 8px 24px rgba(15, 23, 42, 0.10)"  # the only shadow: menus and popovers floating above the page
RADIUS_CARD = "12px"
RADIUS_CTRL = "8px"   # buttons, inputs, filter chips, expanders
CARD = f"background:{WHITE};border:1px solid {CARD_LINE};border-radius:{RADIUS_CARD};box-shadow:{SHADOW};"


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
        "legend": {"labelColor": INK_3, "labelFontSize": 11, "labelFont": FONT, "titleColor": MUTED, "titleFontSize": 11,
                   "symbolType": "circle", "symbolSize": 70, "symbolStrokeWidth": 0, "orient": "top", "direction": "horizontal",
                   "columnPadding": 16},
        "title": {"color": INK, "fontSize": 14, "fontWeight": 600, "font": FONT, "anchor": "start", "offset": 14},
        "range": {"category": CHART},
        "line": {"strokeWidth": 2, "strokeCap": "round", "strokeJoin": "round", "interpolate": "monotone"},
        "area": {"interpolate": "monotone"},
        "point": {"size": 56, "filled": True, "stroke": WHITE, "strokeWidth": 2},
        "bar": {"cornerRadiusEnd": 4, "discreteBandSize": 16, "continuousBandSize": 16},  # 16px at most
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
[data-testid="stAppViewContainer"], [data-testid="stMain"] {background: {CANVAS};}
[data-testid="stHeader"] {background: transparent;}
[data-testid="stMainBlockContainer"] {padding: 1.5rem 2rem 3rem 2rem; max-width: 1360px;}
h1, h2, h3, h4 {color: {INK}; letter-spacing: -0.015em;}
[data-testid="stMain"] h1 {font-size: 1.5rem; font-weight: 600; letter-spacing: -0.02em;}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {color: {MUTED}; font-size: 0.8rem;}
a {color: {LINK};}
hr {border-color: {LINE_SOFT} !important;}

/* Sidebar: white; the active page on a grey fill, its icon the only indigo */
[data-testid="stSidebar"] {background: {WHITE}; border-right: 1px solid {LINE_SOFT};}
[data-testid="stSidebarHeader"] {padding: 1.1rem 1rem 0.6rem 1.15rem;}
[data-testid="stSidebarCollapseButton"] [data-testid="stIconMaterial"] {color: {FAINT};}
[data-testid="stNavSectionHeader"] {text-transform: uppercase; letter-spacing: 0.08em; font-size: 0.68rem; color: {FAINT};
  font-weight: 600; margin-top: 12px; padding-left: 4px;}
[data-testid="stNavSectionHeader"] p {color: {FAINT};}
[data-testid="stSidebarNavLink"] {border-radius: {RADIUS_CTRL}; margin: 1px 0; padding-top: 7px; padding-bottom: 7px;}
[data-testid="stSidebarNavLink"] p {color: {INK_3}; font-weight: 500;}
[data-testid="stSidebarNavLink"] [data-testid="stIconMaterial"] {color: {FAINT};}
[data-testid="stSidebarNavLink"]:hover {background: {FILL};}
[data-testid="stSidebarNavLink"]:hover p, [data-testid="stSidebarNavLink"]:hover [data-testid="stIconMaterial"] {color: {INK};}
[data-testid="stSidebarNavLink"][aria-current="page"] {background: {FILL_2};}
[data-testid="stSidebarNavLink"][aria-current="page"] p {color: {INK}; font-weight: 600;}
[data-testid="stSidebarNavLink"][aria-current="page"] [data-testid="stIconMaterial"] {color: {ACCENT};}
[data-testid="stSidebarNavSeparator"] {border-color: {LINE_SOFT};}
/* Your usage: no box, a hairline above */
.st-key-side-balance-card, .st-key-side-google-card, .side-card {background: none; border: none; border-top: 1px solid {LINE_SOFT};
  border-radius: 0; padding: 16px 0 0 0; margin-top: 16px; gap: 0.1rem;}
[data-testid="stMarkdownContainer"] p.side-label, .side-label {font-size: 0.68rem; color: {FAINT}; margin: 0 0 4px 0;
  text-transform: uppercase; letter-spacing: 0.08em; font-weight: 600;}
.side-balance {font-size: 1.5rem; font-weight: 600; font-feature-settings: "tnum"; color: {INK}; line-height: 1.15; letter-spacing: -0.02em;}
.side-balance.low {color: {WARN};}
[data-testid="stMarkdownContainer"] p.side-note, .side-note {font-size: 0.76rem; color: {MUTED}; line-height: 1.45; margin: 2px 0 0 0;}
[data-testid="stMarkdownContainer"] p.side-note.warn, .side-note.warn {color: {WARN};}
/* The Sandbox note is plain text after a grey dot; the Live note keeps its amber box (it costs money) */
.side-mode {position: relative; padding: 0 0 0 14px; font-size: 0.76rem; line-height: 1.45; margin-top: 8px;
  color: {MUTED};}
.side-mode::before {content: ""; position: absolute; left: 2px; top: 0.5em; width: 6px; height: 6px;
  border-radius: 50%; background: {FAINT};}
.side-mode.live {padding: 9px 11px 9px 24px; border-radius: {RADIUS_CTRL}; background: {LIVE_SOFT};
  color: {LIVE_INK}; border: 1px solid {LIVE_LINE};}
.side-mode.live::before {left: 11px; top: calc(9px + 0.5em); background: {LIVE_TEXT};}
[data-testid="stSidebar"] button[data-testid="stBaseButton-tertiary"] {color: {ACCENT}; min-height: 1.5rem;}
[data-testid="stSidebar"] button[data-testid="stBaseButton-tertiary"]:hover {color: {ACCENT_PRESS};}
/* Usage details: a link under the usage note (the note has no closing margin, so Streamlit pulls this up 1rem) */
.st-key-side_usage {margin-top: 1.4rem;}
.st-key-side_usage button, .st-key-side_usage button:hover {background: transparent !important; border: none !important;
  box-shadow: none !important; padding: 0 !important; min-height: 1.4rem !important;}
.st-key-side_usage button p, .st-key-side_usage button [data-testid="stIconMaterial"] {color: {ACCENT} !important;
  font-size: 0.8rem; font-weight: 600;}
.st-key-side_usage button:hover p {color: {ACCENT_PRESS} !important;}

/* Page header */
.crumbs {font-size: 0.75rem; color: {FAINT}; margin: 0 0 4px 0; letter-spacing: 0.01em;}
.crumbs b {color: {INK_3}; font-weight: 500;}
.crumbs i {font-style: normal; color: {LINE_STRONG}; margin: 0 7px;}
[data-testid="stMarkdownContainer"] p.page-sub, .page-sub {color: {MUTED}; font-size: 0.93rem; margin: -0.45rem 0 10px 0;
  max-width: 110ch; line-height: 1.55;}

/* Cards: any container keyed card-*, hero-*, kpis-* */
[class*="st-key-card"], [class*="st-key-hero"], [class*="st-key-kpis"] {{CARD} padding: 20px 24px;}
[class*="st-key-hero"] {padding: 20px 24px 16px 24px;}
[class*="st-key-hero"] [data-testid="stTextInput"] input {font-size: 0.98rem; min-height: 2.75rem;}
[class*="st-key-hero"] [data-testid="stFormSubmitButton"] button {min-height: 2.75rem; padding-left: 1.1rem; padding-right: 1.2rem;}
.card-title {font-size: 0.95rem; font-weight: 600; color: {INK}; margin: 0 0 2px 0; letter-spacing: -0.01em;}
.card-sub {font-size: 0.8rem; color: {MUTED}; margin: 0 0 10px 0; line-height: 1.5;}

/* Inputs: white, fine border, an accent ring on focus */
[data-testid="stMain"] [data-baseweb="input"], [data-testid="stMain"] [data-baseweb="base-input"],
[data-testid="stMain"] input, [data-testid="stMain"] textarea,
[data-testid="stMain"] [data-baseweb="select"] > div {background-color: {WHITE} !important;}
[data-testid="stPopoverBody"] [data-baseweb="input"], [data-testid="stPopoverBody"] input,
[data-testid="stPopoverBody"] [data-baseweb="select"] > div {background-color: {WHITE} !important;}
[data-testid="stMain"] [data-baseweb="input"]:focus-within, [data-testid="stMain"] [data-baseweb="textarea"]:focus-within,
[data-testid="stPopoverBody"] [data-baseweb="input"]:focus-within {border-color: {ACCENT} !important;
  box-shadow: 0 0 0 3px rgba(79, 70, 229, 0.14);}
input::placeholder, textarea::placeholder {color: {FAINT} !important;}

/* Buttons: indigo for the main action (one per card at most), white with a hairline for the rest; no shadows */
button[data-testid="stBaseButton-primary"], button[data-testid="stBaseButton-primaryFormSubmit"] {background: {ACCENT};
  border: 1px solid {ACCENT}; color: {WHITE}; font-weight: 600; box-shadow: none; min-height: 2.25rem;}
button[data-testid="stBaseButton-primary"]:hover, button[data-testid="stBaseButton-primaryFormSubmit"]:hover {background: {ACCENT_HOVER};
  border-color: {ACCENT_HOVER}; color: {WHITE};}
button[data-testid="stBaseButton-primary"]:disabled, button[data-testid="stBaseButton-primaryFormSubmit"]:disabled {background: {ACCENT_DISABLED};
  border-color: {ACCENT_DISABLED}; color: {WHITE}; box-shadow: none;}
button[data-testid="stBaseButton-secondary"], button[data-testid="stBaseButton-secondaryFormSubmit"],
[data-testid="stPopover"] button:not([kind="primary"]) {background: {WHITE}; border: 1px solid {LINE}; color: {INK_2};
  min-height: 2.25rem; box-shadow: none;}
button[data-testid="stBaseButton-secondary"]:hover, button[data-testid="stBaseButton-secondaryFormSubmit"]:hover,
[data-testid="stPopover"] button:not([kind="primary"]):hover {background: {FILL}; border-color: {LINE_STRONG}; color: {INK};}
[data-testid="stPopover"] button[kind="primary"] {background: {ACCENT}; border: 1px solid {ACCENT}; color: {WHITE};
  font-weight: 600; box-shadow: none; min-height: 2.25rem;}
[data-testid="stPopover"] button[kind="primary"]:hover {background: {ACCENT_HOVER}; border-color: {ACCENT_HOVER};}
[data-testid="stPopover"] button[kind="primary"] p, [data-testid="stPopover"] button[kind="primary"] [data-testid="stIconMaterial"] {color: {WHITE};}
button[data-testid="stBaseButton-tertiary"] {color: {ACCENT};}
button[data-testid="stBaseButton-tertiary"]:hover {color: {ACCENT_PRESS};}
[data-testid="stDownloadButton"] button {background: {WHITE}; border: 1px solid {LINE}; color: {INK_2}; box-shadow: none;}
[data-testid="stPopoverBody"] {border: 1px solid {LINE}; border-radius: {RADIUS_CARD}; box-shadow: {SHADOW_POP};}

/* Switches (segmented controls): a soft grey track with the chosen option raised in white */
[data-testid="stButtonGroup"] [role="radiogroup"]:has(> button[data-variant="segmented_control"]) {background: {FILL_2};
  border-radius: {RADIUS_CTRL}; padding: 3px; gap: 2px; width: fit-content; max-width: 100%;}
[data-testid="stSidebar"] [data-testid="stButtonGroup"] [role="radiogroup"]:has(> button[data-variant="segmented_control"]) {width: 100%;}
[data-testid="stSidebar"] button[data-variant="segmented_control"] {flex: 1 1 0;}
button[data-variant="segmented_control"] {border: none !important; border-radius: 6px !important; background: transparent !important;
  color: {INK_3}; margin: 0 !important; box-shadow: none; min-height: 2rem;}
button[data-variant="segmented_control"] p {font-weight: 500; color: {INK_3};}
button[data-variant="segmented_control"]:hover {background: rgba(255, 255, 255, 0.6) !important;}
button[data-variant="segmented_control"]:hover p {color: {INK};}
button[data-variant="segmented_control"][aria-checked="true"] {background: {WHITE} !important;
  box-shadow: 0 0 0 1px {LINE};}
button[data-variant="segmented_control"][aria-checked="true"] p {font-weight: 600; color: {INK};}

/* Filter bar: on the canvas, not a card of its own */
.st-key-card-kw-filters {background: transparent !important; border: none !important; padding: 0 !important;}
.st-key-filterbar {gap: 0.45rem; flex-wrap: wrap;}
/* Filter buttons always size to their full label (they wrap rather than cut a filter's name) */
.st-key-filterbar > div {flex: 0 0 auto !important; width: max-content !important; min-width: max-content !important; max-width: none !important;}
.st-key-filterbar [data-testid="stPopover"], .st-key-filterbar [data-testid="stPopover"] > div,
.st-key-filterbar [data-testid="stPopoverButton"] {width: max-content !important; min-width: 80px; max-width: none !important;}
.st-key-filterbar [data-testid="stPopoverButton"] [data-testid="stMarkdownContainer"] {overflow: visible !important; text-overflow: clip !important; max-width: none !important;}
.st-key-examples > div {flex: 0 0 auto !important; width: max-content !important; max-width: none !important;}
.st-key-examples [data-testid="stMarkdownContainer"] {overflow: visible !important; text-overflow: clip !important; max-width: none !important;}
/* Example searches: plain indigo text links */
.st-key-examples {gap: 4px 20px;}
.st-key-examples button {background: transparent !important; border: none !important; padding: 0 !important;
  min-height: 1.6rem !important; box-shadow: none !important;}
.st-key-examples button p {color: {ACCENT}; font-weight: 500;}
.st-key-examples button:hover p {color: {ACCENT_PRESS}; text-decoration: underline;}
.st-key-filterbar [data-testid="stPopover"] button {padding-left: 0.75rem; padding-right: 0.55rem; min-height: 2.05rem;
  border-radius: {RADIUS_CTRL};}
.st-key-filterbar [data-testid="stPopover"] button p {font-size: 0.82rem; font-weight: 500;}
[class*="st-key-groups-"] [data-testid="stButtonGroup"] button {min-height: 1.75rem; padding: 0 0.65rem;}
[class*="st-key-groups-"] [data-testid="stButtonGroup"] button p {font-size: 0.8rem;}

/* Tabs, expanders, metrics, tables */
[data-baseweb="tab-list"] {gap: 24px; border-bottom: 1px solid {LINE_SOFT};}
[data-baseweb="tab"] p {font-weight: 500; font-size: 0.92rem; color: {MUTED};}
[data-baseweb="tab"]:hover p {color: {INK};}
[data-baseweb="tab"][aria-selected="true"] p {color: {INK}; font-weight: 600;}
[data-baseweb="tab-highlight"] {background-color: {ACCENT} !important; height: 2px !important; border-radius: 2px;}
[data-testid="stExpander"] details {background: {WHITE}; border: 1px solid {LINE}; border-radius: {RADIUS_CTRL};}
[data-testid="stExpander"] summary {border-radius: {RADIUS_CTRL};}
[data-testid="stExpander"] summary:hover {background: {FILL};}
[data-testid="stExpander"] summary p {font-weight: 500; color: {INK_CONTROL};}
[data-testid="stMetricLabel"] p {color: {MUTED}; font-size: 0.75rem; font-weight: 500;}
[data-testid="stMetricValue"] {letter-spacing: -0.02em; color: {INK}; font-feature-settings: "tnum";}
/* Label above, the number, and the change pill beside the number */
[data-testid="stMetric"] > div {display: flex; flex-wrap: wrap; align-items: center; column-gap: 8px;}
[data-testid="stMetric"] > div > [data-testid="stMetricLabel"] {flex-basis: 100%;}
/* Chosen items in a multi-select are neutral chips, not indigo fills */
[data-baseweb="tag"] {background: {FILL_2} !important; border: 1px solid {LINE} !important;}
[data-baseweb="tag"] span, [data-baseweb="tag"] svg {color: {INK_3} !important; fill: {INK_3} !important;}
[class*="st-key-kpis"] [data-testid="stColumn"] + [data-testid="stColumn"] {border-left: 1px solid {LINE_SOFT}; padding-left: 24px;}
/* Changes as soft pills in their own colour: green up, red down */
[data-testid="stMetricDelta"] {display: inline-flex; width: fit-content; align-items: center; padding: 1px 8px 1px 5px;
  border-radius: 999px; font-size: 0.76rem; font-weight: 600; background: color-mix(in srgb, currentColor 10%, transparent);}
[data-testid="stMetricDelta"] svg {width: 0.9rem; height: 0.9rem;}
[data-testid="stDataFrame"] {border-radius: {RADIUS_CTRL}; overflow: hidden;}
[data-testid="stAlert"] {border-radius: {RADIUS_CTRL};}
[data-testid="stAlert"]:has([data-testid="stAlertContentInfo"]) > div {background: transparent; padding-left: 0;
  padding-right: 0;}

/* Status, tags, stats */
.status-line {display: flex; flex-wrap: wrap; align-items: center; gap: 8px; color: {MUTED}; font-size: 0.85rem; margin: 0.15rem 0 0.8rem 0;}
.tag {display: inline-block; padding: 2px 9px; border-radius: 999px; font-size: 0.72rem; font-weight: 600; line-height: 1.55;
  letter-spacing: 0.01em;}
.tag.live {background: {LIVE_SOFT}; color: {LIVE_TEXT};}
.tag.saved {background: {FILL_2}; color: {INK_3};}
.tag.sandbox {background: {FILL_2}; color: {INK_3};}
.tag.ok {background: {GOOD_SOFT}; color: {GOOD};}
.kd-tag {display: inline-block; padding: 2px 8px; border-radius: 6px; font-size: 0.74rem; font-weight: 600;}
.hint, [data-testid="stMarkdownContainer"] p.hint {color: {MUTED}; font-size: 0.8rem; margin: 0.2rem 0 0 0; line-height: 1.5;}
.statline {display: flex; flex-wrap: wrap; align-items: baseline; gap: 6px 30px; font-size: 0.85rem; color: {MUTED}; padding: 2px 0;}
.statline b {color: {INK}; font-size: 1.2rem; font-weight: 600; font-feature-settings: "tnum"; margin-right: 6px; letter-spacing: -0.01em;}
/* A plain note: no box (warnings keep their tint) */
.estimate {padding: 2px 0; font-size: 0.86rem; margin-top: 8px; color: {INK_3};}
.estimate b {color: {INK};}

/* Seed keyword overview */
.seed {display: flex; flex-wrap: wrap; align-items: stretch; gap: 0; {CARD} margin: 2px 0 16px 0; overflow: hidden;}
.seed-name {flex-basis: 100%; font-weight: 600; font-size: 1.1rem; padding: 16px 22px 6px 22px; color: {INK}; letter-spacing: -0.01em;}
.seed-name span {font-weight: 600; color: {INK_3}; background: {FILL_2}; font-size: 0.72rem; margin-left: 10px; padding: 2px 8px;
  border-radius: 999px; vertical-align: 2px; letter-spacing: 0.01em;}
.seed-context {flex-basis: 100%; color: {MUTED}; font-size: 0.85rem; padding: 0 22px 10px 22px; margin-top: -2px;}
.seed-stat {display: flex; flex-direction: column; gap: 4px; padding: 8px 24px 18px 22px; border-right: 1px solid {LINE_SOFT}; min-width: 124px;}
.seed-stat:last-child {border-right: none;}
.seed-stat small {color: {MUTED}; font-size: 0.75rem; font-weight: 500;}
.seed-stat strong {font-size: 1.5rem; font-weight: 600; font-feature-settings: "tnum"; line-height: 1.15; color: {INK}; letter-spacing: -0.02em;}
.seed-stat .row {display: flex; align-items: center; gap: 8px; flex-wrap: wrap;}
.seed-stat .row span {color: {MUTED}; font-size: 0.82rem;}
.chip {display: inline-block; padding: 2px 9px; border-radius: 999px; font-size: 0.74rem; font-weight: 600; margin-right: 3px;}

/* Empty states: icon, title, description, the steps */
[class*="st-key-card-empty"] h4, .st-key-card-empty-kw h4 {display: flex; align-items: center; gap: 12px; margin: 0 0 4px 0; font-weight: 600;}
[class*="st-key-card-empty"] h4 > span[data-heading-text] {display: inline-flex; align-items: center; gap: 12px;}
[class*="st-key-card-empty"] h4 span[role="img"] {vertical-align: middle; color: {MUTED}; background: {FILL_2}; border-radius: {RADIUS_CTRL};
  padding: 8px; font-size: 1.45rem; line-height: 1; margin-right: 4px;}
[class*="st-key-card-empty"] [data-testid="stHeaderActionElements"] {display: none;}
[class*="st-key-card-empty"] p {color: {MUTED};}
[class*="st-key-fclear"] button p {font-size: 0.82rem;}
[class*="st-key-fpreset"] button {width: 100%; justify-content: flex-start; min-height: 1.9rem; padding-left: 0.3rem;}
[class*="st-key-fpreset"] button > div {justify-content: flex-start; width: 100%;}
[class*="st-key-fpreset"] button p {color: {INK}; font-weight: 500;}
[class*="st-key-fpreset"] {margin-bottom: -0.7rem;}
.empty {{CARD} padding: 22px 24px;}
.empty h4 {margin: 0 0 4px 0; font-size: 1.05rem;}
.empty p {color: {MUTED}; margin: 0;}
/* The steps: plain columns divided by hairlines, each starting with its number */
.steps {display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 12px 0; margin: 16px 0 4px 0;
  counter-reset: step;}
.step {padding: 0 16px; border-left: 1px solid {LINE_SOFT};}
.step:first-child {border-left: none; padding-left: 0;}
.step::before {counter-increment: step; content: counter(step); display: block; color: {FAINT}; font-size: 0.8rem;
  font-weight: 600; margin-bottom: 4px; font-feature-settings: "tnum";}
.step b {display: block; margin-bottom: 3px; color: {INK}; font-weight: 600;}
.step span {color: {MUTED}; font-size: 0.86rem; line-height: 1.5;}

/* SERP preview (Google's own colours, on purpose) */
.serp-list {max-width: 780px;}
.serp-result {display: flex; gap: 14px; padding: 12px 14px 12px 10px; border-left: 3px solid transparent; border-radius: {RADIUS_CTRL};}
.serp-result.mine {background: {ACCENT_SOFT}; border-left-color: {ACCENT};}
.serp-rank {font-weight: 600; color: {MUTED}; min-width: 30px; text-align: right; padding-top: 3px;}
.serp-crumb {font-size: 0.82rem; color: #3C4043; overflow-wrap: anywhere;}
.serp-result a.serp-title, .serp-title {display: inline-block; font-size: 1.1rem; color: #1A0DAB !important; text-decoration: none !important; line-height: 1.35; margin: 2px 0;}
.serp-result a.serp-title:hover {text-decoration: underline !important;}
.serp-desc {font-size: 0.9rem; color: #4D5156; line-height: 1.55;}

/* Site audit signals */
.sig {display: flex; gap: 14px; align-items: flex-start; padding: 12px 0; border-bottom: 1px solid {LINE_SOFT};}
.sig:last-child {border-bottom: none;}
.sig-tag {flex: 0 0 96px; text-align: center; font-size: 0.72rem; font-weight: 600; padding: 3px 0; border-radius: 999px; letter-spacing: 0.01em;}
.sig-title {font-weight: 600; line-height: 1.4; color: {INK};}
.sig-detail {color: {MUTED}; font-size: 0.85rem; margin-top: 2px; overflow-wrap: anywhere; line-height: 1.5;}

/* Score tiles and grades */
/* Tiles in a row share one card, divided by hairlines */
.tiles {display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 0; margin: 6px 0 16px 0;
  {CARD} overflow: hidden;}
.tile {padding: 14px 16px 13px 16px; border-left: 1px solid {LINE_SOFT}; margin-left: -1px;}
.tile-label {color: {MUTED}; font-size: 0.75rem; font-weight: 500;}
.tile-value {font-size: 1.5rem; font-weight: 600; font-feature-settings: "tnum"; line-height: 1.25; display: flex; align-items: center; gap: 10px; color: {INK};
  letter-spacing: -0.02em; margin-top: 2px;}
.tile-grade {display: inline-block; font-size: 0.85rem; padding: 1px 9px; border-radius: 999px; letter-spacing: 0;}
.tile-sub {color: {FAINT}; font-size: 0.74rem; margin-top: 3px;}
.cats {display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 10px; margin: 0 0 18px 0;}
.cat {display: flex; gap: 12px; align-items: center; {CARD} padding: 10px 12px;}
.cat-grade {font-weight: 600; width: 32px; height: 32px; border-radius: {RADIUS_CTRL}; display: flex; align-items: center; justify-content: center; flex: 0 0 32px;}
.cat-name {font-weight: 600; font-size: 0.87rem; line-height: 1.25; color: {INK};}
.cat-sub {color: {MUTED}; font-size: 0.75rem;}

/* Presets menu */
[class*="st-key-preset_"] button {width: 100%; justify-content: flex-start; padding-left: 0.2rem;}
[class*="st-key-preset_"] button > div {justify-content: flex-start; width: 100%;}
[class*="st-key-preset_"] button p {font-weight: 600; color: {ACCENT_HOVER}; text-align: left;}
[data-testid="stMarkdownContainer"] p.preset-help {font-size: 0.8rem; color: {MUTED}; margin: -0.85rem 0 0.35rem 0.2rem;}

/* Business Profile audit */
.gbp-name {font-size: 1.2rem; font-weight: 600; margin: 0 0 4px 0; color: {INK}; letter-spacing: -0.01em;}
.gbp-name a {color: {INK}; text-decoration: none;}
.gbp-name a:hover {color: {ACCENT_HOVER};}
.gbp-facts {color: {MUTED}; font-size: 0.86rem;}

/* Schema checker, laid out like schema.org's validator */
.sv-head {display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 6px 16px; margin: 2px 0 12px 0;}
.sv-title {font-size: 1.4rem; font-weight: 600; color: {INK}; letter-spacing: -0.02em;}
.sv-count {font-size: 0.74rem; font-weight: 600; letter-spacing: 0.05em; text-transform: uppercase; color: {INK_3}; margin-left: 16px;}
.sv-count.bad {color: {BAD};}
.sv-count.warn {color: {WARN};}
.sv-label {font-size: 0.74rem; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase; color: {MUTED}; margin: 0 0 6px 0;}
.sv-def {font-size: 0.86rem; color: {LINK}; text-decoration: none; margin-left: 12px;}
.sv-problems {background: {BAD_SOFT}; border: 1px solid {BAD_LINE}; border-radius: 12px; padding: 12px 16px; margin: 0 0 12px 0; font-size: 0.86rem;}
[class*="st-key-card-schemarow"] {padding: 10px 16px !important;}
[class*="st-key-card-schemarow"] button p {font-weight: 600; color: {INK}; font-size: 1rem;}
.sv-tree {width: 100%; border-collapse: collapse; font-size: 0.86rem; margin-top: 4px;}
.sv-tree td {border-top: 1px solid {LINE_SOFT}; padding: 7px 10px; vertical-align: top;}
.sv-tree td.sv-k {font-weight: 600; color: {INK}; width: 42%;}
.sv-tree td.sv-v {color: {INK_3}; overflow-wrap: anywhere; font-feature-settings: "calt" 0;}  /* shows 592x1024 as written */
.sv-tree tr.sv-error {background: {BAD_SOFT};}
.sv-tree tr.sv-warning {background: {WARN_SOFT};}
.sv-msg {font-size: 0.82rem; font-weight: 500; margin-top: 3px;}
.sv-msg.error {color: {BAD};}
.sv-msg.warning {color: {WARN};}

/* Projects: one card per client */
[class*="st-key-card-pj-"] {padding: 14px 22px 12px 22px !important; gap: 0.35rem;}
[class*="st-key-card-pj-"]:hover {border-color: {CARD_HOVER};}
[class*="st-key-card-pj-"] [class*="st-key-pjname"] button p {font-size: 1.08rem; font-weight: 600; color: {INK}; letter-spacing: -0.01em;}
[class*="st-key-card-pj-"] [class*="st-key-pjname"] button:hover p {color: {ACCENT_HOVER};}
.pj-domain {color: {MUTED}; font-size: 0.85rem;}
.pj-grid {display: grid; grid-template-columns: 1.15fr 0.85fr 1fr 1.05fr 1fr 1.3fr; border-top: 1px solid {LINE_SOFT}; padding-top: 12px;
  margin-bottom: 1rem;}  /* Streamlit pulls the next element up 1rem to cancel a paragraph margin this block lacks */
.pj-cell {padding: 0 16px; border-left: 1px solid {LINE_SOFT}; min-width: 0;}
.pj-cell:first-child {border-left: none; padding-left: 0;}
.pj-label {font-size: 0.75rem; color: {MUTED}; margin-bottom: 4px; font-weight: 500;}
.pj-big {font-size: 1.5rem; font-weight: 600; font-feature-settings: "tnum"; color: {INK}; line-height: 1.3; letter-spacing: -0.02em; display: flex;
  align-items: center; flex-wrap: wrap; gap: 0 2px;}
.pj-big small {font-size: 0.72rem; font-weight: 600; margin-left: 6px; padding: 1px 7px; border-radius: 999px; letter-spacing: 0;}
.pj-up {color: {GOOD};} small.pj-up {background: {GOOD_SOFT};}
.pj-down {color: {BAD};} small.pj-down {background: {BAD_SOFT};}
.pj-none {color: {LINE_STRONG};}
.pj-sub {color: {MUTED}; font-size: 0.76rem; margin-top: 2px;}
/* The health score as a ring: --p is the score, --c the band's colour */
.pj-badge {width: 50px; height: 50px; border-radius: 50%; display: inline-grid; place-items: center; font-size: 1rem; font-weight: 600;
  color: {INK}; letter-spacing: -0.02em;
  background: radial-gradient(closest-side, {WHITE} 80%, transparent 82% 100%), conic-gradient(var(--c) calc(var(--p) * 1%), {LINE_SOFT} 0);}
.pj-rows {margin-top: 8px; font-size: 0.78rem; color: {INK_3};}
.pj-rows div {display: flex; justify-content: space-between; gap: 8px; padding: 1.5px 0;}
.pj-rows b {font-weight: 600; color: {INK}; font-feature-settings: "tnum";}
.pj-rows small {font-size: 0.7rem; font-weight: 600; margin-left: 4px;}
.pj-empty {color: {FAINT}; font-size: 0.8rem; margin-top: 6px;}
.pj-spark {margin-top: 8px;}
@media (max-width: 1100px) {.pj-grid {grid-template-columns: 1fr 1fr 1fr; row-gap: 14px;} .pj-cell:nth-child(4) {border-left: none; padding-left: 0;}}
@media (max-width: 640px) {.pj-grid {grid-template-columns: 1fr 1fr;} .pj-cell:nth-child(odd) {border-left: none; padding-left: 0;}
  .pj-cell:nth-child(4) {border-left: 1px solid {LINE_SOFT}; padding-left: 16px;}}

/* Local rank grid */
.lg-grid {display: grid; gap: 10px; justify-content: center; padding: 18px 0 8px 0;}
.lg-cell {border-radius: 50%; display: flex; align-items: center; justify-content: center; font-weight: 600; font-size: 0.9rem;
  box-shadow: 0 0 0 2px {WHITE}, 0 1px 3px rgba(15, 23, 42, 0.22); font-feature-settings: "tnum";}
.lg-cell.lg-home {box-shadow: 0 0 0 2px {WHITE}, 0 0 0 5px {ACCENT};}
.lg-cell.lg-gap {background: transparent; box-shadow: none; border: 1px dashed {LINE_STRONG};}  /* left out of the scan */
.lg-legend {display: flex; flex-wrap: wrap; justify-content: center; gap: 6px 18px; font-size: 0.82rem; color: {INK_3}; margin: 8px 0 2px 0;}
.lg-key {display: inline-flex; align-items: center; gap: 6px;}
.lg-key i {width: 10px; height: 10px; border-radius: 50%; display: inline-block;}
.lg-note {text-align: center; color: {MUTED}; font-size: 0.8rem; margin-top: 4px;}
/* The map's own styles (pins, tooltips, summary card) are MAP_CSS in lg_report.py, inside the map's frame. */

@media (prefers-reduced-motion: reduce) {* {transition: none !important; animation: none !important;}}
</style>
"""
# Every colour in the CSS above is a token from the top of this file, written as {NAME}: change a token there and
# every place that uses it follows. (Not an f-string: every CSS brace would need doubling.) Google's own SERP colours
# are typed on purpose.
CSS_TOKENS = {k: v for k, v in dict(globals()).items() if k.isupper() and isinstance(v, str)}


def fill_tokens(text):
    """Swap {NAME} for that token's value, for style text kept outside this file (the map's MAP_CSS)."""
    return re.sub(r"\{([A-Z][A-Z0-9_]*)\}", lambda m: CSS_TOKENS[m.group(1)], text)


CSS = fill_tokens(CSS)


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
            st.markdown(f'<p class="crumbs">{html.escape(section)}<i>/</i><b>{html.escape(title)}</b></p>',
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
