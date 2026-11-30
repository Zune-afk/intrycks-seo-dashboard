"""Makes a copy of the dashboard for a teammate: the program only, as a zip on your desktop.

Left out: your saved reports, clients, keyword lists, history, spending log, client demos, the Google robot key and
Search Console and GA4 numbers, and your API details
(secrets.toml). The copy has an empty secrets.toml for the teammate's own details, so everything they search is
saved on their own computer, in their own history.

    py tools/team_copy.py        (or double-click make_team_copy.bat)
"""

import ctypes
import os
import subprocess
import sys
import zipfile
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent
NAME = "Intrycks SEO team copy"
# Never in a copy, whatever else is true: the same names .gitignore keeps out of Git, plus client demos
NEVER_FOLDERS = {".git", "__pycache__", "saved_results", "location_cache", "demos", "google_data"}
NEVER_FILES = {"secrets.toml", "keyword_lists.json", "rank_projects.json", "client_history.json",
               "daily_update_log.json", "brand_terms.json", "app_state.json", "spend_log.jsonl",
               "google_client.json", "google_accounts.json", "google_robot.json"}
SECRETS_TEMPLATE = """# Your DataForSEO API details, from the API Access page at app.dataforseo.com.
# Replace the two paste lines, keep the quote marks, and save.
[dataforseo]
login = "paste your API login here"
password = "paste your API password here"
"""
READ_ME = """Intrycks SEO dashboard: setting up your own copy

This copy has no saved reports, clients or API details in it. Everything you search is saved on your
computer only, in your own history.

1. Unzip this folder somewhere that stays put, like Documents.
2. Install Python 3.13 from python.org: Downloads, Windows, the newest 3.13 release, "Windows installer
   (64-bit)". Tick "Add python.exe to PATH" on the first screen. Not 3.14 or newer: some parts won't install.
3. Double-click setup.bat and wait for "All set".
4. Open the .streamlit folder, open secrets.toml with Notepad, paste the API login and API password
   you were given (keep the quote marks) and save.
5. Double-click make_shortcut.bat. Then open Intrycks SEO from your desktop.

The dashboard opens in Sandbox, which is free sample data. Live searches use the DataForSEO credit.

Search Console and GA4: open Google connections (under Clients) and add the robot key you were given
(a .json file). Then choose each client's Search Console and GA4 property there.
"""


def tracked_files():
    """The program's files: what Git keeps (Git never has the data files), or a walk that leaves them out."""
    try:
        out = subprocess.run(["git", "-C", str(APP_DIR), "ls-files", "-z"], capture_output=True, check=True)
        names = [n for n in out.stdout.decode("utf-8").split("\0") if n]
    except (OSError, subprocess.CalledProcessError):
        names = []
        for folder, subfolders, files in os.walk(APP_DIR):
            subfolders[:] = [d for d in subfolders if d not in NEVER_FOLDERS]
            names += [str((Path(folder) / f).relative_to(APP_DIR)) for f in files]
    return sorted(n.replace("\\", "/") for n in names if allowed(n))


def allowed(name):
    parts = Path(name.replace("\\", "/")).parts
    return bool(parts) and not set(parts[:-1]) & NEVER_FOLDERS and parts[-1] not in NEVER_FILES \
        and (APP_DIR / name).is_file()


def desktop():
    """Your desktop folder, wherever Windows keeps it (it can be inside OneDrive)."""
    try:
        found = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 0, None, 0, found) == 0 and found.value:
            return Path(found.value)
    except (AttributeError, OSError):
        pass
    return Path.home() / "Desktop"


def build(target=None):
    """Write the zip. Returns its path and how many program files are in it."""
    target = Path(target) if target else desktop() / f"{NAME}.zip"
    target.parent.mkdir(parents=True, exist_ok=True)
    names = tracked_files()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        for name in names:
            zf.write(APP_DIR / name, f"{NAME}/{name}")
        zf.writestr(f"{NAME}/.streamlit/secrets.toml", SECRETS_TEMPLATE)
        zf.writestr(f"{NAME}/READ ME FIRST.txt", READ_ME.replace("\n", "\r\n"))
    return target, len(names)


if __name__ == "__main__":
    where, count = build(sys.argv[1] if len(sys.argv) > 1 else None)
    print(f"Made {where} with {count} program files. No saved reports, clients or API details are in it.")
