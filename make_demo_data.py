"""Made-up patients, with optional deliberately bad rows. No real or supplied data."""
import random
import sys
from pathlib import Path

MET = "24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet"


def make(folder, n=300, bad=False):
    random.seed(7)
    patients, conditions = ["Id,BIRTHDATE,GENDER"], ["START,STOP,PATIENT,CODE"]
    meds, obs = ["START,STOP,PATIENT,CODE,DESCRIPTION"], ["DATE,PATIENT,CODE,VALUE,UNITS"]
    for i in range(n):
        pid = f"demo-{i:04d}"
        patients.append(f"{pid},{random.randint(1940, 2000)}-06-01,{random.choice('FM')}")
        if i % 3:
            conditions.append(f"2015-01-01,,{pid},44054006")
        if i % 4:
            meds.append(f"2020-03-01T09:00:00Z,,{pid},860975,{MET}")
        meds.append(f"2020-04-01T09:00:00Z,,{pid},1,Simvastatin 10 MG Oral Tablet")
        obs.append(f"2021-01-01T10:00:00Z,{pid},4548-4,{random.uniform(4.5, 10):.1f},%")
    conditions.append("2015-01-01,,demo-0005,363346000")  # one patient only
    if bad:
        obs += ["2021-01-01,demo-0001,4548-4",                    # truncated line
                "2021-02-30,demo-0001,4548-4,7.0,%",              # impossible date
                "2021-01-01,ghost,4548-4,8.0,%",                  # unknown patient
                "2021-03-01,demo-0001,4548-4,180,mg/dL",          # wrong unit
                obs[1],                                           # repeated row
                "2021-04-01,demo-0002,4548-4,53,mmol/mol"]        # converted to %
    Path(folder).mkdir(parents=True, exist_ok=True)
    for name, lines in [("patients", patients), ("conditions", conditions),
                        ("medications", meds), ("observations", obs)]:
        Path(folder, f"{name}.csv").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    make(sys.argv[1] if len(sys.argv) > 1 else "demo_data")
