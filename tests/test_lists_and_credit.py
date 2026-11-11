"""Ticking keywords (SERP checker, keyword lists), the Keyword lists page, and the balance check on Live runs."""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
os.environ.setdefault("INTRYCKS_DATA_DIR", tempfile.mkdtemp(prefix="intrycks-test-"))
import harness
sys.path.insert(0, str(ROOT))
import core
import keyword_lists as kl
import site_audit as sa
from checks import same, near, has
from streamlit.testing.v1 import AppTest

APP = str(ROOT / "app.py")
HTTPS = "https:" + "/" * 2


def errs(at): return [e.value for e in at.exception]
def ok(at, tag):
    e = errs(at); assert not e, (tag, e)
def calls(part): return len([c for c in harness.CALLS if part in c[0]])
def table_key(at, slot="kw"):
    rec = at.session_state[f"record_{slot}"]
    return f"{slot}-{rec['key']}-{core.slug(rec['label'])[:20]}"
def tick(at, key, rows):
    at.session_state[key] = {"selection": {"rows": rows, "columns": [], "cells": []}}
    at.run()
def kw_table(at):
    return [d.value for d in at.dataframe if "Keyword" in d.value.columns and "Intent" in d.value.columns][0]
def toasts(at): return " ".join(t.value for t in at.toast)
def error_text(at): return " ".join(e.value for e in at.error)
def in_list(name): return [k["Keyword"] for k in kl.load()[name]["keywords"]]


at = AppTest.from_file(APP, default_timeout=120)
at.secrets["dataforseo"] = {"login": "a", "password": "b"}
at.run(); ok(at, "load")
at.switch_page("views/keywords.py"); at.run(); ok(at, "keyword page")  # Projects opens first

# ---- Tick keywords in Keyword explorer and add them to a new list (Sandbox: free)
at.text_input(key="kw_query").input("teeth whitening")
at.button(key="FormSubmitter:kw_form-Search").click().run(); ok(at, "search")
key = table_key(at)
shown = list(kw_table(at)["Keyword"])
same("a hint shows before anything is ticked", any("Tick keywords to check one" in c.value for c in at.caption), True)
tick(at, key, [0, 2]); ok(at, "tick two")
same("the bar counts the ticked keywords", any(m.value == "**2 selected**" for m in at.markdown), True)
same("the SERP checker is only offered for one keyword", [b.key for b in at.button if b.key == f"{key}-serp"], [])
same("no lists yet, so a new one is offered", at.selectbox(key=f"{key}-list").value, "Start a new list")
at.text_input(key=f"{key}-newname").input("Client Dental")
at.button(key=f"{key}-add").click().run(); ok(at, "add")
same("the two ticked keywords are in the new list", in_list("Client Dental"), [shown[0], shown[2]])
same("saved with the market and where the numbers came from",
     {(k["Country"], k["Language"], k["Data"]) for k in kl.load()["Client Dental"]["keywords"]},
     {("United States", "English", "Sandbox")})
has("a note confirms it", toasts(at), "Added 2 to Client Dental.")

# The test tool forgets ticked rows between runs (a browser keeps them), so rows are ticked again each time.
tick(at, key, [1])
same("the list just used is picked next time", at.selectbox(key=f"{key}-list").value, "Client Dental")
at.button(key=f"{key}-add").click().run(); ok(at, "add one more")
same("one more keyword", in_list("Client Dental"), [shown[0], shown[2], shown[1]])
tick(at, key, [1])
at.button(key=f"{key}-add").click().run(); ok(at, "add it again")
same("adding it again updates it instead of doubling it", len(in_list("Client Dental")), 3)
has("and says so", toasts(at), "Added 0 to Client Dental, updated 1 already there.")

# ---- One ticked keyword: open it in the SERP checker, ready but not run
tick(at, key, [0])
before = calls("organic/live/advanced")
at.button(key=f"{key}-serp").click().run(); ok(at, "to serp")
same("on the SERP checker with the keyword filled in", at.text_input(key="serp_kw").value, shown[0])
same("nothing runs until Check is pressed", calls("organic/live/advanced"), before)
has("a note says what to do", toasts(at), "Press Check to see the results.")

# ---- The Keyword lists page
at.switch_page("views/keyword_lists.py"); at.run(); ok(at, "lists page")
same("list picker", at.selectbox(key="kl_pick").value, "Client Dental")
same("keywords in the list", [m.value for m in at.metric if m.label == "Keywords"], ["3"])
has("Sandbox numbers are flagged", " ".join(c.value for c in at.caption), "3 of these keywords came from Sandbox sample data")
tick(at, "kl-client-dental", [0])
at.button(key="kl_remove").click().run(); ok(at, "remove")
same("removed from the list", in_list("Client Dental"), [shown[2], shown[1]])
at.text_input(key="kl_newname").input("Client Dental SEO")
at.button(key="kl_rename").click().run(); ok(at, "rename")
same("renamed", (kl.names(), at.selectbox(key="kl_pick").value), (["Client Dental SEO"], "Client Dental SEO"))
same("delete needs the tick box first", at.button(key="kl_delete").disabled, True)
at.checkbox(key="kl_sure").check().run()
at.button(key="kl_delete").click().run(); ok(at, "delete")
same("deleted", kl.names(), [])
same("back to the empty page", any("No keyword lists yet" in m.value for m in at.markdown), True)

