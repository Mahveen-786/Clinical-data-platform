"""One command: load, clean, de-identify, check, save and report."""
import argparse
import json
import sys
from pathlib import Path
import duckdb
from answer import cohort_ids
from load import load, BadInput
from normalize import normalize
from privacy import load_key, make_private, make_bands, redact_names, save, leaks
import report
import sensitivity

parser = argparse.ArgumentParser()
parser.add_argument("--data", default="data", help="folder with the four CSV files")
parser.add_argument("--out", default="out")
args = parser.parse_args()

try:
    con = normalize(load(args.data))
except (BadInput, duckdb.Error) as error:
    # DuckDB messages can quote raw values, so only our own messages are shown.
    sys.exit(str(error) if isinstance(error, BadInput)
             else f"Could not read the data ({type(error).__name__}). Nothing was saved.")
make_private(con, load_key())
redact_names(con)
make_bands(con)
path = save(con, args.out)
found = leaks(con, path)
if found:
    path.unlink()
    sys.exit(f"Privacy check failed: {found} identifiers found. Output deleted.")

steps = cohort_ids(con)
study = steps[-1][1]
answer = len(study) if len(study) >= 10 else None
Path(args.out, "study.json").write_text(json.dumps({"patients": answer}))
result = report.build(con, args.out, study)
result["sensitivity"] = sensitivity.check(con)
Path(args.out, "report.json").write_text(json.dumps(result, indent=1))
print("Privacy check passed")
for r in result["rules"]:
    print(f"  {r['file']}: {r['rule']}: {r['rows']}")
for a in result["attacks"]:
    print(f"  self-attack, {a['attack']}: {a['result']}")
for s in result["sensitivity"]:
    print(f"  what if: {s['rule']}: {s['answer']}")
# Only the final study figure is printed: earlier funnel steps could be subtracted.
print("Answer to the research question:", answer if answer else "fewer than 10")
print(f"Start the app with: CLINDATA_OUT={args.out} uvicorn api:app")
