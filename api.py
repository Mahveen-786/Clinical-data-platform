import json
import os
from pathlib import Path
import duckdb
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict
from answer import cohort_ids
from guard import Guard, rounded

OUT = Path(os.environ.get("CLINDATA_OUT", "out"))
DB = str(OUT / "clinical.duckdb")
STUDY = json.loads((OUT / "study.json").read_text())
app = FastAPI(title="Clinical query API")


@app.exception_handler(RequestValidationError)
def invalid_request(request, error):
    """The default reply repeats what was sent, which could be an identifier."""
    return JSONResponse({"detail": "Invalid request"}, status_code=422)


def rows(sql, params=()):
    with duckdb.connect(DB, read_only=True) as con:
        return con.execute(sql, list(params)).fetchall()


# Recomputed at start-up so that no patient list is ever written beside the results.
with duckdb.connect(DB, read_only=True) as con:
    study_cohort = cohort_ids(con, prefix="")[-1][1]
guard = Guard([r[0] for r in rows("SELECT patient FROM patients")],
              history=str(OUT / "history.db"), protected=[study_cohort],
              strict=os.environ.get("CLINDATA_STRICT") == "1")

# The only lab thresholds allowed, so a user cannot slide a cut-off past one person.
BANDS = dict(rows("SELECT code, list(cut ORDER BY cut) FROM bands GROUP BY code"))


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    diagnosis: str | None = None  # SNOMED code
    drug: str | None = None       # generic ingredient
    lab: str | None = None        # LOINC code
    above: float | None = None    # one of the published bands


@app.post("/count")
def count(q: Query):
    if q.above is not None and q.above not in BANDS.get(q.lab or "", []):
        raise HTTPException(422, "'above' is limited to the fixed bands listed in /options")
    where, params = [], []
    if q.diagnosis:
        where.append("patient IN (SELECT patient FROM conditions WHERE code = ?)")
        params.append(q.diagnosis)
    if q.drug:  # matches a single ingredient inside a combination product too
        where.append("patient IN (SELECT patient FROM medications "
                     "WHERE list_contains(string_split(drug, ' / '), ?))")
        params.append(q.drug.lower().strip())
    if q.lab:
        value = " AND value > ?" if q.above is not None else ""
        where.append(f"patient IN (SELECT patient FROM observations WHERE code = ?{value})")
        params += [q.lab] + ([q.above] if value else [])
    if not where:
        raise HTTPException(422, "Give at least one filter")
    people = [r[0] for r in rows(f"SELECT patient FROM patients WHERE {' AND '.join(where)}", params)]
    if not guard.allow(people):
        raise HTTPException(403, "Refused to protect patient privacy")
    return {"patients": rounded(len(people)), "rounded_to": 10}


@app.get("/research-question")
def research_question():
    """Pre-registered study: exact, computed by the pipeline, cannot be blocked."""
    if STUDY["patients"] is None:
        raise HTTPException(403, "Fewer than 10 patients")
    return {"patients": STUDY["patients"]}


@app.get("/options")
def options():
    """Choices shared by 10 or more patients."""
    def common(sql):
        return [r[0] for r in rows(sql + " GROUP BY 1 HAVING count(DISTINCT patient) >= 10 ORDER BY 1")]
    return {"diagnosis": common("SELECT code FROM conditions"),
            "drug": common("SELECT d FROM (SELECT unnest(string_split(drug, ' / ')) AS d, "
                           "patient FROM medications)"),
            "lab": common("SELECT code FROM observations"), "bands": BANDS}


@app.get("/report")
def quality_report():
    return json.loads((OUT / "report.json").read_text())


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(Path(__file__).parent / "static" / "index.html")
