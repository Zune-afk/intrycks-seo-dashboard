"""Search Console and GA4: the robot account's key, choosing each client's properties on the Google connections page,
the sums, the client's tabs and card, the daily update, the client PDF and client demos. Google is simulated by
tests/fixtures_google.py, whose docstring gives the sample numbers; every right answer below is worked out by hand from
them. Nothing reaches Google or DataForSEO.
"""
import json
import os
import sys
import tempfile
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
os.environ.setdefault("INTRYCKS_DATA_DIR", tempfile.mkdtemp(prefix="intrycks-test-"))
import harness
import fixtures_google as FG
sys.path.insert(0, str(ROOT))
import client_demo
import clients as cl
import daily_update as du
import ga4
import google_auth as ga
import google_data as gd
import google_report as gr
import gsc
import pdf_client
import rank_tracker as rt
from checks import same, near, has
from streamlit.testing.v1 import AppTest

APP = str(ROOT / "app.py")
H = FG.H
END = FG.END


def raises(label, fn, part):
    try:
        fn()
    except (ga.GoogleError, ValueError) as err:
        has(label, str(err), part)
        return err
    raise AssertionError(f"{label}: expected an error with {part!r}")


# ---- The robot's key file from Google Cloud
raises("a file that isn't JSON", lambda: ga.save_robot_file(b"not json"), "isn't a key file")
raises("the old sign-in (OAuth client) file is refused, with where the key is",
       lambda: ga.save_robot_file(b'{"installed": {"client_id": "1.apps.googleusercontent.com"}}'), "Service accounts")
raises("a file with no service account in it",
       lambda: ga.save_robot_file(b'{"type": "authorized_user", "client_email": "a@b.com"}'), "no service account key")
broken = json.loads(FG.ROBOT_FILE)
broken["private_key"] = "-----BEGIN PRIVATE KEY-----\nnot a key\n-----END PRIVATE KEY-----\n"
raises("a key that can't be read", lambda: ga.save_robot_file(json.dumps(broken)), "can't be read")
same("nothing saved yet", (ga.robot(), ga.accounts()), (None, {}))
raises("no key, no access", lambda: ga.access_token(), "Google connections page")
same("the robot is added: its email, never its key", ga.save_robot_file(FG.ROBOT_FILE), FG.EMAIL)
same("what the screens get", ga.robot(), {"email": FG.EMAIL, "project": "intrycks-test"})
same("only the fields needed are kept", sorted(json.loads(ga.ROBOT_FILE.read_text(encoding="utf-8"))),
     ["client_email", "client_id", "private_key", "private_key_id", "project_id", "type"])

# ---- Access tokens: the robot signs a note, Google checks it and answers with a token for an hour
before = FG.STATE["refreshes"]
ga.access_token()
grant = FG.STATE["grants"][-1]
same("signed with the robot's key (checked by the simulated Google against the key's public half), read-only scopes, "
     "for an hour", (grant["head"], grant["iss"], grant["scope"].split(), grant["exp"] - grant["iat"]),
     ({"alg": "RS256", "typ": "JWT", "kid": "k1"}, FG.EMAIL, [ga.SEARCH_CONSOLE, ga.ANALYTICS], 3600))
ga.access_token()
same("a current token is reused", FG.STATE["refreshes"], before + 1)
ga._TOKEN["expires"] = 0
ga.access_token()
same("an old one is asked for again", FG.STATE["refreshes"], before + 2)
FG.STATE["bad_key"] = True
ga._TOKEN.clear()
err = raises("a key Google no longer accepts", lambda: ga.access_token(), "make a new one")
same("and it says so", err.expired, True)
FG.STATE["bad_key"] = False
print("Google robot key: OK")

# ---- The property lists
sites = gsc.sites(FG.EMAIL)
same("Search Console: unverified sites left out", [(s["site"], s["permission"]) for s in sites],
     [(FG.SITE, "Full user"), (H + "/", "Owner"), ("https:" + "/" * 2 + "www.otherclient.com/", "Restricted user")])
