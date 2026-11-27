"""Simulate visitors for a Flagsmith experiment (for demos and testing only).

Each simulated visitor gets a random ID, asks Flagsmith for its variant (which
records an exposure, exactly like a real page view), then converts with a
probability that depends on the variant. The events are real; the visitors
are not, so say so wherever you show the results.

Usage:
    uv run python examples/simulate_traffic.py --visitors 400 --rate-a 0.30 --rate-b 0.38

Reads the key and API URL from .streamlit/secrets.toml ([flagsmith]) or the
FLAGSMITH_ENVIRONMENT_KEY / FLAGSMITH_API_URL environment variables.
"""

from __future__ import annotations

import argparse
import os
import random
import tomllib
import uuid
from collections import Counter
from pathlib import Path

from flagsmith import Flagsmith
from flagsmith.analytics import EventProcessorConfig
from flagsmith.models import Flag

from streamlit_flagsmith import events_url_for


def _settings() -> tuple[str, str]:
    secrets = Path(".streamlit/secrets.toml")
    section = tomllib.loads(secrets.read_text()).get("flagsmith", {}) if secrets.exists() else {}
    key = section.get("environment_key") or os.environ.get("FLAGSMITH_ENVIRONMENT_KEY")
    api = section.get("api_url") or os.environ.get("FLAGSMITH_API_URL")
    if not key or not api:
        raise SystemExit("Set environment_key and api_url in .streamlit/secrets.toml")
    return key, api


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--feature", default="matchup_layout")
    parser.add_argument("--event", default="matchup_compared")
    parser.add_argument("--visitors", type=int, default=400)
    parser.add_argument("--rate-a", type=float, default=0.30, help="conversion rate for A")
    parser.add_argument("--rate-b", type=float, default=0.38, help="conversion rate for B")
    parser.add_argument("--seed", type=int, default=None, help="for repeatable runs")
    args = parser.parse_args()

    rng = random.Random(args.seed)
    key, api = _settings()
    events_url = events_url_for(api)
    client = Flagsmith(
        environment_key=key,
        api_url=api,
        enable_events=True,
        event_processor_config=EventProcessorConfig(events_api_url=events_url)
        if events_url
        else None,
    )
    rates = {"A": args.rate_a, "B": args.rate_b}
    seen: Counter[str] = Counter()
    converted: Counter[str] = Counter()
    enrolled = 0

    try:
        for i in range(args.visitors):
            visitor = f"sim-{uuid.UUID(int=rng.getrandbits(128)).hex}"
            flag = client.get_experiment_flag(args.feature, identifier=visitor)
            variant = flag.value if isinstance(flag, Flag) and flag.enabled else "A"
            seen[variant] += 1
            if isinstance(flag, Flag) and flag.experiment and flag.experiment.in_experiment:
                enrolled += 1
            if rng.random() < rates.get(variant, args.rate_a):
                client.track_event(args.event, identifier=visitor)
                converted[variant] += 1
            if (i + 1) % 100 == 0:
                print(f"  {i + 1} visitors...")
    finally:
        client.close()  # sends whatever is still buffered

    print(f"\nEnrolled in a running experiment: {enrolled}/{args.visitors}")
    for variant in sorted(seen):
        n, c = seen[variant], converted[variant]
        print(f"  {variant}: {n} visitors, {c} converted ({c / n:.0%})")
    if enrolled == 0:
        print("\nNo exposures were recorded: is an experiment running on this flag?")


if __name__ == "__main__":
    main()
