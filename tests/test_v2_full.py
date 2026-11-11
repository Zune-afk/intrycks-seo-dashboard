import os
import re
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
from checks import same, near, has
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
def suggested():
    # The keywords the simulated DataForSEO sends back, to work out the right answers from.
    return harness.F2.SUGGEST["tasks"][0]["result"][0]["items"]

at = mk(); at.run(); ok(at, "load")
side = " ".join(m.value for m in at.sidebar.markdown)
same("the sample account's balance ($0.9512) isn't shown, your usage is", ("$0.95" in side, "Your usage" in side),
     (False, True))
at.switch_page("views/keywords.py"); at.run(); ok(at, "keyword page")  # Projects opens first

# keyword search via form
at.text_input(key="kw_query").input("teeth whitening")
at.button(key="FormSubmitter:kw_form-Search").click().run(); ok(at, "search")
t = last_task("keyword_suggestions")
same("A request sent, asking for split volumes and sorted by them", {k: t.get(k) for k in (
    "keyword", "exact_match", "limit", "include_clickstream_data", "order_by")},
     {"keyword": "teeth whitening", "exact_match": False, "limit": 50, "include_clickstream_data": True,
      "order_by": ["keyword_info_normalized_with_clickstream.search_volume,desc"]})
same("A rows shown", len(kw_table(at)), len({i["keyword"] for i in suggested()}))

# filters instant, labels update
at.pills(key="kwf_intents").set_value(["Informational"]).run(); ok(at, "intent")
same("B rows after Informational", len(kw_table(at)),
     len([i for i in suggested() if i["search_intent_info"]["main_intent"] == "informational"]))
same("B filters-changed note", any("Filters changed" in m.value for m in at.markdown), True)

# preset applies and replaces
at.button(key="preset_Quick wins").click().run(); ok(at, "preset")
same("C Quick wins replaces the filters (KD, min volume, intent)",
     (at.slider(key="kwf_kd").value, at.number_input(key="kwf_vol_min").value, at.pills(key="kwf_intents").value),
     ((0, 29), 100, []))
same("C presets menu closes", at.session_state["pop_presets"], False)

# search again uses filters server side
at.button(key="kw_again").click().run(); ok(at, "again")
same("D filters sent to DataForSEO, volume on the split volume", last_task("keyword_suggestions").get("filters"),
     [["keyword_info_normalized_with_clickstream.search_volume", ">=", 100], "and",
      ["keyword_properties.keyword_difficulty", "<=", 29]])

# More popover filters (moved competition + trend)
at.pills(key="kwf_comp").set_value(["Low"]); at.radio(key="kwf_trend").set_value("Growing"); at.run(); ok(at, "more")
expected = [i for i in suggested() if i["keyword_properties"]["keyword_difficulty"] <= 29
            and i["keyword_info"]["search_volume"] >= 100 and i["keyword_info"]["competition_level"] == "LOW"
            and i["keyword_info"]["search_volume_trend"]["yearly"] > 0]
same("E rows after Quick wins, Low competition and Growing", len(kw_table(at)) if kw_table(at) is not None else 0,
     len(expected))
at.button(key="kwf_clear").click().run(); ok(at, "clear")
same("E every filter cleared", (at.slider(key="kwf_kd").value, at.pills(key="kwf_comp").value,
                               at.radio(key="kwf_trend").value), ((0, 100), [], "Any"))

# report types
at.segmented_control(key="kw_report").set_value("Related searches").run()
at.button(key="FormSubmitter:kw_form-Search").click().run(); ok(at, "related")
same("F Related searches endpoint used", "related_keywords" in [c[0] for c in harness.CALLS if "dataforseo_labs" in c[0]][-1],
     True)

# split volumes (tests/fixtures2.py SPLIT_SUGGEST, real numbers from a Live search)
at.segmented_control(key="kw_report").set_value("Matching terms").run()
harness.QUEUE["/v3/dataforseo_labs/google/keyword_suggestions/live"] = [harness.Resp(harness.F2.SPLIT_SUGGEST)]
at.text_input(key="kw_query").input("interior painting")
at.button(key="FormSubmitter:kw_form-Search").click().run(); ok(at, "split")
table = kw_table(at)
same("F2 split volume first, highest first, Google's grouped figure beside it",
     list(zip(table["Keyword"], table["Volume"], table["Google volume"])),
     [("interior painting", 39950, 90500), ("interior painting near me", 6384, 110000),
      ("interior painting contract", 220, 12100), ("painting interior", 49, 90500)])
page = " ".join(m.value for m in at.markdown)
same("F2 seed strip: the split volume, with Google's grouped one under it",
     ("<strong>39,950</strong><small>Google Ads, grouped: 90,500</small>" in page), True)
same("F2 total of the split volumes (39,950 + 6,384 + 220 + 49)", "<b>46.6K</b>total volume" in page, True)
has("F2 what split means", " ".join(c.value for c in at.caption), "Google volume is Google Ads' own grouped figure.")
at.number_input(key="kwf_vol_min").set_value(100).run(); ok(at, "split filter")
same("F2 volume 100+ uses the split volume: painting interior (49) is out", list(kw_table(at)["Keyword"]),
     ["interior painting", "interior painting near me", "interior painting contract"])
at.number_input(key="kwf_vol_min").set_value(None).run()
at.segmented_control(key="kw_report").set_value("Related searches").run()
at.text_input(key="kw_query").input("teeth whitening")
at.button(key="FormSubmitter:kw_form-Search").click().run(); ok(at, "plain again")
same("F2 keywords loaded without split figures: no Google volume column", "Google volume" in kw_table(at).columns, False)

