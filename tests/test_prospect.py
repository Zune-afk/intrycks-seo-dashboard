"""Prospecting, step 1: finding businesses with their own website, from a Google Maps search or a CSV of domains.
The Maps answer is tests/fixtures_prospect.py, whose docstring lists each listing and whether it's kept; the right
answers below are worked out from it by hand. Nothing reaches DataForSEO.
"""
import os
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
os.environ.setdefault("INTRYCKS_DATA_DIR", tempfile.mkdtemp(prefix="intrycks-test-"))
import harness
import fixtures_prospect as FPR
sys.path.insert(0, str(ROOT))
import core
import prospect as pr
from checks import same, has
from streamlit.testing.v1 import AppTest

APP = str(ROOT / "app.py")


def ok(at, tag):
    errors = [e.value for e in at.exception]
    assert not errors, (tag, errors)


# ---- The rules
same("directories and social sites, subdomains too; a business's own site isn't one",
     [pr.is_directory(d) for d in ("yelp.com", "m.facebook.com", "business.yelp.com", "brightsmile.com", "yelpdental.com")],
     [True, True, True, False, False])
m = {"loc_code": 2840, "lang_code": "en"}
same("the search: category and place, the country's code, how many", pr.search_payload(" dentist ", "Austin,  Texas", m, 50),
     [{"keyword": "dentist Austin, Texas", "location_code": 2840, "language_code": "en", "depth": 50}])
rows, skipped = pr.businesses({"result": [{"items": FPR.ITEMS}]})
same("kept: the 3 businesses with their own website, in Google's order",
     [(r["Name"], r["Domain"], r["Phone"], r["Branches"]) for r in rows],
     [("Bright Smile Dental", "brightsmile.com", "+1 512-555-0101", 2),
      ("Austin Family Dentistry", "austinfamilydentistry.com", "+1 512-555-0102", 1),
      ("Oak Hill Dental", "oakhilldental.com", "", 1)])
same("left out: Yelp and Facebook, one with no website, a second branch (the ad isn't a listing)", skipped,
     {"directory": 2, "no website": 1, "duplicate": 1, "not a domain": 0})
same("said plainly", pr.skipped_text(skipped),
     "Left out: 2 directory or social listings (Yelp, Facebook and the like); 1 with no website; 1 more branches of a "
     "business already listed.")

# ---- A CSV of domains
csv_rows, csv_skipped = pr.read_csv(("Business,Website,Phone\r\nAcme,https:" + "/" * 2 + "www.acme.com/about,555-1\r\n"
                                     "Bad,not a domain,\r\nYelp page,yelp.com/biz/acme,\r\nAcme again,acme.com,\r\n"
                                     "Beta,beta.io,555-2\r\n\r\n").encode("utf-8-sig"))
same("the Website column, with names and phones", [(r["Name"], r["Domain"], r["Phone"]) for r in csv_rows],
     [("Acme", "acme.com", "555-1"), ("Beta", "beta.io", "555-2")])
same("and what was left out", csv_skipped, {"directory": 1, "no website": 0, "duplicate": 1, "not a domain": 1})
plain, _ = pr.read_csv(b"acme.com\nbeta.io\n")
same("no heading: one domain per line", [r["Domain"] for r in plain], ["acme.com", "beta.io"])
print("Prospecting rules: OK")

# ---- On the page, Sandbox first (free sample data)
at = AppTest.from_file(APP, default_timeout=120)
at.secrets["dataforseo"] = {"login": "a", "password": "b"}
at.run()
at.switch_page("views/prospecting.py")
at.run(); ok(at, "page")
has("Sandbox says it's free", " ".join(m.value for m in at.markdown), "Sandbox: free made-up businesses")
at.button(key="pr_go").click().run(); ok(at, "no category")
has("a category is needed", " ".join(e.value for e in at.error), "Type the kind of business first")
at.text_input(key="pr_category").input("dentist")
at.text_input(key="pr_place").input("Austin, Texas")
at.button(key="pr_go").click().run(); ok(at, "sandbox search")
same("the Sandbox search went to the free sample host, nothing saved",
     (harness.CALLS[-1][0].startswith("https:" + "/" * 2 + core.SANDBOX_HOST), len(core.list_saved())), (True, 0))
