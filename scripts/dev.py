#!/usr/bin/env python3
"""One command to set up and run Financeiro locally (Windows, macOS and Linux).

    python scripts/dev.py            # install what is missing, migrate, seed, start API + web
    python scripts/dev.py --no-demo     # first run without fictitious demo data
    python scripts/dev.py --clear-demo  # remove the demo data, then start
    python scripts/dev.py --setup       # only install, migrate and seed

The API listens on http://127.0.0.1:8000 and the web app on http://127.0.0.1:5173.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
VENV = BACKEND / ".venv"
IS_WINDOWS = os.name == "nt"
VENV_PY = VENV / ("Scripts/python.exe" if IS_WINDOWS else "bin/python")


def log(message: str) -> None:
    print(f"\033[36m[financeiro]\033[0m {message}", flush=True)


def fail(message: str) -> None:
    print(f"\033[31m[financeiro] {message}\033[0m", file=sys.stderr)
    sys.exit(1)


def run(cmd: list[str], cwd: Path) -> None:
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    result = subprocess.run(cmd, cwd=cwd, env=env)
    if result.returncode != 0:
        fail(f"Falhou: {' '.join(cmd)}")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else ""


def needs_refresh(stamp: Path, source: Path) -> bool:
    return not stamp.exists() or stamp.read_text() != digest(source)


def npm() -> str:
    found = shutil.which("npm")
    if not found:
        fail("Node.js/npm não encontrado. Instale o Node.js 20+ (https://nodejs.org).")
    return found  # type: ignore[return-value]


def setup_backend() -> None:
    if sys.version_info < (3, 12):  # noqa: UP036 (runs before the venv exists)
        fail("Python 3.12+ é necessário.")
    if not VENV_PY.exists():
        log("Criando ambiente virtual do backend…")
        run([sys.executable, "-m", "venv", str(VENV)], BACKEND)
    stamp = VENV / ".deps-stamp"
    if needs_refresh(stamp, BACKEND / "pyproject.toml"):
        log("Instalando dependências do backend…")
        run([str(VENV_PY), "-m", "pip", "install", "--upgrade", "pip", "-q"], BACKEND)
        run([str(VENV_PY), "-m", "pip", "install", "-e", ".[dev,mcp]", "-q"], BACKEND)
        stamp.write_text(digest(BACKEND / "pyproject.toml"))


def setup_frontend() -> None:
    stamp = FRONTEND / "node_modules" / ".deps-stamp"
    if needs_refresh(stamp, FRONTEND / "package-lock.json"):
        log("Instalando dependências do frontend…")
        run([npm(), "install", "--no-fund", "--no-audit"], FRONTEND)
        stamp.write_text(digest(FRONTEND / "package-lock.json"))


def migrate_and_seed(demo: bool, clear_demo: bool) -> None:
    log("Aplicando migrações do banco…")
    run([str(VENV_PY), "-m", "alembic", "upgrade", "head"], BACKEND)
    seed = [str(VENV_PY), "-m", "app.seed"]
    if not demo:
        seed.append("--no-demo")
    run(seed, BACKEND)
    if clear_demo:
        run([str(VENV_PY), "-m", "app.seed", "--clear-demo"], BACKEND)


API_PORT = 8000
WEB_PORT = 5173


def port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def looks_like_ours(port: int) -> bool:
    """True if what answers on the port is a leftover API/Vite from this project."""
    path = "/api/health" if port == API_PORT else "/"
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=2) as response:
            body = response.read(4096).decode("utf-8", "replace")
    except (OSError, urllib.error.URLError):
        return False
    return '"version"' in body if port == API_PORT else "/@vite/client" in body


def pids_on_port(port: int) -> set[int]:
    pids: set[int] = set()
    if IS_WINDOWS:
        out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True)
        for line in out.stdout.splitlines():
            parts = line.split()
            if len(parts) >= 5 and parts[1].endswith(f":{port}") and parts[3] == "LISTENING":
                pids.add(int(parts[4]))
    elif shutil.which("lsof"):
        out = subprocess.run(
            ["lsof", "-ti", f"tcp:{port}", "-sTCP:LISTEN"], capture_output=True, text=True
        )
        pids.update(int(p) for p in out.stdout.split() if p.isdigit())
    return pids


def kill_tree(pid: int) -> None:
    if IS_WINDOWS:
        # uvicorn --reload spawns a worker; /T takes the whole tree so no orphan keeps the port.
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
    else:
        try:
            os.killpg(os.getpgid(pid), signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            with contextlib.suppress(ProcessLookupError):
                os.kill(pid, signal.SIGTERM)


def free_ports() -> None:
    for port in (API_PORT, WEB_PORT):
        if not port_in_use(port):
            continue
        if not looks_like_ours(port):
            fail(f"A porta {port} está ocupada por outro programa. Feche-o e tente de novo.")
        log(f"Encerrando uma instância antiga que ficou na porta {port}…")
        for pid in pids_on_port(port):
            kill_tree(pid)
        for _ in range(20):
            if not port_in_use(port):
                break
            time.sleep(0.25)
        else:
            fail(f"Não consegui liberar a porta {port}. Feche o processo manualmente.")


# Force UTF-8 everywhere so accents survive Windows consoles (cp1252) and log files.
CHILD_ENV = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}


def spawn(cmd: list[str], cwd: Path) -> subprocess.Popen[bytes]:
    if IS_WINDOWS:
        return subprocess.Popen(
            cmd, cwd=cwd, env=CHILD_ENV, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP
        )
    return subprocess.Popen(cmd, cwd=cwd, env=CHILD_ENV, start_new_session=True)


def start() -> None:
    free_ports()
    procs = [
        spawn(
            [
                str(VENV_PY),
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                "8000",
                "--reload",
            ],
            BACKEND,
        ),
        spawn([npm(), "run", "dev"], FRONTEND),
    ]
    log("API: http://127.0.0.1:8000/docs  ·  App: http://127.0.0.1:5173")
    log("Ctrl+C para parar.")
    try:
        while all(p.poll() is None for p in procs):
            time.sleep(0.5)
        fail("Um dos processos parou inesperadamente.")
    except KeyboardInterrupt:
        log("Encerrando…")
    finally:
        for p in procs:
            if p.poll() is None:
                kill_tree(p.pid)
        for p in procs:
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--no-demo", action="store_true", help="não cria dados fictícios")
    parser.add_argument("--clear-demo", action="store_true", help="apaga os dados fictícios")
    parser.add_argument("--setup", action="store_true", help="só instala, migra e popula")
    args = parser.parse_args()

    setup_backend()
    setup_frontend()
    migrate_and_seed(demo=not args.no_demo, clear_demo=args.clear_demo)
    if not args.setup:
        start()


if __name__ == "__main__":
    main()
