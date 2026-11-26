"""Stable, anonymous visitor ID for Streamlit apps.

Problem: a Flagsmith experiment needs the *same* identifier for a visitor on
every rerun, refresh and new tab. ``st.session_state`` is lost on refresh, and
Streamlit's Python side can read cookies but cannot write them.

How this works:

1. Fast path: if the browser already has our cookie, Streamlit gives it to us
   in ``st.context.cookies`` on the very first run (return visits, refreshes,
   new tabs). No browser round trip needed.
2. First-ever visit: we mount a tiny Components v2 element (inline JS, no
   iframe, no build step). It reuses the cookie if present or creates a random
   ID, writes the cookie, and sends the ID back to Python. That causes one
   rerun; until then ``visitor_id()`` returns ``None``.
3. The ID is cached in ``st.session_state`` so later reruns are free.
"""

from __future__ import annotations

import re

import streamlit as st
from streamlit.errors import StreamlitDuplicateElementKey

COOKIE_NAME = "sf_visitor_id"
_SESSION_KEY = "_streamlit_flagsmith_visitor_id"
_ONE_YEAR_SECONDS = 365 * 24 * 60 * 60

# The cookie lives in the visitor's browser, so treat it as untrusted input.
_VALID_ID = re.compile(r"^[A-Za-z0-9_-]{8,64}$")

_JS = """
export default function (component) {
  const { data, setStateValue } = component;
  const name = data.cookie_name;
  const valid = /^[A-Za-z0-9_-]{8,64}$/;

  const match = document.cookie.match(new RegExp("(?:^|; )" + name + "=([^;]*)"));
  let id = match ? decodeURIComponent(match[1]) : null;

  if (!id || !valid.test(id)) {
    // getRandomValues works on plain http too (randomUUID needs https).
    const bytes = new Uint8Array(16);
    crypto.getRandomValues(bytes);
    id = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
  }

  let cookie = name + "=" + encodeURIComponent(id) +
    "; Max-Age=" + data.max_age + "; Path=/; SameSite=Lax";
  if (location.protocol === "https:") cookie += "; Secure";
  document.cookie = cookie;

  setStateValue("visitor_id", id);
}
"""

_mount = st.components.v2.component("streamlit_flagsmith.visitor_id", js=_JS)


def _clean(value: object) -> str | None:
    if isinstance(value, str) and _VALID_ID.match(value):
        return value
    return None


def visitor_id(*, key: str = "streamlit_flagsmith_visitor_id") -> str | None:
    """Return this visitor's stable ID, or ``None`` on their first-ever load.

    The same browser gets the same ID across reruns, refreshes, new tabs and
    later visits (cookie valid for one year). ``None`` only happens on the very
    first run of a brand-new visitor, before the browser has replied; the app
    reruns automatically a moment later with the ID filled in.
    """
    cached = _clean(st.session_state.get(_SESSION_KEY))
    if cached:
        return cached

    # 1. Fast path: cookie sent with the initial connection.
    from_cookie = _clean(st.context.cookies.get(COOKIE_NAME))
    if from_cookie:
        st.session_state[_SESSION_KEY] = from_cookie
        return from_cookie

    # 2. Ask the browser (creates the cookie if needed).
    try:
        result = _mount(
            key=key,
            data={"cookie_name": COOKIE_NAME, "max_age": _ONE_YEAR_SECONDS},
            default={"visitor_id": None},
            height=0,
            on_visitor_id_change=lambda: None,
        )
    except StreamlitDuplicateElementKey:
        # Already asked the browser earlier in this same run (visitor_id()
        # called twice before the reply arrived). Still waiting: no ID yet.
        return None
    from_browser = _clean(result.visitor_id)
    if from_browser:
        st.session_state[_SESSION_KEY] = from_browser
    return from_browser
