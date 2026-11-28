"""Minimal Flagsmith experiment on a Streamlit page.

Needs .streamlit/secrets.toml:

    [flagsmith]
    environment_key = "ser.xxxxxxxx"            # Server-side key (SDK Keys page)
    api_url = "http://localhost:8000/api/v1/"   # self-hosted; omit for Flagsmith Cloud

Run:  uv run streamlit run examples/experiment_demo.py
      uv run streamlit run examples/experiment_demo.py -- --feature demo_layout
"""

import sys

import streamlit as st

from streamlit_flagsmith import Experiment

# Flag to use (default matchup_layout); `-- --feature NAME` picks another.
FEATURE = sys.argv[sys.argv.index("--feature") + 1] if "--feature" in sys.argv else "matchup_layout"

st.title("Matchup (streamlit-flagsmith)")

exp = Experiment(FEATURE, events=["matchup_compared"])

if exp.variant == "B":
    st.success("Layout B: the new design")
else:
    st.info("Layout A: the current design")

st.metric("Visitor ID", (exp.visitor_id or "…")[:8])
st.caption("Refresh or open a new tab: same visitor, same layout.")

if st.button("Compare"):
    exp.track("matchup_compared")
    exp.flush()  # demo only: send now instead of within ~10 s
    st.toast("Conversion recorded")

with st.expander("Debug"):
    st.write(
        {
            "feature": FEATURE,
            "visitor_id": exp.visitor_id,
            "variant": exp.variant,
            "source": exp.source,
            "in_experiment": exp.in_experiment,
        }
    )
