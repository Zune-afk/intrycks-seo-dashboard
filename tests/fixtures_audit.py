"""Sample DataForSEO responses for the site audit and technical audit."""
import random
from datetime import date, timedelta
from fixtures import ok, metrics
from fixtures_rich import ITEMS as KW_ITEMS

random.seed(11)
HTTPS = "https:" + "/" * 2
SITE = HTTPS + "client.com"


def days_from_today(days):
    # Expiry dates are relative to today, so the expiry checks give the same answer whenever the tests run.
    return f"{date.today() + timedelta(days=days)} 00:00:00 +00:00"

def org(etv, count):
    m = metrics(count)["organic"]
    m.update({"etv": etv, "count": count})
    return {"organic": m}

HISTORY = ok([{"target": "client.com", "items": [
    {"se_type": "google", "year": 2025 + (i > 2), "month": ((i + 9) % 12) + 1, "metrics": org(820 + i * 38 + random.randint(-40, 40), 140 + i * 4)}
    for i in range(13)]}])
PAGES = ok([{"target": "client.com", "total_count": 10, "items": [
    {"se_type": "google", "page_address": SITE + path, "metrics": org(etv, kw)}
    for path, etv, kw in [("/", 520, 60), ("/teeth-whitening/", 210, 34), ("/emergency-dentist/", 160, 22),
                          ("/dental-implants/", 120, 18), ("/blog/how-long-does-whitening-last/", 64, 15),
                          ("/invisalign/", 51, 9), ("/contact/", 30, 6), ("/about/", 18, 4),
                          ("/blog/is-whitening-safe/", 14, 5), ("/pricing/", 9, 3)]]}])
ranked_items = []
for n, it in enumerate(KW_ITEMS[:30]):
    url = SITE + random.choice(["/", "/teeth-whitening/", "/emergency-dentist/", "/dental-implants/", "/blog/how-long-does-whitening-last/"])
    ranked_items.append({"keyword_data": it, "ranked_serp_element": {"serp_item": {
        "type": "organic", "rank_group": random.choice([1, 2, 3, 4, 5, 7, 9, 11, 14, 18, 23, 35]), "url": url,
        "etv": round(it["keyword_info"]["search_volume"] * random.uniform(0.002, 0.03), 1)}}})
for kw, vol in (("client dental", 880), ("client dental reviews", 140)):
    item = dict(KW_ITEMS[0]); item = {**item, "keyword": kw, "keyword_info": {**item["keyword_info"], "search_volume": vol}}
    ranked_items.append({"keyword_data": item, "ranked_serp_element": {"serp_item": {"type": "organic", "rank_group": 1, "url": SITE + "/", "etv": vol * 0.3}}})
RANKED_RICH = ok([{"target": "client.com", "total_count": 189, "items": ranked_items}])

BL_SUMMARY = ok([{"target": "client.com", "rank": 34, "backlinks": 4567, "backlinks_spam_score": 6, "broken_backlinks": 12,
                  "broken_pages": 3, "referring_domains": 210, "referring_domains_nofollow": 48, "referring_main_domains": 190,
                  "referring_ips": 176, "referring_links_tld": {"com": 2100, "org": 410, "net": 220, "us": 96, "edu": 12},
                  "referring_links_types": {"anchor": 3900, "image": 520, "redirect": 80, "canonical": 6},
                  "referring_links_attributes": {"nofollow": 610, "noopener": 1300, "ugc": 40, "sponsored": 15},
                  "referring_links_platform_types": {"cms": 1800, "blogs": 900, "directories": 410, "news": 120, "organization": 60},
                  "referring_links_countries": {"US": 2600, "CA": 300, "GB": 210, "AU": 120, "IN": 90}}], cost=0.024)
REFDOMAINS = ok([{"target": "client.com", "total_count": 210, "items": [
    {"type": "backlinks_referring_domain", "domain": d, "rank": r, "backlinks": b, "backlinks_spam_score": s, "first_seen": "2024-03-11 08:00:00 +00:00"}
    for d, r, b, s in [("yelp.com", 92, 4, 0), ("healthgrades.com", 88, 2, 0), ("bbb.org", 85, 1, 0), ("minnpost.com", 61, 3, 2),
                       ("localdentistlist.com", 22, 40, 38), ("chamber-stlouispark.org", 34, 1, 0)]]}])
