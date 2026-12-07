#!/usr/bin/env python3
"""Run every quality check (lint, types, tests) for backend and frontend.

    python scripts/check.py

Run `python scripts/dev.py --setup` once before, so dependencies are installed.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
VENV_PY = BACKEND / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def main() -> None:
    npm = shutil.which("npm") or "npm"
    py = str(VENV_PY)
    steps: list[tuple[str, list[str], Path]] = [
        ("ruff check", [py, "-m", "ruff", "check", "."], BACKEND),
        ("ruff format", [py, "-m", "ruff", "format", "--check", "."], BACKEND),
        ("mypy", [py, "-m", "mypy", "app", "tests"], BACKEND),
        ("pytest", [py, "-m", "pytest", "-q"], BACKEND),
        ("eslint", [npm, "run", "lint"], FRONTEND),
        ("prettier", [npm, "run", "format:check"], FRONTEND),
        ("tsc", [npm, "run", "typecheck"], FRONTEND),
        ("vitest", [npm, "test"], FRONTEND),
    ]
    failed = []
    for name, cmd, cwd in steps:
        print(f"\n=== {name} ===", flush=True)
        if subprocess.run(cmd, cwd=cwd).returncode != 0:
            failed.append(name)
    print()
    if failed:
        print(f"Falharam: {', '.join(failed)}")
        sys.exit(1)
    print("Tudo certo.")


if __name__ == "__main__":
    main()
