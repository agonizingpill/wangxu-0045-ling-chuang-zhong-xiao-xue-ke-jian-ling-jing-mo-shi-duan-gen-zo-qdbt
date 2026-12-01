"""Estimate a smoothed next-heard category conditional on prior state and slot purpose."""
from collections import Counter, defaultdict
from hashlib import sha256
import json

from core.errors import DomainError
from domain.contracts import Heard

MIN_DAYS = 6


def fit(series):
    state_counts = defaultdict(Counter)
    purpose_counts = defaultdict(Counter)
    for timeline in series:
        previous = "start"
        for window in timeline:
            heard = window["heard"]
            if heard is not None:
                purpose_counts[window["purpose"]][heard] += 1
                state_counts[(window["purpose"], previous)][heard] += 1
            previous = heard or "unobserved"
    if len(series) < MIN_DAYS:
        raise DomainError(409, "Bell transition history needs six earlier days of this campus day type")
    return state_counts, purpose_counts, sha256(
        json.dumps(series, sort_keys=True, default=str).encode()
    ).hexdigest()


def estimate(model, setting, purpose, previous):
    local, pooled, _ = model
    counts = local[purpose, previous]
    source = "conditional"
    if sum(counts.values()) < setting["fallback_min"]:
        counts = pooled[purpose]
        source = "purpose_fallback"
    total = sum(counts.values())
    smoothing = setting["smoothing"]
    probs = {
        state.value: round((smoothing + counts[state.value]) / (total + smoothing * len(Heard)), 6)
        for state in Heard
    }
    return probs, total, source
