"""A simulated Google Maps search for Prospecting (tests/test_prospect.py works out the right answers from it by hand).

"dentist Austin, Texas" brings back 8 listings:
    1 Bright Smile Dental      brightsmile.com             kept
    2 Austin Family Dentistry  www.austinfamilydentistry.com  kept (www dropped)
    3 Lakeside Dental          yelp.com listing            left out: a directory
    4 Downtown Dental          m.facebook.com page         left out: a directory (a subdomain of facebook.com)
    5 Smile Studio             no website                  left out: no website
    6 Bright Smile Dental North  brightsmile.com           left out: a second branch of 1 (1 now has 2 branches)
    7 Oak Hill Dental          oakhilldental.com, no phone kept
    8 an ad (maps_paid_item)   adsdental.com               left out: not a Maps listing
"""
from fixtures import ok

CATEGORY = "dentist"
CALLS = []


def listing(title, domain, phone, rating=None, votes=None, kind="maps_search"):
    return {"type": kind, "title": title, "domain": domain, "phone": phone, "address": f"{title} St, Austin, TX",
            "category": "Dentist", "rating": {"value": rating, "votes_count": votes} if rating else None}


ITEMS = [listing("Bright Smile Dental", "brightsmile.com", "+1 512-555-0101", 4.8, 210),
         listing("Austin Family Dentistry", "www.austinfamilydentistry.com", "+1 512-555-0102", 4.6, 95),
         listing("Lakeside Dental", "yelp.com", "+1 512-555-0103"),
         listing("Downtown Dental", "m.facebook.com", "+1 512-555-0104"),
         listing("Smile Studio", None, "+1 512-555-0105"),
         listing("Bright Smile Dental North", "brightsmile.com", "+1 512-555-0106"),
         listing("Oak Hill Dental", "oakhilldental.com", None, 4.9, 12),
         listing("Ads Dental", "adsdental.com", "+1 512-555-0108", kind="maps_paid_item")]


def maps(task):
    CALLS.append(task)
    return ok([{"keyword": task["keyword"], "items": ITEMS}], cost=0.002)


# Step 2: monthly organic traffic DataForSEO knows for each site (oakhilldental.com: no data). The bulk request costs
# $0.012 plus $0.00012 for each site it returns.
TRAFFIC = {"brightsmile.com": 4200, "austinfamilydentistry.com": 950, "d4.com": 1000, "d5.com": 12000,
           "d6.com": 300, "d7.com": 2500, "d8.com": 1500}
TRAFFIC_CALLS = []


def traffic(task):
    TRAFFIC_CALLS.append(task)
    items = [{"se_type": "google", "target": t, "metrics": {"organic": {"etv": TRAFFIC[t], "count": 40},
                                                            "paid": {"etv": 0, "count": 0}}}
             for t in task["targets"] if t in TRAFFIC]
    return ok([{"items_count": len(items), "items": items}], cost=round(0.012 + 0.00012 * len(items), 6))


# Step 3: the sites' own pages, read for the decision maker. Right answers (worked out by hand):
#   brightsmile.com   Sarah Lane, Owner (the about page says "Dr. Sarah Lane, DDS, Owner"; Owner outranks DDS),
#                     sarah.lane@brightsmile.com, personal (it names her; info@ is a shared inbox)
#   austinfamilydentistry.com  James Ortiz, Founder (the home page's JSON-LD), office@... from Cloudflare's
#                     protected email on the contact page, a shared inbox
#   d4.com            Maria Gomez, Office Manager (the team page), d4dental@gmail.com, other (not her name)
#   d5.com            nothing on the page ("Our Team", "Contact Us Today" aren't names)
#   d7.com            John Carter, President, john@d7.com, personal
#   d8.com            the site turns visitors away (HTTP 403)
# The services page isn't a contact, about or team page, so it's never read (reading it would fail the test).
def W(domain, path="/"):
    return "https:" + "/" * 2 + domain + path


def cf(email, key=0x42):
    return f"{key:02x}" + "".join(f"{ord(c) ^ key:02x}" for c in email)