same("the table", list(at.dataframe[0].value["Domain"]), ["brightsmile.com", "austinfamilydentistry.com", "oakhilldental.com"])

# ---- Live: the cost is shown first, the search is saved, and reused for 30 days
at.session_state["mode"] = core.LIVE
at.run(); ok(at, "live")
has("the cost before searching", " ".join(m.value for m in at.markdown), "Live: one Google Maps search, $0.002")
sent = len(FPR.CALLS)
at.button(key="pr_go").click().run(); ok(at, "live search")
saved = [r for r in core.list_saved() if r.get("module") == pr.MODULE]
same("one paid search, saved with what was asked", (len(FPR.CALLS) - sent, len(saved), saved[0]["extra"]["place"]),
     (1, 1, "Austin, Texas"))
has("the summary", " ".join(m.value for m in at.markdown), "3 businesses with their own website.")
at.button(key="pr_go").click().run(); ok(at, "again")
same("the same search again is free: the saved copy", len(FPR.CALLS) - sent, 1)
record = saved[0]
record["created"] = (datetime.now() - timedelta(days=31)).isoformat(timespec="seconds")
core.save_record(record)
at.button(key="pr_go").click().run(); ok(at, "after 30 days")
same("after 30 days it's asked for again", len(FPR.CALLS) - sent, 2)

# ---- A CSV, free
at.segmented_control(key="pr_source").set_value("Upload a CSV").run(); ok(at, "csv mode")
has("free", " ".join(m.value for m in at.markdown), "Free: the file is read on your computer.")
print("Prospecting on the page: OK")

# ---- Step 2: traffic and leads, by hand from fixtures_prospect.TRAFFIC
def leads_table(at):
    return next(d.value for d in at.dataframe if "Leads a month" in d.value.columns)


same("1,000 visits at 2.5%: 15 to 25 leads", (pr.leads(1000), pr.lead_text(*pr.leads(1000))), ((15, 25), "15 to 25"))
same("2,500 visits: 62.5 rounds to 63, 60% of it 37.5 to 38", pr.leads(2500), (38, 63))
same("a check of 5 sites: $0.012 a request plus $0.00012 a site", round(pr.traffic_estimate(5), 6), 0.0126)
EIGHT = ["brightsmile.com", "austinfamilydentistry.com", "oakhilldental.com", "d4.com", "d5.com", "d6.com", "d7.com",
         "d8.com"]
at.session_state["pr_list"] = pr.prospect_list([{"Name": d.split(".")[0], "Domain": d, "Phone": "", "Address": "",
                                                 "Category": "", "Rating": None, "Reviews": None, "Branches": 1}
                                                for d in EIGHT], pr.empty_skips(), "csv", "Prospects: eight.csv")
at.run(); ok(at, "eight")
same("five first", at.button(key="pr_check").label, "Check 5 first")
has("its cost, and that it will ask", " ".join(m.value for m in at.markdown),
    "Live: about $0.0126 for 5 sites. You'll be asked before anything is sent.")
sent = len(FPR.TRAFFIC_CALLS)
at.button(key="pr_check").click().run(); ok(at, "ask")
same("nothing sent before saying yes", len(FPR.TRAFFIC_CALLS) - sent, 0)
same("the question", at.button(key="pr_yes").label, "Yes, spend $0.0126")
at.button(key="pr_no").click().run(); ok(at, "cancel")
same("cancel sends nothing", (len(FPR.TRAFFIC_CALLS) - sent, at.button(key="pr_check").label), (0, "Check 5 first"))
at.button(key="pr_check").click().run()
at.button(key="pr_yes").click().run(); ok(at, "yes")
same("one request: the first 5 sites, in the country picked", FPR.TRAFFIC_CALLS[-1],
     {"targets": EIGHT[:5], "location_code": 2840, "language_code": "en"})
