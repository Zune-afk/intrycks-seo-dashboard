"""Client demos, client demo mode and the team copy, against the simulated DataForSEO. No credit is used, no
shortcut is made and nothing outside the temporary data folder is touched.

The right answers are worked out by hand from the records made below: which saved reports are about GWH Dental.
"""
import hashlib
import json
import os
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
os.environ.setdefault("INTRYCKS_DATA_DIR", tempfile.mkdtemp(prefix="intrycks-test-"))
import harness
sys.path.insert(0, str(ROOT))
import client_demo as cd
import clients_report
import core
import desktop_app
import ui
from checks import same, has
from streamlit.testing.v1 import AppTest
import pandas as pd

sys.path.insert(0, str(ROOT / "tools"))
import team_copy

APP = str(ROOT / "app.py")
DATA = core.DATA_DIR
same("the test works in a temporary data folder, never the real one", DATA != ROOT, True)


def project(pid, name, domain):
    return {"id": pid, "name": name, "domain": domain, "keywords": ["dentist cleveland"], "country": "Australia",
            "language": "English", "location": None, "device": "desktop", "depth": 20, "queue": "Standard",
            "created": "2026-10-21T00:00:13", "updated": "2026-10-21T00:00:13", "folder": None, "daily": True}


def write(name, value):
    (DATA / name).write_text(json.dumps(value), encoding="utf-8")


write("rank_projects.json", {"p1": project("p1", "GWH Dental", "gwhdental.com.au"),
                             "p2": project("p2", "KC Farm Stand", "kcfarmstand.com")})
write("client_history.json", {"p1": [{"date": "2026-11-01", "rank": 9, "traffic": 120}],
                              "p2": [{"date": "2026-11-01", "rank": 4, "traffic": 18}]})
write("brand_terms.json", {"gwhdental.com.au": ["gwh"], "kcfarmstand.com": ["kc farm"]})
write("keyword_lists.json", {"Dental": ["dentist"]})
(DATA / "spend_log.jsonl").write_text('{"started": "2026-11-01T00:00:00"}\n', encoding="utf-8")
GWH_BIZ = {"name": "GWH Dental", "cid": "1", "domain": None}
RECORDS = {
    # about GWH Dental
    "a-overview": {"module": "sa_overview", "payload": [{"target": "gwhdental.com.au"}]},
    "b-audit": {"module": "site_audit", "extra": {"domain": "gwhdental.com.au"}},
    "c-serp": {"module": "serp", "payload": [{"keyword": "dentist"}], "extra": {"highlight": "www.gwhdental.com.au"}},
    "d-gap": {"module": "gap", "payload": [{"target1": "rival.com.au", "target2": "gwhdental.com.au"}]},
    "e-grid": {"module": "localgrid", "extra": {"business": GWH_BIZ}},
    "f-rank": {"module": "rank_check", "project": "p1"},
    "schema-g": {"module": "schema", "extra": {"url": "https:" + "/" * 2 + "gwhdental.com.au/contact"}},
    "l-tech": {"module": "sa_tech", "payload": [{"filters": [["domain", "=", "gwhdental.com.au"]], "limit": 1}]},
    # not about GWH Dental
    "h-other": {"module": "sa_overview", "payload": [{"target": "kcfarmstand.com"}]},
    "i-keywords": {"module": "keywords", "payload": [{"keyword": "dentist"}]},
    "j-refresh": {"module": "client_refresh", "rows": [{"Domain": "gwhdental.com.au"}, {"Domain": "kcfarmstand.com"}]},
    "k-rival": {"module": "competitors", "payload": [{"target": "rival.com.au"}],
                "result": [{"items": [{"domain": "gwhdental.com.au"}]}]},
}
for key, record in RECORDS.items():
    core.save_record({"key": key, "label": key, "created": "2026-11-01T10:00:00", "cost": 0.01, **record})
(core.SAVE_DIR / "page_code").mkdir(exist_ok=True)
(core.SAVE_DIR / "page_code" / "schema-g.txt").write_text("<html></html>", encoding="utf-8")
GWH_KEYS = ["a-overview", "b-audit", "c-serp", "d-gap", "e-grid", "f-rank", "l-tech", "schema-g"]


