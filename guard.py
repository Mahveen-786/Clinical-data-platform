"""Query protection: small counts, near-duplicate cohorts, optional strict mode, rounding, saved history."""
import json
import sqlite3
from threading import Lock

MINIMUM = 10
BUDGET = 200  # distinct cohorts that may ever be answered


def split(regions, cohort):
    """Cut every region by the cohort; None if any piece would hold 1 to 9 patients."""
    pieces = []
    for region in regions:
        for piece in (region & cohort, region - cohort):
            if 0 < len(piece) < MINIMUM:
                return None
            if piece:
                pieces.append(piece)
    return pieces


class Guard:
    def __init__(self, everyone, history=":memory:", protected=(), strict=False):
        self.strict = strict
        self.lock = Lock()
        self.db = sqlite3.connect(history, check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS seen (cohort TEXT PRIMARY KEY)")
        # Known from the start: the total and the published study cohorts.
        self.fixed = [frozenset(everyone)] + [frozenset(p) for p in protected]

    def answered(self):
        return [frozenset(json.loads(c)) for (c,) in self.db.execute("SELECT cohort FROM seen")]

    def allow(self, patients):
        patients = frozenset(patients)
        with self.lock:
            if len(patients) < MINIMUM:
                return False
            old = self.answered()
            if self.strict:  # no sum or difference of answers can describe 1 to 9 patients
                regions = [self.fixed[0]]
                for cohort in self.fixed[1:] + old:
                    regions = split(regions, cohort) or regions
                if split(regions, patients) is None:
                    return False
            if any(0 < len(patients - o) < MINIMUM or 0 < len(o - patients) < MINIMUM
                   for o in self.fixed + old):
                return False
            if patients not in old:
                if len(old) >= BUDGET:
                    return False
                with self.db:
                    self.db.execute("INSERT INTO seen VALUES (?)",
                                    [json.dumps(sorted(patients))])
            return True


def rounded(count):
    """Nearest 10, so combining several answers cannot give an exact difference."""
    return (count + MINIMUM // 2) // MINIMUM * MINIMUM
