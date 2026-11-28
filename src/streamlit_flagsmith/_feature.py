"""Plain (non-experiment) Flagsmith flags for the current visitor.

Use it for targeting and rollouts, e.g. a segment override that turns a
compact layout on for mobile visitors::

    compact = feature("compact_matchup", traits=browser_traits())
    if compact.enabled:
        compact_layout()

Same visitor ID, settings, caching and fallback rules as ``Experiment``, but
no exposure is recorded (use ``Experiment`` for A/B tests).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Mapping

import streamlit as st
from flagsmith.models import DefaultFlag

from streamlit_flagsmith._experiment import _client, _settings
from streamlit_flagsmith._visitor import visitor_id as _cookie_visitor_id

logger = logging.getLogger("streamlit_flagsmith")

_STATE_PREFIX = "_streamlit_flagsmith_feature::"


@dataclass(frozen=True)
class FeatureState:
    """A flag as seen by this visitor."""

    enabled: bool
    value: Any
    source: str  # "flagsmith" | "fallback" | "no_visitor"

    def __bool__(self) -> bool:
        return self.enabled


def feature(
    name: str,
    *,
    default: Any = None,
    traits: Mapping[str, Any] | None = None,
    identifier: str | None = None,
    environment_key: str | None = None,
    api_url: str | None = None,
) -> FeatureState:
    """Return flag ``name`` for this visitor (disabled + ``default`` on fallback).

    :param default: value used when Flagsmith can't answer (no visitor ID yet,
        unreachable, flag missing).
    :param traits: traits for segment targeting, e.g. ``browser_traits()``.
    :param identifier: your own user ID instead of the anonymous cookie ID.

    One Flagsmith call per visitor per session for a given set of traits.
    """
    fallback = FeatureState(False, default, "fallback")
    vid = identifier or _cookie_visitor_id()
    if vid is None:
        return FeatureState(False, default, "no_visitor")

    trait_key = tuple(sorted((traits or {}).items()))
    state_key = _STATE_PREFIX + name
    cached = st.session_state.get(state_key)
    if cached and cached[0] == (vid, trait_key):
        return cached[1]

    key, api, events = _settings(environment_key, api_url, None)
    if not key:
        logger.warning("streamlit-flagsmith: no environment key; %r uses the default.", name)
        return fallback
    try:
        flags = _client(key, api, events).get_identity_flags(vid, traits=dict(traits or {}))
        flag = flags.get_flag(name)
    except Exception as exc:  # network down, bad key, ...
        logger.warning("streamlit-flagsmith: couldn't get %r (%s); using the default.", name, exc)
        return fallback

    if isinstance(flag, DefaultFlag):
        result = fallback
    else:
        value = default if flag.value is None else flag.value
        result = FeatureState(bool(flag.enabled), value, "flagsmith")
    st.session_state[state_key] = ((vid, trait_key), result)
    return result
