"""Google access for Search Console and GA4 through a robot account (a Google Cloud service account): read-only.

The robot has its own email (like intrycks-seo@your-project.iam.gserviceaccount.com). Each client's Search Console
property and GA4 property get that email added as a user, and the dashboard reads them as the robot: no sign-in
screens, nothing that runs out. The robot proves who it is with its key file, signing a short note (a JWT) that
Google swaps for an access token for an hour.

The key file is kept in the data folder as google_robot.json: never in Git, a team copy or a client demo, and
blocked for Claude like secrets.toml. Anyone with it can read what the robot can read (and nothing else).
"""

import base64
import json
import threading
import time

import requests
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

import core

ROBOT_FILE = core.DATA_DIR / "google_robot.json"
TOKEN_HOST = "oauth2.googleapis.com"
SCOPE_BASE = core.api_url("www.googleapis.com", "/auth/")
SEARCH_CONSOLE = SCOPE_BASE + "webmasters.readonly"
ANALYTICS = SCOPE_BASE + "analytics.readonly"
SCOPES = [SEARCH_CONSOLE, ANALYTICS]
ROBOT_DOMAIN = ".iam.gserviceaccount.com"
_TOKEN = {}  # the current access token, in memory only: {"email", "token", "expires"}
_LOCK = threading.Lock()


class GoogleError(Exception):
    """A problem with Google, in plain words. expired: the robot key is missing or no longer accepted."""

    def __init__(self, message, expired=False, status=None):
        super().__init__(message)
        self.expired = expired
        self.status = status


# ---------------------------------------------------------------------------
# The robot's key file
# ---------------------------------------------------------------------------

def read_key(raw):
    """The key file's contents, checked. Raises ValueError with what's wrong."""
    try:
        data = json.loads(raw.decode("utf-8-sig") if isinstance(raw, bytes) else raw)
    except (ValueError, UnicodeDecodeError):
        raise ValueError("That isn't a key file from Google Cloud. Download the robot's key as JSON and choose it.")
    if not isinstance(data, dict):
        raise ValueError("That isn't a key file from Google Cloud. Download the robot's key as JSON and choose it.")
    if "installed" in data or "web" in data:
        raise ValueError("That's a sign-in (OAuth client) file, not the robot's key. In Google Cloud open IAM and "
                         "admin, Service accounts, your robot, Keys, Add key, Create new key, JSON.")
    if data.get("type") != "service_account" or not str(data.get("client_email", "")).endswith(ROBOT_DOMAIN) \
            or "PRIVATE KEY" not in str(data.get("private_key", "")):
        raise ValueError("That file has no service account key in it. Download it from IAM and admin, Service "
                         "accounts, your robot, Keys, Add key, Create new key, JSON.")
    try:
        serialization.load_pem_private_key(data["private_key"].encode(), password=None)
    except (ValueError, TypeError):
        raise ValueError("The key inside that file can't be read. Make a new key for the robot and download it "
                         "again.")
    return data


def save_robot_file(raw):
    """Check and keep the robot's key file. Returns the robot's email."""
    data = read_key(raw)
    keep = {k: data[k] for k in ("type", "project_id", "private_key_id", "private_key", "client_email", "client_id")
            if k in data}
    ROBOT_FILE.parent.mkdir(parents=True, exist_ok=True)
    temp = ROBOT_FILE.with_suffix(".tmp")
    temp.write_text(json.dumps(keep, indent=1), encoding="utf-8")
    temp.replace(ROBOT_FILE)
    _TOKEN.clear()
    return data["client_email"]


def load_robot():
    try:
        return read_key(ROBOT_FILE.read_bytes())
    except (OSError, ValueError):
        return None


def robot():
    """{"email", "project"} for the saved robot, or None. Never the key."""
    data = load_robot()
    return {"email": data["client_email"], "project": data.get("project_id")} if data else None


def remove_robot():
    ROBOT_FILE.unlink(missing_ok=True)
    _TOKEN.clear()


def accounts():
    """The Google identities the dashboard can read as: just the robot. {email: {"search_console", "analytics"}}."""
    r = robot()
    return {r["email"]: {"search_console": True, "analytics": True}} if r else {}


