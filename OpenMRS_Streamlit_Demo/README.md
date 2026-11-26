# OpenMRS Testing Simulation

From this folder, run:

    python -m pip install -r requirements.txt
    python -m streamlit run app.py

Select **Run simulation** to recompute 108 scenarios with the manuscript's Python script. The defaults reproduce the October baseline row of Table III for the 97-report cohort. Change the rating set to reproduce the other author rows. The app displays modeled expectations.

For Streamlit Community Cloud, put this folder's contents at the root of a GitHub repository. In Community Cloud, select that repository and branch and set the main file path to `app.py`.
