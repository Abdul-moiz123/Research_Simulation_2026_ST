import csv
import json
from datetime import datetime
from itertools import product
from math import expm1
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = json.loads((ROOT / "inputs.json").read_text(encoding="utf-8"))
WEIGHTS = {"High": 5, "Medium": 3, "Low": 1, "Uncertain": 3}
ordered = sorted(DATA["rows"], key=lambda r: (datetime.fromisoformat(r["timestamp"]), r["id"]))
ratings = DATA["ratings"]
outcome = ratings["October baseline"]
groups = sorted({r["group"] for r in ordered})
omitted = set(DATA["primary_exclusions"])
assert len(groups) == 8 and len(ordered) == 100 and len(omitted) == 3

def allocate(scores):
    return {g: 5 + 60 * v / sum(scores.values()) for g, v in scores.items()}

def expected(effort, high, k, d):
    return sum(-expm1(-k * effort[r["group"]] * d) for r in high)

records = []
for cohort, split in product((97, 100), (50, 70, 80)):
    training = [r for r in ordered[:split] if cohort == 100 or r["id"] not in omitted]
    evaluation = ordered[split:]
    assert len(training) + len(evaluation) == cohort
    high = [r for r in evaluation if outcome[r["id"]] == "High"]
    counts = {g: 1 + sum(r["group"] == g for r in training) for g in groups}
    for label, k, d in product(ratings, (.01, .03, .06), (1, .5)):
        scores = {g: 1 + sum(WEIGHTS[ratings[label][r["id"]]] for r in training if r["group"] == g) for g in groups}
        u = expected(dict.fromkeys(groups, 12.5), high, k, d)
        c = expected(allocate(counts), high, k, d)
        w = expected(allocate(scores), high, k, d)
        records.append(dict(cohort=cohort,training=len(training),evaluation=len(evaluation),
            high=len(high),training_labels=label,k=k,d=d,uniform=u,report_count=c,
            severity_weighted=w,severity_minus_count=w-c))
assert len(records) == 108
target = ROOT / "fixed_endpoint_results.csv"
with target.open("w", encoding="utf-8", newline="") as stream:
    writer = csv.DictWriter(stream, fieldnames=list(records[0]))
    writer.writeheader()
    writer.writerows(records)
for cohort, label in product((97, 100), ratings):
    v = [r for r in records if r["cohort"] == cohort and r["training_labels"] == label]
    b = next(r for r in v if r["evaluation"] == 30 and r["k"] == .03 and r["d"] == 1)
    delta = [r["severity_minus_count"] for r in v]
    print(cohort, label, b["high"], *(f'{b[x]:.3f}' for x in ("uniform","report_count","severity_weighted","severity_minus_count")),sum(x>1e-12 for x in delta),sum(x< -1e-12 for x in delta),f'{min(delta):+.3f}',f'{max(delta):+.3f}')