# Linking domains with a spam score under 30, as one row and the total: 181 of the 190 main domains
CLEAN = ok([{"target": "client.com", "total_count": 181, "items": [
    {"type": "backlinks_referring_domain", "domain": "yelp.com", "rank": 92, "backlinks_spam_score": 0}]}], cost=0.024)
ANCHORS = ok([{"target": "client.com", "items": [
    {"type": "backlinks_anchor", "anchor": a, "referring_domains": rd, "backlinks": b}
    for a, rd, b in [("client dental", 61, 410), ("client.com", 44, 380), ("", 30, 610), ("teeth whitening st louis park", 9, 22), ("click here", 6, 14)]]}])
LINK_HISTORY = ok([{"target": "client.com", "items": [
    {"type": "backlinks_history", "date": f"{2025 + (i > 2)}-{((i + 9) % 12) + 1:02d}-01 00:00:00 +00:00",
     "new_referring_domains": random.randint(4, 14), "lost_referring_domains": random.randint(2, 11), "referring_domains": 180 + i * 2}
    for i in range(13)]}])
TECH = ok([{"type": "domain_technology_item", "domain": "client.com", "title": "Client Dental | Family Dentist in St Louis Park",
            "description": "Family and cosmetic dentistry in St Louis Park.", "country_iso_code": "US", "language_code": "en",
            "technologies": {"content": {"cms": ["WordPress"]}, "analytics": {"analytics": ["Google Analytics", "Google Tag Manager"]},
                             "web_development": {"javascript_libraries": ["jQuery"], "programming_languages": ["PHP"]},
                             "servers": {"web_servers": ["Nginx"]}, "marketing": {"seo": ["Yoast SEO"]}}}])
WHOIS = ok([{"total_count": 1, "items": [{"domain": "client.com", "created_datetime": "2009-05-14 00:00:00 +00:00",
                                          "expiration_datetime": days_from_today(39), "registrar": "GoDaddy.com, LLC"}]}])

# Technical audit ---------------------------------------------------------------------
TASK_POST = {"status_code": 20000, "status_message": "Ok.", "cost": 0.015,
             "tasks": [{"id": "10081234-1535-0216-0000-abcdef", "status_code": 20100, "status_message": "Task Created.",
                        "cost": 0.015, "result": None}]}

def summary(progress, crawled):
    return ok([{"crawl_progress": progress, "crawl_status": {"max_crawl_pages": 100, "pages_in_queue": 0 if progress == "finished" else 40, "pages_crawled": crawled},
                "crawl_stop_reason": "empty_queue" if progress == "finished" else None,
                "domain_info": {"name": "client.com", "cms": "wordpress", "server": "nginx/1.18.0", "extended_crawl_status": "no_errors",
                                "ssl_info": {"valid_certificate": True, "certificate_issuer": "R11, Let's Encrypt", "certificate_expiration_date": days_from_today(17)},
                                "checks": {"sitemap": True, "robots_txt": True, "start_page_deny_flag": False, "ssl": True, "http2": True,
                                           "test_canonicalization": False, "test_www_redirect": True, "test_hidden_server_signature": False,
                                           "test_page_not_found": False, "test_directory_browsing": True, "test_https_redirect": True},
                                "total_pages": crawled, "page_not_found_status_code": 200, "canonicalization_status_code": 200,
                                "www_redirect_status_code": 301},
                "page_metrics": {"onpage_score": 87.4, "redirect_loop": 0, "broken_links": 4, "non_indexable": 3, "checks": {}}}], cost=0)

PATHS = ["/", "/teeth-whitening/", "/emergency-dentist/", "/dental-implants/", "/invisalign/", "/contact/", "/about/",
         "/pricing/", "/blog/", "/blog/how-long-does-whitening-last/", "/blog/is-whitening-safe/", "/blog/braces-vs-invisalign/",
         "/services/", "/services/cleanings/", "/services/crowns/", "/services/veneers/", "/new-patients/", "/insurance/",
         "/team/dr-smith/", "/team/dr-lee/", "/old-offer/", "/specials/", "/thank-you/", "/careers/", "/blog/page/2/",
         "/gallery/", "/faq/", "/reviews/", "/privacy-policy/", "/sitemap/"]

