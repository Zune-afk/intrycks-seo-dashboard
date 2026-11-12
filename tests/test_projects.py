"""The Projects page and the daily update, start to finish, on Live against the simulated DataForSEO.

Windows Task Scheduler is replaced by a stand-in, so no real task is created. Expected numbers are worked out in
tests/test_rules.py (section 12b) from tests/fixtures_rank.py, tests/fixtures_audit.py and tests/fixtures_projects.py.
"""
import os
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
os.environ.setdefault("INTRYCKS_DATA_DIR", tempfile.mkdtemp(prefix="intrycks-test-"))
import harness
sys.path.insert(0, str(ROOT))
import clients as cl
import core
import daily_update as du
import fixtures_rank as FRK
import rank_tracker as rt
import scheduler
from checks import same, has, near
from streamlit.testing.v1 import AppTest

APP = str(ROOT / "app.py")
WINDOWS = []  # what the page asked Task Scheduler to do
TASK = {"on": False}


def fake_schtasks(*args):
    WINDOWS.append(args[0])
    if args[0] == "/Create":
        TASK["on"] = True
    elif args[0] == "/Delete":
        TASK["on"] = False
    elif args[0] == "/Query":
        return (True, "Next Run Time: 21/10/2026 07:00:00\nLast Run Time: N/A\nLast Result: 267011\n") if TASK["on"] \
            else (False, "ERROR: The system cannot find the file specified.")
    return True, "SUCCESS"


scheduler._schtasks = fake_schtasks


def errs(at): return [e.value for e in at.exception]
def ok(at, tag):
    e = errs(at); assert not e, (tag, e)
def md(at): return " ".join(m.value for m in at.markdown)
def calls(part): return len([c for c in harness.CALLS if part in c[0]])
def toasts(at): return " ".join(t.value for t in at.toast)
def cards(at): return [m.value for m in at.markdown if 'class="pj-grid"' in m.value]
def bigs(card):
    return re.findall(r'pj-big[^"]*">(?:<span class="pj-badge"[^>]*>)?([^<]+)(?:</span>)?'
                      r'(?:<small class="pj-(?:up|down)">([^<]+)</small>)*', card)
def groups(card): return re.findall(r"<div><span>(#[^<]+)</span><b>(\d+)", card)


at = AppTest.from_file(APP, default_timeout=120)
at.secrets["dataforseo"] = {"login": "a", "password": "b"}
at.run(); ok(at, "load")
same("Projects is the home page, with a first step", "Add your first client" in md(at), True)
at.segmented_control(key="mode").set_value("Live").run(); ok(at, "live")

# ---- Add a client: name, domain, folder, competitors, keywords
at.text_input(key="pj_new_name").input("Client Dental")
at.text_input(key="pj_new_domain").input("https:" + "/" * 2 + "www.clientdental.com/")
at.text_input(key="pj_new_folder").input("Alaina's Clients")
at.text_input(key="pj_new_competitors").input("brightsmiles.com, parkdental.com")
at.text_area(key="pj_new_keywords").input("\n".join(FRK.PLAN))
at.text_input(key="pj_new_domain").input("clientdental")  # no dot: not a domain
at.button(key="pj_new_create").click().run(); ok(at, "add, not a domain")
has("a client with a domain that isn't one is refused, with the Site audit's hint",
    " ".join(e.value for e in at.error), "That doesn't look like a domain.")
same("and nothing is saved", rt.load_projects(), {})
at.text_input(key="pj_new_domain").input("https:" + "/" * 2 + "www.clientdental.com/")
before = calls("dataforseo")
at.button(key="pj_new_create").click().run(); ok(at, "add")
pid = at.session_state["pj_open"]
client = cl.load()[pid]
same("saved as a Rank tracker project with the client's settings, and nothing sent to DataForSEO",
     (client["domain"], client["folder"], client["competitors"], client["keywords"], client["daily"], calls("dataforseo") - before),
     ("clientdental.com", "Alaina's Clients", ["brightsmiles.com", "parkdental.com"], list(FRK.PLAN), True, 0))
same("it opens on the client's page, nothing measured yet",
     (at.tabs[0].label, "Not measured yet" in md(at), "Not checked yet" in md(at)), ("Rankings", True, True))
