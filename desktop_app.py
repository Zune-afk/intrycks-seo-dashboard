"""Opens the dashboard as a desktop app: its own window with the Intrycks icon, no browser tabs or address bar.

The dashboard still runs on this PC, out of sight (Streamlit on port 8510, only reachable from this PC). The window
is Microsoft Edge in app mode with a profile of its own, so closing the window stops the dashboard. Started by the
Intrycks SEO shortcut (make_shortcut.bat puts it on the desktop and in the Start menu). run.bat still works as before.

A client demo shortcut (made on a client's Settings tab) runs this with --demo and the demo's folder: the copy of that
client's data opens in client demo mode, on the demo's own port and in a window profile of its own.
"""

import ctypes
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from ctypes import wintypes
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
PORT = 8510  # run.bat uses 8501, so both can be open at once
HOST = "127.0.0.1"
URL = "http:" + "/" * 2 + f"{HOST}:{PORT}"
HOME = Path(os.environ.get("LOCALAPPDATA") or APP_DIR) / "IntrycksSEO"
PROFILE = HOME / "window"  # the app window's own Edge profile (zoom, downloads), apart from your browser
LOG = HOME / "dashboard.log"
STARTUP_LIMIT = 120  # seconds to wait for the dashboard to start
CLOSED_FOR = 3       # seconds without a window before the dashboard stops
NO_CONSOLE = 0x08000000  # Windows: start without a console window
SERVER_ENV = {}  # extra settings for the dashboard: a client demo's data folder and demo mode


def use_demo(folder):
    """Point this launch at a client demo (a folder made by client_demo.make, with demo.json in it)."""
    global PORT, URL, PROFILE, LOG
    folder = Path(folder).resolve()
    mark = json.loads((folder / "demo.json").read_text(encoding="utf-8"))
    PORT = int(mark["port"])
    URL = "http:" + "/" * 2 + f"{HOST}:{PORT}"
    PROFILE = HOME / "demo-windows" / folder.name
    LOG = HOME / f"demo-{folder.name}.log"
    SERVER_ENV.update({"INTRYCKS_DATA_DIR": str(folder), "INTRYCKS_PRESENTER": "1"})
    return mark


def token(name):
    """A colour from the design tokens at the top of ui.py (read as text, so the splash opens without loading
    Streamlit first)."""
    found = re.search(rf'^{name} = "(#[0-9A-Fa-f]{{6}})"', (APP_DIR / "ui.py").read_text(encoding="utf-8"), re.M)
    return found.group(1) if found else None


def edge_path():
    for root in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        path = Path(os.environ.get(root) or "") / "Microsoft" / "Edge" / "Application" / "msedge.exe"
        if os.environ.get(root) and path.exists():
            return path
    return None


def edge_command(edge, url=None):
    return [str(edge), f"--app={url or URL}", f"--user-data-dir={PROFILE}", "--no-first-run", "--no-default-browser-check",
            "--hide-crash-restore-bubble", "--start-maximized"]


def prepare_profile():
    """Edge keeps running after its last window closes unless background mode is off; this profile has it off."""
    state_file = PROFILE / "Local State"
    PROFILE.mkdir(parents=True, exist_ok=True)
    try:
        state = json.loads(state_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    if (state.get("background_mode") or {}).get("enabled") is not False:
        state["background_mode"] = {"enabled": False}
        state_file.write_text(json.dumps(state), encoding="utf-8")


def healthy():
    try:
        with urllib.request.urlopen(URL + "/_stcore/health", timeout=2) as reply:
            return reply.read().strip() == b"ok"
    except OSError:
        return False


def start_server():
    HOME.mkdir(parents=True, exist_ok=True)
    log = open(LOG, "w", encoding="utf-8")
    return subprocess.Popen([sys.executable, "-m", "streamlit", "run", "app.py", "--server.port", str(PORT),
                             "--server.address", HOST, "--server.headless", "true"],
                            cwd=APP_DIR, stdout=log, stderr=subprocess.STDOUT, creationflags=NO_CONSOLE,
                            env={**os.environ, **SERVER_ENV})


def open_window():
    """The app window, or the default browser when Edge isn't installed. Returns Edge's process (or None)."""
    edge = edge_path()
    if not edge:
        webbrowser.open(URL)
        return None
    prepare_profile()
    shown = subprocess.STARTUPINFO()
    shown.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    shown.wShowWindow = 3  # maximised, however this was started
    return subprocess.Popen(edge_command(edge), startupinfo=shown)


def has_window(pid):
    """True while the process has a visible window with a title (the app window)."""
    user32 = ctypes.windll.user32
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd):
            found.append(hwnd)
        return True

    user32.EnumWindows(each, 0)
    return bool(found)


def profile_busy():
    """True while an Edge process has the app window's profile open (it holds the profile's lockfile)."""
    try:
        os.remove(PROFILE / "lockfile")
    except PermissionError:
        return True
    except OSError:
        pass
    return False


def watch(edge):
    """Wait until every app window is closed: Edge exits, or stops showing a window (on a first launch it can stay
    in the background), or the Edge that took over the profile from a second launch exits."""
    gone = None
    while True:
        if edge.poll() is None:
            if has_window(edge.pid):
                gone = None
            else:
                gone = gone or time.time()
                if time.time() - gone > CLOSED_FOR:
                    subprocess.run(["taskkill", "/PID", str(edge.pid), "/T", "/F"], capture_output=True,
                                   creationflags=NO_CONSOLE)
                    return
        elif not profile_busy():
            return
        time.sleep(1)


