"""Set up the local environment and run the offline checks."""

from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]

if sys.version_info < (3, 10):
    sys.exit(f"Python 3.10 or newer is required (found {sys.version.split()[0]}). "
             "Run it with a newer Python, for example python3.11 scripts/run_all.py "
             "(on Windows: py -3.11 scripts/run_all.py)")


def run(args: list[str]) -> None:
    subprocess.run(args, cwd=ROOT, check=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-install", action="store_true", help="use installed dependencies")
    args = parser.parse_args()

    venv = ROOT / ".venv"
    python = venv / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    if not python.exists():
        run([sys.executable, "-m", "venv", str(venv)])
    if not args.skip_install:
        run([str(python), "-m", "pip", "install", "-r", str(ROOT / "requirements.txt")])

    run([str(python), "-m", "pytest", "-q", "-p", "no:cacheprovider"])
    run([str(python), "-X", "utf8", "-m", "ars_port.cli", "stress"])


if __name__ == "__main__":
    main()
