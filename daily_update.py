"""The daily update, run once a day by Windows Task Scheduler (switched on from the Projects page).

For every client with the daily update on, on Live:
  - checks its rankings, once a day, if it has keywords
  - refreshes its domain rank, referring domains, organic traffic and keywords, once a week
  - crawls the site for its health score on the client's schedule (every week unless changed in its Settings)
It adds up what the day will cost first and sends nothing if that's more than the balance. Rankings and crawls are
collected for free as they finish, for up to half an hour; anything still running is picked up by the next run or
when the dashboard opens. What happened goes into daily_update_log.json in the data folder, which the Projects page
shows. Running it by hand: py daily_update.py
"""

import json
import os
import time
import traceback
from datetime import date, datetime

os.environ.setdefault("STREAMLIT_LOGGER_LEVEL", "error")  # run outside the app, Streamlit warns about that
import streamlit as st  # noqa: E402 (after the line above, on purpose)

import clients as cl  # noqa: E402
import google_data as gd  # noqa: E402
import core  # noqa: E402
import rank_tracker as rt  # noqa: E402
import tech_audit as ta  # noqa: E402

LOG_FILE = core.DATA_DIR / "daily_update_log.json"
METRICS_EVERY = 7   # days between refreshes of the domain numbers
CRAWL_EVERY = 7     # days between crawls, unless the client's settings say otherwise (0 is off)
CRAWL_MODE = "Standard"
WAIT_MINUTES = 30
LOG_KEEP = 60       # runs kept in the log
GOOGLE_DAYS = 30    # the period whose Search Console and GA4 tables the daily update gets ready


def live_checks(pid, records):
    return sorted([r for r in records if r.get("module") == "rank_check" and r.get("project") == pid
                   and r.get("mode") == "live"], key=lambda r: r.get("created") or "")


def crawl_every(client):
    value = client.get("crawl_every")
    return CRAWL_EVERY if value is None else int(value)


def crawl_settings(client):
    """A scheduled crawl: the client's page limit and crawl mode. Structured data checks and the sitemap are
    included, as on the Technical audit page, so scheduled and manual crawls compare like with like."""
    mode = client.get("crawl_mode") if client.get("crawl_mode") in ta.CRAWL_MODES else CRAWL_MODE
    return {"pages": int(client.get("crawl_pages") or 100), "mode": mode, "lighthouse": False, "schema": True,
            "sitemap": True, "spell": False}


def plan(clients, records, history, today=None):
    """What today's run will do and cost: {"rank": [pid], "metrics": [pid], "crawl": [pid], "cost": dollars}."""
    today = today or date.today()
    todo = {"rank": [], "metrics": [], "crawl": [], "cost": 0.0}
    for pid, c in clients.items():
        if not c.get("daily", True):
            continue
        checks = live_checks(pid, records)
        if c.get("keywords") and not any(cl.check_date(x) == today and x.get("status") != "failed" for x in checks):
            todo["rank"].append(pid)
            todo["cost"] += rt.estimate(len(c["keywords"]), c["depth"], c["queue"])
        last = cl.last_refresh(history.get(pid) or [])
        if not last or (today - last).days >= METRICS_EVERY:
            todo["metrics"].append(pid)
        crawls = [r for r in records if r.get("module") == "technical" and r.get("mode") == "live" and not ta.failed(r)
                  and core.clean_domain((r.get("extra") or {}).get("domain")) == core.clean_domain(c["domain"])]
        newest = max((cl.as_date(r.get("created")) for r in crawls), default=None)
        every = crawl_every(c)
        if every and (not newest or (today - newest).days >= every):
            todo["crawl"].append(pid)
            s = crawl_settings(c)
            todo["cost"] += ta.estimate(s["pages"], s["mode"], s["lighthouse"])
    if todo["metrics"]:
        todo["cost"] += cl.refresh_estimate([clients[p] for p in todo["metrics"]])
    todo["cost"] = round(todo["cost"], 6)
    return todo


def monthly_cost(clients):
    """About what the daily update costs a month for these clients: a rank check a day, the domain numbers every
    week, and each client's scheduled crawls."""
    on = [c for c in clients.values() if c.get("daily", True)]
    ranks = sum(rt.estimate(len(c.get("keywords") or []), c["depth"], c["queue"]) for c in on) * 30
    crawls = sum(ta.estimate(crawl_settings(c)["pages"], crawl_settings(c)["mode"], False) * 30 / crawl_every(c)
                 for c in on if crawl_every(c))
    metrics = cl.refresh_estimate(on) * 30 / METRICS_EVERY if on else 0.0
    return {"ranks": ranks, "metrics": metrics, "crawls": crawls, "total": ranks + metrics + crawls}


