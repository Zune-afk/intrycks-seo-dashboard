"""A simulated Google for the Search Console and GA4 tests: the robot's token (its signed JWT is checked against the
public half of the test key), Search Console's sites and
Search Analytics, GA4's account summaries and batchRunReports. tests/harness.py sends every googleapis.com request
here. The numbers are simple on purpose: tests/test_google.py works out the right answers from them by hand.

Search Console days: the newest day Google has is LAST (two days ago) and Google says it may still change, so the
last whole day is END (three days ago). Counting back from END, k days before it:
    k 0 to 6:    10 clicks, 200 impressions, position 5
    k 7 to 13:    8 clicks, 160 impressions, position 6
    k 14 and up:  5 clicks, 100 impressions, position 8
    LAST itself:  3 clicks,  50 impressions, position 4 (still counting)
GA4 days end yesterday (Y). Organic sessions k days before Y: 20 (k 0 to 6), 15 (7 to 13), 10 (14 and up), with one key
event a day in the newest week; Direct 10 and Paid Search 5 sessions every day.
"""

import base64
import json
from datetime import date, timedelta
from urllib.parse import unquote

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

EMAIL = "intrycks-seo@intrycks-test.iam.gserviceaccount.com"  # the robot
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PEM = KEY.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                        serialization.NoEncryption()).decode()
ROBOT_FILE = json.dumps({"type": "service_account", "project_id": "intrycks-test", "private_key_id": "k1",
                         "private_key": PEM, "client_email": EMAIL, "client_id": "42",
                         "auth_uri": "x", "token_uri": "y"}).encode()
SITE = "sc-domain:clientdental.com"
PROPERTY = "properties/111"
TODAY = date.today()
LAST = TODAY - timedelta(days=2)
END = LAST - timedelta(days=1)
Y = TODAY - timedelta(days=1)
OLDEST = TODAY - timedelta(days=486)
H = "https:" + "/" * 2 + "clientdental.com"

STATE = {"access": {}, "refreshes": 0, "grants": [], "branded": False, "bad_key": False, "forbidden": set(),
         "queries": []}

SITES = {EMAIL: [{"siteUrl": SITE, "permissionLevel": "siteFullUser"},
                 {"siteUrl": H + "/", "permissionLevel": "siteOwner"},
                 {"siteUrl": "https:" + "/" * 2 + "unverified.com/", "permissionLevel": "siteUnverifiedUser"},
                 {"siteUrl": "https:" + "/" * 2 + "www.otherclient.com/", "permissionLevel": "siteRestrictedUser"}]}

ACCOUNTS = {EMAIL: [[{"account": "accounts/1", "displayName": "Client Dental",
                      "propertySummaries": [{"property": "properties/222", "displayName": "Old site"},
                                            {"property": PROPERTY, "displayName": "Client Dental - GA4"}]}],
                    [{"account": "accounts/2", "displayName": "Agency",
                      "propertySummaries": [{"property": "properties/333", "displayName": "Agency site"}]}]]}

# Search Console tables: [key, clicks, impressions, position]. The same for any period length.
QUERIES = [["clientdental", 40, 100, 1.0], ["client dental reviews", 30, 100, 1.2], ["clientdental hours", 20, 100, 1.4],
           ["dentist near me", 5, 200, 1.3], ["teeth whitening", 2, 300, 12.0], ["dental implants cost", 1, 150, 9.0],
           ["emergency dentist", 0, 10, 15.0], ["invisalign price", 0, 40, 25.0]]
QUERIES_BEFORE = [["clientdental", 35, 100, 1.0], ["client dental reviews", 32, 100, 1.1],
                  ["dentist near me", 25, 220, 1.5], ["old query", 12, 90, 6.0], ["teeth whitening", 3, 280, 14.0]]
PAGES = [[H + "/", 80, 600, 3.0], [H + "/services/teeth-whitening/", 10, 400, 10.0],
         [H + "/blog/teeth-whitening/", 4, 200, 14.0], [H + "/contact/", 4, 50, 2.0]]
PAGES_BEFORE = [[H + "/", 90, 640, 3.2], [H + "/services/teeth-whitening/", 25, 420, 8.0], [H + "/contact/", 4, 40, 2.5]]
QUERY_PAGES = [["teeth whitening", H + "/services/teeth-whitening/", 2, 200, 11.0],
               ["teeth whitening", H + "/blog/teeth-whitening/", 0, 100, 13.0],
               ["dentist near me", H + "/", 5, 195, 1.3], ["dentist near me", H + "/contact/", 0, 5, 3.0],
               ["dental implants cost", H + "/", 1, 120, 9.0],
               ["dental implants cost", H + "/services/teeth-whitening/", 0, 10, 9.5]]