def snapshot():
    """Every file in your data folder (outside the demos) with a fingerprint of its contents."""
    out = {}
    for path in DATA.rglob("*"):
        if path.is_file() and "demos" not in path.relative_to(DATA).parts:
            out[str(path.relative_to(DATA))] = hashlib.sha256(path.read_bytes()).hexdigest()
    return out


before = snapshot()

# ---- Making a demo from a client's Settings tab
SHORTCUTS = []
clients_report.shortcut_maker = lambda: (lambda name, folder: (SHORTCUTS.append((name, folder)), (True, ""))[1])
at = AppTest.from_file(APP, default_timeout=120)
at.secrets["dataforseo"] = {"login": "a", "password": "b"}
at.session_state["pj_open"] = "p1"
at.run()
same("no errors", [e.value for e in at.exception], [])
has("the Settings tab offers a client demo", " ".join(c.value for c in at.caption), "Your own data isn't changed.")
at.button(key="pj-p1-set-demo").click().run()
same("no errors after making it", [e.value for e in at.exception], [])
folder = cd.DEMO_DIR / "gwh-dental"
has("it says where to find it", " ".join(t.value for t in at.toast),
    "Client demo ready: double-click GWH Dental demo (Intrycks SEO) on your desktop.")
same("one desktop shortcut, for that folder", SHORTCUTS, [("GWH Dental demo (Intrycks SEO)", str(folder))])
same("only GWH Dental's saved reports are copied",
     sorted(p.stem for p in (folder / "saved_results").glob("*.json")), sorted(GWH_KEYS))
same("with the schema check's page code", (folder / "saved_results" / "page_code" / "schema-g.txt").is_file(), True)


def read(name):
    return json.loads((folder / name).read_text(encoding="utf-8"))


same("only GWH Dental's project, kept out of the daily update",
     (list(read("rank_projects.json")), read("rank_projects.json")["p1"]["daily"]), (["p1"], False))
same("only its history and brand terms", (list(read("client_history.json")), list(read("brand_terms.json"))),
     (["p1"], ["gwhdental.com.au"]))
same("no keyword lists or spending log", ((folder / "keyword_lists.json").exists(), (folder / "spend_log.jsonl").exists()),
     (False, False))
same("it opens in Sandbox", read("app_state.json"), {"mode": "Sandbox", "fresh": False})
mark = read("demo.json")
same("demo.json: client, port and how many reports", (mark["client"], mark["port"], mark["reports"]),
     ("GWH Dental", 8520, 8))
same("your own data didn't change at all", snapshot(), before)
has("its Settings tab now says when it was made", " ".join(c.value for c in at.caption), "with 8 saved reports")

# ---- Making it again replaces only that demo copy, on the same port
(folder / "leftover.txt").write_text("old", encoding="utf-8")
again = cd.make("p1")
same("made again: same port, the old copy's files gone", (again["port"], (folder / "leftover.txt").exists()),
     (8520, False))

# ---- A folder that isn't a demo is never replaced
blocker = cd.DEMO_DIR / "kc-farm-stand"
blocker.mkdir()
(blocker / "notes.txt").write_text("keep me", encoding="utf-8")
try:
    cd.make("p2")
    refused = False
except ValueError as err:
    refused = "isn't a client demo" in str(err)
same("refused, and its file kept", (refused, (blocker / "notes.txt").read_text(encoding="utf-8")), (True, "keep me"))
(blocker / "notes.txt").unlink()
blocker.rmdir()
same("the second client's demo gets the next port", cd.make("p2")["port"], 8521)
same("your own data still didn't change", snapshot(), before)

# ---- The demo shortcut points the dashboard at the demo folder, in demo mode, on its own port and window profile
saved_globals = (desktop_app.PORT, desktop_app.URL, desktop_app.PROFILE, desktop_app.LOG)
desktop_app.use_demo(folder)
same("the demo's own port, window profile and settings",
     (desktop_app.PORT, desktop_app.URL, desktop_app.PROFILE.name, desktop_app.SERVER_ENV),
     (8520, "http:" + "/" * 2 + "127.0.0.1:8520", "gwh-dental",
      {"INTRYCKS_DATA_DIR": str(folder.resolve()), "INTRYCKS_PRESENTER": "1"}))
same("the window opens on it", desktop_app.edge_command(Path("msedge.exe"))[1], "--app=" + desktop_app.URL)
desktop_app.PORT, desktop_app.URL, desktop_app.PROFILE, desktop_app.LOG = saved_globals
desktop_app.SERVER_ENV.clear()
print("Client demos: OK")

