"""Read the four CSV files; every row that is not kept is logged with a reason."""
import csv
from pathlib import Path
import duckdb

# file: (date column, columns that must be filled, columns that must exist)
FILES = {
    "patients": ("BIRTHDATE", ["Id", "BIRTHDATE"], ["GENDER"]),
    "conditions": ("START", ["PATIENT", "CODE", "START"], ["STOP"]),
    "medications": ("START", ["PATIENT", "CODE", "START", "DESCRIPTION"], ["STOP"]),
    "observations": ("DATE", ["PATIENT", "CODE", "DATE", "VALUE"], ["UNITS"]),
}


class BadInput(Exception):
    pass


def day(column):
    """Calendar date as written; NULL if it is not a real date."""
    return (f"CASE WHEN regexp_matches({column}, '^\\d{{4}}-\\d{{2}}-\\d{{2}}($|T| )') "
            f"THEN try_cast(left({column}, 10) AS DATE) END")


def read_file(con, name, path):
    """Strict parse first. If the parser gives up, reread leniently and say so in the log."""
    for strict in ("true", "false"):
        try:
            con.execute(
                f"CREATE TABLE raw_{name} AS SELECT * FROM read_csv(?, all_varchar=true, "
                "header=true, delim=',', quote='\"', escape='\"', "
                f"strict_mode={strict}, store_rejects=true, rejects_table='bad_{name}', "
                f"rejects_scan='scan_{name}')", [str(path)])
            break
        except duckdb.Error:
            if strict == "false":
                raise
            con.execute(f"DROP TABLE IF EXISTS bad_{name}; DROP TABLE IF EXISTS scan_{name}")
    if strict == "false":
        con.execute("INSERT INTO log VALUES (?, NULL, "
                    "'warning: lenient parsing used')", [name])


def line_breaks(path, bad_lines):
    """(parsed row, offset) pairs that turn a parsed row position into its file line."""
    csv.field_size_limit(2**31 - 1)
    breaks, long_rows, row, offset = [], [], 0, None
    with open(path, newline="", encoding="utf-8", errors="replace") as file:
        reader = csv.reader(file)
        width = len(next(reader, []))
        start = reader.line_num + 1
        for record in reader:
            if record and start not in bad_lines:
                row += 1
                if len(record) > width:
                    long_rows.append(start)
                if start - row != offset:
                    offset = start - row
                    breaks.append((row, offset))
            start = reader.line_num + 1
    return breaks or [(1, 1)], long_rows


def load(folder):
    con = duckdb.connect()  # in memory: raw identifiers are never written to disk
    con.execute("CREATE TABLE log (file VARCHAR, row_number BIGINT, reason VARCHAR)")
    for name, (date_column, required, optional) in FILES.items():
        path = Path(folder) / f"{name}.csv"
        if not path.is_file():
            raise BadInput(f"Missing file: {name}.csv")
        read_file(con, name, path)
        # Only the line number and error type are kept, never the line's content.
        con.execute(f"INSERT INTO log SELECT DISTINCT '{name}', line, 'unreadable line: ' "
                    f"|| lower(error_type::VARCHAR) FROM bad_{name}")
        columns = [r[0] for r in con.execute(f"DESCRIBE raw_{name}").fetchall()]
        missing = sorted(set(required + optional) - set(columns))
        if missing:
            raise BadInput(f"{name}.csv is missing columns: {', '.join(missing)}")
        every = ", ".join(f'"{c}"' for c in columns)
        blank = " OR ".join(f'"{c}" IS NULL OR trim("{c}") = \'\'' for c in required)
        bad_lines = {r[0] for r in con.execute(f"SELECT line FROM bad_{name}").fetchall()}
        con.execute(f"CREATE TABLE breaks_{name} (_row BIGINT, _offset BIGINT)")
        breaks, long_rows = line_breaks(path, bad_lines)
        con.executemany(f"INSERT INTO breaks_{name} VALUES (?, ?)", breaks)
        rules = [("exact repeated row", "copy > 1"), ("blank required value", blank),
                 ("impossible date", f"{day(date_column)} IS NULL"),
                 ("date in the future", f"{day(date_column)} > current_date")]
        if long_rows:  # only reaches here after lenient parsing, which would cut fields
            rules.insert(0, ("too many fields", f"row_number IN ({','.join(map(str, long_rows))})"))
        extra = ""
        if name == "patients":
            rules.append(("repeated patient ID", "id_copy > 1"))
            extra = ", row_number() OVER (PARTITION BY Id ORDER BY row_number) AS id_copy"
        else:
            rules += [
                ("patient record was rejected",
                 "PATIENT NOT IN (SELECT Id FROM clean_patients) AND PATIENT IN (SELECT id FROM rejected_ids)"),
                ("unknown patient", "PATIENT NOT IN (SELECT Id FROM clean_patients)"),
                ("date before birth",
                 f"{day(date_column)} < (SELECT {day('BIRTHDATE')} FROM clean_patients p WHERE p.Id = x.PATIENT)")]
        case = " ".join(f"WHEN {test} THEN '{reason}'" for reason, test in rules)
        con.execute(f"""CREATE TABLE checked_{name} AS
            SELECT *, CASE {case} END AS reason FROM (
                SELECT *, row_number() OVER (PARTITION BY {every} ORDER BY row_number) AS copy {extra}
                FROM (SELECT r.*, r._row + b._offset AS row_number
                      FROM (SELECT *, rowid + 1 AS _row FROM raw_{name}) r
                      ASOF JOIN breaks_{name} b ON r._row >= b._row)) x""")
        con.execute(f"INSERT INTO log SELECT '{name}', row_number, reason "
                    f"FROM checked_{name} WHERE reason IS NOT NULL")
        con.execute(f"CREATE TABLE clean_{name} AS SELECT {every}, row_number "
                    f"FROM checked_{name} WHERE reason IS NULL")
        if name == "patients":
            con.execute("""CREATE TABLE rejected_ids AS SELECT Id AS id FROM checked_patients
                WHERE Id IS NOT NULL AND Id NOT IN (SELECT Id FROM clean_patients WHERE Id IS NOT NULL)""")
        con.execute(f"DROP TABLE raw_{name}; DROP TABLE checked_{name}")
    return con