at.button(key="pj_back").click().run(); ok(at, "back")
same("one card", len(cards(at)), 1)

# ---- The daily update: a rank check, the domain numbers and a crawl, then collecting them
plan = du.plan(cl.load(), core.list_saved(), cl.load_history())
near("today's plan costs 5 x 2 x $0.0006 + $0.072576 + 100 x $0.00015", plan["cost"], 0.093576, 1e-9)
entry = du.run(sleep=lambda s: None, poll_every=0, wait_minutes=5)
same("the run did all three, within the balance, with nothing left waiting", (entry["done"], entry["problems"]), ([
    "Client Dental: rank check sent (5 keywords)", "Domain numbers refreshed for 1 client",
    "Client Dental: crawl started (up to 100 pages)"], []))
near("what it cost, as DataForSEO charged it: $0.006 + $0.0123 + 2 x $0.024108 + $0.01224 + $0.015", entry["cost"],
     0.093756, 1e-9)
saved = core.list_saved()
same("the check and the crawl finished and were saved as scheduled",
     sorted((r["module"], r["status"], r["extra"].get("scheduled")) for r in saved if r["module"] in ("rank_check", "technical")),
     [("rank_check", "finished", True), ("technical", "finished", True)])
same("the log has the run", (len(du.read_log()), du.read_log()[-1]["planned"]), (1, {"rank": 1, "metrics": 1, "crawl": 1}))

at.run(); ok(at, "after the run")
card = cards(at)[0]
same("the card: health 73 (22 of 30 pages clean), rank 31, 132 referring domains, traffic 1.2K, 189 keywords, 5 tracked",
     [b[0] for b in bigs(card)], ["73", "31", "132", "1.2K", "189", "5"])
same("the crawl's pages as Ahrefs counts them", re.findall(r"<div><span>(Crawled|Redirects|Broken|Blocked)</span><b>(\d+)", card),
     [("Crawled", "30"), ("Redirects", "1"), ("Broken", "1"), ("Blocked", "1")])
same("tracked keywords in groups, from the first check (invisalign 2; dentist 5, implants 7; emergency 12)",
     groups(card), [("#1-3", "1"), ("#4-10", "2"), ("#11-20", "1"), ("#21+", "0")])
has("traffic value and country", card, '<div class="pj-sub">Value: $5,679</div>')
has("the last run, with its cost", md(at), "Daily update off.")
has("its cost", md(at), "cost $0.0938")
rivals = [d.value for d in at.dataframe if "Site" in d.value.columns][0]
same("competitors next to the client", list(zip(rivals["Site"], rivals["Domain rank"], rivals["Organic traffic"])),
     [("clientdental.com", 31, 1235), ("brightsmiles.com", 44, 2311), ("parkdental.com", 27, 640)])

# ---- The library: daily checks and crawls out of the way, refreshes under their own type
at.switch_page("views/saved.py"); at.run(); ok(at, "library")
lib = [d for d in at.dataframe if d.key == "saved-table"][0].value
same("daily rank checks aren't in All (the weekly crawl and refresh are)", sorted(lib["Type"]),
     ["Project refresh", "Technical audit"])
at.segmented_control(key="saved_type").set_value("Rank checks").run()
same("the daily rank check is under Rank checks", len([d for d in at.dataframe if d.key == "saved-table"][0].value), 1)
at.segmented_control(key="saved_type").set_value("Project refreshes").run()
same("the refresh too, with its cost", list([d for d in at.dataframe if d.key == "saved-table"][0].value["Cost"].round(6)),
     [round(0.0123 + 2 * 0.024108 + 0.01224, 6)])
at.segmented_control(key="saved_type").set_value("All").run()
at.switch_page("views/projects.py"); at.run(); ok(at, "back to projects")