# ---- Client demo mode: nothing about money, no Live, no Saved reports, no Settings
core.PRESENTER = True
harness.CALLS.clear()
at = AppTest.from_file(APP, default_timeout=120)
at.secrets["dataforseo"] = {"login": "a", "password": "b"}
at.session_state["mode"] = "Live"
at.run()
same("no errors in demo mode", [e.value for e in at.exception], [])
side = " ".join(m.value for m in at.sidebar.markdown)
same("Sandbox, whatever was asked for", (at.session_state["mode"], core.is_live()), ("Sandbox", False))
same("no Data source switch or Fetch fresh data", ([s.key for s in at.sidebar.segmented_control],
                                                   [t.key for t in at.sidebar.toggle]), ([], []))
same("the sidebar says it's a client demo, with no balance or spending",
     ("Client demo" in side, "balance" in side.lower(), "Spent today" in side), (True, False, False))
same("the balance isn't even asked for", [c[0] for c in harness.CALLS if "user_data" in c[0]], [])
same("no refreshing or daily update on Projects", ([b.key for b in at.button if b.key == "pj_refresh"],
                                                   "Daily update" in " ".join(m.value for m in at.markdown)),
     ([], False))
at.session_state["pj_open"] = "p1"
at.run()
same("a client's page has no Settings tab, so no demo button",
     ("Settings" in [t.label for t in at.tabs], "Competitors" in [t.label for t in at.tabs],
      [b.key for b in at.button if (b.key or "").endswith("-demo")]), (False, True, []))
try:
    at.switch_page("views/saved.py").run()
    saved_shown = not at.exception and any("Saved reports" in m.value for m in at.markdown)
except Exception:
    saved_shown = False
same("Saved reports isn't there", saved_shown, False)

before_calls = len(harness.CALLS)
try:
    core.call_api("/v3/serp/google/organic/task_post", [{"keyword": "dentist"}], host=core.LIVE_HOST)
    blocked = False
except core.DataForSEOError as err:
    blocked = "client demo" in str(err)
same("a paid Live request is stopped before it's sent", (blocked, len(harness.CALLS) - before_calls), (True, 0))
same("Cost columns are left out of tables", list(ui.without_costs(pd.DataFrame([{"Date": 1, "Cost": 2, "Charged": 3}]))),
     ["Date"])
core.PRESENTER = False
same("outside a demo they stay", list(ui.without_costs(pd.DataFrame([{"Date": 1, "Cost": 2}]))), ["Date", "Cost"])
print("Client demo mode: OK")

# ---- The team copy: the program and the API details, never your data
names = team_copy.tracked_files()
for needed in ("app.py", "core.py", "run.bat", "setup.bat", "requirements.txt", "views/projects.py"):
    has("the program is in the team copy", names, needed)
leaks = [n for n in names if set(Path(n).parts[:-1]) & team_copy.NEVER_FOLDERS or Path(n).name in team_copy.NEVER_FILES]
same("no saved reports, clients, lists, history, spending, demos or secrets", leaks, [])
# A stand-in API details file: the real secrets.toml is never read by the tests
spare = Path(tempfile.mkdtemp(prefix="intrycks-team-"))
fake = spare / "secrets.toml"
fake.write_bytes(b'[dataforseo]' + bytes([13, 10]) + b'login = "team-login"' + bytes([13, 10]))
zip_path, count = team_copy.build(spare / "copy.zip", secrets=fake)
with zipfile.ZipFile(zip_path) as zf:
    inside = zf.namelist()
    copied = zf.read(f"{team_copy.NAME}/.streamlit/secrets.toml")
same("every program file plus secrets.toml and READ ME FIRST", len(inside), count + 2)
same("the API details are copied as they are", copied, fake.read_bytes())
zip_path, _ = team_copy.build(spare / "empty.zip", secrets=spare / "none.toml")
with zipfile.ZipFile(zip_path) as zf:
    template = zf.read(f"{team_copy.NAME}/.streamlit/secrets.toml").decode("utf-8")
same("without API details, the empty template with paste lines",
     (template == team_copy.SECRETS_TEMPLATE, template.count('"paste ')), (True, 2))
same("nothing from a data folder is in the zip",
     [n for n in inside if set(Path(n).parts) & {"saved_results", "location_cache", "demos", ".git"}], [])
print("Team copy: OK")
