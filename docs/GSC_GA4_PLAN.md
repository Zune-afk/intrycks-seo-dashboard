# Search Console and GA4 in the client projects: the plan

Researched 18 November 2026 from Google's own documentation (Search Console API, GA4 Data and Admin APIs, Google
Auth Platform). Built the same day, all at once (the user's choice), with several Google accounts (the user's clients
sit in different accounts). Not yet tried on a real Google account. How to use it: README, Projects, Search Console
and GA4.

## What it gives you

- Connect Google once, then pick each client's Search Console property and GA4 property from a list in the client's
  Settings tab.
- The client card on Projects gains two numbers: **Clicks** (Search Console) and **Organic sessions** (GA4), with the
  change over the chosen period.
- Two new tabs on each client: **Search Console** and **Analytics**.
- The client PDF gains both sections. Client demos show the saved numbers, with no Google controls.
- Free: Google charges nothing for these APIs, and no DataForSEO credit is used.

> Changed 25 November 2026: the user chose a robot account (service account) and one Google connections page
> instead of the sign-in below and the Settings dropdowns. See HANDOVER and README; the rest of this plan stands.

## 1. Signing in to Google (once per person)

**Chosen: Google's "Desktop app" sign-in, read-only.** You sign in with the Google account that already sees your
clients' Search Console and GA4. Each teammate signs in with their own account in their own copy.

Why not the alternative (a "service account" robot email):
- every client would have to add the robot's email to their Search Console and GA4;
- Google now blocks the key file it needs by default on new Workspace accounts (since May 2024);
- one key file would be shared by everyone.

How it works:
1. One-time setup in Google Cloud (about 10 minutes, click steps given when it's built). You create a project, switch
   on three free APIs (Search Console API, Analytics Data API, Analytics Admin API), and download one small sign-in
   file.
2. In the dashboard sidebar, **Google account** > choose that file > **Sign in**. Your browser opens Google's
   sign-in page and you press Allow. The sidebar then shows which Google account is connected, with **Sign out**.

Safety:
- **Read-only access.** The dashboard can't change anything in Search Console or GA4.
- The sign-in is kept in the data folder (`google_token.json`). It is never put in Git, a team copy or a client
  demo, and Claude is blocked from opening it, like `secrets.toml`.
- **Sign out** cancels the sign-in at Google too.

If intrycks.com is on Google Workspace, the sign-in is set to **Internal** (only intrycks.com accounts):
- no Google review is needed;
- there is no "unverified app" warning;
- the sign-in doesn't expire after 7 days.

If it isn't on Workspace, the sign-in is published as External. You'll see a one-time "Google hasn't verified this app"
screen (click Advanced, then continue), which is fine for up to 100 people.

## 2. Connecting a client

- In the client's **Settings** tab, a **Google data** section has two dropdowns:
  - **Search Console property**: every site your account can read.
  - **GA4 property**: every property, shown as account and property name.
- The dashboard pre-selects the matches for the client's domain:
  - Search Console prefers the Domain property (`sc-domain:client.com`), which covers http, https, www and
    subdomains.
  - GA4 matches on the website address in the property's data stream.
- Press **Save**, and the first 16 months of data are fetched. That takes a few seconds.
- Either can be left empty: a client with only Search Console still gets the Search Console tab.
- If a client hasn't given you access yet, the section says so. They add your email in Search Console (Settings >
  Users and permissions, **Restricted** is enough) and in GA4 (Admin > Property access management, **Viewer**).

## 3. The Search Console tab

- **Headline numbers** for the chosen period, each with its change from the period before: clicks, impressions, CTR
  and average position.
- **Trend**: clicks and impressions on two separate charts (never one chart with two scales), with the last few days
  marked "may still change".
- **Queries** and **Pages** tables. Each shows clicks, impressions, CTR, position and their change. Their tick boxes
  add queries to a keyword list, to the client's tracked keywords, or open one in the SERP checker.
