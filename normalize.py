from drugs import generic_name
from load import day

HBA1C = "4548-4"

# (code, unit as written) -> (standard unit, multiply by, add)
UNIT_FIXES = {
    ("6768-6", "[iU]/L"): ("U/L", 1, 0),
    ("1920-8", "[iU]/L"): ("U/L", 1, 0),
    ("1742-6", "[iU]/L"): ("U/L", 1, 0),
    # Values (2.0-3.5) are on the g/dL scale, so only the label is wrong.
    ("10834-0", "g/L"): ("g/dL", 1, 0),
    # Assumed to be the same measure; body surface area is not used.
    ("33914-3", "mL/min"): ("mL/min/{1.73_m2}", 1, 0),
    (HBA1C, "mmol/mol"): ("%", 0.09148, 2.152),
}


def note(con, file, reason, source, where):
    con.execute(f"INSERT INTO log SELECT '{file}', row_number, '{reason}' FROM {source} WHERE {where}")


def normalize(con):
    con.execute(f"""CREATE TABLE patients AS
        SELECT Id AS patient, {day('BIRTHDATE')} AS birth_date, GENDER AS gender
        FROM clean_patients""")

    # Drug names: build a lookup from the distinct descriptions.
    con.execute("CREATE TABLE drugs (raw_name VARCHAR, drug VARCHAR)")
    names = con.execute("SELECT DISTINCT DESCRIPTION FROM clean_medications").fetchall()
    if names:
        con.executemany("INSERT INTO drugs VALUES (?, ?)", [(d, generic_name(d)) for (d,) in names])

    for name, extra, join in [
        ("conditions", "CODE AS code", ""),
        ("medications", "CODE AS code, drug", "JOIN drugs ON raw_name = DESCRIPTION"),
    ]:
        bad_stop = f"STOP IS NOT NULL AND ({day('STOP')} IS NULL OR {day('STOP')} < {day('START')})"
        note(con, name, "modified: invalid stop date blanked", f"clean_{name}", bad_stop)
        con.execute(f"""CREATE TABLE {name} AS
            SELECT PATIENT AS patient, {extra}, {day('START')} AS start_date,
                   CASE WHEN {bad_stop} THEN NULL ELSE {day('STOP')} END AS stop_date
            FROM clean_{name} {join}""")

    con.execute("CREATE TABLE fixes (fix_code VARCHAR, old VARCHAR, new VARCHAR, factor DOUBLE, add_ DOUBLE)")
    con.executemany("INSERT INTO fixes VALUES (?, ?, ?, ?, ?)",
                    [(c, old, *fix) for (c, old), fix in UNIT_FIXES.items()])
    con.execute(f"""CREATE TABLE numeric_results AS
        SELECT row_number, PATIENT AS patient, CODE AS code, {day('DATE')} AS test_date,
               VALUE::DOUBLE * coalesce(factor, 1) + coalesce(add_, 0) AS value,
               coalesce(new, UNITS, '') AS unit, new IS NOT NULL AS fixed
        FROM clean_observations LEFT JOIN fixes ON CODE = fix_code AND UNITS = old
        WHERE try_cast(VALUE AS DOUBLE) IS NOT NULL""")
    # Text results are kept only when 10 or more patients share the exact text.
    con.execute("""CREATE TABLE common_text AS SELECT CODE, VALUE FROM clean_observations
        WHERE try_cast(VALUE AS DOUBLE) IS NULL GROUP BY ALL
        HAVING count(DISTINCT PATIENT) >= 10""")
    note(con, "observations", "removed: rare free text", "clean_observations o",
         """try_cast(VALUE AS DOUBLE) IS NULL AND NOT EXISTS
            (SELECT 1 FROM common_text t WHERE t.CODE = o.CODE AND t.VALUE = o.VALUE)""")
    note(con, "observations", "modified: unit standardised", "numeric_results", "fixed")
    note(con, "medications", "modified: timestamp cut to date", "clean_medications", "length(START) > 10")
    note(con, "observations", "modified: timestamp cut to date", "clean_observations", 'length("DATE") > 10')
    note(con, "medications", "modified: drug description to generic name", "clean_medications", "true")

    # One unit per test: the most common one (always % for HbA1c).
    con.execute(f"""CREATE TABLE standard AS
        SELECT code, CASE WHEN code = '{HBA1C}' THEN '%' ELSE mode(unit) END AS unit
        FROM numeric_results GROUP BY code""")
    con.execute(f"""CREATE TABLE judged AS
        SELECT n.*, CASE
            WHEN n.unit <> s.unit THEN 'rejected: unexpected unit'
            WHEN NOT isfinite(value) THEN 'rejected: value not finite'
            WHEN n.code = '{HBA1C}' AND value NOT BETWEEN 2 AND 20
                THEN 'rejected: HbA1c outside 2-20 %'
        END AS reason
        FROM numeric_results n JOIN standard s USING (code)""")
    con.execute("INSERT INTO log SELECT 'observations', row_number, reason "
                "FROM judged WHERE reason IS NOT NULL")
    con.execute(f"""CREATE TABLE observations AS
        SELECT patient, code, test_date, value, unit, NULL::VARCHAR AS value_text
        FROM judged WHERE reason IS NULL
        UNION ALL
        SELECT o.PATIENT, o.CODE, {day('o.DATE')}, NULL, NULL, o.VALUE
        FROM clean_observations o JOIN common_text t
          ON t.CODE = o.CODE AND t.VALUE = o.VALUE""")
    return con