table = leads_table(at)
same("at least 1,000 visits, highest first: 12,000 (180 to 300), 4,200 (63 to 105), 1,000 (15 to 25); 950 is under",
     list(zip(table["Domain"], table["Monthly traffic"], table["Leads a month"])),
     [("d5.com", 12000, "180 to 300"), ("brightsmile.com", 4200, "63 to 105"), ("d4.com", 1000, "15 to 25")])
has("and what's not in it", " ".join(c.value for c in at.caption),
    "3 sites with at least 1,000 visits a month, highest first. 1 DataForSEO has no traffic data for (usually very "
    "small sites). 3 not checked yet.")
same("then the other 3", at.button(key="pr_check").label, "Check the other 3")
at.button(key="pr_check").click().run()
same("their cost", at.button(key="pr_yes").label, "Yes, spend $0.0124")
at.button(key="pr_yes").click().run(); ok(at, "rest")
same("only the 3 not checked yet are sent", FPR.TRAFFIC_CALLS[-1]["targets"], ["d6.com", "d7.com", "d8.com"])
table = leads_table(at)
same("all of them now: 2,500 (38 to 63) and 1,500 (23 to 38) join",
     list(zip(table["Domain"], table["Leads a month"])),
     [("d5.com", "180 to 300"), ("brightsmile.com", "63 to 105"), ("d7.com", "38 to 63"), ("d8.com", "23 to 38"),
      ("d4.com", "15 to 25")])
at.number_input(key="pr_rate").set_value(5.0).run()
at.number_input(key="pr_min").set_value(500).run(); ok(at, "rate")
table = leads_table(at)
same("at 5% and 500 visits: 1,000 gives 30 to 50, and 950 (28.5 to 47.5, so 29 to 48) is in",
     list(zip(table["Domain"], table["Leads a month"]))[-2:], [("d4.com", "30 to 50"), ("austinfamilydentistry.com", "29 to 48")])
same("nothing left to check", [b.key for b in at.button if b.key == "pr_check"], [])
kept = pr.known_traffic(EIGHT, 2840)
same("kept for 30 days, no data included", (len(kept), kept["oakhilldental.com"]["traffic"]), (8, None))
same("a month later they're asked for again",
     len(pr.known_traffic(EIGHT, 2840, now=datetime.now() + timedelta(days=31))), 0)
same("another country is its own", pr.known_traffic(EIGHT, 2826), {})
print("Prospecting traffic and leads: OK")

# ---- Step 3: decision makers, by hand from fixtures_prospect.PAGES and HUNTER
same("names with a role written right by them; the most senior role; any capitals; a business name isn't a person",
     pr.people_in_text("Our owner is Dr. Ann Fox. Welcome to Bright Smile Dental Learn More About Owner Benefits. "
                       "Sarah Lane, DDS, owner. Tom Reed is our office manager. Owner Jo Bell. Jane Doe - Hygienist"),
     [("Sarah Lane", "Owner"), ("Tom Reed", "Office Manager"), ("Ann Fox", "Owner")])
c = pr.find_contact("brightsmile.com", pause=0)
same("the owner, from the about page, with the email that names her",
     (c["name"], c["role"], c["email"], c["kind"], c["found_on"], c["pages"]),
     ("Sarah Lane", "Owner", "sarah.lane@brightsmile.com", "personal", FPR.W("brightsmile.com", "/about-us/"), 3))
c = pr.find_contact("austinfamilydentistry.com", pause=0)
same("the founder from the page's JSON-LD, and Cloudflare's hidden email", (c["name"], c["role"], c["email"], c["kind"]),
     ("James Ortiz", "Founder", "office@austinfamilydentistry.com", "general"))
