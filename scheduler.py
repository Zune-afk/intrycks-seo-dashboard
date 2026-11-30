"""Switching the daily update on and off in Windows Task Scheduler, from the Projects page.

The task runs daily_update.py once a day at the chosen time, with the windowless Python beside the one running the
dashboard (pythonw, so no window opens and the packages are the same), while you're signed in to Windows. If the computer is off or asleep at that time, Windows runs it as
soon as it can. Switching it on sends nothing to DataForSEO; the cost comes from each day's run.
"""

import os
import shutil
import subprocess
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path
from xml.sax.saxutils import escape

TASK_NAME = "Intrycks SEO daily update"
APP_DIR = Path(__file__).resolve().parent
SCRIPT = APP_DIR / "daily_update.py"
TASK_NS = "http:" + "/" * 2 + "schemas.microsoft.com/windows/2004/02/mit/task"


def python_for_task():
    """The windowless Python beside the one running the dashboard (so the task has the same packages), else the
    launcher."""
    here = Path(sys.executable).with_name("pythonw.exe")
    return str(here) if here.is_file() else (shutil.which("pyw") or shutil.which("py") or sys.executable)


def task_xml(at="07:00", python=None, user=None):
    """The task, in Task Scheduler's own format: daily at `at`, run late if the computer was off, two hours at most,
    never two at once."""
    python = python or python_for_task()
    user = user or f"{os.environ.get('USERDOMAIN', '')}\\{os.environ.get('USERNAME', '')}".strip("\\")
    start = f"{(date.today() + timedelta(days=1)).isoformat()}T{at}:00"
    return (
        '<?xml version="1.0" encoding="UTF-16"?>\n'
        f'<Task version="1.2" xmlns="{TASK_NS}">\n'
        "  <RegistrationInfo><Description>Checks client rankings and refreshes the Projects page of the Intrycks SEO "
        "dashboard.</Description></RegistrationInfo>\n"
        f"  <Triggers><CalendarTrigger><StartBoundary>{start}</StartBoundary><Enabled>true</Enabled>"
        "<ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay></CalendarTrigger></Triggers>\n"
        f"  <Principals><Principal id=\"Author\"><UserId>{escape(user)}</UserId><LogonType>InteractiveToken</LogonType>"
        "<RunLevel>LeastPrivilege</RunLevel></Principal></Principals>\n"
        "  <Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>"
        "<DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>"
        "<StopIfGoingOnBatteries>false</StopIfGoingOnBatteries><StartWhenAvailable>true</StartWhenAvailable>"
        "<RunOnlyIfNetworkAvailable>true</RunOnlyIfNetworkAvailable><ExecutionTimeLimit>PT2H</ExecutionTimeLimit>"
        "<Enabled>true</Enabled></Settings>\n"
        f"  <Actions Context=\"Author\"><Exec><Command>{escape(python)}</Command>"
        f"<Arguments>\"{escape(str(SCRIPT))}\"</Arguments><WorkingDirectory>{escape(str(APP_DIR))}</WorkingDirectory>"
        "</Exec></Actions>\n"
        "</Task>\n")


def _schtasks(*args):
    try:
        done = subprocess.run(["schtasks", *args], capture_output=True, text=True, errors="replace", timeout=30)
    except (OSError, subprocess.TimeoutExpired) as err:
        return False, str(err)
    return done.returncode == 0, (done.stdout or "") + (done.stderr or "")


def turn_on(at="07:00"):
    """(ok, message). Replaces the task if it's already there, so changing the time is the same step."""
    with tempfile.NamedTemporaryFile("w", suffix=".xml", delete=False, encoding="utf-16") as f:
        f.write(task_xml(at))
        path = f.name
    try:
        ok, out = _schtasks("/Create", "/TN", TASK_NAME, "/XML", path, "/F")
    finally:
        Path(path).unlink(missing_ok=True)
    return ok, ("Daily update on, every day at " + at + "." if ok else "Windows didn't accept the task: " + out.strip())


def turn_off():
    ok, out = _schtasks("/Delete", "/TN", TASK_NAME, "/F")
    return ok, ("Daily update off." if ok else "Windows couldn't remove the task: " + out.strip())


def status():
    """{"next": text, "last": text, "result": text} when the task is set up, None when it isn't."""
    ok, out = _schtasks("/Query", "/TN", TASK_NAME, "/FO", "LIST", "/V")
    if not ok:
        return None
    fields = {}
    for line in out.splitlines():
        if ":" in line:
            name, value = line.split(":", 1)
            fields.setdefault(name.strip(), value.strip())
    return {"next": fields.get("Next Run Time"), "last": fields.get("Last Run Time"),
            "result": fields.get("Last Result")}


def run_now():
    """Start today's update in the background (the dashboard keeps working). (ok, message)."""
    try:
        subprocess.Popen([python_for_task(), str(SCRIPT)], cwd=str(APP_DIR),
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError as err:
        return False, f"Couldn't start the update: {err}"
    return True, "Today's update started. Results arrive over the next half hour; refresh this page to see them."