# ---- The client's page
at.button(key=f"pjname-{pid}").click().run(); ok(at, "open")
SIX = ["Rankings", "Trends", "Technical audit", "Site audit", "Competitors", "Settings"]
same("tabs", [t.label for t in at.tabs if t.label in SIX], SIX)
same("already checked today: no second paid check from here", at.button(key=f"pj-{pid}-check").disabled, True)
positions = [d.value for d in at.dataframe if {"Keyword", "Change"} <= set(d.value.columns)][0]
same("the rankings from the daily check (fixtures_rank.py, check 1)",
     dict(zip(positions["Keyword"], positions["Position"].fillna(0).astype(int))),
     {"dentist st louis park": 5, "emergency dentist": 12, "teeth whitening": 0, "dental implants": 7, "invisalign": 2})
same("the technical audit from the weekly crawl", re.findall(r'tile-label">Health score</div><div class="tile-value"[^>]*>(\d+)',
                                                           md(at)), ["73"])
at.text_input(key=f"pj-{pid}-set-folder").input("Brooke's Clients")
at.text_area(key=f"pj-{pid}-set-keywords").input("\n".join(list(FRK.PLAN) + ["Dentist Edina"]))
has("the scheduled crawl starts weekly, Standard, 100 pages", " ".join(c.value for c in at.caption),
    "Each crawl costs up to $0.015 (less when the site has fewer pages), about $0.06 a month.")
at.selectbox(key=f"pj-{pid}-set-every").set_value("Every 2 weeks")
at.selectbox(key=f"pj-{pid}-set-mode").set_value("JavaScript")
at.number_input(key=f"pj-{pid}-set-pages").set_value(200)
at.run(); ok(at, "schedule")
has("200 JavaScript pages: up to $0.30 a crawl, 30 / 14 crawls a month is $0.64", " ".join(c.value for c in at.caption),
    "Each crawl costs up to $0.300 (less when the site has fewer pages), about $0.64 a month.")
at.button(key=f"pj-{pid}-set-save").click().run(); ok(at, "settings")
same("settings saved: folder and keywords (tidied)", (cl.load()[pid]["folder"], cl.load()[pid]["keywords"][-1]),
     ("Brooke's Clients", "dentist edina"))
same("and the scheduled crawl", {k: cl.load()[pid][k] for k in ("crawl_every", "crawl_mode", "crawl_pages")},
     {"crawl_every": 14, "crawl_mode": "JavaScript", "crawl_pages": 200})
at.button(key="pj_back").click().run()

# ---- Folders and stars
same("folders to pick from", at.segmented_control(key="pj_folder").options, ["All", "Starred", "Brooke's Clients"])
at.segmented_control(key="pj_folder").set_value("Starred").run()
same("nothing starred yet", len(cards(at)), 0)
at.segmented_control(key="pj_folder").set_value("All").run()
at.button(key=f"pjstar-{pid}").click().run()
at.segmented_control(key="pj_folder").set_value("Starred").run()
same("starred", (cl.load()[pid]["starred"], len(cards(at))), (True, 1))
at.segmented_control(key="pj_folder").set_value("All").run()

# ---- Refresh the numbers by hand
# The daily update above already refreshed today, so a second paid refresh asks for a tick first
same("refreshed today: the button waits for a tick", at.button(key="pj_refresh").disabled, True)
has("and says the numbers are kept", md(at), "and kept until the next refresh.")
at.checkbox(key="pj_again").check().run()
before = calls("bulk_ranks")
at.button(key="pj_refresh").click().run(); ok(at, "refresh")
same("one bulk request for links", calls("bulk_ranks") - before, 1)
has("its cost: $0.0123 + 2 x $0.024108 + $0.01224 = $0.072756", toasts(at), "Numbers refreshed. Cost $0.0728.")
same("same day: the day's numbers are replaced, not doubled", len(cl.load_history()[pid]), 1)

# ---- Switching the daily update on and off (Task Scheduler stand-in)
has("what it costs a month", md(at), "a month")
at.text_input(key="pj_time").input("7am")
at.button(key="pj_on").click().run(); ok(at, "bad time")
same("a time that isn't HH:MM isn't sent to Windows", ("/Create" in WINDOWS, toasts(at)),
     (False, "Type the time like 07:00 (24-hour clock)."))
at.text_input(key="pj_time").input("07:00")
at.button(key="pj_on").click().run(); ok(at, "on")
same("on: the task is created and the page says when it runs next", ("/Create" in WINDOWS, "Daily update on." in md(at),
                                                                    "21/10/2026 07:00:00" in md(at)), (True, True, True))