class Splash:
    """A small "Opening" card while the dashboard starts. Without tkinter, nothing is shown."""

    def __init__(self):
        try:
            import tkinter as tk
        except ImportError:
            self.root = None
            return
        self.tk = tk
        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.configure(bg=token("WHITE"), highlightthickness=1, highlightbackground=token("LINE"))
        width, height = 380, 170
        x = int((self.root.winfo_screenwidth() - width) / 2)
        y = int((self.root.winfo_screenheight() - height) / 2)
        self.root.geometry(f"{width}x{height}+{x}+{y}")
        try:
            self.logo = tk.PhotoImage(file=str(APP_DIR / "static" / "logo.png")).subsample(2)
            tk.Label(self.root, image=self.logo, bg=token("WHITE")).pack(pady=(34, 14))
        except tk.TclError:
            pass
        self.text = tk.Label(self.root, text="Opening the dashboard...", bg=token("WHITE"), fg=token("INK_3"),
                             font=("Segoe UI", 10), wraplength=340, justify="center")
        self.text.pack()

    def run(self, step):
        """Call step() every 0.3 seconds: "done" closes the card, "failed" leaves it open with the message until
        it's closed, anything else waits."""
        if not self.root:
            while step() not in ("done", "failed"):
                time.sleep(0.3)
            return

        def tick():
            result = step()
            if result == "done":
                self.root.destroy()
            elif result != "failed":
                self.root.after(300, tick)

        self.root.after(100, tick)
        self.root.mainloop()

    def fail(self, message):
        if not self.root:
            return
        self.root.overrideredirect(False)
        self.root.title("Intrycks SEO")
        self.text.configure(text=message, fg=token("INK"))
        self.tk.Button(self.root, text="Close", command=self.root.destroy).pack(pady=10)


def make_shortcuts(name="Intrycks SEO", demo=None):
    """The Intrycks SEO shortcut on the desktop and in the Start menu, opening this app without a console window.
    With demo (a client demo's folder): that demo's shortcut, on the desktop only."""
    # The windowless Python beside the one running this (the one make_shortcut.bat picked), not whichever Python
    # the pyw launcher finds first, which may be one the dashboard's parts aren't installed in
    here = Path(sys.executable).with_name("pythonw.exe")
    python = str(here) if here.is_file() else (shutil.which("pyw") or str(here))

    def quoted(value):
        return "'" + str(value).replace("'", "''") + "'"

    args = chr(34) + str(APP_DIR / "desktop_app.py") + chr(34)
    if demo:
        args += " --demo " + chr(34) + str(demo) + chr(34)
    places = "[Environment]::GetFolderPath('Desktop')" + ("" if demo else ", [Environment]::GetFolderPath('Programs')")
    script = (
        "$shell = New-Object -ComObject WScript.Shell; "
        f"foreach ($place in @({places})) {{ "
        f"$link = $shell.CreateShortcut((Join-Path $place {quoted(name + '.lnk')})); "
        f"$link.TargetPath = {quoted(python)}; "
        f"$link.Arguments = {quoted(args)}; "
        f"$link.WorkingDirectory = {quoted(APP_DIR)}; "
        f"$link.IconLocation = {quoted(APP_DIR / 'static' / 'app.ico')}; "
        f"$link.Description = {quoted('Intrycks SEO client demo' if demo else 'Intrycks SEO dashboard')}; $link.Save() }}")
    done = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
                          capture_output=True, text=True)
    return done.returncode == 0, (done.stderr or "").strip()


def main():
    if healthy():  # already open: another window on the same dashboard
        open_window()
        return
    splash = Splash()
    server = None if port_in_use() else start_server()  # in use: a launch a moment ago is starting it
    began = time.time()
    state = {"edge": None}

    def step():
        if server is not None and server.poll() is not None:
            splash.fail(f"The dashboard stopped while starting. Details are in {LOG}")
            return "failed"
        if state["edge"] is None and healthy():
            state["edge"] = open_window() or "browser"
        if state["edge"] == "browser":
            return "done"
        if state["edge"] is not None:
            shown = has_window(state["edge"].pid) or state["edge"].poll() is not None
            return "done" if shown or time.time() - began > STARTUP_LIMIT else "wait"
        if time.time() - began > STARTUP_LIMIT:
            splash.fail(f"The dashboard didn't start within two minutes. Details are in {LOG}")
            return "failed"
        return "wait"

    splash.run(step)
    if server is None:  # the earlier launch looks after the dashboard
        return
    edge = state["edge"]
    if hasattr(edge, "pid"):
        watch(edge)
    elif edge == "browser":
        stay_open_note()
    server.terminate()


def port_in_use():
    with socket.socket() as probe:
        probe.settimeout(1)
        return probe.connect_ex((HOST, PORT)) == 0


def stay_open_note():
    """Without Edge, the dashboard opens in the default browser; this small window keeps it running until closed."""
    try:
        import tkinter as tk
    except ImportError:
        while True:
            time.sleep(3600)
    root = tk.Tk()
    root.title("Intrycks SEO")
    tk.Label(root, text="The dashboard is open in your browser.\nClose this window to stop it.", padx=30,
             pady=20).pack()
    root.mainloop()


if __name__ == "__main__":
    if "--shortcut" in sys.argv:
        ok, problem = make_shortcuts()
        print("The Intrycks SEO shortcut is on your desktop and in the Start menu." if ok else
              f"The shortcut couldn't be made. {problem}")
    elif "--demo" in sys.argv:
        spot = sys.argv.index("--demo") + 1
        try:
            use_demo(sys.argv[spot])
        except (IndexError, OSError, ValueError, KeyError):
            ctypes.windll.user32.MessageBoxW(0, "This client demo's folder is missing. Make the demo again from "
                                                "the client's Settings tab in the dashboard.", "Intrycks SEO", 0x10)
            sys.exit(1)
        main()
    else:
        main()