same("a site that turns visitors away", pr.find_contact("d8.com", pause=0)["problem"],
     "Couldn't read the site: The site answered with HTTP 403.")
same("a page with no names", (pr.find_contact("d5.com", pause=0)["name"], pr.find_contact("d5.com", pause=0)["problem"]),
     ("", "No name or email on the pages read."))
same("email types", [pr.email_kind(e, "Sarah Lane") for e in ("sarah@x.com", "s.lane@x.com", "info@x.com", "office2@x.com",
                                                              "d4dental@gmail.com")],
     ["personal", "personal", "general", "general", "other"])

has("free, and how long", " ".join(m.value for m in at.markdown), "Free: your computer reads each site's home page and up to 4")
same("5 sites first", at.button(key="pr_find").label, "Find contacts for 5 first")
has("Hunter is optional, and how to add it", " ".join(c.value for c in at.caption), "Optional: Hunter.io can find names")
at.button(key="pr_find").click().run(); ok(at, "find 5")


def contacts_table(at):
    return next(d.value for d in at.dataframe if "Decision maker" in d.value.columns)


table = contacts_table(at)
same("the first 5 in the table's order (d5, brightsmile, d7, d8, d4); austin not yet",
     list(zip(table["Domain"], table["Decision maker"], table["Role"], table["Email"], table["Email type"])),
     [("d5.com", "", "", "", ""), ("brightsmile.com", "Sarah Lane", "Owner", "sarah.lane@brightsmile.com", "Personal"),
      ("d7.com", "John Carter", "President", "john@d7.com", "Personal"), ("d8.com", "", "", "", ""),
      ("d4.com", "Maria Gomez", "Office Manager", "d4dental@gmail.com", "Other"),
      ("austinfamilydentistry.com", "", "", "", "")])
same("their notes", list(table["Note"]), ["No name or email on the pages read.", "", "",
                                          "Couldn't read the site: The site answered with HTTP 403.", "",
                                          "Not looked for yet"])
at.button(key="pr_find").click().run(); ok(at, "find the rest")
same("then the other 1", contacts_table(at).iloc[-1][["Decision maker", "Email type"]].tolist(), ["James Ortiz", "Shared inbox"])
same("kept for 30 days, nothing left to look for", (len(pr.known_contacts(["d5.com", "austinfamilydentistry.com"])),
                                                    [b.key for b in at.button if b.key == "pr_find"]), (2, []))

# Hunter.io, only with a key, and only after saying yes
at.secrets["hunter"] = {"api_key": "test-key"}
at.run(); ok(at, "hunter key")
same("offered for the 2 with no name", at.button(key="pr_hunter_ask").label, "Ask Hunter.io about the 2 with no name found")
at.button(key="pr_hunter_ask").click().run()
same("nothing asked before yes", FPR.HUNTER_CALLS, [])
same("the question names the searches it uses", at.button(key="pr_hunter_yes").label, "Yes, use 2 Hunter searches")
at.button(key="pr_hunter_yes").click().run(); ok(at, "hunter")
same("one Hunter search per site, with the key", FPR.HUNTER_CALLS, [("d5.com", "test-key"), ("d8.com", "test-key")])
table = contacts_table(at)
same("d5: the practice manager, ahead of info@; d8: Hunter knows nobody, the site's note stays",
     [table[table["Domain"] == d][["Decision maker", "Role", "Email", "Found on"]].iloc[0].tolist() for d in ("d5.com", "d8.com")],
     [["Amy Chen", "Practice Manager", "amy.chen@d5.com", "Hunter.io"], ["", "", "", ""]])
has("d8's note", table[table["Domain"] == "d8.com"]["Note"].iloc[0], "Hunter.io knows no email for this site.")
same("asked once only", [b.key for b in at.button if b.key == "pr_hunter_ask"], [])
print("Prospecting decision makers: OK")
