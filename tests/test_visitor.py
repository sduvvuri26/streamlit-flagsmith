"""visitor_id() on a brand-new visitor (no cookie, browser hasn't replied)."""

from streamlit.testing.v1 import AppTest


def test_called_twice_before_browser_replies():
    def page():
        import streamlit as st
        from streamlit_flagsmith import visitor_id

        st.write(f"first={visitor_id()} second={visitor_id()}")

    at = AppTest.from_function(page).run()
    assert not at.exception
    assert at.markdown[0].value == "first=None second=None"


def test_cookie_fast_path_is_validated():
    from streamlit_flagsmith._visitor import _clean

    assert _clean("c124c93ba5bc58acf54ee1f0a3b7fd23") == "c124c93ba5bc58acf54ee1f0a3b7fd23"
    for bad in [None, "", "short", "has space here!", "x" * 65, "<script>"]:
        assert _clean(bad) is None
