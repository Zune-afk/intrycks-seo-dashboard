# Intrycks SEO Dashboard

A private Streamlit dashboard for Intrycks (an SEO and web agency) built on DataForSEO data. The owner, ZunNurain, runs it on Windows and is new to programming: explain changes in plain language, give click-by-click steps, and keep replies short.

Read `docs/HANDOVER.md` before larger changes. It has the feature history, decisions already made, and open questions.

## Run it
- First time or after a dependency change: `setup.bat` (installs `requirements.txt`).
- Use `py`, not `python`: this PC has two Pythons, and only `py` (the one `setup.bat` and `run.bat` use) has the packages.
- Start: `run.bat`, or `py -m streamlit run app.py`. Opens at localhost:8501. It listens on 127.0.0.1 only (`[server] address` in `.streamlit/config.toml`): there is no login, so never bind it to other networks.
- As a desktop app: the Intrycks SEO shortcut (made by `make_shortcut.bat`) runs `desktop_app.py` with `pyw`: Streamlit on 127.0.0.1:8510, out of sight, in an Edge app window with its own profile in `%LOCALAPPDATA%\IntrycksSEO` (background mode off there, so closing the last window stops the dashboard). Don't open it while testing on the real data folder: set `INTRYCKS_DATA_DIR` to a scratch folder first.
- Tests (no credit used, simulated DataForSEO and Teamwork): `py tests/run_all.py`. Run them after every change and before saying a change works.
- Previewing in Claude's browser: `.claude/launch.json` has `dashboard-preview` (port 8502, the real data folder) and `dashboard-preview-scratch-data` (port 8503, an empty temporary data folder, for trying things without touching the user's lists or projects). Stay in Sandbox there.
- Streamlit is pinned in `requirements.txt` (see the note there). Before raising it, check the local grid map still draws.
- Tests state the right answer with `same`, `near` and `has` from `tests/checks.py`, worked out by hand from the sample data, not copied from the app's output. Add a check for any new calculation: logic in `tests/test_rules.py`, screens in the other test files.

## Hard rules
- **Never open, print or edit `.streamlit/secrets.toml`.** It holds the DataForSEO API password and the Teamwork key. A permission rule blocks it. If credentials need changing, tell the user what to edit.
- **Never spend DataForSEO credit without asking first.** The account runs on a tiny balance. Use Sandbox mode in the app, or the mocks in `tests/`. Show the cost estimate before any Live call.
- **Never create real Teamwork tasks while testing.** Use the mock in `tests/harness.py`.
- **No double slashes anywhere** in code, copy or docs. Build URLs as `"https:" + "/" * 2 + host`, use `int(a / b)` instead of the integer division operator, and use `#` comments. Third-party files in `static/fonts` and `static/leaflet` are the only exceptions.
- **No em dashes** in anything the user or a client sees.
- **Audit wording identifies, it doesn't prescribe**: no "fix", "should" or "recommend" in findings. Finding cards use What, Where (full URLs, never slugs), Evidence, Impact.
- **Technical audit scoring**: the health score is the share of crawled pages with no Critical or High finding (Ahrefs style, chosen by the user October 2026). Category grades use the Intrycks rule: start at 100, deduct 15/8/3/1 per finding (Critical/High/Medium/Low), floor 0.
- **Every paid request passes a cost estimate** (`core.execute(..., estimate=)` or `core.require_funds`), so a Live run that costs more than the balance stops before anything is sent.
- Keep the Intrycks look (redesigned October 2026, the user asked for white with one premium accent): every colour is a token at the top of `ui.py` (mirrored in `.streamlit/config.toml`), so don't type new hex values elsewhere. White sidebar and white cards (fine #E6E9F0 border, 14px corners) on a #F7F8FB canvas, slate greys, Inter font, one indigo accent #4F46E5 for buttons, links, the active page and the first chart series. Green, amber and red only where they mean something. Labels (severity, grades, intent) are soft tints with dark text. Draw charts with `ui.altair()` so the chart theme applies; new series colours come from `ui.CHART` in order (checked with the dataviz palette validator). Size tables with `ui.table_height()`.

