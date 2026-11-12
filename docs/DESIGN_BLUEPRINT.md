# Design blueprint: "Quiet Ledger"

A refinement of the October 2026 look, not a new look. The dashboard is already white with one indigo accent. What makes it feel busy today is the number of small decorations: shadows on every card, indigo tints in six places, pills of four different shapes, three font weights above 600, and boxes inside boxes. This blueprint removes those so the data is the only thing that stands out.

Written 12 November 2026 after reading `ui.py`, `.streamlit/config.toml` and the Projects and Keyword explorer screens in the scratch preview.

## 1. The idea in one paragraph

Think of a well-set financial statement: white paper, hairlines, calm grey labels, dark numbers, and colour only where something needs attention. Indigo appears only on things you can act on (the main button, links, the selected tab, the focus ring) and on the first chart series. Everything that is "just structure" (the active page in the sidebar, Sandbox notes, step boxes, tags that carry no warning) becomes neutral grey. Depth comes from 1px lines, never from shadows, except on menus that float above the page.

Three tests for every screen:
1. Squint test: the first things seen are the page title, the main number or table, and at most one indigo button.
2. Count test: no more than one indigo filled element in view at a time.
3. Box test: never a bordered box inside a bordered box inside a card.

## 2. What must not change

- Every hard rule in `CLAUDE.md` (no double slashes, no em dashes, audit wording, cost estimates, never touch `secrets.toml`, never spend credit, Sandbox only while previewing).
- No change to logic, numbers, wording of findings, page names, widget keys or the order of things on a page. This is a styling pass.
- `ui.TABLE_ROW`, `ui.table_height()`, `ui.altair()`, `ui.card()`, `ui.page_header()` and the other shared helpers keep their names and arguments.
- Green, amber and red keep their meaning and their values. The KD bands, intent colours, Google's own colours in the SERP preview and the `ui.CHART` series order stay as they are (they passed the dataviz validator).
- Client demo mode still hides money and Live controls.
- The PDF (`tech_pdf.py`) is out of scope, apart from reusing any token whose value changes.

## 3. Tokens

Keep the token names in `ui.py`. Change only these values, and add the new ones. Mirror in `.streamlit/config.toml`.

| Token | Now | New | Why |
|---|---|---|---|
| `CANVAS` | `#F7F8FB` | `#FAFBFC` | Nearly white, so cards read as paper on paper |
| `LINE` | `#E2E8F0` | `#E5E8EE` | One border colour for cards, inputs, tables |
| card border (typed as `#E6E9F0` in `CARD` and the CSS) | `#E6E9F0` | use `LINE` | Removes a stray hex |
| `LINE_SOFT` | `#EEF2F6` | `#F0F2F5` | Dividers inside cards, chart grid |
| `FILL` | `#F8FAFC` | `#F7F8FA` | Table heads, hover |
| `FILL_2` (new) | none | `#F1F3F6` | Active page in the sidebar, segmented track |
| `LINE_STRONG` (new) | none | `#CBD2DC` | Border of a card or button on hover |
| `SHADOW` | two soft shadows | `none` | Cards are flat |
| `SHADOW_POP` (new) | typed in the popover rule | `0 8px 24px rgba(15, 23, 42, 0.10)` | The only shadow, for menus and popovers |
| `RADIUS_CARD` (new) | 14px | `12px` | |
| `RADIUS_CTRL` (new) | 10px | `8px` | Buttons, inputs, filter chips, expanders |
| `ACCENT`, `ACCENT_HOVER`, text greys, status colours | unchanged | unchanged | |

`ACCENT_SOFT` and `ACCENT_TINT` stay defined, but are used in two places only: the client's row in tables (`ROW_HIGHLIGHT`) and the client's result in the SERP preview.

