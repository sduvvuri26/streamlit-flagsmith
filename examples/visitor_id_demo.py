"""Bare page to check the visitor ID stays put.

Run:  uv run streamlit run examples/visitor_id_demo.py
Then: click the button, refresh, open a new tab: the ID must not change.
"""

import streamlit as st

from streamlit_flagsmith import COOKIE_NAME, visitor_id

st.title("Visitor ID check")

vid = visitor_id()
if vid is None:
    st.info("First visit: asking the browser for a visitor ID...")
    st.stop()

st.metric("Visitor ID", vid)
st.caption(
    "Source this run: "
    + ("cookie on connect (fast path)" if st.context.cookies.get(COOKIE_NAME) else "browser component")
)

st.session_state.clicks = st.session_state.get("clicks", 0) + st.button("Rerun me")
st.write("Button clicks this session:", st.session_state.clicks)
