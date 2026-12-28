from normalize import HBA1C

DIABETES = "44054006"


def cohort_ids(con, prefix="safe_"):
    """Patients at each step, using only the private tables."""
    diabetes = f"""p.patient IN (SELECT patient FROM {prefix}conditions WHERE code = '{DIABETES}')
                   AND p.age_at_first_metformin IS NOT NULL"""
    adult = f"{diabetes} AND p.age_at_first_metformin >= 18"
    high_later = f"""EXISTS (SELECT 1 FROM {prefix}observations o
        WHERE o.patient = p.patient AND o.code = '{HBA1C}' AND o.value > 5.7
          AND o.test_date > (SELECT min(start_date) FROM {prefix}medications m
                             WHERE m.patient = p.patient AND m.drug LIKE '%metformin%'))"""
    steps = [("diabetes and metformin", diabetes),
             ("...and 18 or over at first metformin", adult),
             ("...and a later HbA1c above 5.7%", f"{adult} AND {high_later}")]
    return [(label, [r[0] for r in con.execute(
        f"SELECT patient FROM {prefix}patients p WHERE {where}").fetchall()])
        for label, where in steps]


def cohort(con):
    return [(label, len(ids)) for label, ids in cohort_ids(con)]