SCHEMA = "https:" + "/" * 2 + "schema.org"
PAGES = {
    W("brightsmile.com"): (200, '<html><body><nav><a href="/about-us/">About us</a><a href="/contact/">Contact</a>'
                                '<a href="/services/">Services</a></nav><h1>Welcome to Bright Smile Dental</h1>'
                                '<p>Learn More About Owner Benefits</p></body></html>'),
    W("brightsmile.com", "/about-us/"): (200, "<h1>About</h1><p>Meet Dr. Sarah Lane, DDS, Owner of Bright Smile "
                                              "Dental.</p><p>Office Manager: Maria Gomez</p>"),
    W("brightsmile.com", "/contact/"): (200, '<p><a href="mailto:info@brightsmile.com">Email us</a></p><p>Reach Dr. '
                                             'Lane directly: sarah.lane@brightsmile.com</p>'),
    W("austinfamilydentistry.com"): (200, '<script type="application/ld+json">{"@context": "' + SCHEMA + '", '
                                          '"@type": "Dentist", "name": "Austin Family Dentistry", "founder": '
                                          '{"@type": "Person", "name": "James Ortiz"}}</script>'
                                          '<a href="/contact-us/">Contact</a><h1>Austin Family Dentistry</h1>'),
    W("austinfamilydentistry.com", "/contact-us/"): (200, '<p>Write to <a href="/cdn-cgi/l/email-protection" '
                                                          f'class="__cf_email__" data-cfemail="{cf("office@austinfamilydentistry.com")}">'
                                                          '[email protected]</a></p>'),
    W("d4.com"): (200, '<a href="/team/">Our team</a><footer>Write to d4dental@gmail.com</footer>'),
    W("d4.com", "/team/"): (200, "<ul><li>Maria Gomez - Office Manager</li><li>Tom Reed - Hygienist</li></ul>"),
    W("d5.com"): (200, "<h1>Our Team Family Dentistry</h1><p>Contact Us Today</p>"),
    W("d7.com"): (200, '<p>John Carter, President</p><a href="mailto:john@d7.com">Email John</a>'),
    W("d8.com"): (403, "Forbidden"),
    # The finder's second version, checked on its own (these sites aren't in the leads table):
    #   e1.com  the contact link comes 5th in the menu but is read first; the email is written "Hello (at) E1 (dot)
    #           com" -> hello@e1.com; the services page and the cosmetic-dentistry page are never read
    #   e2.com  no contact link; /contact/ isn't there (404), /contact-us/ is: Jane Roe, Owner, and a mailto with %40
    #           -> jane.roe@e2.com, personal; the privacy page isn't needed, so it isn't read
    #   e3.com  nothing on the home or about page; the privacy page has info&#64;e3.com and a code-like address
    #           from an error tracker (left out) -> info@e3.com; the terms page isn't needed
    W("e1.com"): (200, '<nav><a href="/about/">About</a><a href="/meet-our-team/">Team</a><a href="/our-story/">Story'
                       '</a><a href="/staff/">Staff</a><a href="/contact/">Contact</a><a href="/services/cosmetic-'
                       'dentistry/">Cosmetic</a></nav><p>Kind words &amp; reviews</p>'),
    W("e1.com", "/about/"): (200, "<p>About us</p>"),
    W("e1.com", "/meet-our-team/"): (200, "<p>Our team</p>"),
    W("e1.com", "/our-story/"): (200, "<p>Since 1990</p>"),
    W("e1.com", "/contact/"): (200, "<p>Email us: Hello (at) E1 (dot) com</p>"),
    W("e2.com"): (200, '<a href="/about/">About</a><a href="/privacy-policy/">Privacy</a>'),
    W("e2.com", "/about/"): (200, "<p>Family owned</p>"),
    W("e2.com", "/contact-us/"): (200, '<p>Jane Roe, Owner</p><a href="mailto:jane.roe%40e2.com">Write</a>'),
    W("e3.com"): (200, '<a href="/about/">About</a><a href="/privacy/">Privacy</a><a href="/terms/">Terms</a>'
                       '<a href="/contact/">Contact</a>'),
    W("e3.com", "/about/"): (200, "<p>About</p>"),
    W("e3.com", "/contact/"): (200, "<form>Email (required)</form>"),
    W("e3.com", "/privacy/"): (200, '<p>Questions: info&#64;e3.com</p><script>var dsn="0123456789abcdef0123'
                                    '@o1.ingest.tracker.io"</script>'),
}
SITES = {u.split("/")[2] for u in PAGES}
READ = []  # the sample sites' pages asked for, in order


def is_site(url):
    return url.split("/")[2] in SITES if url.count("/") >= 2 else False


class PageResp:
    def __init__(self, url):
        READ.append(url)
        self.url = url
        self.status_code, body = PAGES.get(url, (404, "Not found"))
        self.headers = {"content-type": "text/html; charset=utf-8"}
        self.content = body.encode("utf-8")


# Hunter.io's Domain Search, for the sites with no name found
HUNTER = {"d5.com": [{"value": "info@d5.com", "type": "generic", "confidence": 80},
                     {"value": "amy.chen@d5.com", "type": "personal", "first_name": "Amy", "last_name": "Chen",
                      "position": "Practice Manager", "seniority": "senior", "confidence": 91}],
          "d8.com": []}
HUNTER_CALLS = []


def hunter(kw):
    domain = (kw.get("params") or {}).get("domain")
    HUNTER_CALLS.append((domain, (kw.get("headers") or {}).get("X-API-KEY")))
    from fixtures_google import Resp
    return Resp({"data": {"domain": domain, "emails": HUNTER.get(domain, [])}, "meta": {"results": 1}})