COUNTRIES = [["usa", 150, 3000, 6.0], ["can", 30, 600, 7.0], ["gbr", 26, 520, 7.5]]
DEVICES = [["MOBILE", 120, 2500, 6.8], ["DESKTOP", 80, 1500, 5.9], ["TABLET", 6, 120, 7.0]]
BRANDED = {"current": [["BRANDED", 95, 320, 1.1], ["NON_BRANDED", 100, 3700, 7.0]],
           "previous": [["BRANDED", 70, 300, 1.0], ["NON_BRANDED", 70, 2600, 8.0]]}

# GA4 period reports: (dimension values, metric values) per date range
CHANNELS = {"current": [("Organic Search", [405, 300, 270, 7, 0]), ("Direct", [300, 250, 150, 2, 0]),
                        ("Paid Search", [150, 120, 90, 1, 0])],
            "previous": [("Organic Search", [300, 240, 180, 0, 0]), ("Direct", [300, 260, 140, 1, 0]),
                         ("Paid Search", [150, 110, 80, 0, 0])]}
LANDING = {"current": [("/", [200, 150, 3, 0]), ("/services/teeth-whitening/", [120, 90, 4, 0]),
                       ("/blog/teeth-whitening/", [75, 25, 0, 0]), ("(not set)", [10, 5, 0, 0])],
           "previous": [("/", [180, 120, 0, 0]), ("/services/teeth-whitening/", [80, 50, 0, 0]),
                        ("/blog/teeth-whitening/", [40, 10, 0, 0])]}
DEVICES_GA = [("mobile", [250, 170, 4]), ("desktop", [140, 90, 3]), ("tablet", [15, 10, 0])]
COUNTRIES_GA = [("United States", [300, 200, 6]), ("Canada", [60, 40, 1]), ("United Kingdom", [45, 30, 0])]
GOOGLE_LANDING = [("/", [150, 110, 2]), ("/services/teeth-whitening/", [100, 80, 4]), ("/blog/teeth-whitening/", [30, 10, 0]),
                  ("/about/", [5, 3, 0]), ("(not set)", [8, 2, 0])]


class Resp:
    def __init__(self, body, status=200):
        self._b, self.status_code = body, status

    def json(self):
        return self._b


