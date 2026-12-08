#!/usr/bin/env python3
"""Open the hub like an app: start it in the background if needed, then open the browser.

The hub runs in app mode (`scripts/dev.py --app`): a single light process on
http://127.0.0.1:8000 serving the API and the already-built frontend, without auto-reload.
If the code on disk changed since the server started (e.g. after `git pull`), it is restarted,
which also rebuilds the frontend.

Made for a desktop shortcut. On Windows, point the shortcut to:
    pythonw.exe C:\\caminho\\do\\projeto\\scripts\\abrir.py
(`pythonw` runs without a console window.)

With `--background` it only makes sure the hub is running and opens nothing. Use it to start
the server when Windows starts (so the scheduled syncs and WhatsApp reports run even if you
never open the app): press Win+R, type `shell:startup`, and in that folder create a shortcut to
    pythonw.exe C:\\caminho\\do\\projeto\\scripts\\abrir.py --background

Optional settings in `.env`:
    BROWSER_PATH=C:/Program Files/Google/Chrome/Application/chrome.exe
    BROWSER_PROFILE=Profile 1      # Chrome/Edge profile folder name
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

from dev import code_stamp

ROOT = Path(__file__).resolve().parents[1]
APP_URL = "http://127.0.0.1:8000"
API_URL = "http://127.0.0.1:8000/api/health"
LOG_FILE = ROOT / "data" / "logs" / "dev.log"
IS_WINDOWS = os.name == "nt"

WINDOWS_BROWSERS = [
    r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
    r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
    r"%LocalAppData%\Google\Chrome\Application\chrome.exe",
    r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
    r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe",
]
MAC_BROWSERS = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
]
LINUX_BROWSERS = ["google-chrome", "chromium", "chromium-browser", "microsoft-edge"]


def read_env() -> dict[str, str]:
    values: dict[str, str] = {}
    env_file = ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def health() -> dict[str, object] | None:
    try:
        with urllib.request.urlopen(API_URL, timeout=2) as response:
            data = json.loads(response.read())
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def up_to_date(info: dict[str, object] | None) -> bool:
    """Running in app mode with the code that is on disk now."""
    return bool(info) and info.get("mode") == "app" and info.get("code_stamp") == code_stamp()


def python_for_dev() -> str:
    # pythonw has no console; dev.py itself needs a regular interpreter.
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe":
        candidate = exe.with_name("python.exe")
        if candidate.exists():
            return str(candidate)
    return sys.executable


def start_hidden() -> None:
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    log = LOG_FILE.open("ab")
    cmd = [python_for_dev(), str(ROOT / "scripts" / "dev.py"), "--app"]
    if IS_WINDOWS:
        flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
        subprocess.Popen(cmd, cwd=ROOT, stdout=log, stderr=log, creationflags=flags)
    else:
        subprocess.Popen(cmd, cwd=ROOT, stdout=log, stderr=log, start_new_session=True)


def find_browser(env: dict[str, str]) -> str | None:
    configured = env.get("BROWSER_PATH") or os.environ.get("BROWSER_PATH")
    if configured and Path(configured).exists():
        return configured
    if IS_WINDOWS:
        candidates = [os.path.expandvars(p) for p in WINDOWS_BROWSERS]
    elif sys.platform == "darwin":
        candidates = MAC_BROWSERS
    else:
        candidates = [shutil.which(name) or "" for name in LINUX_BROWSERS]
    return next((c for c in candidates if c and Path(c).exists()), None)


def open_app(env: dict[str, str]) -> None:
    browser = find_browser(env)
    if browser is None:
        webbrowser.open(APP_URL)
        return
    args = [browser, f"--app={APP_URL}"]
    profile = env.get("BROWSER_PROFILE")
    if profile:
        args.append(f"--profile-directory={profile}")
    subprocess.Popen(args)


def main() -> None:
    background = "--background" in sys.argv[1:]
    env = read_env()
    if not up_to_date(health()):
        # dev.py stops an older instance (dev mode or outdated code) before starting.
        start_hidden()
        deadline = time.monotonic() + 300  # first run installs dependencies and builds
        while time.monotonic() < deadline:
            if up_to_date(health()):
                break
            time.sleep(1)
    if not background:
        open_app(env)


if __name__ == "__main__":
    main()
