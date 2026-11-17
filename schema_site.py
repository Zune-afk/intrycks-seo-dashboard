"""Schema across a site: the home page and the pages in its menu, or the pages in its XML sitemap, each read and
checked like the Schema checker's single page (schema_check.check_code). Free: every page is read straight from this
computer, one at a time, not through DataForSEO.

The site check is saved as one "schema_site" record with a line per page; each page's full check is saved as its
own "sc_page" record (kept out of the library's lists, opened from the site report).
"""

import re
import time
import uuid
from datetime import datetime
from urllib.parse import urljoin, urlsplit, urlunsplit

import core
import schema_check as sc
import tech_audit as ta

SCOPES = {
    "Menu pages": "the home page and the pages its menu links to",
    "Whole site": "the home page and the pages in the site's XML sitemap",
}
LIMITS = [25, 50, 100]
PAUSE = 0.3  # seconds between pages, so the site isn't hurried
NOT_PAGES = re.compile(r"\.(pdf|jpe?g|png|gif|webp|svg|ico|zip|docx?|xlsx?|pptx?|csv|mp4|mp3|mov|xml|txt|css|js|json)$",
                       re.I)
MENU_WORDS = ("menu", "nav")


def same_site(url, home):
    return core.clean_domain(url) == core.clean_domain(home)


def tidy(url, base):
    """A link as a full page address (no #part), or None for mail, phone, script and file links."""
    href = (url or "").strip()
    if not href or href.startswith("#") or re.match(r"^(mailto|tel|javascript|data|sms|whatsapp):", href, re.I):
        return None
    full = urljoin(base, href)
    parts = urlsplit(full)
    if parts.scheme not in ("http", "https") or NOT_PAGES.search(parts.path or ""):
        return None
    return urlunsplit((parts.scheme, parts.netloc.lower(), parts.path or "/", parts.query, ""))


def is_menu(node):
    """A <nav>, anything marked as navigation, a <header>, or an element whose class or id says menu or nav."""
    if node.tag in ("nav", "header") or (node.attrs.get("role") or "").lower() == "navigation":
        return True
    names = " ".join((node.attrs.get("class") or "", node.attrs.get("id") or "")).lower()
    return any(word in names for word in MENU_WORDS)


def links(code, base, menu_only):
    """The page's own-site links in the order they appear: only inside menus, or all of them."""
    root = sc.parse_html(code)
    found = []
    scopes = [n for n in sc.walk(root) if is_menu(n)] if menu_only else [root]
    for scope in scopes:
        for node in sc.walk(scope):
            if node.tag == "a":
                url = tidy(node.attrs.get("href"), base)
                if url and same_site(url, base):
                    found.append(url)
    return list(dict.fromkeys(found))


def sitemap_pages(home):
    """The pages in the site's XML sitemap (robots.txt, /sitemap.xml and the other usual places)."""
    found = ta.read_sitemap({"extra": {"domain": core.clean_domain(home), "target": home}})
    pages = [tidy(u, home) for u in found["urls"]]
    return [u for u in dict.fromkeys(pages) if u and same_site(u, home)], found["problem"]


def pages_to_check(home, code, scope, limit):
    """(addresses, how they were found, how many were found) for a scope, the home page first."""
    if scope == "Menu pages":
        found = links(code, home, menu_only=True)
        how = "the links in the home page's menu"
        if not found:
            found = links(code, home, menu_only=False)
            how = "the links on the home page (no menu was found in its code)"
    else:
        found, problem = sitemap_pages(home)
        how = "the site's XML sitemap"
        if not found:
            found = links(code, home, menu_only=False)
            how = "the links on the home page (" + (problem or "the sitemap listed no pages").rstrip(".") + ")"
    others = [u for u in found if u.rstrip("/") != home.rstrip("/")]
    return [home] + others[:max(limit - 1, 0)], how, len(others) + 1


def check_site(address, scope, limit, progress=None, pause=PAUSE):
    """Read and check the home page and the scope's pages. progress(done, total, url) is called as pages are read.
    Raises schema_check.FetchError when the home page itself can't be read."""
    home, code = sc.fetch(address)
    urls, how, found = pages_to_check(home, code, scope, limit)
    site_key = f"schema-site-{uuid.uuid4().hex[:12]}"
    pages, seen = [], set()
    for n, url in enumerate(urls):
        if progress:
            progress(n, len(urls), url)
        try:
            if n == 0:
                record = sc.check_code(code, url=home, requested=address.strip())
            else:
                time.sleep(pause)
                record = sc.check_page(url)
        except sc.FetchError as err:
            pages.append({"url": url, "error": str(err)})
            continue
        final = record["extra"]["url"]
        if final in seen:  # two menu links that end at the same page
            continue
        seen.add(final)
        record.update(key=f"{site_key}-{n}", module="sc_page")
        record["extra"]["site"] = site_key
        sc.save(record)
        s = sc.summary(record)
        pages.append({"url": final, "key": record["key"], "types": s["types"], "all_types": s["all_types"],
                      "items": s["schema_items"], "errors": s["errors"], "warnings": s["warnings"]})
    if progress:
        progress(len(urls), len(urls), None)
    domain = core.clean_domain(home)
    record = {"key": site_key, "module": "schema_site", "mode": "free", "status": "finished",
              "label": f"Schema across {domain}: {scope.lower()}",
              "created": datetime.now().isoformat(timespec="microseconds"), "cost": 0.0,
              "extra": {"home": home, "url": home, "scope": scope, "limit": limit, "how": how, "found": found,
                        "tried": len(urls)},
              "pages": pages}
    core.save_record(record)
    return record


def summary(record):
    pages = record.get("pages") or []
    read = [p for p in pages if not p.get("error")]
    return {"pages": len(pages), "read": len(read), "unread": len(pages) - len(read),
            "with_schema": len([p for p in read if p["items"]]),
            "types": sorted({t for p in read for t in p["types"]}),
            "errors": sum(p["errors"] for p in read), "warnings": sum(p["warnings"] for p in read)}


def type_rows(record):
    """One row per schema type: how many pages use it (as a top-level item or inside one) and which."""
    read = [p for p in record.get("pages") or [] if not p.get("error")]
    used = {}
    for p in read:
        for t in p["all_types"]:
            used.setdefault(t, []).append(p["url"])
    rows = [{"Type": t, "Pages": len(urls), "Share": len(urls) / len(read) * 100 if read else 0,
             "Top level": len([p for p in read if t in p["types"]]), "On": urls}
            for t, urls in used.items()]
    # Types used as items of their own first: the ones nested inside every page's graph (Action, EntryPoint) would
    # otherwise fill the top of the list
    return sorted(rows, key=lambda r: (-r["Top level"], -r["Pages"], r["Type"]))


def page_rows(record):
    out = []
    for p in record.get("pages") or []:
        if p.get("error"):
            out.append({"Page": p["url"], "Types": "", "Items": None, "Errors": None, "Warnings": None,
                        "Note": p["error"]})
        else:
            out.append({"Page": p["url"], "Types": ", ".join(p["types"]) or "None", "Items": p["items"],
                        "Errors": p["errors"], "Warnings": p["warnings"],
                        "Note": "" if p["items"] else "No structured data"})
    return out


def page_record(page):
    """A page's full check, saved by check_site."""
    return core.load_saved(page["key"]) if page.get("key") else None