def unb64(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def who(kw):
    token = ((kw or {}).get("headers") or {}).get("Authorization", "").replace("Bearer ", "")
    return STATE["access"].get(token)


def new_access(email):
    STATE["refreshes"] += 1
    token = f"at-{email}-{STATE['refreshes']}"
    STATE["access"][token] = email
    return token


def token(form):
    """The robot's JWT: signed with the test key's private half, for the token address, asking for both scopes."""
    if form.get("grant_type") != "urn:ietf:params:oauth:grant-type:jwt-bearer":
        return Resp({"error": "unsupported_grant_type"}, 400)
    head, claims, sig = form.get("assertion", "").split(".")
    try:
        KEY.public_key().verify(unb64(sig), f"{head}.{claims}".encode(), padding.PKCS1v15(), hashes.SHA256())
    except Exception:  # noqa: BLE001 (any bad signature)
        return Resp({"error": "invalid_grant", "error_description": "Invalid JWT Signature."}, 400)
    c = json.loads(unb64(claims))
    STATE["grants"].append({"head": json.loads(unb64(head)), **c})
    if STATE["bad_key"]:
        return Resp({"error": "invalid_grant", "error_description": "Invalid JWT Signature."}, 400)
    if c["aud"] != "https:" + "/" * 2 + "oauth2.googleapis.com/token" or c["exp"] - c["iat"] > 3600:
        return Resp({"error": "invalid_grant", "error_description": "Bad claims."}, 400)
    return Resp({"access_token": new_access(c["iss"]), "expires_in": 3599, "token_type": "Bearer"})


def sc_value(day):
    if day == LAST:
        return [3, 50, 4.0]
    k = (END - day).days
    return [10, 200, 5.0] if k < 7 else [8, 160, 6.0] if k < 14 else [5, 100, 8.0]


def sc_rows(rows, keys=1):
    return [{"keys": r[:keys], "clicks": r[keys], "impressions": r[keys + 1], "ctr": r[keys] / r[keys + 1],
             "position": r[keys + 2]} for r in rows]


def search_analytics(body):
    STATE["queries"].append(body)
    dims = body.get("dimensions") or []
    start, end = date.fromisoformat(body["startDate"]), date.fromisoformat(body["endDate"])
    current = end == END
    if dims == ["date"]:
        days = [start + timedelta(days=i) for i in range((min(end, LAST) - start).days + 1)]
        rows = [{"keys": [str(d)], **dict(zip(["clicks", "impressions", "position"], sc_value(d)))}
                for d in days if d >= OLDEST]
        for r in rows:
            r["ctr"] = r["clicks"] / r["impressions"]
        return Resp({"rows": rows, "responseAggregationType": "byProperty",
                     "metadata": {"first_incomplete_date": str(LAST)}})
    if dims == ["brandedClassification"]:
        if not STATE["branded"]:
            return Resp({"error": {"code": 400, "message": "Invalid value at 'dimensions[0]'."}}, 400)
        return Resp({"rows": sc_rows(BRANDED["current" if current else "previous"])})
    table = {("query",): (QUERIES, QUERIES_BEFORE), ("page",): (PAGES, PAGES_BEFORE),
             ("country",): (COUNTRIES, []), ("device",): (DEVICES, []), ("query", "page"): (QUERY_PAGES, [])}[tuple(dims)]
    return Resp({"rows": sc_rows(table[0] if current else table[1], len(dims))})


def ga_report(req):
    dims = [d["name"] for d in req["dimensions"]]
    metrics = [m["name"] for m in req["metrics"]]
    ranges = req["dateRanges"]
    two = len(ranges) > 1
    headers = [{"name": d} for d in dims] + ([{"name": "dateRange"}] if two else [])
    rows = []

    def add(values, numbers, which=None):
        rows.append({"dimensionValues": [{"value": v} for v in values] + ([{"value": which}] if two else []),
                     "metricValues": [{"value": str(n)} for n in numbers]})

    if dims == ["date", "sessionDefaultChannelGroup"]:
        day = date.fromisoformat(ranges[0]["startDate"])
        while day <= Y:
            k = (Y - day).days
            organic = [20, 15, 1, 0] if k < 7 else [15, 10, 0, 0] if k < 14 else [10, 5, 0, 0]
            stamp = day.strftime("%Y%m%d")
            add([stamp, "Organic Search"], organic)
            add([stamp, "Direct"], [10, 5, 0, 0])
            add([stamp, "Paid Search"], [5, 3, 0, 0])
            day += timedelta(days=1)
    elif dims == ["sessionDefaultChannelGroup"]:
        for which in ("current", "previous"):
            for name, numbers in CHANNELS[which]:
                add([name], numbers, which)
    elif dims == ["landingPage"] and two:
        for which in ("current", "previous"):
            for name, numbers in LANDING[which]:
                add([name], numbers, which)
    elif dims == ["landingPage"]:
        for name, numbers in GOOGLE_LANDING:
            add([name], numbers)
    elif dims == ["deviceCategory"]:
        for name, numbers in DEVICES_GA:
            add([name], numbers)
    elif dims == ["country"]:
        for name, numbers in COUNTRIES_GA:
            add([name], numbers)
    return {"dimensionHeaders": headers, "metricHeaders": [{"name": m, "type": "TYPE_INTEGER"} for m in metrics],
            "rows": rows, "rowCount": len(rows),
            "metadata": {"timeZone": "America/New_York", "currencyCode": "USD",
                         "subjectToThresholding": dims == ["country"]}}


def reply(url, payload, kw):
    path = url.split(".com", 1)[1]
    if url.startswith("https:" + "/" * 2 + "oauth2.googleapis.com"):
        if path == "/token":
            return token(payload or {})
    email = who(kw)
    if not email:
        return Resp({"error": {"code": 401, "message": "Request had invalid authentication credentials."}}, 401)
    if path == "/webmasters/v3/sites":
        return Resp({"siteEntry": SITES.get(email, [])})
    if path.startswith("/webmasters/v3/sites/") and path.endswith("/searchAnalytics/query"):
        site = unquote(path[len("/webmasters/v3/sites/"):-len("/searchAnalytics/query")])
        if site in STATE["forbidden"] or site not in [s["siteUrl"] for s in SITES.get(email, [])]:
            return Resp({"error": {"code": 403, "message": f"User does not have sufficient permission for site '{site}'."}}, 403)
        return search_analytics(payload)
    if path == "/v1beta/accountSummaries":
        pages = ACCOUNTS.get(email, [[]])
        n = int(((kw or {}).get("params") or {}).get("pageToken") or 0)
        body = {"accountSummaries": pages[n]}
        if n + 1 < len(pages):
            body["nextPageToken"] = str(n + 1)
        return Resp(body)
    if path.endswith(":batchRunReports"):
        return Resp({"reports": [ga_report(r) for r in payload["requests"]]})
    raise AssertionError("unexpected Google request " + path)
