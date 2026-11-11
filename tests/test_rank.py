"""The Rank tracker page: projects, Sandbox and Live checks, what moved, editing and deleting."""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
os.environ.setdefault("INTRYCKS_DATA_DIR", tempfile.mkdtemp(prefix="intrycks-test-"))
import harness
import fixtures_rank as FRK
sys.path.insert(0, str(ROOT))
import core
import keyword_lists as kl
import rank_tracker as rt
from checks import same, near, has
from streamlit.testing.v1 import AppTest

APP = str(ROOT / "app.py")


def errs(at): return [e.value for e in at.exception]
def ok(at, tag):
    e = errs(at); assert not e, (tag, e)
def posts(): return [c[1] for c in harness.CALLS if "organic/task_post" in c[0]]
def metrics(at): return [(m.label, m.value, m.delta) for m in at.metric if m.label.startswith(("Average position", "In the top"))]
def estimate(at): return " ".join(m.value for m in at.markdown if "class='estimate'" in m.value)
def table(at, column): return [d.value for d in at.dataframe if column in d.value.columns][0]


at = AppTest.from_file(APP, default_timeout=120)
at.secrets["dataforseo"] = {"login": "a", "password": "b"}
at.run(); at.switch_page("views/rank_tracker.py"); at.run(); ok(at, "page")
same("empty page", any("Track a client's rankings over time" in m.value for m in at.markdown), True)

# ---- Sandbox: a project and a free check
at.text_input(key="rank_new_name").input("Sandbox client")
at.text_input(key="rank_new_domain").input("client.com")
at.text_area(key="rank_new_keywords").input("emergency dentist\nteeth whitening")
at.button(key="rank_create").click().run(); ok(at, "create sandbox project")
sandbox_pid = list(rt.load_projects())[0]
same("new project picked", at.selectbox(key="rank_pid").value, sandbox_pid)
has("Sandbox estimate: 2 keywords x 2 pages x $0.0006", estimate(at), "On Live this check would cost about $0.0024.")
at.button(key="rank_go").click().run(); ok(at, "sandbox check")
# The sample results page has www.client.com as the first organic result, below another site's featured snippet: #2
same("Sandbox check results", metrics(at), [("Average position", "2.0", ""), ("In the top 3", "2 of 2", ""),
                                            ("In the top 10", "2 of 2", ""), ("In the top 20", "2 of 2", "")])
same("nothing was sent to the paid queue", posts(), [])

# ---- Live: a project for Client Dental
at.segmented_control(key="mode").set_value("Live").run(); ok(at, "live")
at.text_input(key="rank_new_name").input("Client Dental")
at.text_input(key="rank_new_domain").input("www.clientdental.com")
at.text_area(key="rank_new_keywords").input("\n".join(FRK.PLAN))
at.button(key="rank_create").click().run(); ok(at, "create live project")
pid = [p for p in rt.load_projects() if p != sandbox_pid][0]
same("the new project is picked", at.selectbox(key="rank_pid").value, pid)
same("Sandbox checks aren't shown on Live", any("Not checked yet." in m.value for m in at.markdown), True)
has("Live estimate: 5 keywords x 2 pages x $0.0006", estimate(at), "Estimated cost: about <b>$0.0060</b> for 5 Google searches.")

at.session_state["balance"] = 0.001
at.button(key="rank_go").click().run(); ok(at, "blocked")
has("not enough credit: stopped first", " ".join(e.value for e in at.error),
    "This would cost about $0.0060, which is more than the credit left on the DataForSEO account.")
same("nothing sent", posts(), [])

at.session_state["balance"] = 1.0
at.button(key="rank_go").click().run(); ok(at, "check 1")
sent = posts()[-1]
same("one search per keyword, Standard queue, top 20", [{k: v for k, v in t.items() if k != "tag"} for t in sent],
     [{"location_code": 2840, "language_code": "en", "device": "desktop", "depth": 20, "keyword": kw, "priority": 1}
      for kw in FRK.PLAN])
