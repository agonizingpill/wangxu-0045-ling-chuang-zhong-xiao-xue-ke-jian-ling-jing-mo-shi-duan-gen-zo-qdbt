"""Read historical sequences for only the target campus and day kind."""
from core.errors import DomainError
from domain.school_calendar import editable
from domain.silence_calendar import covering, windows
from domain.timetable_slots import timeline

CAPACITY = 90


def archive(conn, code):
    record = editable(conn, code)
    current = timeline(conn, record)
    if not current or any(row["heard"] is None for row in current):
        raise DomainError(409, "Before archiving, each timetable slot needs a listening witness")
    pending = conn.execute(
        """
        SELECT 1 FROM timetable_requests r LEFT JOIN approved_requests a ON a.request=r.reference
        WHERE r.day_code=%s AND a.request IS NULL LIMIT 1
        """, (code,),
    ).fetchone()
    if pending:
        raise DomainError(409, "A timing request is still pending for this day")
    return conn.execute(
        "UPDATE bell_days SET historical=true WHERE code=%s RETURNING *", (code,),
    ).fetchone()


def intake(conn, campus):
    """Freeze the archived same-campus records a candidate will be scored on."""
    return [row["code"] for row in conn.execute(
        """
        SELECT d.code FROM bell_days d JOIN bell_timetables t ON t.code=d.timetable
        WHERE d.historical AND t.campus=%s ORDER BY d.held_on,d.code
        """, (campus,),
    ).fetchall()]


def per_kind(conn, campus, day_kind, sample):
    """Archived sample days of one campus day type, newest first."""
    return conn.execute(
        """
        SELECT d.*,t.campus,t.day_kind FROM bell_days d JOIN bell_timetables t ON t.code=d.timetable
        WHERE d.historical AND d.code=ANY(%s) AND t.campus=%s AND t.day_kind=%s
        ORDER BY d.held_on DESC,d.code DESC
        """, (sample, campus, day_kind),
    ).fetchall()


def sequences(conn, day, sample=None):
    """Earlier same-day-kind hearings, optionally restricted to a pinned sample."""
    if sample is None:
        earlier = conn.execute(
            """
            SELECT d.code FROM bell_days d JOIN bell_timetables t ON t.code=d.timetable
            WHERE d.historical AND d.held_on<%s AND t.campus=%s AND t.day_kind=%s
            ORDER BY d.held_on DESC,d.code DESC LIMIT %s
            """, (day["held_on"], day["campus"], day["day_kind"], CAPACITY),
        ).fetchall()
    else:
        earlier = conn.execute(
            """
            SELECT d.code FROM bell_days d JOIN bell_timetables t ON t.code=d.timetable
            WHERE d.historical AND d.code=ANY(%s) AND d.held_on<%s
            AND t.campus=%s AND t.day_kind=%s
            ORDER BY d.held_on DESC,d.code DESC LIMIT %s
            """, (sample, day["held_on"], day["campus"], day["day_kind"], CAPACITY),
        ).fetchall()
    history = []
    for reference in earlier:
        protected = windows(conn, reference["code"])
        history.append([
            {**row, "heard": None} if covering(protected, row["scheduled_minute"]) else row
            for row in timeline(conn, reference)
        ])
    return history
