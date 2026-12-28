"""Recordable demo: bad input rows, then API attacks. Uses made-up data only."""
import os
import subprocess
import sys
import tempfile
from make_demo_data import make

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    make(f"{tmp}/data", bad=True)
    print("== Pipeline on made-up data with 5 bad rows and 1 unit to convert ==", flush=True)
    subprocess.run([sys.executable, "run.py", "--data", f"{tmp}/data", "--out", f"{tmp}/out"], check=True)
    os.environ["CLINDATA_OUT"] = f"{tmp}/out"
    from fastapi.testclient import TestClient
    from api import app
    client = TestClient(app)
    print("\n== API attacks ==")
    for label, body in [
            ("normal query", {"diagnosis": "44054006"}),
            ("single out the only patient with a rare diagnosis", {"diagnosis": "363346000"}),
            ("nobody or too few", {"drug": "no-such-drug"}),
            ("sliding a lab cut-off", {"lab": "4548-4", "above": 6.01}),
            ("unknown filter", {"patient": "demo-0001"}),
            ("SQL injection", {"diagnosis": "x' OR 1=1 --"})]:
        response = client.post("/count", json=body)
        print(f"{label}: {body} -> {response.status_code} {response.json()}")
    print("research question:", client.get("/research-question").json())
