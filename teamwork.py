"""Teamwork.com connection: send technical audit findings as tasks assigned to team members.

Settings live in .streamlit/secrets.toml:

    [teamwork]
    site = "yourcompany"            # the part before .teamwork.com
    api_key = "your Teamwork API key"

Teamwork's V3 API uses HTTP Basic auth with the API key as the username.
"""

from datetime import date
from urllib.parse import urlunsplit

import requests
import streamlit as st

PRIORITY = {"Critical": "high", "High": "high", "Medium": "medium", "Low": "low"}


class TeamworkError(Exception):
    pass


def settings():
    try:
        site = str(st.secrets["teamwork"]["site"]).strip().lower()
        key = str(st.secrets["teamwork"]["api_key"]).strip()
    except Exception:
        return None
    if not site or not key or site.startswith("paste ") or key.startswith("paste "):
        return None
    site = site.split(":", 1)[-1].strip("/") if site.startswith("http") else site
    host = site if "." in site else f"{site}.teamwork.com"
    return {"host": host, "key": key}


def configured():
    return settings() is not None


def _url(path):
    cfg = settings()
    if "?" in path:
        path, query = path.split("?", 1)
    else:
        query = ""
    return urlunsplit(("https", cfg["host"], path, query, ""))


def _call(method, path, payload=None):
    cfg = settings()
    if not cfg:
        raise TeamworkError("Teamwork isn't set up yet. Add your site and API key to secrets.toml.")
    try:
        if method == "GET":
            resp = requests.get(_url(path), auth=(cfg["key"], "x"), timeout=30)
        else:
            resp = requests.post(_url(path), auth=(cfg["key"], "x"), json=payload, timeout=30)
    except requests.exceptions.RequestException:
        raise TeamworkError("Couldn't reach Teamwork. Check your internet connection and the site name in secrets.toml.")
    if resp.status_code == 401:
        raise TeamworkError("Teamwork didn't accept the API key in secrets.toml.")
    if resp.status_code == 403:
        raise TeamworkError("Your Teamwork user doesn't have permission for this. Ask a Teamwork admin.")
    if resp.status_code == 404:
        raise TeamworkError("Teamwork couldn't find that project or task list, or the site name is wrong.")
    if resp.status_code >= 400:
        raise TeamworkError(f"Teamwork returned an error (HTTP {resp.status_code}).", )
    try:
        return resp.json()
    except ValueError:
        raise TeamworkError("Teamwork sent a reply this dashboard couldn't read.")


def task_url(task_id):
    return urlunsplit(("https", settings()["host"], f"/app/tasks/{task_id}", "", ""))


def me():
    person = _call("GET", "/projects/api/v3/me.json").get("person") or {}
    return " ".join(x for x in (person.get("firstName"), person.get("lastName")) if x) or "Connected"


def _cached(name, loader):
    store = st.session_state.setdefault("teamwork_cache", {})
    if name not in store:
        store[name] = loader()
    return store[name]


def people():
    def load():
        rows = _call("GET", "/projects/api/v3/people.json?pageSize=500").get("people") or []
        out = {}
        for p in rows:
            if not p or not p.get("id"):
                continue
            name = " ".join(x for x in (p.get("firstName"), p.get("lastName")) if x).strip() or p.get("email") or str(p["id"])
            out[name] = p["id"]
        return out
    return _cached("people", load)


def projects():
    def load():
        rows = _call("GET", "/projects/api/v3/projects.json?pageSize=500&orderBy=name").get("projects") or []
        return {p["name"]: p["id"] for p in rows if p and p.get("id") and p.get("name")}
    return _cached("projects", load)


def tasklists(project_id):
    def load():
        rows = _call("GET", f"/projects/api/v3/projects/{project_id}/tasklists.json?pageSize=500").get("tasklists") or []
        return {t["name"]: t["id"] for t in rows if t and t.get("id") and t.get("name")}
    return _cached(f"tasklists-{project_id}", load)


def clear_cache():
    st.session_state.pop("teamwork_cache", None)


def match_person(owner, people_map):
    """Owner names in the audit may be short ("TJ", "Alaina"); match them to Teamwork people by first name."""
    if not owner or owner == "Unassigned":
        return None
    if owner in people_map:
        return owner
    low = owner.lower()
    for name in people_map:
        first = name.split()[0].lower() if name.split() else ""
        if low == first or low == name.lower().replace(" ", ""):
            return name
    return None


def task_text(finding, domain, crawled_on):
    """Plain-text task description in the Intrycks audit format: What, Where, Evidence, Impact. Identify only."""
    lines = [f"What: {finding['what']}", "", f"Impact: {finding['impact']}", "",
             f"Where ({len(finding['affected'])} affected):"]
    for item in finding["affected"][:25]:
        evidence = f"  ({item['Evidence']})" if item.get("Evidence") else ""
        lines.append(f"- {item['URL']}{evidence}")
    if len(finding["affected"]) > 25:
        lines.append(f"- and {len(finding['affected']) - 25} more in the dashboard's affected URLs download")
    lines += ["", f"Severity: {finding['severity']}. Category: {finding['category']}.",
              f"From the Intrycks SEO dashboard technical audit of {domain}, crawled {crawled_on}."]
    return "\n".join(lines)


def create_task(tasklist_id, name, description, user_id=None, priority=None, due=None):
    """Create one task. Returns (task_id, note). Optional fields are dropped and retried if Teamwork rejects them."""
    task = {"name": name, "description": description}
    if user_id:
        task["assignees"] = {"userIds": [int(user_id)]}
    full = dict(task)
    if priority:
        full["priority"] = priority
    if isinstance(due, date):
        full["dueAt"] = due.isoformat()
    note = ""
    try:
        body = _call("POST", f"/projects/api/v3/tasklists/{tasklist_id}/tasks.json", {"task": full})
    except TeamworkError as err:
        if full == task or "HTTP 4" not in str(err):
            raise
        body = _call("POST", f"/projects/api/v3/tasklists/{tasklist_id}/tasks.json", {"task": task})
        note = "created without priority or due date"
    task_id = (body.get("task") or {}).get("id")
    if not task_id:
        ids = (body.get("affected") or {}).get("taskIds") or []
        task_id = ids[0] if ids else None
    if not task_id:
        raise TeamworkError("Teamwork accepted the task but didn't return its id.")
    return task_id, note
