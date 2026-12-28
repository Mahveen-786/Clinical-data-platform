"""Recompute the research answer from the raw CSVs, sharing no code with the pipeline."""
import sys
import duckdb

folder = sys.argv[1].replace("'", "''")


def table(name):
    return f"read_csv('{folder}/{name}.csv', all_varchar=true, header=true)"


print(duckdb.execute(f"""
WITH met AS (
    SELECT PATIENT, min(left(START, 10)::DATE) AS first_date
    FROM {table('medications')}
    WHERE lower(DESCRIPTION) LIKE '%metformin%' GROUP BY PATIENT)
SELECT count(*) FROM met
JOIN {table('patients')} p ON p.Id = met.PATIENT
WHERE p.BIRTHDATE::DATE + INTERVAL 18 YEAR <= met.first_date
  AND met.PATIENT IN (SELECT PATIENT FROM {table('conditions')} WHERE CODE = '44054006')
  AND met.PATIENT IN (
    SELECT o.PATIENT FROM {table('observations')} o JOIN met m ON m.PATIENT = o.PATIENT
    WHERE o.CODE = '4548-4' AND o.UNITS = '%' AND o.VALUE::DOUBLE > 5.7
      AND left(o.DATE, 10)::DATE > m.first_date)
""").fetchall()[0][0])
