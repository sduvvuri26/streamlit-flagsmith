"""Tests for feature(), browser_traits() and traits on Experiment."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from flagsmith.models import DefaultFlag
from streamlit.testing.v1 import AppTest

import streamlit_flagsmith._experiment as exp_mod
import streamlit_flagsmith._feature as feat_mod
from streamlit_flagsmith import device_from_user_agent

IPHONE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
)
PIXEL = (
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36"
)
ANDROID_TABLET = "Mozilla/5.0 (Linux; Android 14; SM-X710) AppleWebKit/537.36 Chrome/126 Safari/537.36"
IPAD = "Mozilla/5.0 (iPad; CPU OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148"
MAC = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/18.0 Safari/605.1.15"
)


@pytest.mark.parametrize(
    "ua, device",
    [
        (IPHONE, "mobile"),
        (PIXEL, "mobile"),
        (ANDROID_TABLET, "tablet"),
        (IPAD, "tablet"),
        (MAC, "desktop"),
        ("", "desktop"),
        (None, "desktop"),
    ],
)
def test_device_from_user_agent(ua, device):
    assert device_from_user_agent(ua) == device


class FakeFlagsClient:
    """Mimics a segment override: compact_matchup is on only for device=mobile."""

    def __init__(self, fail=False, missing=False):
        self.fail, self.missing = fail, missing
        self.calls: list[tuple[str, dict]] = []

    def get_identity_flags(self, identifier, traits=None):
        self.calls.append((identifier, traits))
        if self.fail:
            raise ConnectionError("Flagsmith is down")
        mobile = (traits or {}).get("device") == "mobile"
        missing = self.missing

        def get_flag(name):
            if missing:
                return DefaultFlag(enabled=False, value=None)
            return SimpleNamespace(enabled=mobile, value="compact" if mobile else None)

        return SimpleNamespace(get_flag=get_flag)


@pytest.fixture
def flags(monkeypatch):
    client = FakeFlagsClient()
    monkeypatch.setattr(feat_mod, "_client", lambda *a: client)
    return client


def page():
    import streamlit as st
    from streamlit_flagsmith import feature

    f = feature(
        "compact_matchup",
        default="normal",
        traits={"device": st.session_state.get("device", "desktop")},
        identifier="visitor-123",
        environment_key="test-key",
        api_url="http://localhost:8000/api/v1/",
    )
    st.write(f"enabled={f.enabled} value={f.value} source={f.source} truthy={bool(f)}")


def text(at: AppTest) -> str:
    return at.markdown[0].value


def test_segment_override_for_mobile(flags):
    at = AppTest.from_function(page)
    at.session_state["device"] = "mobile"
    at.run()
    assert text(at) == "enabled=True value=compact source=flagsmith truthy=True"
    assert flags.calls == [("visitor-123", {"device": "mobile"})]


def test_desktop_gets_default_value(flags):
    at = AppTest.from_function(page).run()
    assert text(at) == "enabled=False value=normal source=flagsmith truthy=False"


def test_one_call_per_session_and_traits(flags):
    at = AppTest.from_function(page).run()
    at.run()
    assert len(flags.calls) == 1
    at.session_state["device"] = "mobile"  # traits changed: ask again
    at.run()
    assert len(flags.calls) == 2
    assert text(at).startswith("enabled=True")


@pytest.mark.parametrize("kwargs", [dict(fail=True), dict(missing=True)], ids=["down", "missing"])
def test_feature_fallback(monkeypatch, kwargs):
    monkeypatch.setattr(feat_mod, "_client", lambda *a: FakeFlagsClient(**kwargs))
    at = AppTest.from_function(page).run()
    assert not at.exception
    assert text(at) == "enabled=False value=normal source=fallback truthy=False"


def test_feature_without_key_uses_default(monkeypatch):
    # Hide any real key (secrets.toml / env) so this never reaches a real Flagsmith.
    monkeypatch.setattr(exp_mod, "_secret", lambda name: None)
    monkeypatch.delenv("FLAGSMITH_ENVIRONMENT_KEY", raising=False)

    def keyless():
        import streamlit as st
        from streamlit_flagsmith import feature

        f = feature("compact_matchup", default="normal", identifier="v-1")
        st.write(f"{f.enabled} {f.value} {f.source}")

    at = AppTest.from_function(keyless).run()
    assert text(at) == "False normal fallback"


def test_experiment_sends_traits(monkeypatch):
    seen = []

    class Client:
        def get_experiment_flag(self, feature, identifier, traits=None):
            seen.append(traits)
            return SimpleNamespace(enabled=True, value="B", experiment=None)

    monkeypatch.setattr(exp_mod, "_client", lambda *a: Client())

    def exp_page():
        import streamlit as st
        from streamlit_flagsmith import Experiment

        e = Experiment(
            "matchup_layout",
            identifier="v-1",
            traits={"device": "mobile"},
            environment_key="k",
            api_url="http://localhost:8000/api/v1/",
        )
        st.write(e.variant)

    at = AppTest.from_function(exp_page).run()
    assert text(at) == "B"
    assert seen == [{"device": "mobile"}]


def test_browser_traits_in_app():
    def traits_page():
        import streamlit as st
        from streamlit_flagsmith import browser_traits

        st.write(browser_traits()["device"])

    at = AppTest.from_function(traits_page).run()
    assert not at.exception
    assert text(at) == "desktop"  # AppTest sends no User-Agent