# ---- A list with split volumes and older grouped ones
kl.add("Painting", [{"Keyword": "interior painting", "Volume": 39950, "Google volume": 90500},
                    {"Keyword": "painting interior", "Volume": 49, "Google volume": 90500}], "United States", "English",
       "Live", "Matching terms: interior painting")
kl.add("Painting", [{"Keyword": "house painters", "Volume": 74000}], "United States", "English", "Live", "older search")
at.run(); ok(at, "split list")
listed = [d.value for d in at.dataframe if "Google volume" in d.value.columns]
same("the Google figure shown beside the split one", [list(zip(t["Keyword"], t["Volume"], t["Google volume"].fillna(0)))
                                                     for t in listed],
     [[("interior painting", 39950, 90500), ("painting interior", 49, 90500), ("house painters", 74000, 0)]])
has("the older keyword's grouped volume is pointed out", " ".join(c.value for c in at.caption),
    "1 of these keywords was added without split volumes, so its Volume is Google Ads' grouped figure")
kl.delete("Painting")

# ---- Live: a run that costs more than the balance is stopped before anything is sent
at.switch_page("views/keywords.py"); at.run()
at.segmented_control(key="mode").set_value("Live").run(); ok(at, "live")
at.session_state["balance"] = 0.01
before = calls("keyword_suggestions")
at.button(key="FormSubmitter:kw_form-Search").click().run(); ok(at, "blocked search")
has("keyword search blocked: 50 keywords cost $0.018, doubled to $0.036 for split volumes", error_text(at),
    "This would cost about $0.0360, which is more than the credit left on the DataForSEO account.")
at.checkbox(key="kw_split").uncheck().run()
at.button(key="FormSubmitter:kw_form-Search").click().run(); ok(at, "blocked search, no split")
has("without split volumes: $0.018", error_text(at), "This would cost about $0.0180, which is more than the credit left on the DataForSEO account.")
at.checkbox(key="kw_split").check().run()
same("nothing was sent to DataForSEO", calls("keyword_suggestions"), before)
side = " ".join(m.value for m in at.sidebar.markdown)
has("the sidebar flags low credit", side, "DataForSEO credit is running low.")
same("without showing the balance itself", ("$0.01" in side, "DataForSEO balance" in side), (False, False))
has("it shows this computer's usage instead", side, "Live credit used on this computer in the last 30 days.")
has("with today's part of it", side, f"Today: ${core.spent_on():.4f}.")
at.session_state["balance"] = 1.0
at.button(key="FormSubmitter:kw_form-Search").click().run(); ok(at, "allowed search")
same("with enough credit it runs", calls("keyword_suggestions"), before + 1)

at.switch_page("views/site_audit.py"); at.run()
at.text_input(key="sa_domain").input("client.com")
at.session_state["balance"] = 0.05
before = calls("dataforseo_labs")
at.button(key="FormSubmitter:sa_form-Run audit").click().run(); ok(at, "blocked audit")
# Standard: visibility 0.012, history 0.136 ($0.12 + 13 months x $0.0012), pages 0.015, keywords 0.024,
# competitors 0.016 (30 candidates), backlinks 0.048 (the summary and the count without spam, 0.024 each)
has("site audit blocked up front: Standard sections cost about $0.251", error_text(at),
    "This would cost about $0.2510, which is more than the credit left on the DataForSEO account.")
same("no section was fetched", calls("dataforseo_labs"), before)
at.session_state["balance"] = 1.0
at.button(key="FormSubmitter:sa_form-Run audit").click().run(); ok(at, "audit")
fetched = calls("dataforseo_labs")
at.session_state["balance"] = 0.01
at.button(key="FormSubmitter:sa_form-Run audit").click().run(); ok(at, "audit again")
same("the same audit again comes from saved copies, so a small balance doesn't stop it",
     (calls("dataforseo_labs"), error_text(at)), (fetched, ""))


def audits():
    return sorted((r["created"], r["cost"], r["key"]) for r in core.list_saved() if r["module"] == "site_audit")


# Standard: overview, history, pages, keywords and competitors at $0.0123 each, then the backlink summary and the
# count without spam at $0.024 each
STANDARD = 5 * 0.0123 + 2 * 0.024
first_audit = audits()
same("reopening it from saved copies leaves the paid audit as it was: one entry", len(first_audit), 1)
near("at what the run cost", first_audit[0][1], STANDARD, 1e-9)
has("the banner gives the day its data was fetched", " ".join(m.value for m in at.markdown),
    f"From {core.format_date(first_audit[0][0])}. No credit used.")

