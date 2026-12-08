# streamlit-flagsmith

**A/B test any Streamlit app with Flagsmith Experimentation, without the subtle bugs.**

▶️ **[Watch the 3-minute demo](https://youtu.be/GiokeS2wJBY)**: the problem, the fix, and a real experiment on self-hosted Flagsmith.

```python
from streamlit_flagsmith import Experiment

exp = Experiment("matchup_layout", events=["matchup_compared"])

if exp.variant == "B":        # one Flagsmith call per visitor; records the exposure
    new_layout()
else:
    old_layout()

if st.button("Compare"):
    exp.track("matchup_compared")   # conversion, same visitor ID, typo-checked
```

Built for the [Toggle Wars hackathon](https://www.wemakedevs.org/hackathons/flagsmith) (WeMakeDevs × Flagsmith), **Track 03: Build on Open Source Flagsmith**. Everything was developed and tested against **self-hosted** Flagsmith (v2.294.0, Docker). It also works with Flagsmith Cloud.

---

## The Problem

To run an A/B test, an app has to do three things:

1. **Know who each visitor is, consistently.**
2. Record what they saw (an **exposure**).
3. Record what they did (a **conversion**).

On a normal website, (1) comes from a login or a cookie. Streamlit makes it awkward:

- Your Python runs on the server, and **the whole script reruns on every click**.
- Public Streamlit apps have **anonymous visitors**: nobody logs in to look at a dashboard.
- `st.session_state` survives clicks but **is lost on refresh and in new tabs**.
- Python can *read* cookies (`st.context.cookies`) but **can't write them**.

The obvious code therefore goes wrong quietly:

| What you write | What happens |
|---|---|
| `random.choice(["A", "B"])` or a new `uuid4()` per session | A refresh makes the same person a "new visitor". They can flip from A to B, get counted twice, and **the test results are silently wrong**. |
| Ask Flagsmith on every rerun | One network call per click, and duplicate exposures. |
| `track_event(...)` sprinkled around | A different ID than the exposure, or a typo in the event name. Flagsmith **silently ignores** the event either way. |
| Self-hosted Flagsmith + SDK defaults | The SDK sends events to **Flagsmith Cloud** by default, so your self-hosted results stay empty. |

None of this throws an error. The test simply measures the wrong thing.

This has come up in Streamlit's own tracker: [#6545 "Get unique identifier for every visitor"](https://github.com/streamlit/streamlit/issues/6545), [#10041 "browser session API"](https://github.com/streamlit/streamlit/issues/10041) (open), and [#861 "Ability to write cookies"](https://github.com/streamlit/streamlit/issues/861).

## What this package does

| Problem | How `streamlit-flagsmith` handles it |
|---|---|
| Stable visitor ID | `visitor_id()` stores an anonymous random ID in a first-party cookie (`sf_visitor_id`, 1 year, `SameSite=Lax`). It's the same across reruns, refreshes, new tabs and later visits. |
| First load | Return visits read the cookie from `st.context.cookies` on the very first run, so there's no wait. Only a brand-new visitor needs one browser round trip, done by a tiny **Components v2** element (about 20 lines of inline JS, no iframe, no npm build). |
| No exposure under a throwaway ID | Until the ID exists, `exp.variant` returns the control and **records nothing**. |
| One call per visitor | The variant is cached per visitor in the session. The Flagsmith client is created once per process (`st.cache_resource`). |
| Exposure at the right moment | It's recorded the first time you read `exp.variant`, i.e. when the app actually decides what to show. |
| Conversions | `exp.track(name)` uses the **same ID**, makes sure the visitor was exposed first, and with `events=[...]` **rejects typos** instead of letting Flagsmith drop them. |
| Self-hosted events | The events URL is derived from your `api_url`, so events go to *your* server. |
| Flagsmith down / flag missing / flag disabled | It shows the control and logs a warning. The page never crashes. |
| Buffered events on shutdown | The client is closed on exit, so buffered events are flushed. |
| Targeting with segments | `browser_traits()` turns what Streamlit knows about the browser (`device`, `locale`, `timezone`) into Flagsmith traits. `feature()` and `Experiment(traits=...)` send them, so dashboard segments decide who sees what. |

**Honest note:** generic Streamlit cookie libraries already exist (`streamlit-cookies-controller`, `extra-streamlit-components`, and others). The cookie on its own isn't the new part. What's new is the **Flagsmith experiment flow built on a stable identity**: exposures, conversions, caching, self-hosted events and fallback, in a few lines. I couldn't find any existing Streamlit + Flagsmith integration (checked PyPI, GitHub and the Streamlit components gallery).

---

## Quickstart (about 5 minutes)

### 1. Run Flagsmith

Self-hosted, with Docker:

```bash
curl -o docker-compose.yml https://raw.githubusercontent.com/Flagsmith/flagsmith/main/docker-compose.yml
docker compose up -d
```

Open http://localhost:8000 and create an account, an organisation and a project. The official compose file already sets `EXPERIMENTATION_ENABLED`.

> The official compose file uses placeholder secrets. That's fine on your laptop, but change them before exposing it anywhere.

### 2. Set up the experiment in the dashboard (Development environment)

1. **Environment Settings → Warehouse → Flagsmith database → Enable.** This stores experiment events in Flagsmith's own Postgres. No ClickHouse or Kafka needed.
2. **Features → Create feature** `matchup_layout`:
   - control value `A`;
   - add a variation with value `B` (its key, e.g. `B`, is the label on the results page).
3. **Metrics → Create metric** `matchup_compared`, type **Occurrence**, **higher is better**. The "not received yet" warning is normal until the first event arrives.
4. Create the **experiment** only when your app is ready: it **starts immediately** and locks the flag.

### 3. Install

```bash
pip install streamlit-flagsmith
```

or with uv:

```bash
uv add streamlit-flagsmith
```

Requires Python 3.11+, Streamlit 1.67+ (for Components v2) and `flagsmith` 6.6+.

### 4. Configure

Create `.streamlit/secrets.toml` and keep it out of git:

```toml
[flagsmith]
environment_key = "ser.xxxxxxxx"            # Server-side key: Environment → SDK Keys
api_url = "http://localhost:8000/api/v1/"   # self-hosted; omit for Flagsmith Cloud
# events_url = "http://localhost:8000/api/" # optional, derived from api_url
```

Environment variables also work: `FLAGSMITH_ENVIRONMENT_KEY`, `FLAGSMITH_API_URL` and `FLAGSMITH_EVENTS_URL`. You can also pass the settings as arguments to `Experiment(...)`.

### 5. Use it

```python
import streamlit as st
from streamlit_flagsmith import Experiment

exp = Experiment("matchup_layout", events=["matchup_compared"])

if exp.variant == "B":
    st.success("Layout B: the new design")
else:
    st.info("Layout A: the current design")

if st.button("Compare"):
    exp.track("matchup_compared")
```

`examples/experiment_demo.py` is this page plus a debug panel:

```bash
streamlit run examples/experiment_demo.py
```

Open it in two browsers. Each gets its own ID and variant, and refreshing never changes it.

---

## API

### `Experiment(feature, *, control="A", events=None, identifier=None, environment_key=None, api_url=None, events_url=None)`

| Member | What it does |
|---|---|
| `exp.variant` | The flag value this visitor should see (e.g. `"A"` or `"B"`). The first read records the exposure. |
| `exp.track(event, value=None)` | Records a conversion for this visitor. Returns `True` if it was queued. |
| `exp.flush()` | Sends buffered events now instead of within about 10 s. Handy in demos. |
| `exp.visitor_id` | The ID used for flags and events (`None` only on a brand-new visitor's very first run). |
| `exp.in_experiment` | `True` if Flagsmith enrolled this visitor in a running experiment. |
| `exp.source` | `"flagsmith"`, `"fallback"` or `"no_visitor"`. Useful for debugging. |

- `events=[...]`: the conversion names this experiment may send; anything else raises `ValueError`.
- `identifier=`: pass your own user ID (e.g. from `st.user`) if your app has logins.

### `feature(name, *, default=None, traits=None, identifier=None, ...)`

A normal (non-experiment) flag for this visitor, for rollouts and segment targeting. It returns a `FeatureState` with `.enabled`, `.value` and `.source`, and is truthy when enabled. It uses the same visitor ID, settings, one-call-per-session caching and fallback as `Experiment`, but records no exposure.

### `browser_traits()`

`{"device": "mobile" | "tablet" | "desktop", "locale": "en-GB", "timezone": "Asia/Kolkata"}`, built from `st.context`. The device is a rough guess from the User-Agent; iPads on iPadOS 13+ present themselves as Macs, so they count as desktop. With remote evaluation, Flagsmith **stores traits on the identity**, so only send what you're happy to keep there.

### Targeting example: a compact view for mobile visitors

```python
from streamlit_flagsmith import browser_traits, feature

if feature("compact_matchup", traits=browser_traits()):
    compact_layout()
else:
    full_layout()
```

In Flagsmith:

1. Create the flag `compact_matchup`, **off** by default.
2. Create the segment `mobile_visitors` with the rule: trait `device` · Exactly Matches · `mobile`.
3. On the flag, add a **segment override** for `mobile_visitors`, Enabled.

Phones get the compact view and desktops don't. Switch the override off and everyone gets the full view, with no redeploy. To try it on a Mac, use Safari → Develop → **Responsive Design Mode** → pick an iPhone, then reload. That changes the User-Agent, not only the window size.

### `visitor_id()`

The stable anonymous ID on its own, if you want it for something else (analytics, your own flags).

---

## How Flagsmith is used

Flagsmith is the decision-maker and the scorekeeper. This package is the wiring that lets a Streamlit app use it correctly.

| Flagsmith feature | Role |
|---|---|
| **Multivariate flag** `matchup_layout` | Holds both versions: control `A` and variation `B`. |
| **Identities** | Each visitor's cookie ID is a Flagsmith identity. Flagsmith buckets it deterministically, so the same person always gets the same variation. |
| **Experiment** (traffic split) | 50/50 split, 100% rollout. `get_experiment_flag()` returns the variant and records a `$flag_exposure` event. |
| **Metric** `matchup_compared` | Occurrence, higher is better; fed by `track_event()` with the same identity. |
| **Warehouse: Flagsmith database** | Self-hosted event storage in Flagsmith's Postgres. |
| **Results page** | Bayesian verdict: chance to be best, lift, credible interval. |
| **Rolling out the winner** | The same flag serves `B` to everyone, with no code change or redeploy. |
| **Traits + segments** | `device` trait from the browser; segment `mobile_visitors` (`device` = `mobile`) turns on `compact_matchup` for phones through a segment override. |

### Real run (self-hosted)

I wired the package into one page of my own Streamlit app (see below), then created the experiment `matchup-layout-v1`:

- Real browser visits for the end-to-end check, plus **400 simulated visitors** from [`examples/simulate_traffic.py`](https://github.com/sduvvuri26/streamlit-flagsmith/blob/main/examples/simulate_traffic.py).
- The simulator uses the real SDK: real exposures and real conversion events. Only the visitors are pretend, with conversion rates set to 30% for A and 38% for B.
- **Flagsmith's verdict:** B beats A, **+39.3% lift, 98% chance to be best** (observed 42.2% vs 30.3%).
- **Rollout:** after ending the experiment, B is served to 100% of visitors through the same flag. I checked 100 new identities (all B) and fresh browser visitors (all saw layout B).

The two layouts being tested, on the same page with the same data. Layout B adds a row of one-click popular rivalries; the conversion is a visitor exploring a matchup other than the one they landed on.

![Layout A (control): the original Matchup page. Layout B (variant): the same page with a row of Popular rivalries buttons](https://raw.githubusercontent.com/sduvvuri26/streamlit-flagsmith/main/docs/images/layout-a-vs-b.png)

Flagsmith's verdict:

![Flagsmith's results page for matchup-layout-v1: 400 enrolled, Variant (layout B) wins with a 98% chance to be best and +39.3% lift](https://raw.githubusercontent.com/sduvvuri26/streamlit-flagsmith/main/docs/images/experiment-results.png)

*Flagsmith calls the versions **Control** (layout A) and **Variant** (layout B).*

> The traffic is **simulated**: the events are genuine, the people aren't. The app isn't public yet.

```bash
uv run python examples/simulate_traffic.py --visitors 400 --rate-a 0.30 --rate-b 0.38 --seed 7
```

### Gotcha: rolling out the winner on self-hosted Flagsmith 2.294.0

> **Fixed in Flagsmith v2.295.0** ([#9018](https://github.com/Flagsmith/flagsmith/pull/9018)): **End Experiment** now asks which version to serve and removes the experiment's override. The workaround below is only needed on v2.294.0 and earlier.

The docs say that ending an experiment freezes the results and unlocks the flag; then you update the flag so everyone gets the winner. When I did exactly that (variation `B` at 100% on the flag), **new visitors still split 50/50**.

The reason, from Flagsmith's source:
- Creating an experiment adds a hidden **system segment** (`experiment-<id>-rollout`) and a **segment override** holding the split.
- Segment overrides beat the flag's own value.
- Ending the experiment leaves that override in place, read-only in the dashboard. It's only cleaned up when a new experiment on the same flag starts.

What worked:

1. On the flag, go to **Segment Overrides → Create Feature-Specific Segment**, e.g. `rollout-winner`, with the rule `Identifier` · `% Split` · `100` (matches everyone).
2. Set its override to **Enabled**, variation `B` at **100%**, and save.
3. It lands *below* the experiment's override, and the dashboard won't drag it above a managed one. Reorder it with the API, using an admin organisation API key; the lower number wins:

   ```bash
   curl -X POST http://localhost:8000/api/v1/features/feature-segments/update-priorities/ \
     -H "Authorization: Api-Key $FLAGSMITH_ADMIN_KEY" -H "Content-Type: application/json" \
     -d '[{"id": <rollout-winner feature-segment id>, "priority": 0}, {"id": <experiment one>, "priority": 1}]'
   ```

Experimentation is in beta; this behaviour was fixed in v2.295.0 (see the note above).

### Segments in action

Beyond the A/B test, the same package does targeting. Here's the same Matchup page, one visit from a laptop and one from a phone. `browser_traits()` sends `device`, the `mobile_visitors` segment matches the phone, and `feature("compact_matchup")` comes back enabled only there: 3 rivalries instead of 6, and a "Compact view" label.

![Laptop (left) gets the full layout; phone (right) gets the compact layout](https://raw.githubusercontent.com/sduvvuri26/streamlit-flagsmith/main/docs/images/segments-laptop-vs-phone.png)

In Flagsmith, that's one segment override on the `compact_matchup` flag. No code change is needed to turn it on or off.

![The compact_matchup flag's Segment Overrides tab, with mobile_visitors enabled](https://raw.githubusercontent.com/sduvvuri26/streamlit-flagsmith/main/docs/images/segments-flagsmith.png)

The compact view is just one example. Target on any trait: `device`, `locale` and `timezone` from `browser_traits()`, or your own, e.g. `traits={**browser_traits(), "plan": "pro"}`, then create the matching segment in Flagsmith and put whatever you like inside the `if`.

---

## What's new vs. pre-existing (hackathon disclosure)

- **New during the hackathon (26–29 Nov 2026):** everything in this repository: the package, tests, examples and simulator.
- **Pre-existing:** my own cricket stats Streamlit app, used **only as the demo**. It's private, runs locally, and isn't part of this repo. The hackathon changes to it are on one page (the batter vs bowler "Matchup" page):
  - added `streamlit-flagsmith` as a dependency;
  - layout **B**: a new "Popular rivalries" row of one-click matchup buttons;
  - the conversion: a visitor explores a matchup other than the one they landed on (`exp.track("matchup_compared")`);
  - a **compact view for mobile visitors** (flag `compact_matchup` + segment `mobile_visitors`): 3 rivalries instead of 6, 3 stat tiles with the rest under "More stats", and the wide opponents table folded away.

  Layout A is the page as it was. The import is guarded, so the page still works without the package.

  The Flagsmith wiring on that page (excerpt from the private app):

  ```python
  try:
      from streamlit_flagsmith import Experiment, browser_traits, feature
  except ImportError:
      Experiment = feature = browser_traits = None

  exp = Experiment("matchup_layout", events=["matchup_compared"]) if Experiment else None
  layout_b = exp is not None and exp.variant == "B"  # reading the variant records the exposure
  compact = feature is not None and feature("compact_matchup", traits=browser_traits()).enabled

  if layout_b:
      st.markdown("**Popular rivalries**")
      ...  # one button per top pair: 3 on phones, 6 otherwise

  # Conversion: the visitor explored a pair other than the one they landed on (once per session).
  if exp is not None and pair != landing and not st.session_state.get("_matchup_explored"):
      st.session_state["_matchup_explored"] = exp.track("matchup_compared")
  ```

## Limitations

- **First-ever page load:** before the browser has replied with a new visitor's ID (a fraction of a second), the control is shown and nothing is recorded. The app then reruns with the ID.
- **Streamlit Community Cloud** strips cookies at its proxy, so the `st.context.cookies` fast path is empty there and every session uses the browser round trip. It should still work, but I haven't tested it there yet.
- **Cookies are per browser:** the same person on a phone and a laptop counts as two visitors (true of any cookie-based test). Pass `identifier=` if you have logins.
- **Clearing cookies** creates a new visitor.
- Experiments need **remote evaluation** (`get_experiment_flag`), which is Flagsmith's requirement for now.
- Experimentation is **beta** in Flagsmith; tested against v2.294.0 and `flagsmith` SDK 6.7.0.

## Development

```bash
uv sync
uv run pytest            # 36 tests: fake Flagsmith client + Streamlit AppTest
uv run streamlit run examples/visitor_id_demo.py
```

```
src/streamlit_flagsmith/
  _visitor.py      cookie visitor ID (Components v2 inline JS + st.context.cookies fast path)
  _experiment.py   Experiment: variant, exposure, conversions, fallback, self-hosted events
  _feature.py      feature(): plain flags for the visitor (rollouts, segment targeting)
  _traits.py       browser_traits(): device / locale / timezone from st.context
examples/          demo pages and the traffic simulator
tests/
```

## License

MIT