same("the Domain property is suggested first", gsc.suggest("www.clientdental.com", sites)["site"], FG.SITE)
same("then the URL prefix", gsc.suggest("clientdental.com", sites[1:])["site"], H + "/")
same("nothing for another site", gsc.suggest("nothere.com", sites), None)
same("www and a URL prefix", gsc.suggest("otherclient.com", sites)["site"], "https:" + "/" * 2 + "www.otherclient.com/")
props = ga4.properties(FG.EMAIL)
same("GA4: every property across both pages of accounts", [p["property"] for p in props],
     ["properties/222", FG.PROPERTY, "properties/333"])
same("the one named after the client is suggested",
     ga4.suggest({"domain": "clientdental.com", "name": "Client Dental"}, props)["property"], FG.PROPERTY)
same("property labels", ga4.label(props[1]), "Client Dental - GA4 (Client Dental)")

# ---- Sums that must be weighted
tiny = {"2026-01-01": [1, 100, 2.0], "2026-01-02": [3, 300, 6.0]}
t = gsc.totals(tiny, "2026-01-01", "2026-01-02")
same("position weighted by impressions: (2 x 100 + 6 x 300) / 400 = 5, not the plain average 4",
     (t["clicks"], t["impressions"], t["position"], t["ctr"]), (4, 400, 5.0, 0.01))
same("the last whole day is the day before Google's first incomplete one",
     gsc.period_end({"2026-01-01": [], "2026-01-03": []}, "2026-01-03").isoformat(), "2026-01-02")

# ---- A client connected to both
pid = rt.create_project("Client Dental", "clientdental.com", ["dentist near me"], "United States", "English", None,
                        "desktop", 20, "Standard", keywords_required=False)
client = cl.update(pid, google={"gsc": {"site": FG.SITE, "account": FG.EMAIL},
                                "ga4": {"property": FG.PROPERTY, "name": "Client Dental - GA4", "account": FG.EMAIL}})
same("due once connected", gd.due(client, 30), True)
FG.STATE["queries"].clear()
same("first fetch, no problems", gd.refresh(client, 30), [])
first = FG.STATE["queries"][0]
same("16 months of daily totals the first time, fresh data included",
     (first["dimensions"], first["startDate"], first["dataState"], first["type"]),
     (["date"], str(FG.OLDEST), "all", "web"))
same("then the period's tables, the 30 days ending the last whole day, and the 30 before",
     [(q["dimensions"], q["startDate"], q["endDate"]) for q in FG.STATE["queries"][1:3]],
     [(["query"], str(END - timedelta(days=29)), str(END)),
      (["query"], str(END - timedelta(days=59)), str(END - timedelta(days=30)))])
same("not due again today", gd.due(client, 30), False)

n = gd.card_numbers(client, 30)
g = n["gsc"]
same("30 days: 7 x 10 + 7 x 8 + 16 x 5 = 206 clicks; 1,400 + 1,120 + 1,600 = 4,120 impressions",
     (g["current"]["clicks"], g["current"]["impressions"]), (206, 4120))
near("position (1,400 x 5 + 1,120 x 6 + 1,600 x 8) / 4,120 = 6.437", g["current"]["position"], 26520 / 4120, 1e-9)
same("the 30 before: 150 clicks, 3,000 impressions, position 8",
     (g["previous"]["clicks"], g["previous"]["impressions"], g["previous"]["position"]), (150, 3000, 8.0))
same("the still-counting day is left out", (g["current"]["days"], len(g["clicks_series"])), (30, 30))
a = n["ga4"]
same("GA4 organic sessions: 7 x 20 + 7 x 15 + 16 x 10 = 405, the 30 before 300; key events 7 and 0",
     (a["current"]["sessions"], a["previous"]["sessions"], a["current"]["key_events"], a["previous"]["key_events"]),
     (405, 300, 7, 0))
same("GA4 ends yesterday", a["dates"][0][1], FG.Y)

gd.refresh(client, 7)
n7 = gd.card_numbers(client, 7)
same("7 days: 70 clicks against 56, position 5 against 6; sessions 140 against 105",
     (n7["gsc"]["current"]["clicks"], n7["gsc"]["previous"]["clicks"], n7["gsc"]["current"]["position"],
      n7["gsc"]["previous"]["position"], n7["ga4"]["current"]["sessions"], n7["ga4"]["previous"]["sessions"]),
     (70, 56, 5.0, 6.0, 140, 105))
