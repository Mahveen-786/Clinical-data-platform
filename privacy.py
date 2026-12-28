import hashlib
import hmac
import re
import secrets
from pathlib import Path

KEY_FILE = Path.home() / ".clindata.key"  # outside the project, never submitted


def load_key(path=KEY_FILE):
    if not path.exists():
        path.write_text(secrets.token_hex(32))
    return path.read_text().strip().encode()


DATE_OR_ZIP = re.compile(r"\d{4}-\d{2}-\d{2}|\b\d{1,2}/\d{1,2}/\d{2,4}\b|\b\d{5}(-\d{4})?\b")


def digest(key, text):
    return hmac.new(key, text.encode(), hashlib.sha256).hexdigest()


def make_private(con, key):
    """Replace patient IDs and shift every date, birth dates included, per patient."""
    ids = [r[0] for r in con.execute("SELECT patient FROM patients").fetchall()]
    con.execute("CREATE TABLE id_map (patient VARCHAR, fake VARCHAR, shift INTEGER)")
    rows = [
        (i, "P" + digest(key, "id:" + i)[:20], int(digest(key, "shift:" + i)[:8], 16) % 365 + 1)
        for i in ids]
    if rows:
        con.executemany("INSERT INTO id_map VALUES (?, ?, ?)", rows)

    # Age is worked out from the real dates, so shifting cannot change it.
    con.execute("""CREATE TABLE safe_patients AS
        WITH met AS (SELECT patient, min(start_date) AS first_date
                     FROM medications WHERE drug LIKE '%metformin%' GROUP BY patient)
        SELECT fake AS patient, gender,
               year(first_date) - year(birth_date)
               - (strftime(first_date, '%m%d') < strftime(birth_date, '%m%d'))::INTEGER
               AS age_at_first_metformin
        FROM patients JOIN id_map USING (patient) LEFT JOIN met USING (patient)""")

    for table, keep, dates in [
        ("conditions", "code", ["start_date", "stop_date"]),
        ("medications", "code, drug", ["start_date", "stop_date"]),
        ("observations", "code, value, unit, value_text", ["test_date"]),
    ]:
        shifted = ", ".join(f"{d} - shift AS {d}" for d in dates)
        con.execute(f"""CREATE TABLE safe_{table} AS
            SELECT fake AS patient, {keep}, {shifted}
            FROM {table} JOIN id_map USING (patient)""")


def make_bands(con):
    """Fixed cut-offs per lab: rounded quartiles, plus clinical thresholds for HbA1c."""
    cuts = {("4548-4", c) for c in (5.7, 6.5, 8.0, 9.0)}
    for code, *quartiles in con.execute("""SELECT code, quantile_cont(value, 0.25),
            quantile_cont(value, 0.5), quantile_cont(value, 0.75) FROM safe_observations
            WHERE value IS NOT NULL AND code <> '4548-4'
            GROUP BY code HAVING count(DISTINCT patient) >= 40""").fetchall():
        cuts |= {(code, float(f"{q:.2g}")) for q in quartiles}
    con.execute("CREATE TABLE safe_bands (code VARCHAR, cut DOUBLE)")
    if cuts:
        con.executemany("INSERT INTO safe_bands VALUES (?, ?)", sorted(cuts))


def quoted(path):
    return Path(path).as_posix().replace("'", "''")


def save(con, out):
    """Only the safe tables and the log are written to disk."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / "clinical.duckdb"
    path.unlink(missing_ok=True)
    con.execute(f"ATTACH '{quoted(path)}' AS disk")
    for table in ["patients", "conditions", "medications", "observations", "bands"]:
        con.execute(f"CREATE TABLE disk.{table} AS SELECT * FROM safe_{table}")
    con.execute("CREATE TABLE disk.log AS SELECT * FROM log")
    con.execute("DETACH disk")
    con.execute(f"COPY (SELECT file, row_number AS file_line, reason FROM log "
                f"WHERE reason NOT LIKE 'modified:%' AND reason NOT LIKE 'redacted:%' "
                f"AND reason NOT LIKE 'warning:%' ORDER BY ALL) "
                f"TO '{quoted(out / 'rejects.csv')}' (HEADER)")
    return path


def values(con, columns, shortest=4):
    have = {r[0] for r in con.execute("DESCRIBE clean_patients").fetchall()}
    found = set()
    for column in set(columns) & have:
        found |= {r[0].lower() for r in con.execute(
            f'SELECT "{column}" FROM clean_patients WHERE length("{column}") >= {shortest}').fetchall()}
    return found


def redact_names(con):
    """Blank text containing a patient name, or free text containing a date or ZIP."""
    names = values(con, ["FIRST", "LAST", "MAIDEN"], shortest=2)
    for table, column in [("patients", "gender"), ("conditions", "code"), ("medications", "code"),
                          ("medications", "drug"), ("observations", "code"),
                          ("observations", "unit"), ("observations", "value_text")]:
        texts = con.execute(f"SELECT DISTINCT {column} FROM safe_{table} "
                            f"WHERE {column} IS NOT NULL").fetchall()
        for (text,) in texts:
            words = set(re.findall(r"\w+", text.lower()))
            if column == "value_text":
                named = names & words
            else:  # coded field: a lone common word such as "long" must survive
                value = text.strip().lower()
                named = (len(value) >= 4 and value in names) or \
                    len([w for w in names & words if len(w) >= 3]) >= 2
            dated = column == "value_text" and DATE_OR_ZIP.search(text)
            if named or dated:
                con.execute(f"INSERT INTO log SELECT '{table}', NULL, "
                            f"'redacted: name, date or ZIP in text' FROM safe_{table} "
                            f"WHERE {column} = ?", [text])
                con.execute(f"UPDATE safe_{table} SET {column} = 'redacted' "
                            f"WHERE {column} = ?", [text])


def leaks(con, path):
    """Count original ID numbers, addresses and full names found in any saved text column."""
    secret = values(con, ["Id", "SSN", "DRIVERS", "PASSPORT", "ADDRESS"])
    have = {r[0] for r in con.execute("DESCRIBE clean_patients").fetchall()}
    if {"FIRST", "LAST"} <= have:
        secret |= {r[0] for r in con.execute(
            "SELECT lower(FIRST || ' ' || LAST) FROM clean_patients "
            "WHERE FIRST IS NOT NULL AND LAST IS NOT NULL").fetchall()}
    con.execute(f"ATTACH '{quoted(path)}' AS check_db (READ_ONLY)")
    text = []
    for table, column in con.execute(
            "SELECT table_name, column_name FROM information_schema.columns "
            "WHERE table_catalog = 'check_db' AND data_type = 'VARCHAR'").fetchall():
        text += [r[0] for r in con.execute(
            f'SELECT DISTINCT "{column}" FROM check_db.{table}').fetchall() if r[0]]
    con.execute("DETACH check_db")
    blob = "\n".join(text).lower()
    return sum(value in blob for value in secret)
