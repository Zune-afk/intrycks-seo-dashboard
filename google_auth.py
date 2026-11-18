"""Google sign-in for Search Console and GA4: read-only, one or more Google accounts on this computer.

Google's "Desktop app" sign-in (OAuth with a loopback address and PKCE): the browser opens Google's sign-in page,
Google sends the browser back to a short-lived address on this computer (127.0.0.1, a free port), and the code it
carries is swapped for a refresh token. Only read-only scopes are asked for, so nothing can be changed in Search
Console or GA4 from here.

Files in the data folder, never in Git, a team copy or a client demo:
- google_client.json: the sign-in file downloaded from Google Cloud (a Desktop app client).
- google_accounts.json: each signed-in account's refresh token. Treat it like secrets.toml.
"""

import base64
import hashlib
import json
import secrets
import threading
import time
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, quote, urlencode, urlsplit, urlunsplit

import requests

import core

CLIENT_FILE = core.DATA_DIR / "google_client.json"
ACCOUNTS_FILE = core.DATA_DIR / "google_accounts.json"
AUTH_HOST, AUTH_PATH = "accounts.google.com", "/o/oauth2/v2/auth"
TOKEN_HOST = "oauth2.googleapis.com"
SCOPE_BASE = core.api_url("www.googleapis.com", "/auth/")
SEARCH_CONSOLE = SCOPE_BASE + "webmasters.readonly"
ANALYTICS = SCOPE_BASE + "analytics.readonly"
SCOPES = ["openid", "email", SEARCH_CONSOLE, ANALYTICS]
SIGN_IN_MINUTES = 5
_LOCK = threading.Lock()


class GoogleError(Exception):
    """A problem with Google, in plain words. expired: the account has to sign in again."""

    def __init__(self, message, expired=False, status=None):
        super().__init__(message)
        self.expired = expired
        self.status = status


# ---------------------------------------------------------------------------
# The sign-in file from Google Cloud
# ---------------------------------------------------------------------------

def client_info():
    """{"client_id", "client_secret"} from the saved sign-in file, or None."""
    try:
        data = json.loads(CLIENT_FILE.read_text(encoding="utf-8"))
        return {"client_id": data["installed"]["client_id"], "client_secret": data["installed"]["client_secret"]}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def save_client_file(raw):
    """Check and keep the JSON file downloaded from Google Cloud. Raises ValueError with what's wrong."""
    try:
        data = json.loads(raw.decode("utf-8-sig") if isinstance(raw, bytes) else raw)
    except (ValueError, UnicodeDecodeError):
        raise ValueError("That isn't the file from Google Cloud. Download the client's JSON file and choose that.")
    if not isinstance(data, dict):
        raise ValueError("That isn't the file from Google Cloud. Download the client's JSON file and choose that.")
    if "web" in data:
        raise ValueError("This file is for a Web application client. In Google Cloud, create the client with "
                         "Application type Desktop app and download that one.")
    info = data.get("installed")
    if not isinstance(info, dict) or not str(info.get("client_id", "")).endswith(".apps.googleusercontent.com") \
            or not info.get("client_secret"):
        raise ValueError("That file has no Desktop app client in it. Download the JSON file from Google Cloud, "
                         "Google Auth Platform, Clients.")
    write_json(CLIENT_FILE, {"installed": {"client_id": info["client_id"], "client_secret": info["client_secret"]}})


def remove_client_file():
    CLIENT_FILE.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# Signed-in accounts
# ---------------------------------------------------------------------------

def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, indent=1), encoding="utf-8")
    temp.replace(path)


def load_accounts():
    try:
        data = json.loads(ACCOUNTS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def accounts():
    """The signed-in accounts: {email: {"added", "search_console", "analytics"}}, without their tokens."""
    return {email: {"added": a.get("added"), "search_console": SEARCH_CONSOLE in (a.get("scopes") or []),
                    "analytics": ANALYTICS in (a.get("scopes") or [])}
            for email, a in sorted(load_accounts().items())}


def save_account(email, fields):
    with _LOCK:
        data = load_accounts()
        data[email] = {**data.get(email, {}), **fields}
        write_json(ACCOUNTS_FILE, data)


def token_url(path):
    return core.api_url(TOKEN_HOST, path)


def email_from(id_token):
    """The email in Google's ID token. It came straight from Google over https, so its signature needn't be checked
    (Google's own advice for tokens received this way)."""
    try:
        part = id_token.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))).get("email")
    except (AttributeError, IndexError, ValueError):
        return None


def pkce_pair():
    verifier = secrets.token_urlsafe(64)[:96]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    return verifier, challenge


def sign_in_address(client_id, redirect, challenge, state):
    query = urlencode({"client_id": client_id, "redirect_uri": redirect, "response_type": "code",
                       "scope": " ".join(SCOPES), "code_challenge": challenge, "code_challenge_method": "S256",
                       "state": state, "access_type": "offline", "prompt": "consent select_account"}, quote_via=quote)
    return urlunsplit(("https", AUTH_HOST, AUTH_PATH, query, ""))


DONE_PAGE = ("<!doctype html><meta charset='utf-8'><title>Intrycks SEO</title>"
             "<body style='font-family:Segoe UI,Arial,sans-serif;padding:48px'>"
             "<h2 style='font-weight:600'>{title}</h2><p>{text}</p></body>")