same("both periods' tables are kept", sorted(gd.load(pid)["gsc"]["tables"]), ["30", "7"])

# ---- The next day: only the newest days are fetched again
FG.STATE["queries"].clear()
gd.refresh(client, 30, today=FG.TODAY + timedelta(days=1))
same("from 4 days before the newest kept day", FG.STATE["queries"][0]["startDate"], str(FG.LAST - timedelta(days=4)))
same("the older days are kept", min(gd.load(pid)["gsc"]["daily"]), str(FG.OLDEST))

# ---- Search Console tables (30 days)
table = gd.load(pid)["gsc"]["tables"]["30"]
rows = {r["Query"]: r for r in gsc.rows_table(table["queries"], table["queries_before"])}
same("dentist near me: 5 clicks, 20 fewer, up 0.2 places (1.5 to 1.3)",
     (rows["dentist near me"]["Clicks"], rows["dentist near me"]["Clicks change"]), (5, -20))
near("its move", rows["dentist near me"]["Position change"], 0.2, 1e-9)
same("a query new in this period counts all its clicks as the change", rows["clientdental hours"]["Clicks change"], 20)
same("listed queries: 98 of the 206 clicks", gsc.listed(table["queries"]), (98, 1000))
same("close to page one: positions 8 to 20 with 20+ impressions, most impressions first",
     [r[0] for r in gsc.striking(table["queries"])], ["teeth whitening", "dental implants cost"])
same("the usual CTR at position 1: median of 40%, 30%, 20%, 2.5% = 25%", gsc.usual_ctr(table["queries"]), {"1": 0.25})
gaps = gsc.ctr_gaps(table["queries"])
same("dentist near me at 2.5% is under half of 25%; 200 x 25% = 50 clicks at the usual CTR",
     [(r["Query"], r["Clicks at the usual CTR"]) for r in gaps], [("dentist near me", 50)])
same("falling queries: dentist near me 25 to 5, old query 12 to 0 (client dental reviews lost only 2)",
     [(r["Query"], r["Clicks change"]) for r in gsc.falling(table["queries"], table["queries_before"])],
     [("dentist near me", -20), ("old query", -12)])
same("falling pages: teeth whitening service 25 to 10; the home page lost 10 of 90, under a fifth",
     [(r["Page"], r["Clicks change"]) for r in gsc.falling(table["pages"], table["pages_before"], name="Page")],
     [(H + "/services/teeth-whitening/", -15)])
split = gsc.split_queries(table["query_pages"])
same("several pages: teeth whitening on the service page (200 of 300) and the blog (100 of 300); the contact page's "
     "5 of 200 and the 10 of 130 are under a tenth",
     [(r["Query"], r["Page"], round(r["Share"], 4)) for r in split],
     [("teeth whitening", H + "/services/teeth-whitening/", 0.6667), ("teeth whitening", H + "/blog/teeth-whitening/", 0.3333)])
splits, terms = gr.brand_rows(client, gd.load(pid)["gsc"], table)
same("brand terms from the client's name", terms, ["client dental"])
same("brand by terms: 40 + 30 + 20 clicks; non-brand 5 + 2 + 1; not listed 206 - 98 = 108 (impressions 4,120 - 1,000)",
     {k: splits[0][1][k] for k in gr.BRAND_PARTS}, {"Brand": [90, 300], "Non-brand": [8, 700], "Not listed": [108, 3120]})
same("the period before: brand 35 + 32; non-brand 25 + 12 + 3; not listed 150 - 107 = 43",
     {k: splits[1][1][k] for k in gr.BRAND_PARTS}, {"Brand": [67, 200], "Non-brand": [40, 590], "Not listed": [43, 2210]})
FG.STATE["branded"] = True
gd.refresh(client, 30, force=True)
table = gd.load(pid)["gsc"]["tables"]["30"]
splits, _ = gr.brand_rows(client, gd.load(pid)["gsc"], table)
same("Google's own brand label when the property has it: not listed 206 - 195 = 11",
     (splits[0][1]["source"], {k: splits[0][1][k] for k in gr.BRAND_PARTS}),
     ("google", {"Brand": [95, 320], "Non-brand": [100, 3700], "Not listed": [11, 100]}))
print("Search Console sums: OK")

