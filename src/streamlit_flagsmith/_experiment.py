"""Flagsmith experiments for Streamlit: variant, exposure and conversions.

Usage::

    exp = Experiment("matchup_layout")
    if exp.variant == "B":
        new_layout()
    else:
        old_layout()

    if st.button("Compare"):
        exp.track("matchup_compared")

What it takes care of:

- the same visitor ID for flags and events (``visitor_id()`` cookie);
- one Flagsmith call per visitor per session, not one per rerun;
- the exposure is recorded the first time ``exp.variant`` is read, i.e. when
  the app actually uses it to decide what to show;
- self-hosted Flagsmith: events go to your server, not Flagsmith Cloud;
- Flagsmith down or flag missing: the control is shown, nothing breaks;
- typo-proof conversions when you list the expected event names.
"""

from __future__ import annotations

import atexit
import logging
import os
import re
from dataclasses import dataclass
from typing import Any, Iterable, Mapping

import streamlit as st
from flagsmith import Flagsmith
from flagsmith.analytics import EventProcessorConfig
from flagsmith.models import DefaultFlag

from streamlit_flagsmith._visitor import visitor_id as _cookie_visitor_id

logger = logging.getLogger("streamlit_flagsmith")

CLOUD_API_URL = "https://edge.api.flagsmith.com/api/v1/"
_STATE_PREFIX = "_streamlit_flagsmith_exp::"
_EVENT_NAME = re.compile(r"^[A-Za-z0-9_.:\-]{1,128}$")


@dataclass(frozen=True)
class _Assignment:
    visitor_id: str
    value: Any
    source: str  # "flagsmith" | "fallback"
    in_experiment: bool
    experiment_name: str | None


# --------------------------------------------------------------------- config


def _secret(name: str) -> str | None:
    """Read ``[flagsmith] name`` from st.secrets, else ``FLAGSMITH_NAME`` env."""
    try:
        section = st.secrets.get("flagsmith", {})
        if name in section:
            return str(section[name])
    except Exception:  # no secrets.toml at all
        pass
    return os.environ.get(f"FLAGSMITH_{name.upper()}")


def events_url_for(api_url: str) -> str | None:
    """Work out the events URL from the flags API URL.

    Self-hosted Flagsmith with the "Flagsmith database" warehouse takes events
    at ``<host>/api/v1/events``; the SDK appends ``v1/events`` itself, so we
    need ``<host>/api/``. For Flagsmith Cloud return None (SDK default).
    """
    url = api_url.rstrip("/") + "/"
    if "api.flagsmith.com" in url:
        return None
    if url.endswith("/v1/"):
        url = url[: -len("v1/")]
    return url


def _settings(
    environment_key: str | None, api_url: str | None, events_url: str | None
) -> tuple[str | None, str, str | None]:
    """Arguments first, then st.secrets["flagsmith"], then FLAGSMITH_* env vars."""
    key = environment_key or _secret("environment_key")
    api = api_url or _secret("api_url") or CLOUD_API_URL
    events = events_url or _secret("events_url") or events_url_for(api)
    return key, api, events


@st.cache_resource(show_spinner=False)
def _client(environment_key: str, api_url: str, events_url: str | None) -> Flagsmith:
    config = EventProcessorConfig(events_api_url=events_url) if events_url else None
    client = Flagsmith(
        environment_key=environment_key,
        api_url=api_url,
        request_timeout_seconds=3,
        enable_events=True,
        event_processor_config=config,
    )
    # Events are buffered (sent every ~10 s); send what's left on shutdown.
    atexit.register(client.close)
    return client


# ----------------------------------------------------------------- experiment


