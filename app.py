import csv
import json
from collections import Counter
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import altair as alt
import streamlit as st

ROOT = Path(__file__).resolve().parent
METHODS = {
    "Uniform": "uniform",
    "Report count": "report_count",
    "Severity weighted": "severity_weighted",
}


def run_simulation():
    with TemporaryDirectory() as directory:
        work = Path(directory)
        for name in ("fixed_endpoint.py", "inputs.json"):
            shutil.copyfile(ROOT / name, work / name)
        subprocess.run(
            [sys.executable, str(work / "fixed_endpoint.py")],
            check=True, capture_output=True, timeout=30,
        )
        with (work / "fixed_endpoint_results.csv").open(encoding="utf-8", newline="") as source:
            return list(csv.DictReader(source))


def show_pareto():
    data = json.loads((ROOT / "inputs.json").read_text(encoding="utf-8"))
    excluded = set(data["primary_exclusions"])
    ratings = data["ratings"]["October baseline"]
    selected = [row for row in data["rows"] if row["id"] not in excluded]
    counts = Counter(row["group"] for row in selected if ratings[row["id"]] == "High")
    groups = sorted({row["group"] for row in selected}, key=lambda group: (-counts[group], group))
    total = sum(counts.values())
    cumulative = 0
    rows = []
    for group in groups:
        cumulative += counts[group]
        rows.append({"Area": group, "High reports": counts[group], "Cumulative share": cumulative / total})

    top_two = sum(counts[group] for group in groups[:2])
    st.info(f"**RQ1 finding:** {groups[0]} and {groups[1].lower()} account for "
            f"**{top_two} of {total} High reports ({top_two / total:.1%})**.")
    st.subheader("RQ1 | Where high-severity reports were concentrated")
    st.caption("Pareto chart for the 97-report primary cohort using the October baseline ratings.")
    base = alt.Chart(alt.Data(values=rows)).encode(
        x=alt.X("Area:N", sort=groups, title=None, axis=alt.Axis(labelAngle=-30, labelLimit=230)),
        tooltip=[alt.Tooltip("Area:N"), alt.Tooltip("High reports:Q"),
                 alt.Tooltip("Cumulative share:Q", format=".1%")],
    )
    bars = base.mark_bar(color="#4188B8").encode(y=alt.Y("High reports:Q"))
    line = base.mark_line(point=True, color="#E19646").encode(
        y=alt.Y("Cumulative share:Q", scale=alt.Scale(domain=[0, 1]),
                axis=alt.Axis(format="%"))
    )
    st.altair_chart(alt.layer(bars, line).resolve_scale(y="independent").properties(height=300))


def main():
    st.set_page_config(page_title="OpenMRS Testing Simulation", layout="wide")
    st.title("OpenMRS Testing Simulation")
    st.markdown("How much does bug severity add when the testing budget stays the same?")
    st.caption("Abdul Moiz and Ghulam Mohiuddin · University of Karachi")
    with st.sidebar:
        st.header("Scenario")
        cohort = st.selectbox("Reports in cohort", (97, 100))
        holdout = st.selectbox("Later reports used for evaluation", (30, 50, 20))
        labels = st.selectbox("Ratings used to set priorities", ("October baseline", "Abdul Moiz", "Ghulam Mohiuddin"))
        coefficient = st.selectbox("Detection coefficient", (0.03, 0.01, 0.06))
        difficulty = st.selectbox("Detection multiplier", (1.0, 0.5))
        if st.button("Run simulation", type="primary"):
            try:
                st.session_state["results"] = run_simulation()
            except (OSError, subprocess.SubprocessError):
                st.session_state.pop("results", None)
                st.error("The simulation could not complete. Check that the program and data files are present.")
    st.caption("All strategies use 100 relative testing-effort units. Results are expected detections from a retrospective simulation.")
    if "results" not in st.session_state:
        st.info("Select Run simulation. The defaults reproduce the October baseline row in Table III.")
        return

    records = st.session_state["results"]
    result = next(row for row in records if (
        int(row["cohort"]), int(row["evaluation"]), row["training_labels"],
        float(row["k"]), float(row["d"]),
    ) == (cohort, holdout, labels, coefficient, difficulty))
    st.caption(f'{result["training"]} earlier reports set priorities. {holdout} later reports were evaluated, including {result["high"]} rated High in the fixed October reference set.')
    gain = float(result["severity_minus_count"])
    st.info(f"**RQ3 finding:** Severity weighting changed expected high-risk detections "
            f"by **{gain:+.3f} per simulated run** versus report counts alone.")
    st.subheader("RQ3 | Expected high-risk detections per simulated run")
    for column, (name, key) in zip(st.columns(3), METHODS.items()):
        column.metric(name, f'{float(result[key]):.3f}')
    st.metric("Severity weighting gain over report count", f'{float(result["severity_minus_count"]):+.3f}')
    st.bar_chart(
        [{"Strategy": name, "Expected detections": float(result[key])} for name, key in METHODS.items()],
        x="Strategy", y="Expected detections", horizontal=True,
    )
    st.download_button("Download this scenario (CSV)", ",".join(result) + "\n" + ",".join(result.values()) + "\n", "openmrs_scenario.csv", "text/csv")
    show_pareto()


if __name__ == "__main__":
    main()