- **Countries** and **Devices**.
- **Opportunities**. The cut-offs are judgement calls, stated on screen, and the wording identifies rather than
  prescribes:
  - *Close to page one*: positions 8 to 20 with many impressions.
  - *CTR below expected*: clicks well under what the site's own CTR curve gives for that position.
  - *Falling*: queries and pages with the biggest drop in clicks against the previous period.
  - *Several pages for one query*: two or more pages each taking a real share of a query's impressions.
- **Brand and non-brand** split. Google's own branded label is used where the property has it (added to the API in
  November 2026; checked on a real property before it is relied on). Otherwise the dashboard uses the brand terms the
  Site audit already keeps.

## 4. The Analytics tab (GA4)

- **Organic search** headline numbers, each with its change: sessions, users, engagement rate, key events (GA4's
  name for conversions since 2024), and revenue (only when the property records any).
- **Share of organic**: organic sessions out of all sessions, and the channel split.
- **Trend** of organic sessions.
- **Top organic landing pages**, joined with Search Console clicks for the same page, so one table shows searches,
  clicks, sessions and key events side by side.
- **Devices** and **countries** for organic traffic.

## 5. Getting the numbers right

These are the traps the research turned up. Each is handled on purpose and checked in the tests:

- **Average position**: weighted by impressions, `sum(position x impressions) / sum(impressions)`, never a plain
  average.
- **CTR**: worked out again as clicks / impressions, never an average of CTRs.
- **Hidden queries**: Google leaves rare queries out of the query rows, so the query table adds up to less than the
  total. The total comes from the date-only figures, and the hidden share is shown ("12% of clicks are from queries
  Google doesn't list").
- **Pages vs site totals**: Google counts page totals and site totals differently, so the two are never added
  together.
- **Delays and time zones**:
  - Search Console runs 2 to 3 days behind and on California time. GA4 runs a day behind and on the property's own
    time zone.
  - Each tab says which days it covers, and the newest days are marked as still changing.
- **History**: Search Console keeps only 16 months. The dashboard saves every day it fetches, so a client's history
  grows past 16 months from the day they're connected.
- **GA4 limits**: "(not set)" landing pages are shown as their own row. When GA4 groups rows into "(other)" or
  withholds small numbers, a note says so.
- **Key events**: these count only from the day an event was marked as a key event. This is noted on screen.

## 6. Fetching and storing

- New days are fetched one at a time and kept. GA4 tables come in one batched request per client. Both stay far
  inside Google's limits (Search Console: 1,200 requests a minute per site; GA4: 200,000 tokens a day per property).
- Data is refreshed when you open a client and it's over a day old, or with **Refresh**. The daily update also
  refreshes it, still free, after the DataForSEO checks.
- Where it's stored: `google_data/` in the data folder, one file per client. It is not in Git, and it is copied into
  that client's demo.
- How it's built:
  - Plain `requests` calls, and the sign-in written with Python's standard library (as built: no new packages to
    install). Google's client libraries aren't needed.
  - The tests' fake web answers the Google calls too, so the tests never touch your Google account.

## 7. Files

- New:
  - `google_auth.py`: sign-in, sign-out and the account in use.
  - `gsc.py` and `ga4.py`: fetching, storing and the sums.
  - `google_report.py`: the two tabs and the card numbers.
  - `tests/fixtures_google.py` and `tests/test_google.py`: hand-worked answers.
- Changed:
  - `app.py`: sidebar Google account.
  - `clients_report.py`: the card, the tabs and the Settings section.
  - `daily_update.py`, `pdf_client.py`, `client_demo.py` and `tools/team_copy.py`: leave out the sign-in, copy the
    data.
  - `.gitignore`, `tools/team_copy.py`, `.claude/settings.json`: keep the sign-in files out of Git, team copies and Claude's reach.
  - CLAUDE.md, README and HANDOVER.

## 8. Build order

1. Sign-in, the property pickers, the Search Console tab and the card's Clicks.
2. The Analytics tab and the joined landing pages.
3. Opportunities, brand split, daily update, PDF and demo copy.

Each step is tested and committed on its own, and tried on one real client before the next.

## The user's answers

- intrycks.com is on Google Workspace: Internal when every Google account used is an intrycks.com address,
  otherwise External and published.
- Clients sit in different Google accounts, so several accounts can be signed in at once; each client remembers which
  account its properties come from.
