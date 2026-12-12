import csv
import json
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import altair as alt
import streamlit as st

ROOT = Path(__file__).resolve().parent
METHODS = {"Uniform": "uniform", "Report count": "report_count", "Severity weighted": "severity_weighted"}


def run_simulation():
    with TemporaryDirectory() as directory:
        work = Path(directory)
        for name in ("simulation.py", "primary_cohort.csv", "sensitivity_cohort.csv"):
            shutil.copyfile(ROOT / name, work / name)
        subprocess.run([sys.executable, str(work / "simulation.py")], check=True, capture_output=True, timeout=30)
        with (work / "simulation_results.csv").open(encoding="utf-8", newline="") as file:
            return list(csv.DictReader(file))


def show_pareto():
    with (ROOT / "primary_cohort.csv").open(encoding="utf-8-sig", newline="") as file:
        selected = list(csv.DictReader(file))
    counts = Counter(row["group"] for row in selected if row["reference_severity"] == "High")
    groups = sorted({row["group"] for row in selected}, key=lambda group: (-counts[group], group))
    total = sum(counts.values())
    cumulative = 0
    rows = []
    for group in groups:
        cumulative += counts[group]
        rows.append({"Area": group, "High reports": counts[group], "Cumulative share": cumulative / total})
    top_two = sum(counts[group] for group in groups[:2])
    st.subheader("RQ1 | Where high-severity reports were concentrated")
    st.info(f"{groups[0]} and {groups[1].lower()} account for {top_two} of {total} High reports ({top_two / total:.1%}).")
    st.caption("Pareto chart for the 347-report primary cohort, using the operational reference ratings.")
    base = alt.Chart(alt.Data(values=rows)).encode(
        x=alt.X("Area:N", sort=groups, title=None, axis=alt.Axis(labelAngle=-30, labelLimit=230)),
        tooltip=["Area:N", "High reports:Q", alt.Tooltip("Cumulative share:Q", format=".1%")],
    )
    bars = base.mark_bar(color="#4188B8").encode(y="High reports:Q")
    line = base.mark_line(point=True, color="#E19646").encode(
        y=alt.Y("Cumulative share:Q", scale=alt.Scale(domain=[0, 1]), axis=alt.Axis(format="%"))
    )
    st.altair_chart(alt.layer(bars, line).resolve_scale(y="independent").properties(height=300))


def show_benchmark():
    summary = json.loads((ROOT / "equal_budget_results.json").read_text(encoding="utf-8"))
    with (ROOT / "verified_benchmark_outcomes.csv").open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    st.header("Automated fault-detection benchmark")
    for column, (label, value) in zip(st.columns(3), (("Baseline tests passed", sum(row["baseline"] == "Passed" for row in rows)),
                                                     ("Seeded faults detected", summary["observed_faults_detected"]),
                                                     ("Equal test slots", summary["test_slots"]))):
        column.metric(label, value)
    st.caption("Six report-linked tests were executed on a fixed OpenMRS revision and an isolated fault-seeded variant. The three-slot allocation comparison replays observed test outcomes.")
    results = summary["results"]
    for column, result in zip(st.columns(3), results):
        column.metric(result["policy"], f'{round(result["expected_high_detections"], 6):.3f}',
                      f'{result["probability_at_least_one_high"]:.2%} probability of at least one High detection')
    st.bar_chart([{"Strategy": row["policy"], "Expected High detections": row["expected_high_detections"]} for row in results],
                 x="Strategy", y="Expected High detections", horizontal=True)
    st.dataframe([{"Issue": row["issue_id"], "Consequence": row["severity"], "Baseline": row["baseline"],
                   "Fault variant": row["fault"], "Fault test seconds": float(row["fault_test_seconds"])}
                  for row in rows], hide_index=True)
    st.caption("Equal test counts; observed method runtimes differ. The six cases cover five groups and the replay does not establish equal wall-clock effectiveness.")
    st.download_button("Download verified test outcomes (CSV)", (ROOT / "verified_benchmark_outcomes.csv").read_bytes(),
                       "verified_benchmark_outcomes.csv", "text/csv")