In `config.toml`: `baseRadius = "8px"`, `buttonRadius = "8px"`, `borderColor = "#E5E8EE"`, `secondaryBackgroundColor = "#F7F8FA"`, `dataframeHeaderBackgroundColor = "#F7F8FA"`, `dataframeBorderColor = "#F0F2F5"`, `headingFontWeights = [600, 600, 600, 600, 600, 600]`, `headingFontSizes` first value `"1.5rem"`, `metricValueFontSize = "1.5rem"`, `metricValueFontWeight = 600`. Same border and fill values in `[theme.sidebar]`.

## 4. Type, spacing, shape

Type (Inter, base 14px, three weights only: 400, 500, 600; replace every 650 and 700):

| Use | Size | Weight | Colour |
|---|---|---|---|
| Page title | 1.5rem, tracking -0.02em | 600 | `INK` |
| Card title | 0.95rem | 600 | `INK` |
| Big number (KPIs, tiles, project cards) | 1.5rem, tabular numerals (`"tnum"`) | 600 | `INK` |
| Body | 0.875rem to 0.93rem | 400 | `INK_2` |
| Label above a number | 0.75rem | 500 | `MUTED` |
| Section label (sidebar, small caps) | 0.68rem, tracking 0.08em, uppercase | 600 | `FAINT` |
| Caption, hint | 0.8rem | 400 | `MUTED` |

Spacing: only 4, 8, 12, 16, 24, 32px. Card padding 20px 24px. 16px between cards. Page container max width 1360px, top padding 1.5rem.

Shape: cards 12px corners, controls 8px, and the full pill (999px) only for status tags and change pills. Nothing else is a pill.

## 5. Components

**Sidebar.** White, hairline right border. Active page: `FILL_2` background, `INK` text at weight 600, icon in `ACCENT` (the only indigo in the sidebar). Hover: `FILL`. The Sandbox note becomes plain `MUTED` text with a small grey dot in front, no box. The Live note keeps its amber tint (it means "this costs money"). The usage card loses its fill and border: a hairline above it, label, number, note, link.

**Page header.** Breadcrumb drops the "Intrycks SEO" root and shows "Research / Keyword explorer" in `FAINT` at 0.75rem. Title, then one line of subtitle in `MUTED`. 24px before the first card.

**Cards.** White, 1px `LINE`, 12px corners, no shadow. Project cards on hover: border goes to a new `LINE_STRONG` token (`#CBD2DC`), no shadow lift.

**Buttons.** Primary: `ACCENT` fill, white text, weight 600, no coloured glow. Secondary: white, 1px `LINE`, `INK_2` text, no shadow. Tertiary: `ACCENT` text. All 8px corners, 2.25rem high. One primary button per card at most.

**Inputs.** White, 1px `LINE`, 8px corners. Focus: `ACCENT` border plus the existing 3px soft ring (keep it, it is the keyboard focus sign).

**Segmented switches.** Track `FILL_2`, 8px corners. Chosen option white with a 1px `LINE` outline instead of a shadow.

**Filter bar.** Not a card of its own. It sits inside the search card under a `LINE_SOFT` divider, or directly on the canvas with no border. Chips: white, 1px `LINE`, 8px corners (not pills), 0.82rem text. A chip with a filter set: `INK` text, weight 600, `FILL_2` background.

**Example chips** (teeth whitening and so on): text links in `ACCENT`, separated by spacing, no pill background.

**Tabs.** As now: 2px `ACCENT` underline on the selected tab, `MUTED` text for the rest. Gap 24px.

**Tables.** Fill the card's full width. Header `FILL`, text `MUTED` at weight 500. Row height unchanged (31px, `TABLE_ROW`). Numbers right aligned with tabular numerals where the column config allows.

**Tags.** One shape: pill, 0.72rem, weight 600. `Sandbox sample` and `Saved copy` are neutral (`FILL_2` background, `INK_3` text). `Live data` stays amber, `Free check` stays green. Severity, grade, KD and intent labels keep their soft tints and dark text.

**KPIs and tiles.** Label above, number below, change pill beside the number. Columns divided by `LINE_SOFT` hairlines. Tiles in a row share one card with dividers when there are four or more, instead of four separate bordered boxes.

