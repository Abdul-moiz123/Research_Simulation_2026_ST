import csv
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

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
    st.subheader("Expected high-risk detections per simulated run")
    for column, (name, key) in zip(st.columns(3), METHODS.items()):
        column.metric(name, f'{float(result[key]):.3f}')
    st.metric("Severity weighting gain over report count", f'{float(result["severity_minus_count"]):+.3f}')
    st.bar_chart(
        [{"Strategy": name, "Expected detections": float(result[key])} for name, key in METHODS.items()],
        x="Strategy", y="Expected detections", horizontal=True,
    )
    st.download_button("Download this scenario (CSV)", ",".join(result) + "\n" + ",".join(result.values()) + "\n", "openmrs_scenario.csv", "text/csv")


if __name__ == "__main__":
    main()
