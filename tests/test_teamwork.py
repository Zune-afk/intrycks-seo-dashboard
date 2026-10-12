import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
os.environ.setdefault("INTRYCKS_DATA_DIR", tempfile.mkdtemp(prefix="intrycks-test-"))
DATA = Path(os.environ["INTRYCKS_DATA_DIR"])
import sys, re
import harness
from streamlit.testing.v1 import AppTest
APP = str(ROOT / "app.py")
def errs(at): return [e.value for e in at.exception]

# unit checks
sys.path.insert(0, str(ROOT))
import teamwork as tw
people = {"ZunNurain Khalid": 11, "Alaina Smith": 12, "TJ Brown": 13, "Bob Jones": 14}
print("match:", {o: tw.match_person(o, people) for o in ["TJ", "Alaina", "ZunNurain", "Developer", "Unassigned"]})

at = AppTest.from_file(APP, default_timeout=120)
at.secrets["dataforseo"] = {"login": "a", "password": "b"}
at.secrets["teamwork"] = {"site": "intrycks", "api_key": "tw-key"}
at.run()
at.segmented_control(key="mode").set_value("Live").run()
at.switch_page("views/technical_audit.py"); at.run()
at.text_input(key="ta_target").input("client.com")
at.button(key="FormSubmitter:ta_form-Start crawl").click().run()
for _ in range(4):
    at.run()
    if at.session_state["record_ta"]["status"] == "finished": break
print("crawl:", at.session_state["record_ta"]["status"], "| errors:", errs(at)[:1])
key = "ta-" + at.session_state["record_ta"]["key"]
owner_col = None
print("teamwork project options:", at.selectbox(key=f"{key}-twproject").options)
at.selectbox(key=f"{key}-twproject").set_value("Client Dental SEO").run()
print("task lists:", at.selectbox(key=f"{key}-twlist").options)
at.selectbox(key=f"{key}-twlist").set_value("Technical fixes").run()
ms = [m for m in at.multiselect if m.key and m.key.startswith(f"{key}-twpick")][0]
ms.set_value(["Missing title tags", "Pages returning 4xx errors"]).run()
at.checkbox(key=f"{key}-twdue").check().run()
btn = at.button(key=f"{key}-twgo")
print("button label:", btn.label, "| disabled:", btn.disabled)
btn.click().run()
print("errors:", errs(at)[:1])
print("posted tasks:", len(harness.TW_POSTS))
for t in harness.TW_POSTS:
    print("  name:", t["name"], "| priority:", t.get("priority"), "| due:", t.get("dueAt"), "| assignees:", t.get("assignees"))
print("  description starts:", harness.TW_POSTS[0]["description"][:140].replace("\n", " / "))
print("success messages:", [s.value[:90] for s in at.success])
print("record saved with links:", list((at.session_state["record_ta"].get("teamwork") or {}).keys()))
print("task column link in table present:", any("app/tasks/" in str(v) for v in at.session_state["record_ta"]["teamwork"].values()))

# retry without optional fields when Teamwork rejects them
harness.TW_REJECT_OPTIONAL["on"] = True
[m for m in at.multiselect if m.key and m.key.startswith(f"{key}-twpick")][0].set_value(["Duplicate titles"]).run()
at.button(key=f"{key}-twgo").click().run()
print("retry result:", [s.value[:110] for s in at.success][-1:], "| last post fields:", sorted(harness.TW_POSTS[-1].keys()))
# duplicates are guarded
[m for m in at.multiselect if m.key and m.key.startswith(f"{key}-twpick")][0].set_value(["Missing title tags"]).run()
print("resend guard: button disabled =", at.button(key=f"{key}-twgo").disabled, "| label:", at.button(key=f"{key}-twgo").label)