# ---------------------------------------------------------------------------
# Access tokens
# ---------------------------------------------------------------------------

def b64(data):
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def assertion(key, now=None):
    """The signed note Google swaps for an access token (a JWT signed with RS256)."""
    now = int(now or time.time())
    head = {"alg": "RS256", "typ": "JWT", "kid": key.get("private_key_id")}
    claims = {"iss": key["client_email"], "scope": " ".join(SCOPES), "aud": core.api_url(TOKEN_HOST, "/token"),
              "iat": now, "exp": now + 3600}
    unsigned = b64(json.dumps(head).encode()) + "." + b64(json.dumps(claims).encode())
    private = serialization.load_pem_private_key(key["private_key"].encode(), password=None)
    return unsigned + "." + b64(private.sign(unsigned.encode(), padding.PKCS1v15(), hashes.SHA256()))


def safe_json(reply):
    try:
        body = reply.json()
        return body if isinstance(body, dict) else {}
    except ValueError:
        return {}


def access_token(email=None):
    """A current access token for the robot, asked for again shortly before it runs out."""
    key = load_robot()
    if not key:
        raise GoogleError("The robot's key isn't added yet. Add it on the Google connections page.", expired=True)
    with _LOCK:
        if _TOKEN.get("email") == key["client_email"] and _TOKEN.get("expires", 0) > time.time() + 60:
            return _TOKEN["token"]
        reply = requests.post(core.api_url(TOKEN_HOST, "/token"), data={
            "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion(key)}, timeout=30)
        body = safe_json(reply)
        if reply.status_code != 200 or not body.get("access_token"):
            if body.get("error") in ("invalid_grant", "invalid_client", "unauthorized_client"):
                raise GoogleError("Google didn't accept the robot's key (" + (body.get("error_description") or
                                  body["error"]) + "). The key may have been deleted in Google Cloud: make a new "
                                  "one and add it on the Google connections page.", expired=True)
            raise GoogleError("Couldn't reach Google: " + (body.get("error_description") or body.get("error")
                                                            or f"HTTP {reply.status_code}") + ".")
        _TOKEN.update(email=key["client_email"], token=body["access_token"],
                      expires=time.time() + int(body.get("expires_in") or 0))
        return body["access_token"]


# ---------------------------------------------------------------------------
# Calling Google's APIs
# ---------------------------------------------------------------------------

def call(email, host, path, body=None, params=None, retried=False):
    """A Google API request as the robot: POST with a JSON body, or GET. Returns the JSON reply. email: the robot
    the connection was made with (any robot key on this computer is used)."""
    url = core.api_url(host, path)
    headers = {"Authorization": "Bearer " + access_token(email)}
    try:
        if body is None:
            reply = requests.get(url, params=params, headers=headers, timeout=60)
        else:
            reply = requests.post(url, json=body, headers=headers, timeout=120)
    except requests.RequestException as err:
        raise GoogleError(f"Couldn't reach Google: {err}")
    data = safe_json(reply)
    if reply.status_code == 200:
        return data
    error = data.get("error") if isinstance(data.get("error"), dict) else {}
    message = error.get("message") or f"HTTP {reply.status_code}"
    if reply.status_code == 401 and not retried:  # the access token was refused: get a new one and try once more
        _TOKEN.clear()
        return call(email, host, path, body, params, retried=True)
    if reply.status_code in (500, 502, 503) and not retried:
        time.sleep(core.RETRY_WAIT)
        return call(email, host, path, body, params, retried=True)
    if reply.status_code == 403:
        if "has not been used" in message or "is disabled" in message:
            raise GoogleError("An API isn't switched on in Google Cloud: " + message, status=403)
        raise GoogleError("The robot can't see this in Google. Add its email to the property as a user. "
                          f"Google said: {message}", status=403)
    if reply.status_code == 429:
        raise GoogleError("Google's limit for this property was reached for now. Try again later.", status=429)
    raise GoogleError(f"Google answered: {message}", status=reply.status_code)
