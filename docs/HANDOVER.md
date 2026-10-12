# Handover notes

Built in a Claude.ai chat, then moved to Claude Code. This file records what exists, why it's built the way it is, and what's still open.

## Pages and status
- **Keyword explorer**: Matching terms, Exact match, Related searches, Topic ideas. Ahrefs and Semrush style filter bar with presets (Quick wins, Blog topics, Buyer keywords, Long tail, Rising topics, Local intent), quick-pick ranges for Volume and KD, per-filter Clear, keyword groups. Filters are sent to DataForSEO with the search (so only matches are paid for) and also applied locally (so changing a filter afterwards is free). The Questions toggle was removed at the user's request.
- **SERP checker**: Google results for a keyword, optionally at city level, with a client domain highlighted.
- **Competitors and gap**: competitor domains, then keywords a competitor ranks for that the client doesn't.
- **Local rank grid**: Google Maps rank at every point of a grid around a business, like Local Falcon. Add a business by pasting its Google Maps link (free, exact listing id) or by searching by name (one Live search). Metrics: SoLV (share of points in the top 3), ATRP (average rank, misses count as 21), ARP (average rank where found). Interactive Leaflet map with pins, hover cards and a summary card; Grid, Competitors, Point details and History tabs. Grid geometry was validated against WGS84 to within 0.002%.
- **Business Profile audit** (October 2026): the profile (Business Data `my_business_info/live`, keyword `cid:<id>`), one Google Maps search for the main keyword at the business's own location (13z, `search_places: false`) for competitors, and the newest reviews and latest posts as Priority tasks collected with `task_get` (free). About $0.019 with 50 reviews. 22 checks, Intrycks score and category grades, finding cards with full Maps or review URLs. Shares saved businesses with the Local rank grid through `business_picker.py`. Q&A left out for now: DataForSEO's docs page for its endpoint returned "not found" when this was built (October 2026). Tested in DataForSEO's real Sandbox (sample listing RustyBrick); not yet run on Live.
- **Site audit**: modules picked one by one (visibility, traffic history, top pages, top keywords, competitors, backlink profile, linking sites and anchors, link growth, technology and domain facts). "What stands out" turns data into Risk, Watch, Opportunity, Strength and Note statements.
- **Technical audit**: DataForSEO On-Page crawl, 50+ checks, an Ahrefs-style health score, category grades on the Intrycks rule, priority table with an Owner column, finding cards, What's working, Needs confirmation, pages, links, Lighthouse. Separate from the Site audit so crawl costs only apply when it's run.
- **Teamwork**: audit findings become Teamwork tasks assigned to the chosen owner (V3 API, Basic auth with the API key). Sent tasks are linked and not sent twice. Tested only against a mock so far.
- **Ticked keywords**: every keyword table (Keyword explorer, keyword gap, site audit Keywords tab, saved reports) has tick boxes. One ticked keyword opens in the SERP checker, ready but not run, in the market its numbers came from (and with the client highlighted for gaps and site audits). Any number can go into a keyword list.
- **Keyword lists**: named lists (one per client or topic) in `keyword_lists.json` in the data folder, kept out of Git. Re-adding a keyword updates its numbers; the same keyword in another country is a separate entry. Sandbox keywords are flagged. Remove, rename, delete, download CSV. Free.
- **Saved reports**: every Live search, reopened free.

## Decisions already made
- Streamlit app on the user's Windows PC, not hosted. Sharing with the team (Bob, Alaina, TJ) later would need hosting with a login.
- Semrush look, using Semrush's open-source Intergalactic design tokens; branding stays Intrycks.
- Dark sidebar around the light work area (October 2026), after comparing Semrush's and Ahrefs' current screens: both wrap a light canvas in dark navigation. Its colours are Intergalactic's "invert" tokens (#191B23 background, #2B2E38 raised, #8ECDFF links), set in `.streamlit/config.toml` under `[theme.sidebar]` and styled in `ui.py`. The sidebar uses `static/logo-on-dark.png`, a white version of `logo.png`; if the logo changes, make a new white version too. The balance turns amber with a note under $1.
- The local grid map uses Leaflet bundled in `static/leaflet`. Two earlier attempts failed on the user's machine: pydeck (WebGL) drew no pins, and a fixed HTML picture couldn't pan or zoom and had missing tiles. Tiles come from OpenStreetMap; CARTO Voyager is offered if a free CARTO key is added under `[carto]` in secrets.toml. Failed tiles retry up to 4 times.
- Local Finder isn't supported: its coordinate format couldn't be confirmed in DataForSEO's docs, and a wrong format would silently give wrong positions.
- KD shows in six Semrush bands; intent shows as I, N, C, T chips.
- DataForSEO's temporary faults (5xxxx) are retried once, after 2 seconds, for every request (`core.retry_once`). Timeouts aren't retried, because DataForSEO may already have run and charged the request. The business lookup on the local grid also gives a Google error (40101, 40103) or a timeout one more try, as it did before.
- Technical audit health score (October 2026): the share of crawled pages with no Critical or High finding, the way Ahrefs scores site health. Site-wide Critical or High findings count against the home page. Category grades keep the Intrycks rule (100 minus 15/8/3/1 per finding). The old rule gave the user's real 30-page crawl of intrycks.com 73; the new one gives 100, since it had only Medium and Low findings.
- Balance check (October 2026): a Live request whose estimate is more than the sidebar balance is stopped before anything is sent. Every paid call passes an estimate (`core.execute(..., estimate=)`, `core.require_funds`). The site audit checks once up front and counts only sections not already saved; the local grid checks before the first batch, so a scan is never half-sent. Prices: Labs $0.012 per request plus $0.00012 per row, Live Google results $0.002 per 10, Maps $0.0006 per point (Standard).
- Streamlit is pinned to 1.65.0 in `requirements.txt` (October 2026). Streamlit announced it will remove `st.components.v1.html`, which `lg_report.show_map` uses; moving the map to `st.iframe` is deferred until the user asks. pandas, altair and requests are capped below their next major versions.
- `E:\DataForSEO\CLAUDE.md` is only a pointer to this folder, so the two can't drift apart. `E:\DataForSEO\intrycks-seo-dashboard-claude-code` is an older copy whose tests and docs were merged in here; the user can delete it.
- Tests check answers, not just that screens load (October 2026). Expected values are worked out by hand from the sample data in `tests/`, and each was confirmed to fail when the matching code is broken on purpose. `tests/test_rules.py` checks the calculations directly; the other test files drive the screens. Sample expiry dates are relative to today so results don't drift.

## Open questions for the user
- First real Live runs of the local grid, Teamwork sending and the site audit still need checking against real data.

## Ideas the user may ask for next
Google Business Profile audit (Business Data API), AI search visibility (AI Optimization API), rank tracker with saved history, backlink gap and new or lost links, a schema checker, review monitoring, Google Trends.

## User preferences that apply here
No em dashes in user-facing copy; no double slashes anywhere; full URLs in audits; identify-only audit language; conversational consulting voice in audit text; deliver exactly what's asked, and for a small change show only the changed part.