class Experiment:
    """One Flagsmith experiment (multivariate flag) on a Streamlit page.

    :param feature: the flag name in Flagsmith, e.g. ``"matchup_layout"``.
    :param control: value shown when Flagsmith can't decide (no visitor ID
        yet, Flagsmith unreachable, flag missing or disabled).
    :param events: optional list of conversion event names this experiment
        sends. ``track()`` refuses anything else, catching typos that
        Flagsmith would otherwise silently ignore.
    :param identifier: use your own user ID (e.g. from ``st.user``) instead
        of the anonymous cookie ID.
    :param traits: traits sent with the identity, e.g. ``browser_traits()``,
        so Flagsmith segments can target or exclude visitors. Sent once, with
        the first flag request of the session.
    :param environment_key, api_url, events_url: override the settings read
        from ``st.secrets["flagsmith"]`` / ``FLAGSMITH_*`` env vars.
    """

    def __init__(
        self,
        feature: str,
        *,
        control: Any = "A",
        events: Iterable[str] | None = None,
        identifier: str | None = None,
        traits: Mapping[str, Any] | None = None,
        environment_key: str | None = None,
        api_url: str | None = None,
        events_url: str | None = None,
    ) -> None:
        self.feature = feature
        self.traits = dict(traits) if traits else None
        self.control = control
        self.events = frozenset(events) if events is not None else None
        for name in self.events or ():
            _check_event_name(name)

        self._environment_key, self._api_url, self._events_url = _settings(
            environment_key, api_url, events_url
        )
        self._identifier = identifier
        self._assignment: _Assignment | None = None

    # -- who -----------------------------------------------------------------

    @property
    def visitor_id(self) -> str | None:
        """The ID used for this visitor's flags and events (None on first load)."""
        if self._identifier is None:
            vid = _cookie_visitor_id()
            if vid is None:
                return None
            self._identifier = vid
        return self._identifier

    # -- what they see ---------------------------------------------------------

    @property
    def variant(self) -> Any:
        """The value this visitor should see. Reading it records the exposure."""
        assignment = self._assign()
        return self.control if assignment is None else assignment.value

    @property
    def in_experiment(self) -> bool:
        """True if Flagsmith enrolled this visitor in a running experiment."""
        assignment = self._assign()
        return bool(assignment and assignment.in_experiment)

    @property
    def source(self) -> str:
        """Where the variant came from: flagsmith, fallback or no_visitor."""
        assignment = self._assign()
        return "no_visitor" if assignment is None else assignment.source

    def _assign(self) -> _Assignment | None:
        if self._assignment is not None:
            return self._assignment

        vid = self.visitor_id
        if vid is None:
            # Brand-new visitor, browser hasn't replied yet: show the control
            # and record nothing. The app reruns with an ID a moment later.
            return None

        key = _STATE_PREFIX + self.feature
        cached = st.session_state.get(key)
        if isinstance(cached, _Assignment) and cached.visitor_id == vid:
            self._assignment = cached
            return cached

        assignment = self._fetch(vid)
        st.session_state[key] = assignment
        self._assignment = assignment
        return assignment

    def _fetch(self, vid: str) -> _Assignment:
        if not self._environment_key:
            logger.warning(
                "streamlit-flagsmith: no environment key (set [flagsmith] "
                "environment_key in secrets.toml); showing the control."
            )
            return _Assignment(vid, self.control, "fallback", False, None)
        try:
            client = _client(self._environment_key, self._api_url, self._events_url)
            # Records the exposure, but only if an experiment is running and
            # this visitor is enrolled in it.
            flag = client.get_experiment_flag(self.feature, identifier=vid, traits=self.traits)
        except Exception as exc:  # network down, bad key, ...
            logger.warning(
                "streamlit-flagsmith: couldn't get %r from Flagsmith (%s); "
                "showing the control.", self.feature, exc,
            )
            return _Assignment(vid, self.control, "fallback", False, None)

        if isinstance(flag, DefaultFlag) or not flag.enabled or flag.value is None:
            return _Assignment(vid, self.control, "fallback", False, None)

        experiment = getattr(flag, "experiment", None)
        return _Assignment(
            visitor_id=vid,
            value=flag.value,
            source="flagsmith",
            in_experiment=bool(experiment and experiment.in_experiment),
            experiment_name=experiment.name if experiment else None,
        )

    # -- what they do ----------------------------------------------------------

    def track(self, event: str, value: float | int | str | bool | None = None) -> bool:
        """Record a conversion for this visitor. Returns True if it was queued.

        Call it at the moment it happens, e.g. ``if st.button(...): exp.track(...)``.
        Uses the same visitor ID as the exposure, so Flagsmith can link them.
        """
        _check_event_name(event)
        if self.events is not None and event not in self.events:
            raise ValueError(
                f"Event {event!r} isn't in this experiment's events "
                f"{sorted(self.events)}. Flagsmith matches event names exactly, "
                "so a typo would be silently ignored."
            )

        vid = self.visitor_id
        if vid is None:
            logger.warning("streamlit-flagsmith: no visitor ID yet; %r not sent.", event)
            return False
        if not self._environment_key:
            logger.warning("streamlit-flagsmith: no environment key; %r not sent.", event)
            return False
        # Make sure this visitor has been assigned (and exposed) first:
        # Flagsmith only counts conversions after an exposure.
        self._assign()
        try:
            client = _client(self._environment_key, self._api_url, self._events_url)
            client.track_event(event, identifier=vid, value=value)
        except Exception as exc:
            logger.warning("streamlit-flagsmith: couldn't track %r (%s).", event, exc)
            return False
        return True

    def flush(self) -> None:
        """Send buffered events now instead of within ~10 seconds."""
        if self._environment_key:
            _client(self._environment_key, self._api_url, self._events_url).flush_events()


def _check_event_name(name: str) -> None:
    if not isinstance(name, str) or not _EVENT_NAME.match(name):
        raise ValueError(
            f"Invalid event name {name!r}: use letters, digits, _ - . : "
            "(no spaces), up to 128 characters."
        )
    if name.startswith("$"):
        raise ValueError(f"Event names starting with '$' are reserved: {name!r}")
