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
import hashlib
import os
import shutil
import subprocess
import sys
import time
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
    result = subprocess.run(cmd, cwd=cwd)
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
        run([str(VENV_PY), "-m", "pip", "install", "-e", ".[dev]", "-q"], BACKEND)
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


def start() -> None:
    procs = [
        subprocess.Popen(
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
            cwd=BACKEND,
        ),
        subprocess.Popen([npm(), "run", "dev"], cwd=FRONTEND),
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
                p.terminate()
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
