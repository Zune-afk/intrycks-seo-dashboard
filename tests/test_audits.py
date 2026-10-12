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
    e = errs(at); assert not e, (tag, e)
def mk():
    at = AppTest.from_file(APP, default_timeout=90)
    at.secrets["dataforseo"] = {"login": "me@x.com", "password": "abc123"}
    return at
def md(at): return " ".join(m.value for m in at.markdown)

at = mk(); at.run(); ok(at, "load")
# ---------------- Site audit
at.switch_page("views/site_audit.py"); at.run(); ok(at, "sa page")
print("SA hint:", [m.value[:110] for m in at.markdown if "Estimated cost" in m.value or "Free in Sandbox" in m.value][:1])
at.button(key="sa_preset_Full audit").click().run(); ok(at, "preset")
print("SA full preset ticks:", [at.checkbox(key=f"sa_mod_{m}").value for m in ["history", "refdomains", "linkgrowth", "tech"]])
n0 = len(harness.CALLS)
at.text_input(key="sa_domain").input("https:" + "/"*2 + "www.client.com/")
at.button(key="FormSubmitter:sa_form-Run audit").click().run(); ok(at, "sa run")
paths = sorted({c[0].split(".com", 1)[1] for c in harness.CALLS[n0:]})
print("SA endpoints called:", len(paths)); print("  ", paths)
sigs = [m.value for m in at.markdown if 'class="sig"' in m.value]
import re
titles = re.findall(r'sig-title">([^<]+)', " ".join(sigs))
kinds = re.findall(r'sig-tag"[^>]*>([^<]+)', " ".join(sigs))
print("SA signals:", list(zip(kinds, titles)))
print("SA metrics:", [(m.label, m.value, m.delta) for m in at.metric][:4])
print("SA tabs:", [t.label for t in at.tabs])
print("SA warnings:", [w.value[:80] for w in at.warning])
# brand filter + striking toggle
seg = [s for s in at.segmented_control if s.key and s.key.startswith("sa-brand")][0]
seg.set_value("Branded").run(); ok(at, "branded")
print("SA branded caption:", [c.value[:90] for c in at.caption if "top keywords shown" in c.value])
tog = [t for t in at.toggle if t.key and t.key.startswith("sa-strike")][0]
seg = [s for s in at.segmented_control if s.key and s.key.startswith("sa-brand")][0]; seg.set_value("All")
tog.set_value(True).run(); ok(at, "striking")
print("SA striking caption:", [c.value[:60] for c in at.caption if "top keywords shown" in c.value])

# ---------------- Technical audit
at.switch_page("views/technical_audit.py"); at.run(); ok(at, "ta page")
print("TA estimate:", [m.value[:120] for m in at.markdown if "estimate" in m.value][:1])
at.radio(key="ta_mode").set_value("With resources"); at.checkbox(key="ta_lighthouse").check(); at.slider(key="ta_pages").set_value(200)
at.run(); ok(at, "ta settings")
print("TA estimate 200 pages with resources + LH:", re.findall(r"\$[0-9.]+", [m.value for m in at.markdown if "estimate" in m.value][0])[:1])
at.text_input(key="ta_target").input("client.com")
at.button(key="FormSubmitter:ta_form-Start crawl").click().run(); ok(at, "ta start")
post = [c[1] for c in harness.CALLS if "task_post" in c[0]][-1][0]
print("TA task_post payload:", post)
print("TA status after start:", at.session_state["record_ta"]["status"], "| progress text:", [p.value for p in at.get("progress")][:1] if at.get("progress") else None)
for i in range(4):
    at.run(); ok(at, f"poll {i}")
    rec = at.session_state["record_ta"]
    if rec["status"] == "finished":
        print(f"TA finished after {i+1} polls"); break
rec = at.session_state["record_ta"]
print("TA report keys:", sorted(rec["report"].keys()), "| notes:", rec["report"]["notes"])
tiles = re.findall(r'tile-label">([^<]+)</div><div class="tile-value"[^>]*>([^<]+)', md(at))
print("TA tiles:", tiles)
print("TA categories:", re.findall(r'cat-name">([^<]+)</div><div class="cat-sub">([^<]+)', md(at)))
print("TA tabs:", [t.label for t in at.tabs])
exps = [e.label for e in at.expander]
print("TA finding cards:", len(exps)); print("   ", exps[:6])
# owners
ed = [d for d in at.get("arrow_data_frame")] if False else None
# needs-confirmation and working text
print("TA confirm:", re.findall(r"\*\*([^*]+)\.\*\*", " ".join(m.value for m in at.markdown))[:8])
print("TA working chips:", len(re.findall(r'class="tag ok"', md(at))))
# page filter
sel = [s for s in at.selectbox if s.key and s.key.endswith("-pagefilter")][0]
print("TA page filter options:", len(sel.options))
sel.set_value("Missing title tags").run(); ok(at, "page filter")
# library
at.switch_page("views/saved.py"); at.run(); ok(at, "saved")
print("Saved (sandbox mode, so none expected):", [d.value.shape for d in at.dataframe if d.key == "saved-table"])
