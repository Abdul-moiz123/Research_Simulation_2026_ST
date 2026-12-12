"""Calculate equal-budget allocation using chronological training cohorts."""
import csv
import json
from collections import Counter
from datetime import datetime
from itertools import product
from math import expm1
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WEIGHTS = {"High": 5, "Medium": 3, "Low": 1, "Uncertain": 3}
LABELS = {"Reference": "reference_severity", "Abdul Moiz": "abdul_severity", "Ghulam Mohiuddin": "ghulam_severity"}


def load(name):
    with (ROOT / name).open(encoding="utf-8-sig", newline="") as file:
        return sorted(csv.DictReader(file), key=lambda row: (datetime.fromisoformat(row["timestamp"]), row["id"]))


def allocate(scores):
    return {group: 5 + 60 * score / sum(scores.values()) for group, score in scores.items()}


def calculate(training, evaluation, label, k, difficulty):
    groups = sorted({row["group"] for row in primary})
    high = [row for row in evaluation if row["reference_severity"] == "High"]
    counts = {group: 1 + sum(row["group"] == group for row in training) for group in groups}
    weights = {group: 1 + sum(WEIGHTS[row[label]] for row in training if row["group"] == group) for group in groups}
    efforts = [dict.fromkeys(groups, 12.5), allocate(counts), allocate(weights)]
    assert all(abs(sum(effort.values()) - 100) < 1e-9 for effort in efforts)
    values = [sum(-expm1(-k * effort[row["group"]] * difficulty) for row in high) for effort in efforts]
    return dict(high=len(high), uniform=values[0], report_count=values[1], severity_weighted=values[2],
                severity_minus_count=values[2]-values[1])


def compare(name, cohort, training, evaluation):
    assert not {row["id"] for row in training} & {row["id"] for row in evaluation}
    assert max(datetime.fromisoformat(row["timestamp"]) for row in training) <= min(datetime.fromisoformat(row["timestamp"]) for row in evaluation)
    for (display, label), k, difficulty in product(LABELS.items(), (.01,.03,.06), (1,.5)):
        if any(not row[label] for row in training):
            continue
        yield dict(validation=name, cohort=cohort, training=len(training), evaluation=len(evaluation),
                   training_labels=display, k=k, d=difficulty,
                   **calculate(training, evaluation, label, k, difficulty))


primary = load("primary_cohort.csv")
sensitivity = load("sensitivity_cohort.csv")
legacy = [row for row in primary if row["provenance"] == "Original primary cohort"]
assert len(primary) == 347 and len(sensitivity) == 391 and len(legacy) == 97
records = []
for holdout in (50, 30, 20):
    evaluation = legacy[-holdout:]
    evaluation_ids = {row["id"] for row in evaluation}
    for cohort in (primary, sensitivity):
        training = [row for row in cohort if row["id"] not in evaluation_ids]
        records.extend(compare("Fixed chronological holdout", len(cohort), training, evaluation))

# Non-overlapping chronological evaluation blocks cover the second half of the primary cohort.
# Block sizes are determined by cohort position rather than by observed risk outcomes.
for start, end in ((174, 217), (217, 260), (260, 303), (303, 347)):
    training, evaluation = primary[:start], primary[start:end]
    records.extend(compare("Chronological validation blocks", len(primary), training, evaluation))

with (ROOT / "simulation_results.csv").open("w", encoding="utf-8", newline="") as file:
    writer = csv.DictWriter(file, fieldnames=list(records[0]))
    writer.writeheader()
    writer.writerows(records)

summary = []
for key in sorted({(row["validation"], row["cohort"], row["training_labels"]) for row in records}):
    selected = [row for row in records if (row["validation"], row["cohort"], row["training_labels"]) == key]
    delta = [row["severity_minus_count"] for row in selected]
    summary.append(dict(validation=key[0], cohort=key[1], training_labels=key[2],
                        scenarios=len(delta), positive=sum(x > 1e-12 for x in delta),
                        negative=sum(x < -1e-12 for x in delta), tied=sum(abs(x) <= 1e-12 for x in delta),
                        minimum=min(delta), maximum=max(delta)))
central = [row for row in records if row["validation"] == "Fixed chronological holdout" and row["evaluation"] == 30 and row["k"] == .03 and row["d"] == 1]
groups = Counter(row["group"] for row in primary if row["reference_severity"] == "High")
result = dict(central=central, scenario_summary=summary, high_by_group=groups,
              validation_blocks=[dict(training=s, evaluation=e-s, high=sum(row["reference_severity"]=="High" for row in primary[s:e])) for s,e in ((174,217),(217,260),(260,303),(303,347))])
(ROOT / "simulation_summary.json").write_text(json.dumps(result, indent=2)+"\n",encoding="utf-8")
print(json.dumps(result, indent=2))
