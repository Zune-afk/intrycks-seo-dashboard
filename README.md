# Intrycks SEO Dashboard

A private SEO workbench that runs on your computer and pulls data from your DataForSEO account. Pages are listed in the left sidebar:

- **Projects** (the home page): every client on one screen, like Ahrefs' dashboard, with health score, links, organic traffic and tracked keywords, updated every day if you switch the daily update on. Click a client for its full picture.
- **Keyword explorer**: keyword ideas with Ahrefs and Semrush style filters.
- **SERP checker**: Google's live results page for a keyword, down to a single city.
- **Competitors and gap**: who competes with a client, and the keywords a competitor wins that the client doesn't.
- **Rank tracker**: where a client ranks in Google for its keywords, check after check, with what moved.
- **Local rank grid**: where a business ranks in Google Maps across a grid of points around it, like Local Falcon.
- **Business Profile audit**: a client's Google Business Profile checked for gaps, with its newest reviews, latest posts, nearby competitors and their categories, and its name, address and phone across the web.
- **Site audit**: an SEO health check of a whole domain, built from sections you choose.
- **Technical audit**: a page-by-page crawl of a site, with a health score and a grade per category. Separate from the Site audit, so it only costs money when you start a crawl.
- **Schema checker**: any page's structured data (schema), its types, and anything that doesn't follow schema.org's rules. Free.
- **Saved reports**: every Live search, ready to reopen for free.
- **Keyword lists**: keywords you pick from any report, kept by client or topic.

## Updating

Changes are made in this folder with Claude Code, and each one is saved in Git, so any change can be undone. After a change to `requirements.txt`, double-click **setup.bat** once. Your `secrets.toml`, saved reports and keyword lists are never part of an update.

## First-time setup (new computer)

1. Install **Python 3.13, 64-bit** from python.org (Downloads, Windows, the newest 3.13 release, **Windows installer (64-bit)**). On the first installer screen, tick **Add python.exe to PATH**, then click **Install Now**. Newer Pythons such as 3.14, and 32-bit ones, can't install some of the dashboard's parts (setup.bat stops with "Failed building wheel for pyarrow"); setup.bat, run.bat and make_shortcut.bat pick a 3.13, 3.12 or 3.11 64-bit Python by themselves when there are several.
2. Extract the dashboard zip somewhere easy to find, like Documents.
3. Open the **.streamlit** folder, open **secrets.toml** with Notepad, and paste your API login and API password from the API Access page at app.dataforseo.com. Keep the quote marks and save. The API password is not the password you sign in with.
4. Double-click **setup.bat**, wait for "All set", then double-click **run.bat**.

If Windows shows "Windows protected your PC", click **More info**, then **Run anyway**.

## Open it as an app

The dashboard can open in its own window, like any program: the Intrycks icon on the taskbar, no browser tabs or address bar.

1. Double-click **make_shortcut.bat** once. It puts an **Intrycks SEO** shortcut on the desktop and in the Start menu.
2. Double-click **Intrycks SEO** to open the dashboard. A small Intrycks card shows while it starts (a few seconds), then the window opens. To keep it on the taskbar, right-click its icon there and pick **Pin to taskbar**.
3. Close the window to stop the dashboard. Opening the shortcut again while it's open gives a second window.

It still runs on your computer in the background, and only your computer can reach it. The window is Microsoft Edge without its toolbar, so downloads (CSV and PDF) go to your Downloads folder as usual, and links to client sites open in Edge. **run.bat** still opens the dashboard in your browser, as before, and both can be open at once. If the window ever doesn't open, the details are in `%LOCALAPPDATA%\IntrycksSEO\dashboard.log`.

## The sidebar

**Data source** switches between **Sandbox** and **Live**.
- Sandbox returns made-up sample data for free. Use it to learn the screens.
- Live returns real data and uses credit. The cost of each search shows in a pop-up and in the line above the results, and in your usage.

Under it you'll see **Your usage**: the Live credit used on this computer in the last 30 days, and today. **Usage details** shows each day as a chart and what the credit went on (Google results, site crawls, backlinks and so on). Each person's copy keeps its own usage, so it shows what they used, not the whole account. The account's balance isn't shown; when it drops under $1 a note says the credit is running low. On Live, **Fetch fresh data** decides whether repeating a search reuses your saved copy (free) or asks DataForSEO again (uses credit).

**Not enough credit?** If a Live search would cost more than the credit left on the account, the dashboard stops it before anything is sent and tells you the cost. Saved copies still open for free.

**Country and language** live in the button at the top right of each page. They apply everywhere.

## Projects

Every client on one screen, laid out like Ahrefs' dashboard. A client is a Rank tracker project with a few extras (a folder, a star, competitors), so a client added here shows in the Rank tracker too, and the other way round.

1. Press **Add client**: the client's name and domain, and optionally a folder (like "Alaina's Clients"), up to 3 competitors and the keywords to track. Country, city, device, how many results to look through and the queue stay fixed so every check compares like with like. Adding a client is free.
2. Each client gets a card:
   - **Health score**: from the client's latest Technical audit, the share of crawled pages with no Critical or High issue, with the pages crawled, redirected, broken (anything but 2xx and 3xx) and blocked by robots.txt, as Ahrefs counts them.
   - **Domain rank**: DataForSEO's link score out of 100. It plays the part of Ahrefs' DR but isn't the same number.
   - **Referring domains**: root domains linking to the site (subdomains aren't counted separately, as in Ahrefs).
   - **Organic traffic** with its value (what the traffic would cost in Google Ads), and **organic keywords**, for the client's country.
   - **Tracked keywords**: how many, how many moved up and down, and how many sit in #1-3, #4-10, #11-20 and #21+.
   - Green and red numbers are the change since the start of the period picked at the top (**Last 7 days**, **Last 30 days** or **Last 3 months**), with a trend line. Until there are that many days of numbers, changes compare with the first ones.
3. **Show competitors** puts the competitors' domain rank, referring domains, traffic and keywords next to the client's.
4. The folder buttons show one folder, or the **Starred** clients (press the star on a card). **Sort** orders the cards. To remove a client, press the **three dots** at the top right of its card, tick **Yes, remove this client**, then **Remove client**. Its rank checks, audits and other saved reports stay in Saved reports.
5. Click a client's name for its full picture: the same numbers, then **Rankings** (every keyword, what moved, history, competing domains), **Trends** (charts of every number over time), **Technical audit**, **Site audit**, **Competitors** and **Settings** (folder, competitors, keywords, the daily update, the scheduled crawl, or remove the client). **Competitors** shows the tracked competitors' numbers, then finds more: **Local** reads the client's latest rank check, so it costs nothing and stays up to date with the daily update; **Country** and **Worldwide** search DataForSEO (about $0.024 and $0.09, reopened free afterwards). Tick sites and press **Track** to add them.

### Search Console and GA4

Each client can show its own Google Search Console and Google Analytics 4 numbers. It's free (Google doesn't charge, and no DataForSEO credit is used) and read-only: the dashboard can see Search Console and GA4, never change them.

