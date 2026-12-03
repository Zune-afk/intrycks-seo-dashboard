import json, sys
import requests
import fixtures as F
import fixtures2 as F2
import fixtures_audit as FA
import fixtures_lg as FL
import fixtures_gbp as FG
import fixtures_rank as FRK
import fixtures_schema as FS
import fixtures_projects as FP
import fixtures_comp as FC
import fixtures_google as FGO
import fixtures_prospect as FPR
import math
GBP = {'review_gets': 0}
RANK = {'posted': {}, 'checks': 0}
LG = {'posted': {}, 'ready_calls': 0, 'post_calls': 0}
LG_FAIL = {'lookup_errors': 0, 'empty_points': False}
LOOKUPS = []
SUMMARY_CALLS = {'n': 0}
TW_POSTS = []
TW_REJECT_OPTIONAL = {'on': False}
import os
if os.environ.get('RICH'):
    import fixtures_rich as FR
    F2.SUGGEST = FR.SUGGEST

CALLS = []
FAIL = {}
QUEUE = {}  # path: replies (or exceptions to raise) handed out first, in order, before the normal sample reply

class Resp:
    def __init__(self, body, status=200):
        self._b = body; self.status_code = status
    def json(self): return self._b

class PageResp:
    """A web page as requests returns it, from tests/fixtures_schema.py (redirects followed)."""
    def __init__(self, url):
        self.url = FS.REDIRECTS.get(url, url)
        self.status_code, kind, body = FS.PAGES[self.url]
        self.headers = {"content-type": kind}
        self.content = body.encode("utf-8")