def page(i, path):
    url = SITE + path
    status = 404 if path == "/old-offer/" else (301 if path == "/specials/" else 200)
    title = {"/": "Client Dental | Family & Cosmetic Dentist in St Louis Park, MN | Same-Day Emergency Appointments Available",
             "/contact/": "Contact", "/about/": "Contact", "/faq/": None, "/blog/page/2/": "Blog"}.get(path, f"{path.strip('/').split('/')[-1].replace('-', ' ').title()} | Client Dental")
    if title is None:
        title = ""
    checks = {"is_4xx_code": status == 404, "is_5xx_code": False, "is_redirect": status == 301, "redirect_chain": False,
              "has_meta_refresh_redirect": False, "has_links_to_redirects": path in ("/", "/blog/"),
              "canonical_to_broken": False, "recursive_canonical": False, "canonical_to_redirect": path == "/gallery/",
              "canonical_chain": False, "is_orphan_page": path == "/careers/", "is_link_relation_conflict": False,
              "no_title": title == "" and status == 200, "duplicate_title_tag": False,
              "title_too_long": len(title) > 65, "title_too_short": 0 < len(title) < 30,
              "no_description": path in ("/faq/", "/gallery/", "/blog/page/2/", "/team/dr-lee/"),
              "irrelevant_title": False, "irrelevant_description": path == "/pricing/", "duplicate_meta_tags": False,
              "no_h1_tag": path in ("/contact/", "/gallery/"), "low_character_count": path in ("/thank-you/", "/gallery/", "/contact/"),
              "lorem_ipsum": path == "/services/veneers/", "low_readability_rate": False,
              "https_to_http_links": path == "/insurance/", "no_image_alt": path in ("/", "/gallery/", "/team/dr-smith/", "/team/dr-lee/"),
              "high_loading_time": path in ("/gallery/", "/"), "high_waiting_time": path == "/gallery/",
              "size_greater_than_3mb": False, "large_page_size": path == "/gallery/", "has_render_blocking_resources": True,
              "no_content_encoding": False, "is_http": False, "flash": False, "no_doctype": False, "deprecated_html_tags": False,
              "frame": path == "/contact/", "no_favicon": False, "no_encoding_meta_tag": False,
              "seo_friendly_url": path != "/blog/page/2/"}
    score = 100 - sum(1 for v in checks.values() if v) * 3
    # structured data: none on four pages, validator errors on two
    checks["has_micromarkup"] = path not in ("/contact/", "/thank-you/", "/gallery/", "/privacy-policy/")
    checks["has_micromarkup_errors"] = path in ("/", "/services/crowns/")
    social = {} if path == "/faq/" else {"og:title": title, "og:description": "Gentle family dentistry in St Louis Park."}
    if path not in ("/faq/", "/gallery/"):
        social["og:image"] = SITE + "/og.jpg"
    return {"resource_type": "html", "status_code": status, "location": SITE + "/" if status == 301 else None, "url": url,
            "size": 1_400_000 if path == "/gallery/" else 62000 + i * 900, "click_depth": path.count("/") - 1,
            "onpage_score": score, "checks": checks,
            "broken_links": path in ("/blog/", "/services/", "/insurance/"), "broken_resources": False,
            "duplicate_title": path in ("/contact/", "/about/"), "duplicate_description": path in ("/services/crowns/", "/services/cleanings/"),
            "duplicate_content": path == "/blog/page/2/", "url_length": len(url),
            "meta": {"title": title, "title_length": len(title), "description": "Gentle family dentistry in St Louis Park." if not checks["no_description"] else None,
                     "description_length": 0 if checks["no_description"] else 41, "canonical": None if path in ("/specials/", "/faq/") else url,
                     "htags": {"h1": [] if checks["no_h1_tag"] else (["Teeth Whitening", "Book a whitening visit"] if path == "/teeth-whitening/" else [path.strip("/").replace("-", " ").title() or "Client Dental"])},
                     "internal_links_count": 40, "inbound_links_count": 0 if path == "/careers/" else 12, "images_count": 14 if path == "/gallery/" else 4,
                     "render_blocking_scripts_count": 3, "render_blocking_stylesheets_count": 2,
                     "social_media_tags": social,
                     "content": {"plain_text_word_count": 90 if checks["low_character_count"] else 640}},
            "page_timing": {"duration_time": 4200 if checks["high_loading_time"] else 900 + i * 40, "waiting_time": 1900 if checks["high_waiting_time"] else 210 + i * 5}}

