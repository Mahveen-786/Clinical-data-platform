"""One command for everything: python start.py --data FOLDER

Makes a virtual environment, installs, tests, runs the pipeline, checks the answer
independently and starts the web app. Needs only Python 3.10+.
"""
import argparse
import os
import subprocess
import sys
import venv
import webbrowser
from pathlib import Path
from threading import Timer

ROOT = Path(__file__).resolve().parent
PYTHON = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def step(title, *command, **options):
    print(f"\n== {title}", flush=True)
    if subprocess.run([str(PYTHON), *command], cwd=ROOT, **options).returncode:
        sys.exit(f"Stopped at: {title}")


parser = argparse.ArgumentParser()
parser.add_argument("--data", required=True)
parser.add_argument("--out", default="out")
parser.add_argument("--port", default="8000")
parser.add_argument("--strict", action="store_true", help="block combination attacks")
parser.add_argument("--no-server", action="store_true")
args = parser.parse_args()
data, out = str(Path(args.data).resolve()), str(Path(args.out).resolve())

if not PYTHON.exists():
    venv.create(ROOT / ".venv", with_pip=True)
step("Install", "-m", "pip", "install", "-q", "-r", "requirements.txt")
step("Tests", "-m", "pytest", "-q")
step("Pipeline", "run.py", "--data", data, "--out", out)
step("Independent check of the answer", "verify_answer.py", data)
if not args.no_server:
    url = f"http://127.0.0.1:{args.port}"
    Timer(2, webbrowser.open, [url]).start()
    step(f"App on {url} (Ctrl+C to stop)", "-m", "uvicorn", "api:app", "--port", args.port,
         env={**os.environ, "CLINDATA_OUT": out,
              "CLINDATA_STRICT": "1" if args.strict else "0"})
