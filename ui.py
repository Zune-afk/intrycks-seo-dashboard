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

/* Business Profile audit */
.gbp-name {font-size: 1.15rem; font-weight: 700; margin: 0 0 4px 0;}
.gbp-name a {color: #006DCA; text-decoration: none;}
.gbp-facts {color: #6C6E79; font-size: 0.86rem;}

/* Schema checker, laid out like schema.org's validator */
.sv-head {display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 6px 16px; margin: 2px 0 10px 0;}
.sv-title {font-size: 1.45rem; font-weight: 600; color: #191B23;}
.sv-count {font-size: 0.78rem; font-weight: 600; letter-spacing: 0.04em; text-transform: uppercase; color: #484A54; margin-left: 16px;}
.sv-count.bad {color: #D1002F;}
.sv-count.warn {color: #C33909;}
.sv-label {font-size: 0.78rem; font-weight: 600; letter-spacing: 0.04em; text-transform: uppercase; color: #6C6E79; margin: 0 0 4px 0;}
.sv-def {font-size: 0.86rem; color: #006DCA; text-decoration: none; margin-left: 12px;}
.sv-problems {background: #FFF0F3; border-left: 3px solid #D1002F; border-radius: 4px; padding: 10px 14px; margin: 0 0 12px 0; font-size: 0.86rem;}
[class*="st-key-card-schemarow"] {padding: 10px 16px !important;}
[class*="st-key-card-schemarow"] button p {font-weight: 700; color: #191B23; font-size: 1rem;}
.sv-tree {width: 100%; border-collapse: collapse; font-size: 0.86rem; margin-top: 4px;}
.sv-tree td {border-top: 1px solid #F0F0F4; padding: 6px 10px; vertical-align: top;}
.sv-tree td.sv-k {font-weight: 600; color: #191B23; width: 42%;}
.sv-tree td.sv-v {color: #484A54; overflow-wrap: anywhere; font-feature-settings: "calt" 0;}  /* shows 592x1024 as written */
.sv-tree tr.sv-error {background: #FFF0F3;}
.sv-tree tr.sv-warning {background: #FFF8EC;}
.sv-msg {font-size: 0.82rem; font-weight: 500; margin-top: 3px;}
.sv-msg.error {color: #D1002F;}
.sv-msg.warning {color: #C33909;}

/* Projects: one card per client, laid out like Ahrefs' dashboard */
[class*="st-key-card-pj-"] {padding: 12px 20px 10px 20px !important; gap: 0.35rem;}
[class*="st-key-card-pj-"] [class*="st-key-pjname"] button p {font-size: 1.12rem; font-weight: 700; color: #191B23;}
.pj-domain {color: #6C6E79; font-size: 0.86rem;}
.pj-grid {display: grid; grid-template-columns: 1.15fr 0.85fr 1fr 1.05fr 1fr 1.3fr; border-top: 1px solid #E0E1E9; padding-top: 10px;
  margin-bottom: 1rem;}  /* Streamlit pulls the next element up 1rem to cancel a paragraph margin this block lacks */
.pj-cell {padding: 0 14px; border-left: 1px solid #E0E1E9; min-width: 0;}
.pj-cell:first-child {border-left: none; padding-left: 0;}
.pj-label {font-size: 0.82rem; color: #484A54; margin-bottom: 2px;}
.pj-big {font-size: 1.55rem; font-weight: 600; color: #191B23; line-height: 1.25; font-feature-settings: "tnum";}
.pj-big small {font-size: 0.8rem; font-weight: 600; margin-left: 6px;}
.pj-up {color: #007C65;} .pj-down {color: #D1002F;} .pj-none {color: #A9ABB6;}
.pj-sub {color: #6C6E79; font-size: 0.78rem; margin-top: 2px;}
.pj-badge {display: inline-block; min-width: 40px; padding: 2px 8px; border-radius: 15px; color: #FFFFFF; font-weight: 700;
  font-size: 1.15rem; text-align: center; font-feature-settings: "tnum";}
.pj-rows {margin-top: 8px; font-size: 0.8rem; color: #484A54; font-feature-settings: "tnum";}
.pj-rows div {display: flex; justify-content: space-between; gap: 8px; padding: 1px 0;}
.pj-rows b {font-weight: 500; color: #191B23;}
.pj-empty {color: #A9ABB6; font-size: 0.82rem; margin-top: 6px;}
.pj-spark {margin-top: 6px;}
@media (max-width: 1100px) {.pj-grid {grid-template-columns: 1fr 1fr 1fr; row-gap: 14px;} .pj-cell:nth-child(4) {border-left: none; padding-left: 0;}}
@media (max-width: 640px) {.pj-grid {grid-template-columns: 1fr 1fr;} .pj-cell:nth-child(odd) {border-left: none; padding-left: 0;}
  .pj-cell:nth-child(4) {border-left: 1px solid #E0E1E9; padding-left: 14px;}}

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
/* The map's own styles (pins, tooltips, summary card) are MAP_CSS in lg_report.py, inside the map's frame. */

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
    elif how == "free" or (how == "saved" and record.get("mode") == "free"):
        tag = '<span class="tag ok">Free check</span>'
        pasted = (record.get("extra") or {}).get("source") == "code"
        text = (f"Checked {core.format_date(record.get('created'))}. "
                + ("Pasted code" if pasted else "Read straight from the page") + ", no credit used. "
                + ("Saved to your library." if how == "free" else "Check the page again for an up to date result."))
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


def sparkline(values, width=132, height=30, color=SERP_BLUE, label="Search volume over the last 12 months"):
    values = [v for v in (values or []) if v is not None]
    if len(values) < 2:
        return ""
    lo, hi = min(values), max(values)
    span = (hi - lo) or 1
    step = width / (len(values) - 1)
    points = " ".join(f"{i * step:.1f},{height - 3 - (v - lo) / span * (height - 6):.1f}" for i, v in enumerate(values))
    return (f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" '
            f'aria-label="{html.escape(label, quote=True)}"><polyline points="{points}" fill="none" '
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