at.button(key="pj_off").click().run(); ok(at, "off")
same("off: the task is removed", ("/Delete" in WINDOWS, "Daily update off." in md(at)), (True, True))

# ---- A second run the same day has nothing to do
again = du.run(sleep=lambda s: None, poll_every=0, wait_minutes=1)
same("nothing sent twice in a day", (again["done"], again["cost"], again["planned"]),
     ([], 0.0, {"rank": 0, "metrics": 0, "crawl": 0}))

# ---- Too little credit: nothing is sent
harness.F.USER = harness.F.ok([{"login": "x", "money": {"total": 1, "balance": 0.001}}], cost=0)
cl.update(pid, daily=True)
history = cl.load_history(); history[pid][-1]["date"] = "2026-01-01"; cl.write_history(history)
before = len(harness.CALLS)
short = du.run(sleep=lambda s: None, poll_every=0, wait_minutes=1)
same("over the balance: skipped, sends nothing paid (only the free balance check)",
     (short["done"], [c[0].rsplit("/", 2)[-2] for c in harness.CALLS[before:]]), ([], ["appendix"]))
has("and says why: the numbers are due again ($0.072576 estimated)", short["problems"][0],
    "Skipped: today's update would cost about $0.0726, more than the "
    "credit left on the DataForSEO account.")

# ---- Sandbox: the saved numbers still show (the dashboard reopens in Sandbox); made-up ones stay in the session
live_cards = cards(at)
same("there are saved numbers to show", any("n/a" not in b for card in live_cards for b, _ in bigs(card)), True)
sent = len(harness.CALLS)
at.segmented_control(key="mode").set_value("Sandbox").run(); ok(at, "sandbox")
same("in Sandbox the saved Live numbers show, not n/a", cards(at), live_cards)
has("and the page says so", " ".join(c.value for c in at.caption), "Sandbox: showing your saved numbers")
same("nothing paid was sent to show them",
     [c[0] for c in harness.CALLS[sent:] if "appendix" not in c[0] and "sandbox" not in c[0]], [])
kept = cl.HISTORY_FILE.read_text(encoding="utf-8")
at.button(key="pj_refresh").click().run(); ok(at, "sandbox refresh")
same("Sandbox numbers don't touch the saved history", cl.HISTORY_FILE.read_text(encoding="utf-8"), kept)
has("and the page says they're samples", " ".join(c.value for c in at.caption), "Sandbox: rankings and domain numbers")

# ---- Removing a client from its card's menu
old = rt.create_project("Old Client", "oldclient.com", [], "United States", "English", None, "desktop", 20, "Standard",
                        keywords_required=False)
at.run(); ok(at, "old client added")
same("the card is there", any(b.key == f"pjname-{old}" for b in at.button), True)
same("remove waits for the tick", at.button(key=f"pjremove-{old}").disabled, True)
at.checkbox(key=f"pjsure-{old}").check().run()
at.button(key=f"pjremove-{old}").click().run(); ok(at, "removed")
same("removed, the other client stays", (old in rt.load_projects(), pid in rt.load_projects()), (False, True))
same("and its card is gone", any(b.key == f"pjname-{old}" for b in at.button), False)
has("said so", toasts(at), "Old Client removed. Its saved checks and audits stay in Saved reports.")

# ---- DataForSEO's new traffic estimate from 1 November 2026: the traffic chart doesn't join the two estimates
at.segmented_control(key="mode").set_value("Live").run(); ok(at, "live again")
history = cl.load_history()
history[pid] = [{"date": "2026-10-20", "country": "United States", "traffic": 1000, "keywords": 100},
                {"date": "2026-10-27", "country": "United States", "traffic": 1050, "keywords": 104},
                {"date": "2026-11-05", "country": "United States", "traffic": 1500, "keywords": 110}]
cl.write_history(history)
at.session_state["pj_open"] = pid
at.run(); ok(at, "trends across the switch")
has("the traffic chart is split at the switch, and says why", " ".join(c.value for c in at.caption),
    "DataForSEO estimates traffic a new way from 1 November 2026, so the two lines aren't compared.")
print("Projects page and daily update: OK")