# ---- GA4 tables (30 days)
gtable = gd.load(pid)["ga4"]["tables"]["30"]
h = ga4.headline(gtable)
same("organic: 405 sessions against 300, 300 users against 240, key events 7 against 0",
     (h["current"]["sessions"], h["previous"]["sessions"], h["current"]["users"], h["previous"]["users"],
      h["current"]["key_events"], h["previous"]["key_events"]), (405, 300, 300, 240, 7, 0))
near("engagement 270 / 405", h["current"]["engagement"], 270 / 405, 1e-9)
near("share of all sessions 405 / (405 + 300 + 150)", h["current"]["share"], 405 / 855, 1e-9)
near("and before, 300 / 750", h["previous"]["share"], 0.4, 1e-9)
pages = ga4.page_rows(gtable)
same("organic landing pages, most sessions first, with the change",
     [(r["Landing page"], r["Sessions"], r["Sessions change"], r["Key events"]) for r in pages],
     [("/", 200, 20, 3), ("/services/teeth-whitening/", 120, 40, 4), ("/blog/teeth-whitening/", 75, 35, 0),
      ("(not set)", 10, 10, 0)])
same("Google organic landing pages are asked for Search Console's own 30 days",
     gtable["gsc_dates"], [str(END - timedelta(days=29)), str(END)])
joined = ga4.joined_pages(table["pages"], gtable["google_pages"], "clientdental.com")
same("pages joined on their path: clicks beside Google organic sessions; (not set) left out",
     [(r["Page"], r["Clicks"], r["Sessions"], r["Key events"]) for r in joined],
     [(H + "/", 80, 150, 2), (H + "/services/teeth-whitening/", 10, 100, 4), (H + "/blog/teeth-whitening/", 4, 30, 0),
      (H + "/contact/", 4, 0, 0), (H + "/about/", 0, 5, 0)])
near("the home page's engagement 110 / 150", joined[0]["Engagement rate"], 110 / 150, 1e-9)
same("GA4's thresholding is flagged, its time zone kept", (gtable["thresholded"], gd.load(pid)["ga4"]["time_zone"]),
     (True, "America/New_York"))
print("GA4 sums: OK")

# ---- Problems are kept with the data, which stays
FG.STATE["forbidden"].add(FG.SITE)
problems = gd.refresh(client, 30, force=True)
has("a property the account lost", problems[0], "can't see this in Google")
same("the numbers already kept stay", gd.card_numbers(client, 30)["gsc"]["current"]["clicks"], 206)
same("a property with a problem isn't fetched again on every visit", gd.due(client, 30), False)
FG.STATE["forbidden"].clear()
same("Refresh clears it", (gd.refresh(client, 30, force=True), gd.load(pid)["gsc"].get("error")), ([], None))

# ---- The daily update refreshes it, free
entry = {"done": [], "problems": []}
du.google_update(entry)
same("the daily update", entry, {"done": ["Search Console and GA4 refreshed for 1 client (free)"], "problems": []})

# ---- The client PDF
html_page = pdf_client.build(cl.load()[pid], [], [], [], 30).html()
for part in ("Google Search Console", "Organic traffic (Google Analytics)", "dentist near me", "Close to page one",
             "/services/teeth-whitening/"):
    has("the client PDF", html_page, part)
has("with the hidden share: 108 of 206 clicks", html_page, f"{108 / 206 * 100:.1f}% of the clicks")

# ---- Client demos get the numbers, never the sign-ins
made = client_demo.make(pid)
folder = Path(made["folder"])
same("the demo copy has the numbers, never the robot's key",
     ((folder / "google_data" / f"{pid}.json").is_file(), (folder / "google_robot.json").exists(),
      ga.ROBOT_FILE.is_file()), (True, False, True))
print("Google data kept, refreshed, printed and copied: OK")

# ---- The client's page
other = rt.create_project("New Client", "newclient.com", [], "United States", "English", None, "desktop", 20,
                          "Standard", keywords_required=False)
third = rt.create_project("Other Client", "otherclient.com", [], "United States", "English", None, "desktop", 20,
                          "Standard", keywords_required=False)
