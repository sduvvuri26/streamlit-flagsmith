"""The problem, on purpose: a hand-rolled A/B test that looks fine but isn't.

This is the pattern tutorials suggest: pick a random variant, keep it in
st.session_state. It survives clicks, but st.session_state is per browser tab
connection, so a refresh or a new tab makes the same person a "new visitor"
who may now see the other variant. Nothing errors; the test data is just wrong.

Run:  uv run streamlit run examples/naive_demo.py
Compare with experiment_demo.py, which uses streamlit-flagsmith.
"""

import random
import uuid

import streamlit as st

st.title("Matchup (hand-rolled A/B)")

if "visitor_id" not in st.session_state:
    st.session_state.visitor_id = uuid.uuid4().hex[:8]
    st.session_state.variant = random.choice(["A", "B"])

if st.session_state.variant == "B":
    st.success("Layout B: the new design")
else:
    st.info("Layout A: the current design")

st.metric("Visitor ID", st.session_state.visitor_id)
st.caption("Now refresh the page: you're a 'new visitor', and you may get the other layout.")

with st.expander("The code"):
    st.code(
        """if "visitor_id" not in st.session_state:
    st.session_state.visitor_id = uuid.uuid4().hex[:8]
    st.session_state.variant = random.choice(["A", "B"])""",
        language="python",
    )