# pages keep state across page switches
at.switch_page("views/serp.py"); at.run(); ok(at, "serp page")
at.text_input(key="serp_kw").input("emergency dentist"); at.text_input(key="serp_hl").input("client.com")
at.button(key="FormSubmitter:serp_form-Check").click().run(); ok(at, "serp")
# Sample page: 3 organic results, 123,000,000 results, 5 features besides organic (one a featured snippet held by
# healthinfo.org), so www.client.com, the first organic result, is position 2 as Google counts it
same("G SERP numbers", [(m.label, m.value) for m in at.metric], [
    ("Organic results checked", "3"), ("Google's result count", "123M"), ("Search features", "5"),
    ("Best spot for client.com", "#2")])
page = " ".join(m.value for m in at.markdown)
same("G the featured snippet is listed first, labelled, then the organic results from 2",
     re.findall(r'serp-rank">(\d+)</div><div><div class="serp-crumb">(<span class="tag saved">Featured snippet</span> )?([^<]+)', page),
     [("1", '<span class="tag saved">Featured snippet</span> ', "healthinfo.org"), ("2", "", "client.com &gt; emergency"),
      ("3", "", "other.com"), ("4", "", "other.com")])
same("G a javascript: address is never turned into a link", 'href="javascript' in page, False)
has("G result titles are shown as text, not run as HTML", page, "Emergency Dentist &lt;24/7&gt;")
at.switch_page("views/keywords.py"); at.run(); ok(at, "back")
same("H seed and report kept after switching pages",
     (at.text_input(key="kw_query").value, at.segmented_control(key="kw_report").value),
     ("teeth whitening", "Related searches"))

# competitors and gap
at.switch_page("views/competitors.py"); at.run()
at.text_input(key="comp_target").input("www.client.com")
at.button(key="FormSubmitter:comp_form-Find").click().run(); ok(at, "comp")
# 100 candidates, scored and sorted on the dashboard; organic results only (DataForSEO counts ads too unless told)
same("I competitors request, Google's organic results only",
     last_task("competitors_domain"),
     {"target": "client.com", "location_code": 2840, "language_code": "en", "limit": 100, "exclude_top_domains": True,
      "item_types": ["organic"]})
comp = [d.value for d in at.dataframe if "Competitor" in d.value.columns][0]
same("I competitors listed, without the client itself", list(comp["Competitor"]), ["rival.com", "rival2.com"])
same("I a fresh search isn't marked as an older copy", any("saved before" in c.value for c in at.caption), False)
at.text_input(key="gap_typed").input("rival.com")
at.button(key="FormSubmitter:gap_form-Compare").click().run(); ok(at, "gap")
same("I gap request, organic results only",
     {k: v for k, v in last_task("domain_intersection").items() if k in ("target1", "target2", "intersections", "item_types")},
     {"target1": "rival.com", "target2": "client.com", "intersections": False, "item_types": ["organic"]})
gap = [d.value for d in at.dataframe if "Their position" in d.value.columns][0]
same("I gap keywords: the one where the competitor only had an ad is left out", list(gap["Keyword"]),
     ["dentist open saturday"])
has("I and the page says so", " ".join(c.value for c in at.caption), "Left out: 1 keyword where rival.com only had a Google ad.")

# site audit replaces domain overview; live mode saves, then saved page lists it
at.switch_page("views/site_audit.py"); at.run(); ok(at, "sa")
at.segmented_control(key="mode").set_value("Live").run(); ok(at, "live")
at.text_input(key="sa_domain").input("client.com")
at.button(key="FormSubmitter:sa_form-Run audit").click().run(); ok(at, "live sa")
# Sample overview: 1,234.5 visits, 189 keywords, 5 + 12 + 40 in the top 10; backlinks: 210 referring domains
same("J site audit numbers", [(m.label, m.value) for m in at.metric][:4], [
    ("Est. monthly organic traffic", "1.2K"), ("Ranking keywords", "189"), ("Keywords in top 10", "57"),
    ("Referring domains", "210")])
same("J the headline shows the linking domains without spam (181 of the 190 main domains in the sample)",
     [m.delta for m in at.metric if m.label == "Referring domains"][:1], ["181 without spam"])
at.switch_page("views/saved.py"); at.run(); ok(at, "saved")
tbl = [d for d in at.dataframe if d.key == "saved-table"][0].value
same("K saved library", (len(tbl), sorted(set(tbl["Type"]))), (1, ["Site audit"]))
# Standard audit: 5 sections at $0.0123 each in the samples, plus the backlink profile: its summary at $0.024 and
# the count of linking domains without spam at $0.024
near("K credit the saved audit cost", float(tbl["Cost"][0]), 5 * 0.0123 + 0.024 + 0.024, 1e-9)
near("K spent this session", at.session_state["spent"], 5 * 0.0123 + 0.024 + 0.024, 1e-9)
# error path
harness.FAIL["/v3/dataforseo_labs/google/keyword_suggestions/live"] = harness.Resp({"status_code": 20000, "cost": 0, "tasks": [{"status_code": 40210, "status_message": "Not enough funds.", "result": None}]})
at.switch_page("views/keywords.py"); at.run()
at.segmented_control(key="kw_report").set_value("Matching terms"); at.toggle(key="fresh").set_value(True)
at.button(key="FormSubmitter:kw_form-Search").click().run(); ok(at, "err")
has("L low balance explained", " ".join(e.value for e in at.error), "Your DataForSEO balance is too low")
print("Keyword explorer, SERP, competitors, site audit and library: OK")
