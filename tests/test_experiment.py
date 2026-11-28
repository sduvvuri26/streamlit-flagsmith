"""Tests for Experiment using Streamlit's AppTest and a fake Flagsmith client."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from flagsmith.models import DefaultFlag
from streamlit.testing.v1 import AppTest

import streamlit_flagsmith._experiment as mod
from streamlit_flagsmith import events_url_for


class FakeClient:
    def __init__(self, value="B", enabled=True, in_experiment=True, fail=False, default=False):
        self.value, self.enabled, self.in_experiment = value, enabled, in_experiment
        self.fail, self.default = fail, default
        self.flag_calls: list[tuple[str, str]] = []
        self.traits_seen: list[object] = []
        self.events: list[tuple[str, str, object]] = []

    def get_experiment_flag(self, feature, identifier, traits=None):
        self.flag_calls.append((feature, identifier))
        self.traits_seen.append(traits)
        if self.fail:
            raise ConnectionError("Flagsmith is down")
        if self.default:
            return DefaultFlag(enabled=True, value="whatever")
        exp = SimpleNamespace(in_experiment=self.in_experiment, name="test", id=1)
        return SimpleNamespace(enabled=self.enabled, value=self.value, experiment=exp)

    def track_event(self, event, identifier, value=None):
        self.events.append((event, identifier, value))

    def flush_events(self):
        pass


@pytest.fixture
def fake(monkeypatch):
    client = FakeClient()
    monkeypatch.setattr(mod, "_client", lambda *a: client)
    return client


def page():
    import streamlit as st
    from streamlit_flagsmith import Experiment

    exp = Experiment(
        "matchup_layout",
        identifier=st.session_state.get("who", "visitor-123"),
        environment_key="test-key",
        api_url="http://localhost:8000/api/v1/",
        events=["matchup_compared"],
    )
    st.write(f"variant={exp.variant} source={exp.source} in={exp.in_experiment}")
    if st.button("Compare"):
        exp.track("matchup_compared")


def text(at: AppTest) -> str:
    return at.markdown[0].value


def test_variant_from_flagsmith(fake):
    at = AppTest.from_function(page).run()
    assert text(at) == "variant=B source=flagsmith in=True"
    assert fake.flag_calls == [("matchup_layout", "visitor-123")]


def test_one_flagsmith_call_per_session(fake):
    at = AppTest.from_function(page).run()
    at.run()
    at.button[0].click().run()
    assert len(fake.flag_calls) == 1


def test_conversion_uses_same_identifier(fake):
    at = AppTest.from_function(page).run()
    at.button[0].click().run()
    assert fake.events == [("matchup_compared", "visitor-123", None)]


def test_new_identity_gets_new_assignment(fake):
    at = AppTest.from_function(page).run()
    at.session_state["who"] = "visitor-456"
    at.run()
    assert fake.flag_calls[-1] == ("matchup_layout", "visitor-456")


@pytest.mark.parametrize(
    "kwargs",
    [dict(fail=True), dict(enabled=False), dict(default=True), dict(value=None)],
    ids=["flagsmith-down", "flag-disabled", "flag-missing", "no-value"],
)
def test_falls_back_to_control(monkeypatch, kwargs):
    monkeypatch.setattr(mod, "_client", lambda *a: FakeClient(**kwargs))
    at = AppTest.from_function(page).run()
    assert not at.exception
    assert text(at) == "variant=A source=fallback in=False"


def test_rollout_without_experiment(monkeypatch):
    # After the experiment ends, the flag just returns B to everyone.
    monkeypatch.setattr(mod, "_client", lambda *a: FakeClient(in_experiment=False))
    at = AppTest.from_function(page).run()
    assert text(at) == "variant=B source=flagsmith in=False"


def test_unknown_event_name_is_rejected(fake):
    exp = mod.Experiment("f", identifier="v", environment_key="k", events=["matchup_compared"])
    with pytest.raises(ValueError, match="silently ignored"):
        exp.track("Matchup_Compared")


@pytest.mark.parametrize("bad", ["", "has space", "$flag_exposure", "x" * 129])
def test_invalid_event_names(bad):
    with pytest.raises(ValueError):
        mod.Experiment("f", events=[bad])


def test_no_key_shows_control_and_skips_events(monkeypatch):
    monkeypatch.delenv("FLAGSMITH_ENVIRONMENT_KEY", raising=False)
    exp = mod.Experiment("f", identifier="v")
    exp._environment_key = None
    assert exp.variant == "A"
    assert exp.track("matchup_compared") is False


@pytest.mark.parametrize(
    "api, expected",
    [
        ("http://localhost:8000/api/v1/", "http://localhost:8000/api/"),
        ("http://localhost:8000/api/v1", "http://localhost:8000/api/"),
        ("https://flags.example.com/api/v1/", "https://flags.example.com/api/"),
        ("https://edge.api.flagsmith.com/api/v1/", None),
    ],
)
def test_events_url_for(api, expected):
    assert events_url_for(api) == expected
