"""Data-quality and privacy report: rows affected per rule, plus self-attacks."""
import json
from pathlib import Path
from guard import Guard


def build(con, out, study):
    rules = [dict(zip(("file", "rule", "rows"), r)) for r in con.execute(
        "SELECT file, reason, count(*) FROM log GROUP BY ALL ORDER BY ALL").fetchall()]
    seen = {(r["file"], r["rule"]) for r in rules}
    for file in ["patients", "conditions", "medications", "observations"]:
        common = ["exact repeated row", "blank required value", "impossible date"]
        if file != "patients":
            common.append("unknown patient")
        rules += [{"file": file, "rule": r, "rows": 0} for r in common if (file, r) not in seen]
    people = [r[0] for r in con.execute("SELECT patient FROM safe_patients").fetchall()]
    attacks = []

    def attack(name, blocked):
        attacks.append({"attack": name, "result": "blocked" if blocked else "NOT BLOCKED"})

    attack("count of 9 patients", not Guard(people).allow(people[:9]))
    attack("everyone except 1 patient", not Guard(people).allow(people[1:]))
    if len(study) > 10:
        attack("study cohort minus 1 patient",
               not Guard(people, protected=[study]).allow(study[1:]))
    if len(people) >= 251:
        # Three overlapping queries through one guard. All allowed means the attack works.
        one, two = people[:104], people[150:250]
        guard = Guard(people)
        allowed = [guard.allow(q) for q in (one, two, one + two + [people[250]])]
        attack("union of two cohorts plus 1 patient (default mode)", not all(allowed))
        guard = Guard(people, strict=True)
        allowed = [guard.allow(q) for q in (one, two, one + two + [people[250]])]
        attack("union of two cohorts plus 1 patient (strict mode)", not all(allowed))
    report = {"rules": rules, "attacks": attacks}
    Path(out, "report.json").write_text(json.dumps(report, indent=1))
    return report
