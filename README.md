# streamlit-flagsmith

Run Flagsmith A/B tests (Experimentation) in Streamlit apps, correctly.

> Work in progress, built for the Toggle Wars hackathon (Flagsmith, Track 03: Build on Open Source Flagsmith).

## The problem

A Flagsmith experiment needs a stable identifier per visitor. In Streamlit:

- the whole script reruns on every click,
- `st.session_state` is lost on refresh and in new tabs,
- Python can read cookies (`st.context.cookies`) but cannot write them.

So the obvious code gives one person a new ID on refresh, and they can flip between variants A and B, which silently ruins the test.

## What's here so far

`visitor_id()`: a stable, anonymous visitor ID stored in a first-party cookie (`sf_visitor_id`, 1 year, `SameSite=Lax`).

- **Return visits** (refresh, new tab, next day): read straight from `st.context.cookies` on the first run, with no wait.
- **First-ever visit:** a tiny Streamlit Components v2 element (inline JS, no iframe, no build step) creates the ID, writes the cookie and sends it back to Python. Until then `visitor_id()` returns `None`.

```python
from streamlit_flagsmith import visitor_id

vid = visitor_id()   # None only on a brand-new visitor's very first run
```

Generic Streamlit cookie libraries exist. The point of this package is the Flagsmith experiment flow built on top of the ID (coming next: an `Experiment` helper for variants, exposures and conversions).

## Try it

```bash
uv run streamlit run examples/visitor_id_demo.py
```

Click, refresh, open a new tab: the ID stays the same.

## License

MIT