same("each search tagged with its check and keyword", [t["tag"].split("|")[1] for t in sent], ["0", "1", "2", "3", "4"])
first = [r for r in core.list_saved() if r.get("module") == "rank_check"]
same("check saved and finished", [(r["status"], len(r["results"])) for r in first], [("finished", 5)])
near("cost: 5 keywords x 2 pages x $0.0006", first[0]["cost"], 0.006, 1e-9)
# Check 1 positions: 5, 12, (not found, counted as 21), 7, 2: 47 / 5 = 9.4
same("first check", metrics(at), [("Average position", "9.4", ""), ("In the top 3", "1 of 5", ""),
                                  ("In the top 10", "3 of 5", ""), ("In the top 20", "4 of 5", "")])

same("same day: the repeat guard is on", (any("already checked today" in i.value for i in at.info),
                                          at.button(key="rank_go").disabled), (True, True))
at.checkbox(key="rank_again").check().run()
at.button(key="rank_go").click().run(); ok(at, "check 2")
# Check 2 positions: 3, 9, 18, (lost, counted as 21), 1 (the client holds the featured snippet): 52 / 5 = 10.4.
# Losing dental implants (7 to 21) outweighs the gains, so the average is worse by 1.0; counting only the keywords
# found it would have read 7.75, as if the loss weren't there.
same("second check, with changes", metrics(at), [("Average position", "10.4", "+1.0"), ("In the top 3", "2 of 5", "+1"),
                                                 ("In the top 10", "3 of 5", "no change"),
                                                 ("In the top 20", "4 of 5", "no change")])
kw = table(at, "Change")
same("what moved per keyword", list(zip(kw["Keyword"], kw["Change"])), [
    ("dentist st louis park", "Up 2"), ("emergency dentist", "Up 3"), ("teeth whitening", "New"),
    ("dental implants", "Lost"), ("invisalign", "Up 1")])
same("the featured snippet is shown against its keyword", dict(zip(kw["Keyword"], kw["Snippet"]))["invisalign"], "Yes")
same("history has both checks", len(table(at, "Top 10")), 2)
same("most common competing domain", table(at, "Domain").iloc[0].tolist()[:2], ["rival1.com", 5])

# ---- Edit: add keywords from a keyword list
kl.add("Client Dental", [{"Keyword": "Dental Crowns"}], "United States", "English", "Live", "test")
at.run()
at.selectbox(key=f"rank_editlist_{pid}").set_value("Client Dental").run()
at.button(key=f"rank_editfromlist_{pid}").click().run(); ok(at, "add from list")
has("list keyword added to the box", at.text_area(key=f"rank_edit_{pid}").value, "dental crowns")
at.button(key=f"rank_save_{pid}").click().run(); ok(at, "save keywords")
same("project keywords saved", rt.load_projects()[pid]["keywords"], list(FRK.PLAN) + ["dental crowns"])
same("a new keyword waits for the next check", table(at, "Change")["Change"].tolist()[-1], "Not checked yet")

# ---- Check 3 with the new keyword: positions as in check 2, and dental crowns not in the top 20 (counted as 21).
# Over all 6: (3 + 9 + 18 + 21 + 1 + 21) / 6 = 12.17. The change compares the 5 keywords both checks looked up, which
# didn't move, so adding a keyword isn't shown as a fall (counting all 6 against 5 would have read +1.8).
at.checkbox(key="rank_again").check().run()
at.button(key="rank_go").click().run(); ok(at, "check 3")
same("third check: like with like", metrics(at), [("Average position", "12.2", "no change"),
                                                 ("In the top 3", "2 of 6", "no change"),
                                                 ("In the top 10", "3 of 6", "no change"),
                                                 ("In the top 20", "4 of 6", "no change")])
has("and the page says what was compared", " ".join(m.help or "" for m in at.metric if m.label == "Average position"),
    "The change compares the 5 keywords both checks looked up.")

# ---- Library, then delete the project
at.switch_page("views/saved.py"); at.run(); ok(at, "library")
same("the three Live checks in the library", sorted(table(at, "Search")["Type"].tolist()), ["Rank check"] * 3)
at.switch_page("views/rank_tracker.py"); at.run()
at.selectbox(key="rank_pid").set_value(pid).run()
at.checkbox(key=f"rank_sure_{pid}").check().run()
at.button(key=f"rank_delete_{pid}").click().run(); ok(at, "delete")
same("project deleted, the other one is picked", (pid in rt.load_projects(), at.selectbox(key="rank_pid").value),
     (False, sandbox_pid))
print("Rank tracker page: OK")
