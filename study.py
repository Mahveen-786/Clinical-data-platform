"""Answer a new research question from the raw folder. Prints one count, saves nothing.

For the trusted person who already holds the raw files; it is not exposed by the API.
"""
import argparse
import sys
import duckdb
from load import load, BadInput
from normalize import normalize


def count(con, diagnosis=None, drug=None, lab=None, above=None, below=None, min_age=None):
    """Patients matching every filter. With a drug, lab results must be on a later day."""
    if (above is not None or below is not None) and not lab:
        raise BadInput("--above and --below need --lab")
    if min_age is not None and not drug:
        raise BadInput("--min-age is the age at first use of --drug, so give --drug")
    where, params = [], []
    if diagnosis:
        where.append("p.patient IN (SELECT patient FROM conditions WHERE code = ?)")
        params.append(diagnosis)
    first = ("(SELECT min(start_date) FROM medications m WHERE m.patient = p.patient "
             "AND list_contains(string_split(m.drug, ' / '), ?))")
    if drug:
        where.append(f"{first} IS NOT NULL")
        params.append(drug.lower())
    if min_age is not None:
        where.append(f"(year({first}) - year(p.birth_date) - (strftime({first}, '%m%d') "
                     "< strftime(p.birth_date, '%m%d'))::INTEGER) >= ?")
        params += [drug.lower(), drug.lower(), min_age]
    if lab:
        test = "o.patient = p.patient AND o.code = ?"
        params.append(lab)
        for limit, sign in [(above, ">"), (below, "<")]:
            if limit is not None:
                test += f" AND o.value {sign} ?"
                params.append(limit)
        if drug:
            test += f" AND o.test_date > {first}"
            params.append(drug.lower())
        where.append(f"EXISTS (SELECT 1 FROM observations o WHERE {test})")
    if not where:
        raise BadInput("Give at least one filter")
    return con.execute(f"SELECT count(*) FROM patients p WHERE {' AND '.join(where)}",
                       params).fetchone()[0]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True)
    for name in ["diagnosis", "drug", "lab"]:
        parser.add_argument(f"--{name}")
    for name in ["above", "below", "min-age"]:
        parser.add_argument(f"--{name}", type=float)
    args = vars(parser.parse_args())
    try:
        found = count(normalize(load(args.pop("data"))), **args)
    except (BadInput, duckdb.Error) as error:
        sys.exit(str(error) if isinstance(error, BadInput) else "Could not read the data.")
    print("Patients:", found if found >= 10 else "fewer than 10")