at = AppTest.from_file(APP, default_timeout=120)
at.secrets["dataforseo"] = {"login": "a", "password": "b"}
at.session_state["pj_open"] = pid
at.run()
assert not at.exception, [e.value for e in at.exception]
labels = [t.label for t in at.tabs]
TOP = ("Rankings", "Search Console", "Analytics", "Trends", "Technical audit", "Site audit", "Competitors", "Settings")
same("the client's tabs", [l for l in labels if l in TOP], list(TOP))
metrics = [(m.label, m.value) for m in at.metric]
same("Search Console's numbers", metrics[:4],
     [("Clicks", "206"), ("Impressions", "4,120"), ("CTR", "5.0%"), ("Average position", "6.4")])
same("GA4's numbers", metrics[4:9], [("Organic sessions", "405"), ("Organic users", "300"),
                                     ("Engagement rate", "66.7%"), ("Key events", "7"), ("Share of all sessions", "47%")])
same("their changes", [m.delta for m in at.metric][:9], ["+56", "+1,120", "", "-1.6", "+105", "+60", "+6.7 pts", "+7",
                                                         "+7.4 pts"])
card = " ".join(m.value for m in at.markdown if "pj-grid-google" in m.value)
for part in ("Clicks", "206", "Organic sessions", "405", "Search Console", "GA4, organic"):
    has("the card's Google row", card, part)
has("Settings says which properties it reads", " ".join(c.value for c in at.caption),
    "Search Console: clientdental.com (Domain property). GA4: Client Dental - GA4. Choose or change them on the Google "
    "connections page.")
at.session_state["pj_open"] = other
at.run()
has("an unconnected client's Search Console tab explains how to connect", " ".join(m.value for m in at.markdown),
    "Connect Search Console")
print("Search Console and GA4 on the client's page: OK")

# ---- The Google connections page
at.switch_page("views/connections.py")
at.run()
assert not at.exception, [e.value for e in at.exception]
same("the robot's email, to copy", [c.value for c in at.code], [FG.EMAIL])
has("what the robot can see", " ".join(c.value for c in at.caption),
    "The robot can see 3 Search Console properties and 3 GA4 properties.")
same("each client's choices: the saved ones; the match for a client never set up; nothing for no match",
     [(at.selectbox(key=f"gc-gsc-{p}").value, at.selectbox(key=f"gc-ga4-{p}").value) for p in (pid, other, third)],
     [(FG.SITE, FG.PROPERTY), ("", ""), ("https:" + "/" * 2 + "www.otherclient.com/", "")])
captions = " ".join(c.value for c in at.caption)
has("a working client says so", captions, "Working: 206 clicks, 405 organic sessions in the last 30 days")
has("a match not saved yet", captions, "Not saved yet")
has("properties no saved client uses (unverified sites aren't listed at all)", captions,
    "Not used by any client yet: " + H + "/ (URL prefix), https:" + "/" * 2 + "www.otherclient.com/ (URL prefix), "
    "Old site (Client Dental), Agency site (Agency).")
same("one change to save", at.button(key="gc_save").label, "Save connections (1)")
at.button(key="gc_save").click().run()
assert not at.exception, [e.value for e in at.exception]
same("saved as the robot, then fetched",
     (cl.load()[third]["google"], bool(gd.load(third).get("gsc", {}).get("daily"))),
     ({"gsc": {"site": "https:" + "/" * 2 + "www.otherclient.com/", "account": FG.EMAIL}}, True))
has("its numbers came through", " ".join(c.value for c in at.caption),
    "Working: 206 clicks in the last 30 days")
same("a client set to nothing keeps nothing", "google" in cl.load()[other], False)
at.selectbox(key=f"gc-ga4-{pid}").set_value("").run()
at.button(key="gc_save").click().run()
same("taking GA4 off one client", cl.load()[pid]["google"], {"gsc": {"site": FG.SITE, "account": FG.EMAIL}})
same("its card shows Search Console only", sorted(gd.card_numbers(cl.load()[pid], 30)), ["gsc"])
FG.STATE["queries"].clear()
at.button(key="gc_check").click().run()
same("checking every connection asks Google again for both connected clients",
     len([q for q in FG.STATE["queries"] if q["dimensions"] == ["date"]]), 2)
ga.remove_robot()
at.run()
has("without the key, the page shows how to make the robot", " ".join(m.value for m in at.markdown), "Make the robot")
print("Google connections page: OK")