# Fetch fresh data on: the messages say every section is charged again, and it is, as a new entry
at.session_state["balance"] = 1.0
at.toggle(key="fresh").set_value(True).run(); ok(at, "fresh on")
has("the estimate says saved sections are charged again", " ".join(m.value for m in at.markdown),
    "Fetch fresh data is on, so every section is fetched and charged again, even ones saved earlier.")
has("the sidebar too", " ".join(m.value for m in at.sidebar.markdown),
    "Fetch fresh data is on, so every search is fetched and charged again")
spent_before, labs_before = core.spent_on(), calls("dataforseo_labs")
at.button(key="FormSubmitter:sa_form-Run audit").click().run(); ok(at, "fresh audit")
same("every Labs section fetched again (overview, history, pages, keywords, competitors)",
     calls("dataforseo_labs") - labs_before, 5)
second_audit = audits()
same("a second entry; the first is untouched", (len(second_audit), first_audit[0] in second_audit), (2, True))
near("Spent today goes up by the second run's charge and still counts the first (the saved sections were replaced)",
     core.spent_on() - spent_before, STANDARD, 1e-9)

# A run the page interrupted carries on without paying again for what it had fetched
m = {"country": "United States", "language": "English", "loc_code": 2840, "lang_code": "en", "iso": "us"}
modules = ["overview", "history", "pages", "keywords", "competitors", "backlinks"]
done = {core.request_key(path, payload): True for mod in modules for path, payload in sa.requests_for(mod, "client.com", m).values()}
before = len(harness.CALLS)
at.session_state["sa_job"] = {"domain": "client.com", "modules": modules, "market": m, "done": done, "checked": True}
at.run(); ok(at, "resumed audit")
same("nothing sent again", len([c for c in harness.CALLS[before:] if "user_data" not in c[0]]), 0)
same("the job is done and the button is back", ("sa_job" in at.session_state,
                                                at.button(key="FormSubmitter:sa_form-Run audit").disabled), (False, False))
at.toggle(key="fresh").set_value(False).run()

at.text_input(key="sa_domain").input("not a domain")
spent_before, sent_before = core.spent_on(), len(harness.CALLS)
at.button(key="FormSubmitter:sa_form-Run audit").click().run(); ok(at, "not a domain")
same("text that isn't a domain: an error, nothing sent or charged", (
    "That doesn't look like a domain." in error_text(at), len(harness.CALLS) - sent_before, core.spent_on() - spent_before),
     (True, 0, 0.0))
at.text_input(key="sa_domain").input("client.com")

at.switch_page("views/technical_audit.py"); at.run()
at.text_input(key="ta_target").input("client.com")
at.session_state["balance"] = 0.01
before = calls("on_page/task_post")
at.button(key="FormSubmitter:ta_form-Start crawl").click().run(); ok(at, "blocked crawl")
has("crawl blocked: 100 Standard pages cost about $0.015", error_text(at), "This would cost about $0.0150")
same("no crawl was started", calls("on_page/task_post"), before)

at.switch_page("views/local_grid.py"); at.run()
at.session_state["balance"] = 0.001
lookups = len(harness.LOOKUPS)
at.text_input(key="lg_find_name").input("Client Dental"); at.text_input(key="lg_find_area").input("St Louis Park MN")
at.button(key="FormSubmitter:lg_find-Find").click().run(); ok(at, "blocked lookup")
has("business search blocked: one Maps search costs about $0.002", error_text(at), "This would cost about $0.0020")
same("no Maps search was sent", len(harness.LOOKUPS), lookups)
link = HTTPS + "www.google.com/maps/place/Client+Dental/@44.95,-93.35,17z/data=!4m6!3m5!1s0x52b3aa:0x3ed5ad0b4b9b5c4e!8m2!3d44.9483!4d-93.348"
at.text_input(key="lg_link_url").input(link)
at.button(key="FormSubmitter:lg_link-Read link").click().run()
at.button(key="lg_use_link").click().run(); ok(at, "free link")
at.text_area(key="lg_keywords").input("dentist near me").run()
at.session_state["balance"] = 0.01
posts = harness.LG["post_calls"]
at.button(key="lg_go").click().run(); ok(at, "blocked scan")
has("grid scan blocked: 25 points cost about $0.015", error_text(at), "This would cost about $0.0150")
same("no points were sent", harness.LG["post_calls"], posts)

# ---- The sidebar remembers its switches across visits, and Spent today comes from the saved searches
at.segmented_control(key="mode").set_value("Live").run(); ok(at, "live")
again = AppTest.from_file(APP, default_timeout=120)
again.secrets["dataforseo"] = {"login": "a", "password": "b"}
again.run(); ok(again, "a new visit")
same("a new visit (a reload or a restart) opens in Live, as it was left", again.session_state["mode"], "Live")
spent = core.spent_on()
side = " ".join(m.value for m in again.sidebar.markdown)
has("the sidebar shows what the Live searches cost today", side, f"Today: ${spent:.4f}.")
has("and the same in the 30 days, as every search in this test ran today", side,
    f'<div class="side-balance">${spent:,.2f}</div>')
same("and that's more than nothing: this test ran Live searches", spent > 0, True)
print("Ticking keywords, keyword lists and the balance check: OK")
