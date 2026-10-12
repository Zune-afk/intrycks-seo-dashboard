import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
os.environ.setdefault("INTRYCKS_DATA_DIR", tempfile.mkdtemp(prefix="intrycks-test-"))
DATA = Path(os.environ["INTRYCKS_DATA_DIR"])
import sys, json
import harness
from streamlit.testing.v1 import AppTest
APP = str(ROOT / "app.py")

def errs(at): return [e.value for e in at.exception]
def ok(at, tag):
    e = errs(at)
    assert not e, (tag, e)
def mk():
    at = AppTest.from_file(APP, default_timeout=60)
    at.secrets["dataforseo"] = {"login": "me@x.com", "password": "abc123"}
    return at
def last_task(part):
    return [c[1] for c in harness.CALLS if part in c[0]][-1][0]
def kw_table(at):
    for d in at.dataframe:
        if "Keyword" in d.value.columns and "Intent" in d.value.columns:
            return d.value

at = mk(); at.run(); ok(at, "load")
print("sidebar balance shown:", any("$0.95" in m.value for m in at.sidebar.markdown))

# keyword search via form
at.text_input(key="kw_query").input("teeth whitening")
at.button(key="FormSubmitter:kw_form-Search").click().run(); ok(at, "search")
t = last_task("keyword_suggestions"); print("A task:", {k: t[k] for k in ("keyword", "exact_match", "limit")})
print("A rows:", len(kw_table(at)), "| statline:", [m.value[:90] for m in at.markdown if "statline" in m.value][-1:])

# filters instant, labels update
at.pills(key="kwf_intents").set_value(["Informational"]).run(); ok(at, "intent")
print("B rows after Informational:", len(kw_table(at)), "| changed note:", any("Filters changed" in m.value for m in at.markdown))

# preset applies and replaces
at.button(key="preset_Quick wins").click().run(); ok(at, "preset")
print("C preset state:", at.slider(key="kwf_kd").value, at.number_input(key="kwf_vol_min").value, at.pills(key="kwf_intents").value,
      "| popover open state:", at.session_state["pop_presets"] if "pop_presets" in at.session_state else "n/a")

# search again uses filters server side
at.button(key="kw_again").click().run(); ok(at, "again")
t = last_task("keyword_suggestions"); print("D filters sent:", json.dumps(t.get("filters")))

# More popover filters (moved competition + trend)
at.pills(key="kwf_comp").set_value(["Low"]); at.radio(key="kwf_trend").set_value("Growing"); at.run(); ok(at, "more")
print("E rows after comp+trend:", len(kw_table(at)) if kw_table(at) is not None else 0)
at.button(key="kwf_clear").click().run(); ok(at, "clear")
print("E cleared:", at.slider(key="kwf_kd").value, at.pills(key="kwf_comp").value, at.radio(key="kwf_trend").value)

# report types
at.segmented_control(key="kw_report").set_value("Related searches").run()
at.button(key="FormSubmitter:kw_form-Search").click().run(); ok(at, "related")
print("F related endpoint used:", "related_keywords" in harness.CALLS[-1][0] or "related_keywords" in harness.CALLS[-2][0])

# pages keep state across page switches
at.switch_page("views/serp.py"); at.run(); ok(at, "serp page")
at.text_input(key="serp_kw").input("emergency dentist"); at.text_input(key="serp_hl").input("client.com")
at.button(key="FormSubmitter:serp_form-Check").click().run(); ok(at, "serp")
print("G serp metrics:", [(m.label, m.value) for m in at.metric])
at.switch_page("views/keywords.py"); at.run(); ok(at, "back")
print("H kept seed after page switch:", at.text_input(key="kw_query").value, "| report:", at.segmented_control(key="kw_report").value)

# competitors and gap
at.switch_page("views/competitors.py"); at.run()
at.text_input(key="comp_target").input("www.client.com")
at.button(key="FormSubmitter:comp_form-Find").click().run(); ok(at, "comp")
print("I comp task:", last_task("competitors_domain"))
at.text_input(key="gap_typed").input("rival.com")
at.button(key="FormSubmitter:gap_form-Compare").click().run(); ok(at, "gap")
print("I gap task:", {k: v for k, v in last_task("domain_intersection").items() if k in ("target1", "target2", "intersections")})

# site audit replaces domain overview; live mode saves, then saved page lists it
at.switch_page("views/site_audit.py"); at.run(); ok(at, "sa")
at.segmented_control(key="mode").set_value("Live").run(); ok(at, "live")
at.text_input(key="sa_domain").input("client.com")
at.button(key="FormSubmitter:sa_form-Run audit").click().run(); ok(at, "live sa")
print("J site audit KPIs:", [(m.label, m.value) for m in at.metric][:4])
at.switch_page("views/saved.py"); at.run(); ok(at, "saved")
tbl = [d for d in at.dataframe if d.key == "saved-table"][0].value
print("K saved rows:", len(tbl), "| types:", sorted(set(tbl["Type"])))
# error path
harness.FAIL["/v3/dataforseo_labs/google/keyword_suggestions/live"] = harness.Resp({"status_code": 20000, "cost": 0, "tasks": [{"status_code": 40210, "status_message": "Not enough funds.", "result": None}]})
at.switch_page("views/keywords.py"); at.run()
at.segmented_control(key="kw_report").set_value("Matching terms"); at.toggle(key="fresh").set_value(True)
at.button(key="FormSubmitter:kw_form-Search").click().run(); ok(at, "err")
print("L error shown:", [e.value[:70] for e in at.error])
