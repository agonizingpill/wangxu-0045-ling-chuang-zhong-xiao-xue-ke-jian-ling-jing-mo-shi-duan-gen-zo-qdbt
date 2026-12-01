"""Classify quiet witnesses as reviewed missing bells only outside announced pauses."""
from domain.contracts import Heard
from domain.markov_transitions import estimate, fit
from domain.silence_calendar import covering


def scan(day, record, silence, history, setting, version):
    model = fit(history)
    results = []
    previous = "start"
    for slot in record:
        actual = slot["heard"]
        expected, samples, fallback = estimate(model, setting, slot["purpose"], previous)
        protected = covering(silence, slot["scheduled_minute"])
        if protected:
            flag = "announced_silence"
        elif actual is None:
            flag = "unobserved"
        elif actual == Heard.QUIET and samples >= 5 and expected["ring"] >= .68:
            flag = "suspected_missing"
        else:
            flag = "reviewed"
        results.append({
            **slot, "previous_state": previous, "probabilities": expected,
            "historical_samples": samples, "transition_scope": fallback,
            "finding": flag, "silence_references": protected})
        previous = actual or "unobserved"
    return {
        "method": "smoothed_categorical_markov", "day": day["code"], "timetable": day["timetable"],
        # Record the setting actually used, not whichever happens to be operative now.
        "probability_version": version, "smoothing": setting["smoothing"],
        "fallback_min": setting["fallback_min"],
        "matching_history_days": len(history), "history_sha256": model[2], "slots": results,
    }
