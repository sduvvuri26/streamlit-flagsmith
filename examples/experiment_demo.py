"""Minimal Flagsmith experiment on a Streamlit page.

Needs .streamlit/secrets.toml:

    [flagsmith]
    environment_key = "ser.xxxxxxxx"            # Server-side key (SDK Keys page)
    api_url = "http://localhost:8000/api/v1/"   # self-hosted; omit for Flagsmith Cloud

Run:  uv run streamlit run examples/experiment_demo.py
"""

import streamlit as st

from streamlit_flagsmith import Experiment

st.title("Matchup")

exp = Experiment("matchup_layout", events=["matchup_compared"])

if exp.variant == "B":
    st.success("Layout B: the new design")
else:
    st.info("Layout A: the current design")

if st.button("Compare"):
    exp.track("matchup_compared")
    exp.flush()  # demo only: send now instead of within ~10 s
    st.toast("Conversion recorded")

with st.expander("Debug"):
    st.write(
        {
            "visitor_id": exp.visitor_id,
            "variant": exp.variant,
            "source": exp.source,
            "in_experiment": exp.in_experiment,
        }
    )
