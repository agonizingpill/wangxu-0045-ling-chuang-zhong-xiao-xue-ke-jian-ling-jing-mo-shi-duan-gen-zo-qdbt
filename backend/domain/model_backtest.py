"""Score a candidate smoothing setting against the operative one on the same archived hearings."""
from core.errors import DomainError
from domain.markov_transitions import MIN_DAYS, estimate, fit
from domain.probability_versions import decode, find, normalise, operative
from domain.silence_calendar import covering, windows
from domain.timetable_slots import timeline
from domain.transition_archive import per_kind, sequences

KINDS = ("regular", "short")
MIN_EVALUATED_DAYS = MIN_DAYS + 1


def score_day(conn, record, sample, setting):
    """Walk one archived day with only earlier same-kind days from the pinned sample."""
    history = sequences(conn, record, sample)
    if len(history) < MIN_DAYS:
        return None
    model = fit(history)
    protected = windows(conn, record["code"])
    previous = "start"
    errors = []
    for slot in timeline(conn, record):
        expected, _samples, _scope = estimate(model, setting, slot["purpose"], previous)
        actual = slot["heard"]
        if not covering(protected, slot["scheduled_minute"]) and actual is not None:
            errors.append((expected["ring"] - (1.0 if actual == "ring" else 0.0)) ** 2)
        previous = actual or "unobserved"
    if not errors:
        return None
    return sum(errors), len(errors)


def score_kind(conn, campus, day_kind, sample, setting):
    squares, predictions, days = 0.0, 0, 0
    for record in per_kind(conn, campus, day_kind, sample):
        outcome = score_day(conn, record, sample, setting)
        if outcome is not None:
            squares += outcome[0]
            predictions += outcome[1]
            days += 1
    if days < MIN_EVALUATED_DAYS:
        return {"days": days, "predictions": predictions, "mean_squared_error": None,
                "reason": f"needs {MIN_EVALUATED_DAYS} archived {day_kind} days, has {days}"}
    return {"days": days, "predictions": predictions,
            "mean_squared_error": round(squares / predictions, 6)}


def decide(version_code, operative_code, sample_days, report):
    """A switch needs both day kinds scored, and neither of them allowed to get worse."""
    # Every campus must be scorable on both day kinds before any comparison counts.
    comparable = bool(report) and all(
        entry["candidate"]["mean_squared_error"] is not None
        and entry["operative"]["mean_squared_error"] is not None for entry in report
    )
    never_risen = comparable and all(
        entry["candidate"]["mean_squared_error"] <= entry["operative"]["mean_squared_error"]
        for entry in report
    )
    return {
        "candidate": version_code, "operative": operative_code, "accepted": never_risen,
        "both_day_kinds_comparable": comparable, "no_kind_worse": never_risen,
        "sample_days": sample_days, "scores": report,
    }


def scores(conn, version_code):
    """Compare candidate and operative on the candidate's pinned intake sample."""
    candidate_row = find(conn, version_code)
    candidate = normalise(candidate_row["params"])
    sample = candidate_row["sample"]
    if not candidate_row["campus"]:
        raise DomainError(409, "Candidate has no campus to score against")
    reference_row = operative(conn)
    reference = decode(reference_row)["params"]
    report = []
    for day_kind in KINDS:
        report.append({
            "campus": candidate_row["campus"], "day_kind": day_kind,
            "candidate": score_kind(conn, candidate_row["campus"], day_kind, sample, candidate),
            "operative": score_kind(conn, candidate_row["campus"], day_kind, sample, reference),
        })
    return decide(version_code, reference_row["code"], len(sample), report)