def main():
    st.set_page_config(page_title="OpenMRS Testing Simulation", layout="wide")
    st.title("OpenMRS Testing Simulation")
    st.caption("Hussain Allawi Saleem, Abdul Moiz and Ghulam Mohiuddin | University of Karachi")
    st.markdown("How much does defect severity add when the testing budget stays the same?")
    for column, (label, value) in zip(st.columns(3), (("Reports screened", 1147), ("Primary reports", 347), ("Sensitivity reports", 391))):
        column.metric(label, value)
    with st.sidebar:
        st.header("Scenario")
        validation = st.selectbox("Validation design", ("Fixed chronological holdout", "Chronological validation blocks"))
        if validation == "Fixed chronological holdout":
            cohort = st.selectbox("Reports in cohort", (347, 391))
            holdout = st.selectbox("Later reports used for evaluation", (30, 50, 20))
            training = 0
        else:
            cohort = 347
            training = st.selectbox("Earlier reports used for training", (174, 217, 260, 303))
            holdout = 44 if training == 303 else 43
        options = ("Abdul Moiz", "Ghulam Mohiuddin") if cohort == 391 else ("Reference", "Abdul Moiz", "Ghulam Mohiuddin")
        labels = st.selectbox("Ratings used to set priorities", options)
        coefficient = st.selectbox("Detection coefficient", (0.03, 0.01, 0.06))
        difficulty = st.selectbox("Detection multiplier", (1.0, 0.5))
        if st.button("Run simulation", type="primary"):
            try:
                st.session_state["results"] = run_simulation()
            except (OSError, subprocess.SubprocessError):
                st.session_state.pop("results", None)
                st.error("The simulation could not complete. Check that the program and data files are present.")
    st.caption("Chronological simulation: all strategies use 100 relative effort units and modeled detection probabilities.")
    if "results" not in st.session_state:
        st.info("Select Run simulation to calculate the scenarios.")
        show_benchmark()
        return
    records = st.session_state["results"]
    result = next(row for row in records if (
        row["validation"] == validation and int(row["cohort"]) == cohort and int(row["evaluation"]) == holdout
        and row["training_labels"] == labels and float(row["k"]) == coefficient and float(row["d"]) == difficulty
        and (not training or int(row["training"]) == training)
    ))
    st.caption(f'{result["training"]} earlier reports set priorities. {holdout} later reports were evaluated, including {result["high"]} reference-high reports.')
    gain = float(result["severity_minus_count"])
    st.subheader("RQ3 | Expected high-risk detections per simulated run")
    st.info(f"Severity weighting changes expected detections by {gain:+.3f} per run versus report-count allocation.")
    for column, (name, key) in zip(st.columns(3), METHODS.items()):
        column.metric(name, f'{float(result[key]):.3f}')
    st.bar_chart([{"Strategy": name, "Expected detections": float(result[key])} for name, key in METHODS.items()],
                 x="Strategy", y="Expected detections", horizontal=True)
    relevant = [row for row in records if row["validation"] == validation and int(row["cohort"]) == cohort and row["training_labels"] == labels]
    positive = sum(float(row["severity_minus_count"]) > 1e-12 for row in relevant)
    st.metric("Positive severity-weighting comparisons", f"{positive}/{len(relevant)}")
    st.download_button("Download this scenario (CSV)", ",".join(result) + "\n" + ",".join(result.values()) + "\n", "openmrs_scenario.csv", "text/csv")
    show_pareto()
    with st.expander("RQ2 | Can we assess stability across releases?"):
        st.write("Release stability could not be determined. Report dates allow descriptive trends, but reliable release assignments and comparable testing exposure are unavailable.")
        with (ROOT / "primary_cohort.csv").open(encoding="utf-8-sig", newline="") as file:
            years = Counter(row["timestamp"][:4] for row in csv.DictReader(file))
        st.bar_chart([{"Year": year, "Selected reports": count} for year, count in sorted(years.items())], x="Year", y="Selected reports")
        st.caption("Counts describe selected reports; they do not measure release-level failure rates.")
    show_benchmark()


if __name__ == "__main__":
    main()
