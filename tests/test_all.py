import pytest
from answer import cohort
from drugs import generic_name
from guard import Guard, rounded
from load import load
from make_demo_data import make
from normalize import normalize
from privacy import make_private, redact_names

MET = "24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet"


@pytest.mark.parametrize("raw, expected", [
    ("1 ML DOCEtaxel 20 MG/ML Injection", "docetaxel"),
    ("NDA020503 200 ACTUAT Albuterol 0.09 MG/ACTUAT Metered Dose Inhaler", None),
    ("Abuse-Deterrent 12 HR Oxycodone Hydrochloride 15 MG Extended Release Oral Tablet", "oxycodone"),
    ("Acetaminophen/Hydrocodone", "acetaminophen / hydrocodone"),
    ("Camila 28 Day Pack", "norethindrone"),
    (MET, "metformin")])
def test_drug_names(raw, expected):
    name = generic_name(raw)
    assert name == expected if expected else name.startswith("albuterol")


def test_bad_rows_are_logged_not_fatal(tmp_path):
    make(tmp_path, bad=True)
    con = normalize(load(tmp_path))
    reasons = " ".join(r[0] for r in con.execute("SELECT reason FROM log").fetchall())
    for expected in ["unreadable line", "impossible date", "unknown patient",
                     "unexpected unit", "exact repeated row"]:
        assert expected in reasons


def test_hand_worked_cohort_survives_date_shift(tmp_path):
    rows = {"patients": ["Id,BIRTHDATE,GENDER"], "conditions": ["START,STOP,PATIENT,CODE"],
            "medications": ["START,STOP,PATIENT,CODE,DESCRIPTION"],
            "observations": ["DATE,PATIENT,CODE,VALUE,UNITS"]}

    def person(pid, birth="1970-06-01", day="2020-03-02", value="7.1", unit="%"):
        rows["patients"].append(f"{pid},{birth},F")
        rows["conditions"].append(f"2015-01-01,,{pid},44054006")
        rows["medications"].append(f"2020-03-01T23:30:00Z,,{pid},1,{MET}")
        rows["observations"].append(f"{day}T00:10:00Z,{pid},4548-4,{value},{unit}")

    for i in range(10):
        person(f"ok{i}")
    person("just18", birth="2002-03-01")
    person("mmol", value="53", unit="mmol/mol")
    person("age17", birth="2002-03-02")
    person("sameday", day="2020-03-01")
    person("boundary", value="5.7")
    for name, lines in rows.items():
        (tmp_path / f"{name}.csv").write_text("\n".join(lines) + "\n")
    con = normalize(load(tmp_path))
    make_private(con, b"test-key")
    assert [n for _, n in cohort(con)] == [15, 14, 12]


def test_guard(tmp_path):
    history = str(tmp_path / "h.db")
    guard = Guard(range(1000), history, protected=[range(66)])
    assert not guard.allow(range(9))
    assert not guard.allow(range(69))      # 3 away from the published study
    assert guard.allow(range(120))
    assert not Guard(range(1000), history).allow(range(117))  # survives restart
    assert rounded(201) - rounded(100) - rounded(100) == 0


def test_log_gives_true_file_lines(tmp_path):
    make(tmp_path)
    path = tmp_path / "observations.csv"
    lines = path.read_text().split("\n")
    lines[1:1] = ["broken,line", ""]
    lines.insert(5, "2021-02-30,demo-0001,4548-4,7.0,%")
    path.write_text("\n".join(lines))
    log = load(tmp_path).execute("SELECT row_number, reason FROM log").fetchall()
    assert sorted(log) == [(2, "unreadable line: missing columns"), (6, "impossible date")]


def test_identifiers_in_free_text_are_redacted(tmp_path):
    make(tmp_path)
    people = (tmp_path / "patients.csv").read_text().split()
    people = [people[0] + ",FIRST"] + [p + (",Ng" if i == 0 else ",Zed") for i, p in enumerate(people[1:])]
    (tmp_path / "patients.csv").write_text("\n".join(people))
    with open(tmp_path / "observations.csv", "a") as file:
        for i in range(12):
            for text in ("Seen by Ng", "born 1970-01-01", "zip 02139", "Never smoker"):
                file.write(f"2021-01-01,demo-{i:04d},X-1,{text},\n")
    con = normalize(load(tmp_path))
    make_private(con, b"test-key")
    redact_names(con)
    found = con.execute("SELECT DISTINCT value_text FROM safe_observations WHERE code = 'X-1'")
    assert {r[0] for r in found.fetchall()} == {"redacted", "Never smoker"}


def test_names_in_coded_fields(tmp_path):
    files = {
        "patients": "Id,BIRTHDATE,GENDER,FIRST,LAST\na,1970-01-01,F,Zelda,Quimby\nb,1970-01-01,F,Ann,Long\n",
        "conditions": "START,STOP,PATIENT,CODE\n2020-01-01,,a,Zelda Quimby\n",
        "medications": "START,STOP,PATIENT,CODE,DESCRIPTION\n2020-01-01,,a,1,long acting insulin\n",
        "observations": "DATE,PATIENT,CODE,VALUE,UNITS\n2020-01-01,a,1-1,5,Quimby\n"}
    for name, text in files.items():
        (tmp_path / f"{name}.csv").write_text(text)
    con = normalize(load(tmp_path))
    make_private(con, b"test-key")
    redact_names(con)
    assert con.execute("SELECT code FROM safe_conditions").fetchall() == [("redacted",)]
    assert con.execute("SELECT unit FROM safe_observations").fetchall() == [("redacted",)]
    assert con.execute("SELECT drug FROM safe_medications").fetchall() == [("long acting insulin",)]


def test_no_combination_isolates_a_small_group():
    guard = Guard(range(1000), strict=True)
    assert guard.allow(range(0, 104)) and guard.allow(range(150, 250))
    assert not guard.allow([*range(0, 104), *range(150, 250), 700])


def test_new_question(tmp_path):
    from study import count
    make(tmp_path)
    con = normalize(load(tmp_path))
    assert count(con, drug="metformin", min_age=18) == 225


@pytest.mark.parametrize("extra", [
    "2021-01-01,demo-0001,9999-9," + "a" * 200000 + ",x\n",
    "2021-01-01,demo-0001,4548-4,7,%,extra\n"])
def test_awkward_rows_do_not_crash(tmp_path, extra):
    make(tmp_path)
    with open(tmp_path / "observations.csv", "a") as f:
        f.write(extra)
    normalize(load(tmp_path))


def test_empty_medications_file(tmp_path):
    make(tmp_path)
    (tmp_path / "medications.csv").write_text("START,STOP,PATIENT,CODE,DESCRIPTION\n")
    con = normalize(load(tmp_path))
    make_private(con, b"k")