**Once, about 15 minutes: the robot account.** The dashboard reads Search Console and GA4 as a "robot" (a Google Cloud service account): a Google account of its own that only reads what it's given. No sign-in screens, and nothing runs out. The **Google connections** page (under Clients) shows these steps too. Signed in to Google with your intrycks.com account:
1. Open console.cloud.google.com and pick your Intrycks SEO project at the top (or make one: **New project**).
2. **APIs and services**, **Library**: **Enable** **Google Search Console API**, **Google Analytics Data API** and **Google Analytics Admin API**. All three are free.
3. **IAM and admin**, **Service accounts**, **Create service account**. Name it intrycks-seo, press **Create and continue**, then **Done**. It needs no roles.
4. Click the robot, open **Keys**, **Add key**, **Create new key**, **JSON**, **Create**. A file downloads.
5. In the dashboard, open **Google connections** and choose that file.

If step 4 says key creation is disabled: Google switches it off on new Workspace accounts. At the top, pick your organisation (intrycks.com), open **IAM and admin**, **IAM**, **Grant access**, type your email and give yourself the role **Organization Policy Administrator**. Pick the project again, open **IAM and admin**, **Organization policies**, search for "service account key creation", open **Disable service account key creation**, **Manage policy**, choose **Override parent's policy**, set **Enforcement** to **Off** and **Set policy** (do the same for a second policy of that name if there is one). Then try step 4 again.

**Give the robot each client's properties.** The page shows the robot's email with a copy button. For each client:
- Search Console: open the client's property, **Settings**, **Users and permissions**, **Add user**, paste the email, choose **Restricted**, **Add**. You need to be an Owner of the property.
- GA4: **Admin**, **Property access management**, the **+** button, **Add users**, paste the email, choose **Viewer**, untick **Notify**, **Add**. You need the Administrator role on the property.

**Choosing each client's properties.** The **Google connections** page lists every client in one table, with a Search Console dropdown and a GA4 dropdown on each row, holding every property the robot can see. The matches for each client's domain are picked for you (a Search Console Domain property first, since it covers http, https, www and subdomains). Check them, change any, and press **Save connections**: the numbers load straight away, and the **Status** column says "Working" with the client's clicks and sessions, or what went wrong. **Check every connection now** asks Google again for every client. Below the table, the properties no client uses yet are listed, so a missed one is easy to spot. Press **Reload the lists** after adding the robot to more properties. A client's **Settings** tab says which properties it reads.