**Empty states.** Icon in `MUTED` on a `FILL_2` square (not indigo). The three steps become three plain columns divided by hairlines, each starting with a `FAINT` number: no fill, no border, no indigo tick.

**Notes and estimates.** The `.estimate` box and `st.alert` keep a tint only when they warn. A plain note is `MUTED` text with no box.

**Charts** (in `chart_theme`). Keep the theme. Add: bars no thicker than about 16px (set the bar size in the theme and check a one-row chart, which today draws a very fat bar), chart height worked out from the number of rows for horizontal bars (about 28px a row plus axes), legend text 11px. Grid stays `LINE_SOFT`, value axis only.

**Local rank grid and map.** Pins and legend unchanged. `MAP_CSS` in `lg_report.py` picks up the new border, radius and shadow tokens for its summary card and tooltips.

## 6. First job: make the CSS use the tokens

Today the big `CSS` string in `ui.py` types hex values by hand (about 200 of them), so a token change does nothing. Before any visual change:

1. Replace each hex in `CSS` with a placeholder filled from the tokens, the way `{CARD}` already works (for example `CSS.replace("{LINE}", LINE)` in a small loop over a dict of tokens). Do not turn the string into an f-string: CSS braces would all need doubling.
2. Leave Google's SERP colours and the KD and intent values as they are.
3. Run `py tests/run_all.py`. The screens must look identical after this step. Take the "before" screenshots now.

## 7. Order of work

1. Read `CLAUDE.md` and `docs/HANDOVER.md`. Run `py tests/run_all.py` to confirm a green start.
2. Start `dashboard-preview-scratch-data` (port 8503, Sandbox). Screenshot at 1440 wide: Projects, Keyword explorer after a Sandbox search, SERP checker, Rank tracker, Site audit, Technical audit, Schema checker, Local rank grid.
3. Section 6 (tokenise, no visual change). Tests.
4. Section 3 and 4 (token values, type, config.toml). Tests. Check the local grid map still draws.
5. Section 5, one component at a time in this order: cards and shadows, sidebar, buttons and inputs, tags, filter bar, empty states, KPIs and tiles, charts. Tests after each.
6. Search the other files for hex values typed outside `ui.py` (`views/`, `*_report.py`, `renderers.py`, `lg_report.py`) and point them at tokens.
7. Same screenshots again, side by side with the "before" set. Check 1100px and 640px widths on Projects.
8. Update the "Keep the Intrycks look" rule in `CLAUDE.md` and add a short entry to `docs/HANDOVER.md`.

## 8. Done means

- `py tests/run_all.py` passes.
- No card has a shadow; only popovers and menus do.
- A search of `ui.py` finds weights 400, 500 and 600 only.
- A search of the project finds no hex colour outside the token block in `ui.py`, `config.toml`, and the allowed exceptions (SERP preview, third-party files in `static/`).
- On every screenshot: at most one filled indigo element, and no box inside a box inside a card.
- No double slashes and no em dashes were added.
- Before and after screenshots are shown to the owner in plain language.

## 9. The prompt to give Opus

```text
Read CLAUDE.md, docs/HANDOVER.md and docs/DESIGN_BLUEPRINT.md, then carry out the blueprint.

This is a styling pass only: make the dashboard lighter, flatter and more minimal as the blueprint
describes ("Quiet Ledger"). Do not change logic, numbers, wording, page names or widget keys.

Follow section 7's order exactly. Start with section 6 (make the CSS in ui.py read its colours from
the tokens, with no visual change) and take "before" screenshots in the dashboard-preview-scratch-data
preview, in Sandbox. Run py tests/run_all.py after every step and stop if anything fails.

Never open .streamlit/secrets.toml, never switch to Live, never spend DataForSEO credit, never run the
daily update. No double slashes and no em dashes anywhere.

Where the blueprint and what Streamlit can really do disagree, keep the idea (flat, hairlines, one
indigo action per view, three font weights) and tell me what you changed and why.

When finished, show me before and after screenshots of Projects, Keyword explorer and Technical audit,
check them against section 8, and explain in plain language what changed. I am new to programming.
```