class _Answer(BaseHTTPRequestHandler):
    """Google sends the browser here with ?code=... (or ?error=...)."""

    def do_GET(self):  # noqa: N802 (the standard library's name)
        query = parse_qs(urlsplit(self.path).query)
        if "code" in query or "error" in query:
            self.server.answer = {k: v[0] for k, v in query.items()}
            ok = "code" in query
            page = DONE_PAGE.format(title="Signed in" if ok else "Not signed in",
                                    text="You can close this tab and go back to the Intrycks SEO dashboard."
                                    if ok else "Google didn't sign you in. Close this tab and try again from the "
                                               "dashboard.")
        else:
            page = DONE_PAGE.format(title="Waiting for Google", text="")
        body = page.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):  # keep the console quiet
        pass


def sign_in(open_browser=webbrowser.open, minutes=SIGN_IN_MINUTES):
    """Open Google's sign-in page and wait for the answer. Returns the email of the account signed in."""
    client = client_info()
    if not client:
        raise GoogleError("Add the sign-in file from Google Cloud first.")
    verifier, challenge = pkce_pair()
    state = secrets.token_urlsafe(16)
    server = HTTPServer(("127.0.0.1", 0), _Answer)
    server.answer, server.timeout = None, 1
    redirect = urlunsplit(("http", f"127.0.0.1:{server.server_address[1]}", "/", "", ""))
    try:
        open_browser(sign_in_address(client["client_id"], redirect, challenge, state))
        deadline = time.monotonic() + minutes * 60
        while server.answer is None and time.monotonic() < deadline:
            server.handle_request()
    finally:
        server.server_close()
    answer = server.answer
    if answer is None:
        raise GoogleError(f"No answer from Google within {minutes} minutes. Press Sign in again.")
    if answer.get("error"):
        raise GoogleError("Sign-in was cancelled." if answer["error"] == "access_denied"
                          else f"Google didn't sign you in ({answer['error']}).")
    if answer.get("state") != state:
        raise GoogleError("The answer from Google didn't match this sign-in, so it wasn't used. Try again.")
    reply = requests.post(token_url("/token"), data={
        "code": answer["code"], "client_id": client["client_id"], "client_secret": client["client_secret"],
        "redirect_uri": redirect, "grant_type": "authorization_code", "code_verifier": verifier}, timeout=30)
    body = safe_json(reply)
    if reply.status_code != 200 or not body.get("refresh_token"):
        raise GoogleError("Google didn't finish the sign-in: " + (body.get("error_description") or body.get("error")
                                                                  or f"HTTP {reply.status_code}") + ".")
    email = email_from(body.get("id_token")) or "Google account"
    scopes = (body.get("scope") or "").split()
    save_account(email, {"refresh_token": body["refresh_token"], "access_token": body.get("access_token"),
                         "expires": time.time() + int(body.get("expires_in") or 0), "scopes": scopes,
                         "added": datetime.now().isoformat(timespec="seconds")})
    return email


def safe_json(reply):
    try:
        body = reply.json()
        return body if isinstance(body, dict) else {}
    except ValueError:
        return {}


def access_token(email):
    """A current access token for the account, refreshed when it's about to run out."""
    account = load_accounts().get(email)
    if not account or not account.get("refresh_token"):
        raise GoogleError(f"{email} isn't signed in on this computer. Sign in under Google accounts in the sidebar.",
                          expired=True)
    if account.get("access_token") and account.get("expires", 0) > time.time() + 60:
        return account["access_token"]
    client = client_info()
    if not client:
        raise GoogleError("The sign-in file from Google Cloud is missing. Add it under Google accounts in the "
                          "sidebar.", expired=True)
    reply = requests.post(token_url("/token"), data={
        "client_id": client["client_id"], "client_secret": client["client_secret"],
        "refresh_token": account["refresh_token"], "grant_type": "refresh_token"}, timeout=30)
    body = safe_json(reply)
    if reply.status_code != 200 or not body.get("access_token"):
        if body.get("error") in ("invalid_grant", "unauthorized_client", "invalid_client"):
            raise GoogleError(f"The Google sign-in for {email} has run out or was removed. Sign in again under "
                              "Google accounts in the sidebar.", expired=True)
        raise GoogleError(f"Couldn't reach Google for {email}: {body.get('error_description') or body.get('error') or reply.status_code}.")
    save_account(email, {"access_token": body["access_token"], "expires": time.time() + int(body.get("expires_in") or 0)})
    return body["access_token"]


def sign_out(email):
    """Forget the account here and cancel its sign-in at Google."""
    account = load_accounts().get(email) or {}
    if account.get("refresh_token"):
        try:
            requests.post(token_url("/revoke"), data={"token": account["refresh_token"]}, timeout=15)
        except requests.RequestException:
            pass  # forgotten here either way
    with _LOCK:
        data = load_accounts()
        data.pop(email, None)
        write_json(ACCOUNTS_FILE, data)


# ---------------------------------------------------------------------------
# Calling Google's APIs
# ---------------------------------------------------------------------------

def call(email, host, path, body=None, params=None, retried=False):
    """A Google API request as an account: POST with a JSON body, or GET. Returns the JSON reply."""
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
        save_account(email, {"expires": 0})
        return call(email, host, path, body, params, retried=True)
    if reply.status_code in (500, 502, 503) and not retried:
        time.sleep(core.RETRY_WAIT)
        return call(email, host, path, body, params, retried=True)
    if reply.status_code == 403:
        if "has not been used" in message or "is disabled" in message:
            raise GoogleError("An API isn't switched on in Google Cloud: " + message, status=403)
        raise GoogleError(f"{email} can't see this in Google: {message}", status=403)
    if reply.status_code == 429:
        raise GoogleError("Google's limit for this property was reached for now. Try again later.", status=429)
    raise GoogleError(f"Google answered: {message}", status=reply.status_code)