**What you see.** The client's card gets a second row: Search Console clicks, impressions and average position, GA4 organic sessions and organic key events, with the change over the period picked at the top. Two tabs:
- **Search Console**: clicks, impressions, CTR and average position against the period before, clicks and impressions by day, then **Queries** (tick queries to check one in the SERP checker, add them to a keyword list, or track them for this client), **Pages**, **Opportunities** (close to page one, CTR below the site's usual, falling queries and pages, several pages for one query), **Brand** (brand, non-brand and searches Google doesn't list) and **Countries and devices**.
- **Analytics**: organic search sessions, users, engagement rate, key events, revenue when the site records any, and organic's share of all sessions; organic sessions by day and every channel's sessions; organic **Landing pages**; **Search Console and GA4** (each page's Search Console clicks beside its Google organic sessions, for the same days); **Devices and countries**.

The client's **Download PDF report** adds both. Client demos show the saved numbers, but never the robot's key.

**Why the numbers are what they are.** Search Console runs 2 to 3 days behind on California time, so its period ends on its last whole day; GA4's ends yesterday in the property's time zone. Google leaves rare searches out of the query list, so the queries add up to less than the total; the tab says how much. Page totals and site totals are counted differently by Google, so they're never added together. Average position is weighted by impressions, as Google does. The dashboard keeps every day it fetches, so a client's history grows past Google's 16 months from the day it's connected. The numbers refresh when you open a client and they're from an earlier day, when you press **Refresh**, and in the daily update.

**The daily update** (the **Daily update** button). Once a day, at the time you pick, for each client with the daily update on:
- a **rank check** of its keywords (every day)
- its **domain numbers** (every week: DataForSEO's traffic data only changes every few weeks, so daily would pay for repeats)
- its **Search Console and GA4** numbers, when connected (free)
- a **crawl** for the health score, on each client's schedule: every week, every 2 weeks, every month or off, in the crawl mode and up to the pages you pick under the client's Settings (every week, Standard mode, 100 pages unless changed). A crawl you start yourself counts, so the next scheduled one waits. Scheduled crawls check structured data and read the sitemap, like crawls from the Technical audit page, so the two compare like with like

It runs through Windows Task Scheduler while you're signed in to this computer, even with the dashboard closed. If the computer is off at that time, it runs as soon as it's back on. Before sending anything it adds up the day's cost and stops if that's more than your balance. Each run is listed under **Recent runs** in the same menu. **Run today's update now** runs it straight away. **Turn the daily update off** stops it.

**What it costs** (Live, DataForSEO's prices in October 2026). The **Daily update** menu shows the total for your clients. Rank checks are most of it:

| Per client | Cost |
|---|---|
| Rank check, each keyword, top 20, Standard queue | $0.0012 a day, about $0.036 a month |
| 50 keywords checked daily | about $1.80 a month |
| Domain numbers, weekly | about $0.26 a month for one client on its own, about $0.07 each with 10 clients (the link numbers for every client come from one shared request) |
| Crawl of 100 pages, weekly (Standard mode) | about $0.06 a month; With resources about $0.19, JavaScript about $0.64 |
| **50 keywords, everything** | **about $2.10 a month for one client, about $1.95 each with 10** |

So 10 clients with 50 keywords each come to about $19.40 a month. Competitors add very little (5 each for 10 clients: about $0.09 a month in all). Checking the top 100 results instead of the top 20 costs 5 times as much for rank checks. **Refresh numbers** refreshes every client's domain numbers now: about $0.06 for one client, $0.17 for 10.

**DataForSEO's new traffic estimate (from 1 November 2026).** DataForSEO now estimates organic traffic a new way (it allows for AI Overviews, featured snippets, ads and search intent), so a client's traffic and its value can jump on that day without anything real changing. The dashboard doesn't compare across that day: a traffic change is counted from 1 November (the card says so), and the Trends chart shows the earlier and new estimates as two lines that don't join. In the Site audit, the 12-month traffic chart is DataForSEO's history, which keeps the earlier estimate, so it can differ from the traffic figure at the top; the audit says so.

**Your numbers are kept.** Every Live refresh is saved, and the Projects page shows the last saved numbers whenever you open it, in Sandbox or Live, without spending anything. The top line says when they were last refreshed. You only need **Refresh numbers** when you want newer ones (DataForSEO's numbers change every few weeks). Once every client has been refreshed today, the button waits for a tick in **Again today**, so a second refresh the same day isn't paid for by accident.

**Sandbox** shows made-up numbers only after you press Refresh numbers in Sandbox; they're kept until the dashboard closes.

## Prospecting

Finds businesses with their own website for the sales team. Three steps: finding businesses, traffic and leads, and decision makers. The last gives the lead list for the sales team. Emails aren't drafted here (the user's choice).

1. Open **Prospecting** (under Sales). Pick the country at the top right.
2. Type the **Kind of business** (like dentist) and the **Place** (like Austin, Texas), choose **Up to** 20, 50 or 100 businesses, and press **Find businesses**. On Live that's one Google Maps search, $0.002, whatever the number. The same search is reused free for 30 days.
3. Or choose **Upload a CSV**: a file with one domain per line, or a column headed Domain, Website or URL (Name and Phone columns are kept). Free, up to 1,000 domains.

Businesses with no website, listings that point to Yelp, Facebook or another directory, and a chain's extra branches are left out, and the page says how many. **Download CSV** saves the list.

**Traffic and leads.** Under the list, **Check 5 first** gets the first 5 sites' estimated monthly visits from Google search. On Live you see the cost and press **Yes, spend $...** before anything is sent (5 sites about $0.013). Then **Check the other ...** does the rest in one go (100 sites about $0.024). Each site's traffic is kept for 30 days, so it's never paid for twice. The table shows sites with at least the **Minimum monthly traffic** (1,000 to start), highest first, with **Leads a month**: visits x **Leads from visits (%)** (2.5% to start), shown from 60% to 100% of that, so 1,000 visits shows 15 to 25. Sites DataForSEO has no data for (usually very small ones) are counted under the table. **Download CSV** saves it, with the low and high lead numbers in their own columns.

**Decision makers.** Under that, **Find contacts for 5 first** (then **for the other ...**) reads each site's home page, its contact page first, then its about or team pages, free, about 3 seconds a site. With no email yet it also tries a contact page the menu doesn't link and the privacy page. It reads emails written in disguise too, like info (at) site (dot) com. It shows the most senior person named (owner, founder, president, then managers) and the best email: one with their name first, then others, then shared inboxes like info@ (careers@ and privacy addresses last). **Other emails** lists the rest. Names come from the site's own words, so check them before writing. Sites that turn automated visits away, and sites with only a contact form, show no email: open those in your browser. Each site is kept for 30 days.

**Lead list.** **Download lead list** saves the whole table (name, website, phone, traffic, leads, decision maker, role and emails) as a CSV file for the sales team. It opens in Excel or Google Sheets.

**Hunter.io (optional)** finds names a site doesn't show; its free plan has 25 searches a month. To use it, open the .streamlit folder, open secrets.toml with Notepad, add these two lines at the end, save, and restart the dashboard:

    [hunter]
    api_key = "your Hunter API key"

Then **Ask Hunter.io about the ... with no name found** appears; it says how many Hunter searches it uses and waits for **Yes**. Apollo works the same way but needs a paid Apollo plan, so it isn't built yet.

## Keyword explorer

1. Type a seed keyword and press **Search** (or Enter). For Topic ideas, separate several seeds with commas.
2. Pick a report: **Matching terms**, **Exact match**, **Related searches** or **Topic ideas**. **Search options** holds sort order, how many keywords to load, Hide close variants, Split grouped volumes and Load SERP features.
3. Narrow the list with the filter buttons. A filter that's on turns blue and shows its value, like "KD: up to 29".
   - **Presets** sets a group of filters in one click: Quick wins, Blog topics, Buyer keywords, Long tail, Rising topics and Local intent.
   - **Intent**, **Volume**, **KD**, **CPC**, **Words**, **Include**, **Exclude** and **SERP** features.
   - **Volume** and **KD** open with quick picks, such as 1,001 to 10,000 searches or Easy, 15 to 29%. One click applies the range and closes the menu. You can also type a custom range; if the second number is lower, the two swap.
   - Every filter menu has its own **Clear** link.
   - **More** holds Google Ads competition, the year-over-year trend, top pages' referring domains and hiding other-language keywords.
   - The filter icon at the end clears everything.

**How filters save credit.** Filters set before you search are sent to DataForSEO, so it searches its whole database and you only pay for keywords that match. After a search, changing a filter updates the table instantly and for free using the keywords already loaded. When filters have changed, a **Search again** button appears so you can pull matches from the full database.

**Volumes and the country.** Every number is for the country picked at the top right (United States, Australia, Canada, United Kingdom or New Zealand), never worldwide. After changing the country, press **Search** again.

Google Ads, where the volumes come from, gives every close variant of a keyword the whole group's searches: "interior painting", "painting interior" and "interior-painting" each showed 90,500 in the US. With **Split grouped volumes** (on by default), DataForSEO shares each group out between its keywords using browsing data, the way Semrush and Ahrefs count: in that search "interior painting" kept 39,950 and "painting interior" had 49. The table then shows two columns: **Volume** (the split figure, used for sorting, filters, totals and the trend line) and **Google volume** (Google Ads' grouped figure). Splitting doubles the cost of a search: 50 keywords cost $0.036 instead of $0.018. Turn it off in **Search options** to pay the lower price.

Volume is the average of the last 12 months, so a keyword whose searches have dropped shows a higher volume than its latest months.

**Reading the results**
- The **seed keyword** strip shows its volume (and Google's grouped figure under it when volumes are split), difficulty, CPC, intent and a 12-month trend line.
- **Keyword groups** are words shared by several keywords, like Semrush's groups. Click some to narrow the table.
- **Intent** shows as coloured chips: blue informational, violet navigational, orange commercial, green transactional.
- **KD** is coloured by difficulty in six bands, from Very easy (0 to 14, green) to Very hard (85 to 100, deep red).
- Click any column header to sort. Hover over a header to see what it means.
- **Tick keywords** with the box at the start of a row. With one ticked, **Check in SERP checker** fills it in there, in the same country, ready for you to press Check. With any number ticked, **Add to keyword list** saves them to a list.
- **Download CSV** exports exactly what the table shows.

## SERP checker

Type a keyword and press **Check**. Optional extras:
- **City or region**: the first time, download the location list for your country. It's saved, so this only happens once.
- **Device**: desktop or mobile.
- **Highlight a domain**: that domain's results turn yellow and its best position shows at the top.

Positions are counted the way Google counts them: when the page has a featured snippet (the answer box above the results), the snippet is position 1, listed first and labelled, and the results below it move down one. Google stopped repeating the snippet's page in the results below it in January 2020, and Search Console counts it as position 1.

## Competitors and gap

1. Type the client's domain, pick **where they compete**, and press **Find**. The cost shows before you search.
   - **Local**: Google's first page in the client's city for the services it offers (type them, or press **Use the client's tracked keywords and city** for a client on the Projects page). One search per keyword on the queue, $0.0006 each (Standard), with results in a few minutes. Shows each site's **visibility** (first place scores 100%, tenth 10%, page two 5%, averaged over the searches), how often it's in the top 10 and top 20, and in the **map pack**. Map pack businesses without a website are listed too.
   - **Country**: everyone ranking in the country picked at the top right. **Worldwide**: the US, Australia, the UK, Canada and New Zealand together, for SaaS and content sites (DataForSEO needs a country for these searches, so worldwide means the dashboard's five markets).
   - For Country and Worldwide, **Compare** decides what's compared. **The client's keywords** finds sites ranking for the same keywords as the client, about $0.024 for a country or $0.09 worldwide. **Keywords you choose** finds sites ranking for services or topics you list (up to 200), best for new sites and SaaS or content sites, at the same price.
2. The **Match** column is how closely a site's keywords line up with the client's: the keywords they share, measured against how many each site ranks for. A site sharing 30 keywords out of its 4,000 is a much closer match than one sharing 30 out of 5 million, so the closest match comes first, not the one with the most shared keywords.
3. **Left out** lists the sites that aren't counted as competitors, each with the reason: directories and review sites (Yelp, MapQuest, Angi), social networks, marketplaces, reference and news sites, job boards, search engines, government and education sites, giant sites (100,000 keywords or more, fewer than 1 in 10,000 of them the client's), sites sharing under 3 keywords or under 2% of the client's, and sites not in the top 20 for any shared keyword. For local and chosen-keyword searches, a site has to show up in at least 2 of the searches (and 1 in 10).
4. Tick a site to load it into step 2, or type one, then press **Compare**. You get the keywords the competitor ranks for and the client doesn't.
5. Tick one or more sites and press **Track for a client** to add them to a client's competitors on the Projects page (up to 5 per client). Their numbers show next to the client's from the next refresh.

All of it uses Google's organic results only, like Semrush's organic Keyword Gap and Ahrefs' Content Gap. Google Ads aren't counted (DataForSEO counts them unless told not to). Copies saved before 14 October 2026 may include ads; they say so, and a gap copy leaves out keywords where the competitor only had an ad.

## Rank tracker

Tracks where a client's site ranks in Google for its keywords, one check at a time, so you can see what moved.

1. **Project:** open **New project** and fill in the client's name, domain and keywords (up to 100, one per line, or **Add them** from a keyword list). Pick the country, optionally a city (to see Google the way locals do), desktop or mobile, how many results to look through (top 10 to top 100), and the queue. Creating and editing projects is free.
2. **Check:** press **Run check**. The cost shows first: each keyword costs $0.0006 per 10 results on the Standard queue, so 20 keywords in the top 20 cost about $0.024. Results usually arrive within minutes and are collected for free; you can use other pages meanwhile. A second check on the same day asks first, and after 7 days the page says the project is due.

**Reading the results**
- **Average position**, and how many keywords are in the **top 3**, **top 10** and anywhere in the results checked, each compared with the check before. The average covers every keyword checked: one that isn't in the results counts as one place past the last result checked (21 when checking the top 20), the way Advanced Web Ranking counts it (Semrush counts it as 100). So a keyword dropping out makes the average worse, never better. The changes compare only the keywords both checks looked up, so adding or removing keywords doesn't show as a rise or a fall. **History** also shows the average where the site shows up, the figure Ahrefs reports.
- **Keywords**: each keyword's position, what changed (Up, Down, New, Lost), its best position so far, a small trend line (up is better), the ranking page, whether the site holds the featured snippet, whether it's also in the map pack, and what else is on the results page. **Download positions** exports it.
- **Featured snippets**: a site holding the featured snippet ranks 1, and the results below it move down one, the way Google and Search Console count it (Google doesn't repeat the snippet's page below it, so counting organic results only would show the site as not ranking).
- **History**: average position and top 3/top 10 counts over every check. **Movers**: the biggest gains and drops. **Competing domains**: the sites that show up most in the top 10 for these keywords.

**Edit project** changes the keywords from the next check on, or deletes the project (its saved checks stay in Saved reports). Country, city, device and depth stay fixed so checks compare like with like; for different settings, create another project. In Sandbox, checks use sample results and disappear when the dashboard closes.

## Local rank grid

Shows where a business ranks in Google Maps when someone searches from each point of a grid around it, like Local Falcon.

1. **Business:** pick a saved business, or open **Add a business**:
   - **Paste its Google Maps link (free, recommended).** Open the business in Google Maps on a computer, click its name so its panel opens, and copy the address from the browser bar (share links from maps.app.goo.gl work too). The link holds the listing's exact Google id and pin position, so there's no search, no cost and no waiting.
   - **Search by name.** Type the name plus the city and state (for example Columbus MN, since several states have a Columbus), press Find and choose the right listing. This is one live search, about $0.002, and can take up to a minute. If DataForSEO has a temporary problem on their side (errors like 50000) it retries once by itself, and failed searches aren't charged.

   Either way the business is saved and reused for free.
2. **Scan:** type up to 5 keywords (one per line), then pick the grid size (3x3 to 9x9), the distance between points, the map zoom (13z suits most towns), the device and the queue. The cost shows before you run anything, and **Preview the grid on the map** is free.
   To change the grid, open **Preview and adjust the grid on the map (free)**: drag a point to search from somewhere else (a pin over a lake or a field, say), or click a point to leave it out of the scan (click it again to bring it back). **Leave out the centre point** does that for the middle point, and **Back to the square grid** undoes every change. Each point left out is one search fewer, and the cost line shows the new total. The scan's report says when its grid was adjusted, and the grid view shows a dashed gap where a point was left out.
3. Press **Run grid scan**. On the Standard queue results usually arrive within about 5 minutes; Priority is about a minute for twice the price. The page fills in as results arrive, and you can use other pages meanwhile.

**Cost:** each point is one Google Maps search: $0.0006 on Standard, $0.0012 on Priority. A 5x5 grid with one keyword is about $0.015. Collecting results is free, and running the same scan twice in a day asks before charging again.

**Reading the results**
- **SoLV** (share of local voice): the share of points where the business is in the top 3.
- **ATRP** (average total rank): the average rank across every point, counting "not in the top 20" as 21.
- **ARP** (average rank where found): the average rank across the points where it appears.
- **Map**: an interactive map. Drag to move it, scroll or use + and - to zoom, and press **Fit grid** to see the whole grid again. **Map style** switches between street map styles. There's a pin at every grid point with the business's rank there, a star where it's number 1, and a blue ring at the business's own location. Pin colours: green 1 to 3, yellow 4 to 6, orange 7 to 10, red 11 to 20, grey 20+ (not in the top 20). Hover over a pin to see the top 3 businesses at that spot. If a map tile fails to load, it retries by itself.
- **Summary card** (top left of the map): average rank, plus the share of points that are High (1 to 3), Med (4 to 10), Low (11 to 20) and Out (not in the top 20), as in Local Falcon.
- **Grid**: the same ranks as a compact grid. **Point details** shows the full top 20 for any point.

**Map style:** the map uses OpenStreetMap by default, which needs no setup. For CARTO's Voyager style, which looks closer to Google Maps, get a free key at carto.com/basemaps/apikey (it's emailed straight back) and add these lines to secrets.toml:

```toml
[carto]
key = "paste your CARTO key here"
```
- **Competitors**: every business that appeared, ranked by share of local voice, with yours highlighted.
- **History**: re-run the same business, keyword and grid size to see SoLV and ATRP over time. The numbers at the top also show the change since the last scan.

**Accuracy:** each point is a separate Google Maps search at that exact spot. The business is matched by its Google listing id only, so similarly named businesses can't be confused, and neither can another listing that uses the same website (a dentist's own listing at the practice, or another branch). Where only that other listing shows, the point counts as not in the top 20. The grid is measured on the real shape of the Earth, so points are the set distance apart anywhere in the world.

## Business Profile audit

Checks a client's Google Business Profile, the listing that shows in Google Maps.

1. **Business:** pick a saved business (the same ones as the Local rank grid), or add one from its Google Maps link (free) or by name.
2. **Audit:** optionally type the main keyword, like dentist. Left empty, it uses the profile's main category. Pick how many of the newest reviews to read (20, 50 or 100). **Check name, address and phone** is on by default and adds about half a cent. The cost shows before you run anything: about $0.025 with 50 reviews and the NAP check, $0.019 without it.
3. Press **Run audit**. The profile, competitors and NAP check load straight away (the NAP check adds a few seconds); the reviews and posts arrive in about a minute, and collecting them is free.

**The report**
- **Profile score**: the Intrycks rule. It starts at 100 and each finding deducts 15 (Critical), 8 (High), 3 (Medium) or 1 (Low). Each category gets a grade the same way.
- **Findings**: What, Impact, and Where with evidence. Profile findings link to the listing on Google Maps; unanswered 1 and 2 star reviews link to each review. **Download findings** exports them all.
- **Checks**: claimed, open or closed, website, phone, hours, description, categories, logo, photos, posts, rating, review count, unanswered low ratings, reply rate, how recent the newest review is, whether reviews name the city and the service, the map position for the main keyword, whether the top results use a different main category, categories the top competitors share that the profile lacks, and the name, address and phone on the website and directory listings.
- **Competitors**: the businesses Google Maps shows for the main keyword at the client's own location, side by side with the client: position, rating, reviews, photos, categories, claimed, hours and website. The client is found by its Google listing id. Other listings that link to the client's website, like a dentist's own listing or another branch, are listed apart under **Other listings with the client's website**: they aren't the client's map position and aren't counted as competitors. When one shows above the client, the map position finding names it. Below that, **the top 4 competitors' categories**, with the ones missing from the client's profile picked out.
- **Reviews**: reply rate, the newest review, how many reviews name the city and the service (whole words, singular or plural, so "Saint Louis Park" counts for St Louis Park and "dentists" for dentist), and the newest reviews themselves with the words each one mentions and links.
- **Name, address, phone**: the profile's details next to the website's home and contact pages and up to 6 directory listings (Yelp, Facebook, Yellow Pages, BBB, Healthgrades and others) found with one Google search for the business name and city. Each page shows Matches, Differs, Not found or Not read for the address and phone. Some sites, like Facebook, block automated reading, and a directory page can show other businesses' numbers too, so open a flagged listing to confirm it.
- **Posts**, **Profile details** (hours, description, attributes, what reviewers mention most) and **Needs confirmation** complete it.

Every Live audit is saved, listed under **Your Business Profile audits** and in Saved reports. Google's questions and answers aren't checked yet.

## Site audit

Type a domain and press **Run audit**. Under **Sections to include**, tick what you need, or start from **Quick check**, **Standard** or **Full audit**. Each section shows its estimated cost.

- **Search visibility**: visibility snapshot, 12-month traffic history, top pages, top 100 keywords and competitors.
- **Links**: backlink profile, top linking sites and anchors, and link growth month by month.
- **Site facts**: technology on the site (CMS, analytics, plugins) and domain registration and expiry dates.

**What stands out** turns the data into plain statements, each tagged Risk, Watch, Opportunity, Strength or Note. For example, a domain that expires soon, traffic up or down since the first month with data, keywords sitting in positions 4 to 20, one page carrying most of the traffic, or the share of branded searches. It identifies; it doesn't prescribe.

- **Branded searches**: the **Brand terms** box on the Keywords tab lists what counts as the brand. It's filled in from the site's title, the client's name on the Projects page and short forms people search (for kcfarmstand.com: "kc farm stand, kc farm", which also catches kcfarm, k c farm and kc farms, but not "kc farmers market"). Change it to suit; your terms are kept for that domain, and **Back to suggested** undoes them.
- **Spam links**: the Backlink profile also counts the linking domains with a spam score under 30, shown as "without spam" next to the total. Gaining links is only a Strength when there's no sign of a link network; with a high spam score, few linking domains left once spam is out, or one anchor text on half the linking domains or more, it's a Risk and says why.
- **Checks before it runs**: text that isn't a domain (like "not a domain") is stopped before anything is sent, so it costs nothing. While an audit runs, its button shows **Running...** and can't be pressed again. If the page reloads part way through, the audit carries on without paying again for the sections it already fetched.
- **Each run is its own entry** in Saved reports. Reopening an audit from saved copies shows that audit with its own date and cost; it doesn't add or replace an entry.
- **Saved sections**: every section is saved on its own. Adding a section later, or re-running the same audit, only pays for what hasn't been fetched yet, and the cost shown before you run it leaves those out. Sections reused from an earlier day are named with their date at the top of the audit, because their numbers can differ from today's (a backlink summary from a week ago next to today's linking sites, say). Turn on **Fetch fresh data** to update them. With it on, every section is fetched and charged again, and the cost messages say so. The whole audit appears in Saved reports as one entry.

## Technical audit

1. Type a domain (or a start URL) and open **Crawl settings**.
2. Choose how many pages to crawl and a crawl mode. Prices per 1,000 pages: Standard $0.15, With resources $0.45, JavaScript $1.50, Browser rendering $5.10. Optional: Lighthouse on the home page ($0.005), structured data checks, reading the sitemap, and spelling.
   - **Crawl as**: DataForSEO's own crawler, or Googlebot (smartphone or desktop), to see what Google is served. Some sites and firewalls block crawlers that say they're Googlebot but don't come from Google, so such a crawl can come back empty.
   - **Leave out URLs matching**: one pattern per line, `*` matches anything (for example `/author/*` or `*?replytocom=*`). Patterns that start with `/` are sent to the crawler as robots.txt rules, so those pages aren't crawled or charged; every pattern also keeps matching pages out of the report.
   - **Page types left out of the content checks**: author, category, tag, date and paginated archives, search results and feeds are lists of other pages, so the title, description, heading, thin and duplicate content checks skip them. Pages kept out of search (noindex, blocked, or with a canonical pointing elsewhere) are skipped by those checks too.
3. Press **Start crawl**. Progress updates on its own every few seconds. You can start crawls of other sites while one runs: each shows its own progress bar and **Stop** button (which builds the report from the pages crawled so far). Starting the same crawl twice is refused with a message.

DataForSEO reserves the cost of the whole page limit when a crawl starts and refunds the pages it didn't crawl. Once a crawl finishes, the dashboard shows what was charged (pages crawled at the mode's price, plus Lighthouse), with the reserved amount beside it. A crawl that comes back without any pages says why in plain words (DataForSEO's crawl status, such as a noindex header on the start page or a firewall), costs nothing, isn't counted in a client's health score, and has a **Retry this crawl** button.

Every crawl is kept under **Your crawls** at the bottom of the page, with its health score and what it cost. Tick a row to open it. Opening a report is free.

**Compare two crawls** (below Your crawls) picks a site and two of its crawls and lists every issue as new, fixed or still open, by finding and by URL. Findings the newer crawl didn't check (another mode or setting) are "not checked", not fixed. Comparing a JavaScript crawl with one without JavaScript also lists what only exists after JavaScript runs: text, internal links, canonicals, titles, H1s and descriptions that change, and pages found only when JavaScript ran.

**The report**
- **Health score**: the share of crawled pages with no Critical or High finding, the way Ahrefs scores site health. Medium and Low findings are listed but don't lower it. A site-wide Critical or High finding counts against the home page. A broken link in the site template (on half the crawled pages or more, like a header icon) is one site-wide finding, **Broken links in the site template**, so it counts once instead of against every page.
- **Category grades** (A to F) use the Intrycks rule within each category: start at 100 and deduct 15 (Critical), 8 (High), 3 (Medium) or 1 (Low) per finding, whatever the number of pages affected.
- **Leave out of this report**: change the URL patterns, page types and the noindex rule on a finished report. The health score and findings update, and the choice is saved with the report.
- **Evidence details**: each finding's evidence names what was found: the broken link's target, status and anchor text (and when it's a WordPress link by post id, like `?p=1007`, that it usually points to an unpublished post), the links to redirects and http pages, the images without alt text, the frame's address, the near-copy page, the structured data errors, the readability score. A report from before this was added shows a **Load evidence details** button (free, while DataForSEO keeps the crawl, 30 days).
- **Priority table**: findings by severity, pages affected and an **Owner** column you can assign. Owners are saved with the audit and included in **Download action plan**.
- **Finding cards**: What, Impact, and Where (full URLs with evidence).
- **Download client report (PDF)**: the health score, grades and every finding (What, Impact and up to 8 of its URLs with evidence), what's working and what to confirm, in the Intrycks look, ready to send. Owners, Teamwork and notes for the team aren't in it. It needs the PDF library from `requirements.txt`: after this update, double-click **setup.bat** once on each computer.
- **What's working**: every check that ran and passed.
- **Needs confirmation**: things to check by hand, such as pages kept out of search (often intentional), pages left out of the content checks, and anything the crawl settings didn't cover.
- **Pages**: every crawled page with status, page type, indexable or why not, title, H1, words, links in, click depth, load time, structured data types, canonical, whether it's in the sitemap and issue count. Pick more columns (first byte, size, OnPage score and others) under **Columns**, and filter by any finding.
- **Indexing and links**: broken links grouped by where they point (pages linking, anchor text, followed or nofollow, and whether the link sits in the site template or the page's content), internal links to redirects, links to http pages, nofollowed internal links, **Links on a page** (every link on one page, free), pages kept out of search, the **sitemap against the crawl**, hreflang annotations, redirect chains, and duplicate title and description groups. DataForSEO doesn't say where on a page a link sits, so "site template" is worked out from how many pages carry it.
- **Structured data**: pages with and without schema markup, the types used across the site, and each page's types, errors and warnings from DataForSEO's validator (stricter than Google's rich result rules).
- **Performance**: Lighthouse scores and Core Web Vitals for the home page, plus load times across all pages. With resources crawls return 0 for the server's response time, so their first byte shows n/a, their load times leave out the server's response, and the slow page checks don't run.

The sitemap and the frame addresses are read from the site itself, from your computer (free). Findings from the sitemap: listed URLs that don't return 200, listed URLs kept out of search, indexable pages missing from it, and listed URLs the crawl didn't reach (only when the page limit didn't end the crawl).

## Schema checker

Checks the structured data (schema markup) on any page against schema.org's own rules. Free: the page is read straight from your computer, not through DataForSEO.

1. Paste the page's address and press **Check page**. Or switch to **Pasted code** and paste a page's HTML or just its JSON-LD, to check markup before it goes live.
2. The report is laid out like schema.org's own validator (validator.schema.org). On the left is the page's code with line numbers. On the right, **Detected** gives the page's errors, warnings and items, then one row per type found (Product, BreadcrumbList and so on) with its own counts. Anything that couldn't be read at all, like JSON-LD with a missing comma, is listed above the types.
3. Click a type to open it. Each item of that type shows its properties as a tree: a nested item (an address, an offer) sits one step in, under its property. An error or warning is shown in red or orange on the row it belongs to, and the item's lines are highlighted in the code. When a type has more than one item, pick one from the list; items are told apart by their @id (like #product). **Detected** at the top goes back.
4. **All errors and warnings** below lists every issue in one table, with the item's type and line (**Download** exports them).

**A whole site**: switch to **Site pages**, type the home page, and choose **Menu pages** (the home page and the pages its menu links to) or **Whole site** (the pages in the site's XML sitemap; the home page's links when it has none), up to 25, 50 or 100 pages. Press **Check pages**. Every page is read from your computer one at a time (about 2 to 4 seconds each, still free). The report shows how many pages have structured data, the schema types across the site with how many pages use each, and a table of every page with its types, errors and warnings; tick a page to open its full check below. **Download PDF report** makes a client-ready summary, and the check is kept under **Your schema checks** and in Saved reports.

**Linked items**: SEO plugins like Rank Math and Yoast write a page's schema as separate pieces joined by @id (the product links to its web page, which links to the website, which links to the organisation). As schema.org's validator does, a piece another one links to is shown inside it, not as an item of its own, and pieces that share an @id are one item. So a product page often shows as just a Product and a BreadcrumbList. A mistake in a piece linked from two places is counted once.

**What's checked** (schema.org 30.1, kept in `static/schemaorg-vocab.json`)
- **Errors**: a type or property schema.org doesn't have (with the right spelling when it's a typo, like postalcode for postalCode), a property used on a type it doesn't belong to (author on a Dentist), JSON-LD that isn't valid JSON, JSON-LD without an @context, and Microdata properties outside any item.
- **Warnings**: values not written the way schema.org expects (dates like 2026-10-13, whole numbers, true or false, set values like Monday or InStock), a nested item of a type the property doesn't expect (a brand that's a Person), and pending, retired or replaced terms.
- Schema.org accepts plain text or a number where it expects an item (an author written as a name), so those aren't flagged.

**Limits**: structured data added by JavaScript after the page loads isn't in the page's code, so it isn't seen. Some sites turn away automated visits; for those, open the page in your browser, view its source, and paste the code. Google's rich results ask for more than schema.org does, and those requirements aren't part of this check.

Every check is saved under **Your schema checks** and in Saved reports, with the page's code (in `page_code`, inside the saved results folder). Checks saved before the code was kept open without the code panel. When schema.org publishes a new release, ask Claude Code to run `tools/build_schema_vocab.py` to update the rules.

## Sending findings to Teamwork

The technical audit can turn findings into Teamwork tasks, assigned to the people you choose.

**Connect it once**
1. In Teamwork, click your profile picture, then **Edit my details**, then the **API & Mobile** tab, and copy your API key.
2. Open the **.streamlit** folder, then **secrets.toml** with Notepad, and add these lines at the end (keep the quote marks):

```toml
[teamwork]
site = "yourcompany"
api_key = "paste your Teamwork API key here"
```

3. For `site`, use the part of your Teamwork address before .teamwork.com. Save, close the black window, and double-click run.bat.

**Use it**
1. Run a Live crawl in Technical audit. Sandbox sample reports can't create real tasks, but they do show a button to test the connection.
2. In the priority table, choose an **Owner** for each finding. Once Teamwork is connected, the list includes your Teamwork people.
3. Under **Send to Teamwork**, pick the project and task list. Findings with an owner are already selected. Add a due date if you want one, then press **Create tasks in Teamwork**.

Each task is named after the finding and the domain (for example "Missing title tags (4 pages) on client.com"). The description holds the What, Impact, full affected URLs with evidence, severity and category, in the Intrycks audit format. Critical and High findings get high priority, Medium gets medium, and Low gets low. Owners are matched to Teamwork people by name, so "TJ" matches "TJ Brown". An owner with no Teamwork account, such as "Developer", creates an unassigned task.

Sent tasks are remembered: a **Task** column links to each one, and a finding isn't sent twice unless you tick the box to send it again. If Teamwork rejects the priority or due date, the task is still created without them and the dashboard tells you.

## Keyword lists

Keep the keywords you pick for each client or topic. In any keyword table (Keyword explorer, a keyword gap, or a site audit's Keywords tab), tick keywords, press **Add to keyword list**, and start a new list or pick one you have. Adding a keyword that's already there updates its numbers.

Open **Keyword lists** in the sidebar to see a list with its total volume and average KD. Tick keywords to check one in the SERP checker or remove them, use **Download CSV** to export, and **Manage list** to rename or delete. Keywords added from Sandbox are flagged, because their numbers are made up. Lists are free and stay on this computer in `keyword_lists.json`.

## PDF reports

Every report has a **Download PDF report** button at the top: Site audit, Technical audit, Local rank grid, Business Profile audit, Rank tracker, a client's page in Projects, Competitors and gap, SERP checker, Schema checker and Keyword explorer results (also when opened from Saved reports). The PDF is in the dashboard's look, with the Intrycks logo, "Prepared for" the client and the date of the data. Every tab is printed one after another, with the charts, the map and full tables (long tables show the first 60 rows; the CSV downloads have every row). It's made for clients: nothing about costs, credit, owners or Teamwork.

Making one takes a few seconds (the first Local rank grid PDF a little longer, while it fetches the map). It needs Microsoft Edge, which Windows has. If the button says to run setup.bat, run it once.

## Saved reports

Every Live search lands here. Filter by type or search by keyword or domain, then tick the box at the start of a row to open it. Opening a saved report never uses credit.

## Making the free $1 last

- Learn the screens in Sandbox first.
- Start with small row counts. You pay for each keyword or competitor returned.
- Set filters before you search so you only pay for matches.
- In Site audit, **Traffic history** and **Technology and domain facts** cost about $0.14 each, ten times most other sections, because DataForSEO charges more for history and domain registration data. Leave them unticked when you don't need them. A Standard audit is about $0.23 and a Full audit about $0.44.
- In Technical audit, Standard mode is cheapest (100 pages cost about $0.015). Browser rendering is 34 times the price, so keep it for when you need Core Web Vitals on every page.
- Reopen past searches from Saved reports instead of running them again.
- Don't open a second free DataForSEO account; DataForSEO suspends accounts that do.

## If something goes wrong

- **"Python was not found"**: install Python with **Add python.exe to PATH** ticked. If you missed it, run the installer again, choose **Modify**, then **Next**, and tick **Add Python to environment variables**.
- **Login not accepted**: check secrets.toml has the API login and API password from the API Access page, with quote marks around each.
- **"DataForSEO had a temporary problem on their side"**: the dashboard already tried a second time by itself. Requests that fail this way aren't charged. Wait a minute and try again.
- **The browser didn't open**: open a browser and type `localhost:8501` in the address bar.
- **Google connections says "The robot can't see this in Google"**: the robot's email isn't added to that client's Search Console or GA4 yet, or was removed. Add it (see Projects, Search Console and GA4), then press **Reload the lists**.
- **"An API isn't switched on in Google Cloud"**: enable the API it names under **APIs and services**, **Library**, in the robot's project.
- **Anything else**: copy the message from the black window or the red box in the dashboard and send it to Claude.

## Map library

The local rank grid map uses Leaflet 1.9.4 (BSD licence), stored in `static/leaflet` with its licence file, so the map itself works without downloading anything. Only the street map pictures come from the internet.

## Look and feel

The design is white and quiet, like a well-set financial statement: white cards with fine lines on a near-white page, no shadows, slate grey labels and dark numbers, the Inter typeface. Indigo appears only on things you can press or follow (the main button, links, the selected tab) and the main chart line; the page you're on is marked in grey. Green, amber and red appear only where they mean something (good, worth watching, a problem). Keyword difficulty uses six colour bands, from Very easy (green) to Very hard (deep red), and search intent shows as coloured letters: I informational, N navigational, C commercial, T transactional. Hover over any column header for a reminder.

Inter is stored in `static/fonts` with its SIL Open Font License, so the dashboard looks the same without an internet connection.

## Sharing with your team

Each teammate runs their own copy on their own computer, with their own history. To make one, double-click **make_team_copy.bat**. It puts **Intrycks SEO team copy.zip** on your desktop with the program and your API details (your **secrets.toml**, copied as it is), so it works straight away: no saved reports, clients, keyword lists or spending. Send them the zip privately, since it holds the API password, never in a public place; its **READ ME FIRST** file has the steps (Python 3.13, setup.bat, make_shortcut.bat). Never send your **saved_results** folder. For Search Console and GA4, give them the robot's key file (the JSON from Google Cloud) only if they should read every client the robot can; they add it on **Google connections**. The key you added (**google_robot.json**) stays on your computer and is never in the zip.

The dashboard only opens on the computer it runs on, and it has no login. Opening one copy from several computers would need hosting with a login in front of it.

## Client demos

To let a client try the dashboard, open the client in **Projects**, go to **Settings** and press **Make a client demo**. It copies that client's data only (its audits, crawls, rankings, competitors, Business Profile and local grid scans, and SERP checks that highlight its site) into a demos folder, and puts a shortcut like **GWH Dental demo (Intrycks SEO)** on your desktop. Your own data isn't changed.

The demo shortcut opens in client demo mode: no balance, spending, Saved reports, Settings tab, daily update or Teamwork, and new searches use free Sandbox sample data, so nothing in it costs credit. Pressing **Make the demo again** later replaces the copy with the client's latest data.

## Working on the dashboard in Claude Code

`CLAUDE.md` tells Claude Code how this project works and the rules to follow, and `docs/HANDOVER.md` has the history and open questions. `.claude/settings.json` stops Claude Code from reading secrets.toml. To check everything still works without spending credit, run `py tests/run_all.py`.
