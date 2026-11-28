"""Traits Streamlit already knows about a visitor, ready for Flagsmith segments.

Flagsmith segments target identities by their traits (e.g. ``device`` exactly
matches ``mobile``). In Streamlit the browser's details are available from
``st.context``; this turns them into a small dict of traits.
"""

from __future__ import annotations

import re

import streamlit as st

_TABLET = re.compile(r"iPad|Tablet|Android(?!.*Mobi)", re.IGNORECASE)
_MOBILE = re.compile(r"Mobi|iPhone|iPod|Android", re.IGNORECASE)


def device_from_user_agent(user_agent: str | None) -> str:
    """``"mobile"``, ``"tablet"`` or ``"desktop"`` from a User-Agent string.

    A rough guess, good enough for layout targeting. Note that iPads on
    iPadOS 13+ present themselves as a Mac by default, so they count as desktop.
    """
    ua = user_agent or ""
    if _TABLET.search(ua):
        return "tablet"
    if _MOBILE.search(ua):
        return "mobile"
    return "desktop"


def browser_traits() -> dict[str, str]:
    """Traits for the current visitor from ``st.context``.

    Returns ``device`` (mobile / tablet / desktop) always, plus ``locale``
    (e.g. ``en-GB``) and ``timezone`` (e.g. ``Asia/Kolkata``) when the browser
    has reported them. Pass the result as ``traits=`` to ``Experiment`` or
    ``feature()``.

    Flagsmith stores traits on the identity (remote evaluation), so only send
    what you're happy to keep there.
    """
    ctx = st.context
    traits = {"device": device_from_user_agent(ctx.headers.get("User-Agent"))}
    if ctx.locale:
        traits["locale"] = ctx.locale
    if ctx.timezone:
        traits["timezone"] = ctx.timezone
    return traits