PAGES_ITEMS = [page(i, p) for i, p in enumerate(PATHS)]
ON_PAGES = ok([{"crawl_progress": "finished", "total_items_count": len(PAGES_ITEMS), "items": PAGES_ITEMS}], cost=0)
DUP_TITLES = ok([{"items": [{"accumulator": "Contact", "total_count": 2, "pages": [p for p in PAGES_ITEMS if p["duplicate_title"]]}]}], cost=0)
DUP_DESC = ok([{"items": [{"accumulator": "Gentle family dentistry in St Louis Park.", "total_count": 2, "pages": [p for p in PAGES_ITEMS if p["duplicate_description"]]}]}], cost=0)
REDIRECTS = ok([{"items": [{"is_redirect_loop": False, "chain": [
    {"link_from": SITE.replace("https", "http") + "/specials", "link_to": SITE + "/specials/", "page_to_status_code": 301},
    {"link_from": SITE + "/specials/", "link_to": SITE + "/", "page_to_status_code": 200}]}]}], cost=0)
NON_INDEX = ok([{"items": [{"url": SITE + "/thank-you/", "reason": "meta_tag"}, {"url": SITE + "/wp-admin/", "reason": "robots_txt"},
                           {"url": SITE + "/cart/", "reason": "http_header"}]}], cost=0)
BROKEN = ok([{"items": [
    {"type": "anchor", "link_from": SITE + "/blog/", "link_to": SITE + "/old-offer/", "page_to_status_code": 404, "direction": "internal",
     "text": "Spring offer", "dofollow": True},
    {"type": "anchor", "link_from": SITE + "/services/", "link_to": SITE + "/old-offer/", "page_to_status_code": 404, "direction": "internal",
     "text": "Spring offer", "dofollow": True},
    {"type": "anchor", "link_from": SITE + "/insurance/", "link_to": HTTPS + "partner-insurer.com/plans", "page_to_status_code": 410, "direction": "external",
     "text": "Partner plans", "dofollow": False, "link_attribute": ["nofollow"]}]}], cost=0)
# Links to redirects and to http pages (the pages flagged has_links_to_redirects and https_to_http_links)
REDIRECT_LINKS = ok([{"items": [
    {"type": "anchor", "link_from": SITE + "/", "link_to": SITE + "/specials/", "page_to_status_code": 301, "direction": "internal",
     "text": "Specials", "dofollow": True},
    {"type": "anchor", "link_from": SITE + "/blog/", "link_to": SITE + "/specials/", "page_to_status_code": 301, "direction": "internal",
     "text": "This month's specials", "dofollow": True}]}], cost=0)
HTTP_LINKS = ok([{"items": [
    {"type": "anchor", "link_from": SITE + "/insurance/", "link_to": "http:" + "/" * 2 + "partner-insurer.com/claims",
     "page_to_status_code": 200, "direction": "external", "text": "Claim form", "dofollow": True}]}], cost=0)
NO_LINKS = ok([{"items": []}], cost=0)


def resources(url):
    """The images on a page flagged for missing alt text: one missing on each, three on the gallery."""
    count, missing = (14, 3) if url.endswith("/gallery/") else (4, 1)
    items = [{"resource_type": "image", "url": f"{SITE}/img/{url.rstrip('/').rsplit('/', 1)[-1] or 'home'}-{n}.jpg",
              "status_code": 200, "meta": {"alternative_text": "" if n < missing else f"Photo {n}"}} for n in range(count)]
    items.append({"resource_type": "stylesheet", "url": SITE + "/style.css", "status_code": 200, "meta": {}})
    return ok([{"items": items}], cost=0)


