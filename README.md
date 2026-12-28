# Mini Clinical Data Platform

Raw patient CSVs in; a de-identified DuckDB dataset, quality report, reject log (`out/rejects.csv`), query API and web page out.

## One command
    python start.py --data path/to/coherent-clinical-data-csv

Installs, tests, runs, verifies and opens the app. Needs internet the first time.
New question: `python study.py --data FOLDER --drug metformin --min-age 18` (data holder only).

## Run step by step
Python 3.10+.

    pip install -r requirements.txt
    python run.py --data path/to/coherent-clinical-data-csv
    uvicorn api:app            # open http://127.0.0.1:8000

With `--out somewhere`, start the app with `CLINDATA_OUT=somewhere uvicorn api:app`.

    python demo.py             # bad rows and API attacks, on made-up data
    python -m pytest           # tests

The ID key is created at `~/.clindata.key`. Keep it private; a new key gives new fake IDs,
so delete `out/history.db` if you change it or the data.

    python verify_answer.py path/to/csv   # independent recheck of the answer

## Deploy on Render (made-up data only)
1. Create an empty GitHub repository, then in this folder:

        git init
        git add .
        git commit -m "Clinical data platform"
        git branch -M main
        git remote add origin https://github.com/YOUR_NAME/YOUR_REPO.git
        git push -u origin main

2. On render.com choose New, then Blueprint, pick the repository and apply.
3. Open the URL Render shows.

The build creates made-up patients, so the live answer differs from the hackathon answer.
`.gitignore` keeps CSVs, outputs and the environment out of the repository.

## Files
`load.py` ingest and reject log, `normalize.py` and `drugs.py` cleaning, `privacy.py` de-identification,
`answer.py` study, `guard.py` query protection, `sensitivity.py` what-if checks, `report.py` self-check, `api.py` and `static/` app.