def read_log():
    try:
        return json.loads(LOG_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def write_log(entry):
    runs = (read_log() + [entry])[-LOG_KEEP:]
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    LOG_FILE.write_text(json.dumps(runs, indent=1), encoding="utf-8")


def run(today=None, wait_minutes=WAIT_MINUTES, sleep=time.sleep, poll_every=60):
    """One day's update. Returns the log entry it wrote."""
    st.session_state["mode"] = core.LIVE  # the app's helpers read the mode and balance from here
    entry = {"started": datetime.now().isoformat(timespec="seconds"), "done": [], "problems": [], "cost": 0.0}
    google_update(entry)
    try:
        balance = core.get_balance(force=True)
    except core.DataForSEOError as err:
        entry["finished"] = datetime.now().isoformat(timespec="seconds")
        entry["problems"].append(f"Couldn't reach DataForSEO: {err}")
        write_log(entry)
        return entry
    clients = cl.load()
    records = core.list_saved()
    todo = plan(clients, records, cl.load_history(), today)
    entry.update({"balance": balance, "estimate": todo["cost"],
                  "planned": {k: len(v) for k, v in todo.items() if k != "cost"}})
    if balance is not None and todo["cost"] > balance:
        entry["problems"].append(f"Skipped: today's update would cost about ${todo['cost']:.4f}, more than the "
                                 "credit left on the DataForSEO account. Add funds at app.dataforseo.com.")
        entry["finished"] = datetime.now().isoformat(timespec="seconds")
        write_log(entry)
        return entry

    checks, crawls = [], []
    for pid in todo["rank"]:
        try:
            record = rt.start_check(clients[pid])
            record["extra"]["scheduled"] = True
            core.save_record(record)
            entry["cost"] += record["cost"]
            if record["status"] == "failed":
                entry["problems"].append(f"{clients[pid]['name']}: rank check refused. " + "; ".join(record["errors"][:2]))
            else:
                checks.append(record)
                entry["done"].append(f"{clients[pid]['name']}: rank check sent ({len(record['tasks'])} keywords)")
        except core.DataForSEOError as err:
            entry["problems"].append(f"{clients[pid]['name']}: rank check: {err}")
    if todo["metrics"]:
        due = [clients[p] for p in todo["metrics"]]
        cost, problems = cl.refresh(due, core.LIVE_HOST)
        entry["cost"] += cost
        entry["problems"] += [f"Domain numbers: {p}" for p in problems]
        entry["done"].append(f"Domain numbers refreshed for {len(due)} client{'s' if len(due) != 1 else ''}")
        cl.save_refresh_record(due, cost, scheduled=True)
    for pid in todo["crawl"]:
        c = clients[pid]
        try:
            record = ta.start_crawl(c["domain"], crawl_settings(c))
            record["extra"]["scheduled"] = True
            core.save_record(record)
            entry["cost"] += record["cost"]
            crawls.append(record)
            mode = crawl_settings(c)["mode"]
            entry["done"].append(f"{c['name']}: crawl started (up to {crawl_settings(c)['pages']} pages"
                                 f"{'' if mode == CRAWL_MODE else ', ' + mode})")
        except core.DataForSEOError as err:
            entry["problems"].append(f"{c['name']}: crawl: {err}")

    deadline = time.monotonic() + wait_minutes * 60
    stuck = set()  # crawls whose progress couldn't be read: left for the dashboard to pick up

    def open_work():
        return ([r for r in checks if r["status"] == "running"]
                + [r for r in crawls if r["status"] == "crawling" and r["key"] not in stuck])

    while open_work() and time.monotonic() < deadline:
        sleep(poll_every)
        for record in checks:
            if record["status"] == "running":
                rt.poll(record)
        for record in crawls:
            if record["status"] != "crawling" or record["key"] in stuck:
                continue
            try:
                if ta.get_status(record)["progress"] == "finished":
                    ta.finish(record)
            except core.DataForSEOError as err:
                entry["problems"].append(f"{record['extra']['domain']}: crawl progress: {err}")
                stuck.add(record["key"])
    waiting = [r for r in checks if r["status"] == "running"] + [r for r in crawls if r["status"] == "crawling"]
    if waiting:
        entry["done"].append(f"{len(waiting)} still collecting results; they're picked up later for free")
    entry["cost"] = round(entry["cost"], 6)
    entry["finished"] = datetime.now().isoformat(timespec="seconds")
    write_log(entry)
    return entry


def google_update(entry, days=GOOGLE_DAYS):
    """Search Console and GA4 for every connected client in the daily update. Free: Google doesn't charge."""
    due = [c for c in cl.load().values() if c.get("daily", True) and gd.connected(c)]
    fine = 0
    for c in due:
        problems = gd.refresh(c, days)
        entry["problems"] += [f"{c['name']}: {p}" for p in problems]
        fine += not problems
    if fine:
        entry["done"].append(f"Search Console and GA4 refreshed for {fine} client{'s' if fine != 1 else ''} (free)")


def main():
    try:
        run()
    except Exception:  # noqa: BLE001 (a crash is written to the log, so the Projects page can show it)
        write_log({"started": datetime.now().isoformat(timespec="seconds"),
                   "finished": datetime.now().isoformat(timespec="seconds"), "done": [], "cost": 0.0,
                   "problems": ["The daily update stopped with an error: " + traceback.format_exc(limit=3)]})


if __name__ == "__main__":
    main()
