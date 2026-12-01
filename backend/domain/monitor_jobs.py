"""Run the campus listening review asynchronously against the operative day schedule."""
from core.jobs import enqueue
from domain.missing_bells import scan
from domain.school_calendar import editable
from domain.silence_calendar import windows
from domain.probability_versions import normalise, operative
from domain.timetable_slots import timeline
from domain.transition_archive import sequences


def submit(conn, code):
    editable(conn, code)
    version = operative(conn, lock=True)
    setting = normalise(version["params"])
    name = version["code"]
    # The review must finish on the setting that was operative when it was queued.
    job = enqueue(conn, "review_school_bells", {
        "day": code,
        "probability_version": name,
        "setting": setting,
    })
    return {**job, "probability_version": name}


def review(conn, code, setting, version):
    day = editable(conn, code)
    return scan(day, timeline(conn, day), windows(conn, code),
                sequences(conn, day), setting, version)