def duplicates(url):
    return ok([{"items": [{"url": url, "total_count": 1, "pages": [{"similarity": 9, "page": [{"url": SITE + "/blog/"}]}]}]}], cost=0)


def microdata(url):
    """Every page with markup has a WebPage; the home page and Crowns have a Dentist missing its telephone."""
    if url in (SITE + "/", SITE + "/services/crowns/"):
        items = [{"type": "json_ld", "inspection_info": {"types": [HTTPS + "schema.org/Dentist"], "fields": [
            {"name": "telephone", "types": ["Text"], "value": None,
             "test_results": [{"level": "error", "message": "missing field 'telephone'"}]},
            {"name": "image", "types": ["URL"], "value": None,
             "test_results": [{"level": "warning", "message": "missing field 'image'"}]}]}}]
    else:
        items = [{"type": "json_ld", "inspection_info": {"types": [HTTPS + "schema.org/WebPage"], "fields": []}}]
    return ok([{"crawl_progress": "finished", "items": items}], cost=0)


# The site itself, read from this PC: robots.txt, the sitemap index and its two sitemaps, and the contact page
# (its frame is a Google map). The sitemaps list 27 addresses: 4xx /old-offer/, the /specials/ redirect, the noindex
# /thank-you/ and /sedation-dentistry/, which the crawl never reached; /careers/, /blog/page/2/, /privacy-policy/
# and /sitemap/ were crawled but aren't listed.
def urlset(paths):
    return ('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="' + "http:" + "/" * 2 + 'www.sitemaps.org/schemas/sitemap/0.9">'
            + "".join(f"<url><loc>{SITE}{p}</loc></url>" for p in paths) + "</urlset>")


SITEMAP_PAGES = ["/", "/teeth-whitening/", "/emergency-dentist/", "/dental-implants/", "/invisalign/", "/contact/", "/about/",
                 "/pricing/", "/services/", "/services/cleanings/", "/services/crowns/", "/services/veneers/", "/new-patients/",
                 "/insurance/", "/team/dr-smith/", "/team/dr-lee/", "/old-offer/", "/specials/", "/thank-you/", "/gallery/",
                 "/faq/", "/reviews/", "/sedation-dentistry/"]
SITEMAP_POSTS = ["/blog/", "/blog/how-long-does-whitening-last/", "/blog/is-whitening-safe/", "/blog/braces-vs-invisalign/"]
WEB = {
    SITE + "/robots.txt": "User-agent: *\nDisallow: /wp-admin/\nSitemap: " + SITE + "/sitemap_index.xml\n",
    SITE + "/sitemap_index.xml": ('<?xml version="1.0" encoding="UTF-8"?><sitemapindex>'
                                  f"<sitemap><loc>{SITE}/page-sitemap.xml</loc></sitemap>"
                                  f"<sitemap><loc>{SITE}/post-sitemap.xml</loc></sitemap></sitemapindex>"),
    SITE + "/page-sitemap.xml": urlset(SITEMAP_PAGES),
    SITE + "/post-sitemap.xml": urlset(SITEMAP_POSTS),
    SITE + "/contact/": ('<html><body><h2>Find us</h2><iframe src="' + HTTPS + 'www.google.com/maps/embed?pb=1" '
                         'width="600"></iframe></body></html>'),
}


class WebResp:
    def __init__(self, url):
        self.url, self.status_code, self.headers = url, 200, {}
        self.content = WEB[url].encode("utf-8")
LIGHTHOUSE = ok([{"requestedUrl": SITE + "/", "finalUrl": SITE + "/",
                  "categories": {"performance": {"score": 0.58}, "accessibility": {"score": 0.91}, "best-practices": {"score": 0.96}, "seo": {"score": 0.92}},
                  "audits": {"largest-contentful-paint": {"numericValue": 3900}, "cumulative-layout-shift": {"numericValue": 0.04},
                             "total-blocking-time": {"numericValue": 420}, "first-contentful-paint": {"numericValue": 1900},
                             "speed-index": {"numericValue": 4100}}}], cost=0.005)