## Files
- `app.py`: shell, sidebar (Sandbox or Live switch, your usage over 30 days), navigation. Projects is the home page.
- `clients.py` and `clients_report.py`: Projects page (Ahrefs-style client cards: health, domain rank, referring domains, traffic, keywords, tracked keyword groups; history in `client_history.json`, not in Git). `daily_update.py`: the daily run (rank checks daily, domain numbers and a crawl weekly, balance checked first), started by Windows Task Scheduler through `scheduler.py`. Never switch the scheduled task on or run the daily update while testing: it spends Live credit. `project_form.py`: the add-a-client form shared with the Rank tracker.
- `core.py`: DataForSEO client (`call_api`, `call_api_batch`), error meanings, saved results, helpers. Every Live charge is appended to `spend_log.jsonl` (not in Git) the moment DataForSEO reports it; the sidebar's usage (`core.usage`, last 30 days, by day and by kind) reads that log, since saved results are replaced when a search is run again. The account balance is read for cost checks but never shown (user's choice, November 2026): messages say "more than the credit left", without the amount. `valid_domain` is checked before paid domain requests. Data folder is `INTRYCKS_DATA_DIR` or the app folder.
- `ui.py`: design tokens, CSS, shared pieces (page header, cards, status line, empty states).
- `keyword_engine.py` and `renderers.py`: keyword filters (sent to DataForSEO and mirrored locally), tables, charts.
- `site_audit.py`: Site audit modules, signals ("What stands out"), tabs, brand terms (typed ones in `brand_terms.json`, not in Git), spam signs in the backlinks (`link_health`).
- `tech_audit.py` and `tech_report.py`: On-Page crawl lifecycle, findings engine (evidence from extra free link lists and per-page lookups, broken links in the site template counted once, page types and exclude patterns, charged cost, failed crawls, sitemap and hreflang checks, crawl compare), report screens. `tech_pdf.py`: its client-ready PDF (`outline` is the content, `report` lays it out on the PDF engine).
- `teamwork.py`: Teamwork V3 API, sends audit findings as tasks.
- `competitor_engine.py` and `competitor_report.py`: finding competitors (Local, Country, Worldwide; the client's keywords or chosen keywords), the Match and visibility scores, the left-out list with reasons, tracking for a client. Used by the Competitors page, a client's Competitors tab, the Site audit and Saved reports.
- `keyword_lists.py`: named keyword lists in `keyword_lists.json` (not in Git). Keyword tables in `renderers.py` have tick boxes to add to a list or open one keyword in the SERP checker.
- `localgrid.py` and `lg_report.py`: Local rank grid (Google Maps positions across a grid), Leaflet map.
- `rank_tracker.py` and `rank_report.py`: Rank tracker (projects in `rank_projects.json`, not in Git; queued Google checks; movement and history).
- `gbp_audit.py` and `gbp_report.py`: Business Profile audit (profile, reviews, posts, Maps competitors and their categories, words in reviews, findings). `nap_check.py`: its name, address and phone check on the website and directory listings. `business_picker.py`: the business card shared with the Local rank grid.
- `schema_check.py` and `schema_report.py`: Schema checker (reads a page with `requests`, parses JSON-LD, Microdata and RDFa with the standard library, validates against `static/schemaorg-vocab.json`). The report is laid out like validator.schema.org: JSON-LD @id links are followed, linked nodes show inside the item that links to them, and the page's code is saved in `saved_results/page_code` in the data folder. `tools/build_schema_vocab.py` rebuilds that file from a new schema.org release.
- `client_demo.py`: a client demo (a copy of one client's data in `demos/` in the data folder, not in Git) made from a client's Settings tab, opened by its own desktop shortcut (`desktop_app.py --demo`) in client demo mode: `core.PRESENTER`, from `INTRYCKS_PRESENTER=1`. Demo mode hides the balance, spending, Saved reports, Settings, daily update, Teamwork and costs, keeps Sandbox on, and `core.demo_guard` refuses paid Live requests. Keep new money or Live controls out of demo mode. `tools/team_copy.py` (`make_team_copy.bat`): a zip of the program for a teammate, never the data files or secrets.
- PDF reports: `pdf_report.py` is the engine. A `Report` is an HTML page in the dashboard's look (ui.CSS plus print styles, Inter embedded, Altair charts drawn to SVG with vl-convert), printed to PDF by Edge headless in a throwaway profile; `download_button` builds only when pressed. `static_map` puts OpenStreetMap tiles together with Pillow (two at a time, kept 30 days in `location_cache/map_tiles`) and draws pins over them. One module per report: `pdf_site_audit.py`, `pdf_local_grid.py`, `pdf_gbp.py`, `pdf_rank.py`, `pdf_client.py`, `pdf_competitors.py`, `pdf_serp.py`, `pdf_schema.py`, `pdf_keywords.py`, `tech_pdf.py`. PDFs are client-ready: no costs, credit, owners, Teamwork or screen instructions; every tab one after another. Button keys are `pdf-{ctx}-{key}`.
- `views/`: one file per page. `static/`: logo, Inter font, Leaflet.
- `tests/`: `harness.py` patches `requests` to return fixtures; `test_*.py` drive the app with Streamlit's AppTest.

## DataForSEO facts that matter
- Hosts: `api.dataforseo.com` (Live, costs credit) and `sandbox.dataforseo.com` (free sample data). Every Live result is saved and reused unless "Fetch fresh data" is on.
- Status codes: 20000 ok, 20100 task created, 40100 login rejected, 40101 Google error, 40102 no results (treat as empty, not as an error), 40103 task failed, 40200/40210 low balance, 5xxxx DataForSEO's own temporary fault (not charged, retried once by `core.retry_once`).
- Only creating a task costs money; collecting results (task_get, tasks_ready, On-Page summary and pages) is free.
- Google Maps (local grid): Standard queue $0.0006 per point, Priority $0.0012, Live $0.002. `location_coordinate` is "lat,lng,zoomz" with up to 7 decimals. Set `search_places: false` for grid points. Depth up to 100 costs the same.
- Labs filters accept up to 8 conditions; regex is RE2 (avoid backslashes). On-Page crawl from $0.00015 per page; content parser (one page, live) $0.00015; Lighthouse $0.005 per page.
