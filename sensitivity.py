"""Would the answer change if one rule were different?"""
from answer import DIABETES
from guard import MINIMUM, rounded
from normalize import HBA1C


def count(con, later=">", cutoff="> 5.7", adults_only=True):
    age = "p.age_at_first_metformin >= 18" if adults_only else "p.age_at_first_metformin IS NOT NULL"
    timing = "" if later is None else f"""AND o.test_date {later} (SELECT min(start_date)
        FROM safe_medications m WHERE m.patient = p.patient AND m.drug LIKE '%metformin%')"""
    return con.execute(f"""SELECT count(*) FROM safe_patients p WHERE {age}
        AND p.patient IN (SELECT patient FROM safe_conditions WHERE code = '{DIABETES}')
        AND EXISTS (SELECT 1 FROM safe_observations o WHERE o.patient = p.patient
                    AND o.code = '{HBA1C}' AND o.value {cutoff} {timing})""").fetchall()[0][0]


VARIANTS = [
    ("Count HbA1c tests on the first metformin day too", {"later": ">="}),
    ("Count HbA1c tests from any date", {"later": None}),
    ("Include HbA1c of exactly 5.7%", {"cutoff": ">= 5.7"}),
    ("Require HbA1c of 6.5% or more", {"cutoff": ">= 6.5"}),
    ("Remove the age 18 limit", {"adults_only": False}),
]


def describe(base, other):
    """Never reveal a small group, either as a count or as a difference."""
    if base < MINIMUM or other < MINIMUM:
        return "hidden (small group)"
    if other == base:
        return "no change"
    if abs(other - base) < MINIMUM:
        return "changes by fewer than 10 patients"
    return f"about {rounded(other)} patients"


def check(con):
    base = count(con)
    return [{"rule": name, "answer": describe(base, count(con, **change))}
            for name, change in VARIANTS]