def route(url, payload, kw=None):
    CALLS.append((url, payload))
    if "api.hunter.io" in url:  # Prospecting's optional Hunter.io lookups
        return FPR.hunter(kw or {})
    if FPR.is_site(url):  # Prospecting: the sample sites' own pages (404 for any other page on them)
        return FPR.PageResp(url)
    path = url.split(".com", 1)[1]
    if QUEUE.get(path):
        reply = QUEUE[path].pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply
    if path in FAIL:
        return FAIL[path]
    if "googleapis.com" in url.split("?")[0]:  # Search Console, GA4 and Google sign-in
        return FGO.reply(url, payload, kw)
    if url in FS.PAGES or url in FS.REDIRECTS:
        return PageResp(url)
    if url in FA.WEB:
        return FA.WebResp(url)
    if path.startswith("/projects/api/v3/"):
        if path.startswith("/projects/api/v3/me.json"): return Resp({"person": {"id": 1, "firstName": "Zun", "lastName": "Nurain"}})
        if path.startswith("/projects/api/v3/people.json"):
            return Resp({"people": [{"id": 11, "firstName": "ZunNurain", "lastName": "Khalid"}, {"id": 12, "firstName": "Alaina", "lastName": "Smith"},
                                    {"id": 13, "firstName": "TJ", "lastName": "Brown"}, {"id": 14, "firstName": "Bob", "lastName": "Jones"}]})
        if path.startswith("/projects/api/v3/projects.json"): return Resp({"projects": [{"id": 501, "name": "Client Dental SEO"}, {"id": 502, "name": "Intrycks internal"}]})
        if "/tasklists.json" in path: return Resp({"tasklists": [{"id": 9001, "name": "Technical fixes"}, {"id": 9002, "name": "Content"}]})
        if path.endswith("/tasks.json"):
            task = payload["task"]
            if TW_REJECT_OPTIONAL["on"] and ("priority" in task or "dueAt" in task):
                return Resp({"errors": [{"detail": "bad field"}]}, 400)
            TW_POSTS.append(task)
            return Resp({"task": {"id": 70000 + len(TW_POSTS)}}, 201)
    if path.startswith("/v3/serp/google/organic/") and not path.endswith("/live/advanced"):
        if path.endswith("/task_post"):
            RANK["checks"] += 1
            tasks = []
            for t in payload:
                tid = f"rank-task-{len(RANK['posted']) + 1}"
                RANK["posted"][tid] = {**t, "check": RANK["checks"]}
                cost = 0.0006 * t.get("priority", 1) * math.ceil(t.get("depth", 10) / 10)
                tasks.append({"id": tid, "status_code": 20100, "status_message": "Task Created.", "cost": cost, "data": t, "result": None})
            return Resp({"status_code": 20000, "cost": round(sum(x["cost"] for x in tasks), 6), "tasks": tasks})
        if "/tasks_ready" in path:
            return Resp({"status_code": 20000, "cost": 0, "tasks": [{"status_code": 20000, "result": [{"id": i} for i in RANK["posted"]]}]})
        if "/task_get/advanced/" in path:
            t = RANK["posted"][path.rsplit("/", 1)[1]]
            return Resp(FRK.serp(t["keyword"], t["check"]))
    if path.endswith("/serp/google/organic/live/advanced") and payload and payload[0].get("keyword") == FG.NAP_QUERY:
        return Resp(FG.NAP_SERP)
    if path.endswith("/on_page/content_parsing/live"):
        return Resp(FG.page_reply(payload[0]["url"]))
    if path.startswith("/v3/business_data/google/"):
        if path.endswith("/my_business_info/live"): return Resp(FG.INFO)
        if path.endswith("/reviews/task_post"): return Resp(FG.REVIEWS_POST)
        if "/reviews/task_get/" in path:
            GBP["review_gets"] += 1
            return Resp(FG.REVIEWS_GET if GBP["review_gets"] > 1 else FG.REVIEWS_PENDING)  # first look: still queued
        if path.endswith("/my_business_updates/task_post"): return Resp(FG.POSTS_POST)
        if "/my_business_updates/task_get/" in path: return Resp(FG.POSTS_GET)
    if path.endswith("/serp/google/maps/live/advanced") and payload and str(payload[0].get("keyword", "")).startswith(FPR.CATEGORY + " ")             and "location_coordinate" not in payload[0] and payload[0].get("depth") in (20, 50, 100):
        return Resp(FPR.maps(payload[0]))  # a Prospecting search
    if path.startswith("/v3/serp/google/maps/"):
        if path.endswith("/live/advanced"):
            t = payload[0]
            if "location_coordinate" in t:
                lat, lng, _ = t["location_coordinate"].split(",")
                return Resp(FL.point_result(float(lat), float(lng), t["keyword"]))
            LOOKUPS.append(t)
            if LG_FAIL["lookup_errors"] > 0:
                LG_FAIL["lookup_errors"] -= 1
                return Resp({"status_code": 50000, "status_message": "Internal Error.", "cost": 0, "tasks": []})
            return Resp(FL.lookup(t["keyword"]))
        if path.endswith("/task_post"):
            LG["post_calls"] += 1
            tasks = []
            for t in payload:
                tid = f"lgtask-{len(LG['posted']) + 1}"
                LG["posted"][tid] = t
                tasks.append({"id": tid, "status_code": 20100, "status_message": "Task Created.", "cost": 0.0006 * t.get("priority", 1), "data": t, "result": None})
            return Resp({"status_code": 20000, "cost": round(sum(x["cost"] for x in tasks), 6), "tasks": tasks})
        if path.endswith("/tasks_ready"):
            LG["ready_calls"] += 1
            ids = list(LG["posted"])
            ready = ids[: max(1, int(len(ids) * LG["ready_calls"] / 2))]
            return Resp({"status_code": 20000, "cost": 0, "tasks": [{"status_code": 20000, "result": [{"id": i, "tag": LG["posted"][i]["tag"]} for i in ready]}]})
        if "/task_get/advanced/" in path:
            tid = path.rsplit("/", 1)[1]
            t = LG["posted"][tid]
            if LG_FAIL["empty_points"] and t["tag"].endswith("|0|0"):
                return Resp({"status_code": 20000, "cost": 0, "tasks": [{"id": tid, "status_code": 40102, "status_message": "No Search Results.", "result": None}]})
            lat, lng, _ = t["location_coordinate"].split(",")
            return Resp(FL.point_result(float(lat), float(lng), t["keyword"]))
    if path.endswith("user_data"): return Resp(F.USER)
    if "/on_page/task_post" in path:
        SUMMARY_CALLS["n"] = 0
        SUMMARY_CALLS["posts"] = SUMMARY_CALLS.get("posts", 0) + 1
        reply = json.loads(json.dumps(FA.TASK_POST))
        if SUMMARY_CALLS["posts"] > 1:  # each crawl gets its own id, the first one the sample's
            reply["tasks"][0]["id"] += f"-{SUMMARY_CALLS['posts']}"
        return Resp(reply)
    if "/on_page/summary/" in path:
        SUMMARY_CALLS["n"] += 1
        n = SUMMARY_CALLS["n"]
        return Resp(FA.summary("finished", 30) if n > 2 else FA.summary("in_progress", 12 * n))
    if "/on_page/pages" in path: return Resp(FA.ON_PAGES)
    if "/on_page/duplicate_tags" in path:
        return Resp(FA.DUP_TITLES if payload[0]["type"] == "duplicate_title" else FA.DUP_DESC)
    if "/on_page/redirect_chains" in path: return Resp(FA.REDIRECTS)
    if "/on_page/non_indexable" in path: return Resp(FA.NON_INDEX)
    if "/on_page/links" in path:
        wanted = json.dumps(payload[0].get("filters"))
        if "is_broken" in wanted: return Resp(FA.BROKEN)
        if "page_to_status_code" in wanted: return Resp(FA.REDIRECT_LINKS)
        if "page_to_scheme" in wanted: return Resp(FA.HTTP_LINKS)
        return Resp(FA.NO_LINKS)  # nofollowed internal links and hreflang: none on the sample site
    if "/on_page/resources" in path: return Resp(FA.resources(payload[0]["url"]))
    if "/on_page/duplicate_content" in path: return Resp(FA.duplicates(payload[0]["url"]))
    if "/on_page/microdata" in path: return Resp(FA.microdata(payload[0]["url"]))
    if "/on_page/lighthouse/live" in path: return Resp(FA.LIGHTHOUSE)
    if "/on_page/force_stop" in path: return Resp(F.ok([], cost=0))
    if "historical_rank_overview" in path: return Resp(FA.HISTORY)
    if "relevant_pages" in path: return Resp(FA.PAGES)
    if "backlinks/referring_domains" in path and payload and payload[0].get("filters"): return Resp(FA.CLEAN)
    if "backlinks/referring_domains" in path: return Resp(FA.REFDOMAINS)
    if "backlinks/anchors" in path: return Resp(FA.ANCHORS)
    if "backlinks/history" in path: return Resp(FA.LINK_HISTORY)
    if "domain_technologies" in path: return Resp(FA.TECH)
    if "whois/overview" in path: return Resp(FA.WHOIS)
    if "/locations/" in path: return Resp(F.LOCS)
    if "keyword_suggestions" in path: return Resp(F2.SUGGEST)
    if "keyword_ideas" in path: return Resp(F2.IDEAS2)
    if "related_keywords" in path: return Resp(F2.RELATED2)
    if "organic/live/advanced" in path: return Resp(F.SERP)
    if "competitors_domain" in path and payload and payload[0].get("target") in FC.TARGETS:
        return Resp(FC.overlap(payload[0]))
    if "competitors_domain" in path: return Resp(F.COMP)
    if "serp_competitors" in path: return Resp(FC.topics(payload[0]))
    if "domain_intersection" in path: return Resp(F.GAP)
    if "domain_rank_overview" in path:
        if payload and payload[0]["target"] == "nothing.com": return Resp(F.OVERVIEW_EMPTY)
        return Resp(F.OVERVIEW)
    if "ranked_keywords" in path: return Resp(FA.RANKED_RICH if os.environ.get("RICH") or payload[0].get("limit") == 100 else F.RANKED)
    if "backlinks/summary" in path: return Resp(FA.BL_SUMMARY)
    if "backlinks/bulk_ranks" in path: return Resp(FP.ranks(payload[0]["targets"]))
    if "backlinks/bulk_referring_domains" in path: return Resp(FP.refdomains(payload[0]["targets"]))
    if "bulk_traffic_estimation" in path and any(t in FPR.TRAFFIC or t == "oakhilldental.com" for t in payload[0]["targets"]):
        return Resp(FPR.traffic(payload[0]))  # Prospecting
    if "bulk_traffic_estimation" in path: return Resp(FP.traffic(payload[0]["targets"]))
    raise AssertionError("unexpected " + path)

requests.post = lambda url, auth=None, json=None, timeout=None, **kw: route(url, json if json is not None else kw.get("data"), kw)
requests.get = lambda url, auth=None, timeout=None, **kw: route(url, None, kw)
