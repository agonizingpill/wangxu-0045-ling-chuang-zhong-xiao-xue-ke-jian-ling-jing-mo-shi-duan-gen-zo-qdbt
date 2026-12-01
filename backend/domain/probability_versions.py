"""Registered smoothing variants of the bell transition model and their operative state."""
from core.errors import DomainError
from psycopg.types.json import Jsonb

SWITCH_LOCK = 884302


def lock_switch(conn):
    """Serialise scoring and acceptance so a comparison cannot straddle a version switch."""
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (SWITCH_LOCK,))


def normalise(raw):
    """Validate smoothing parameters carried by a registered or queued version."""
    try:
        smoothing = float(raw["smoothing"])
        fallback_min = int(raw["fallback_min"])
    except (KeyError, TypeError, ValueError):
        raise DomainError(500, "Probability version parameters are invalid") from None
    if smoothing <= 0 or fallback_min < 0:
        raise DomainError(500, "Probability version parameters are invalid")
    return {"smoothing": smoothing, "fallback_min": fallback_min}


def decode(row):
    return {"code": row["code"], "params": normalise(row["params"]), "sample": row["sample"],
            "campus": row["campus"]}


def operative(conn, *, lock=False):
    query = "SELECT * FROM probability_versions WHERE is_active"
    if lock:
        query += " FOR UPDATE"
    row = conn.execute(query).fetchone()
    if row is None:
        raise DomainError(409, "No operative probability version is registered")
    return row


def find(conn, code, *, lock=False):
    query = "SELECT * FROM probability_versions WHERE code=%s"
    if lock:
        query += " FOR UPDATE"
    row = conn.execute(query, (code,)).fetchone()
    if row is None:
        raise DomainError(404, "Probability version not found")
    return row


def catalogue(conn):
    rows = conn.execute(
        "SELECT code,params,sample,campus,is_active,registered_by,registered_at,accepted_by,accepted_at "
        "FROM probability_versions ORDER BY code"
    ).fetchall()
    return [
        {**decode(row), "is_active": row["is_active"],
         "registered_by": row["registered_by"],
         "registered_at": row["registered_at"], "accepted_by": row["accepted_by"],
         "accepted_at": row["accepted_at"]}
        for row in rows
    ]


def register(conn, body, actor, sample, campus):
    setting = normalise(body.params.model_dump())
    refs = [code for code in sample if conn.execute(
        "SELECT 1 FROM bell_days WHERE code=%s", (code,)
    ).fetchone()]
    if len(refs) != len(sample):
        raise DomainError(409, "Pinned archived hearings are no longer registered")
    conn.execute(
        "INSERT INTO probability_versions(code,params,sample,campus,registered_by) "
        "VALUES(%s,%s,%s,%s,%s)",
        (body.code, Jsonb(setting), Jsonb(sample), campus, actor),
    )
    return decode(find(conn, body.code))


def activate(conn, code, actor):
    """Make a backtested candidate operative and report what it replaces."""
    lock_switch(conn)
    reference = operative(conn)
    candidate = find(conn, code)
    if candidate["is_active"]:
        raise DomainError(409, "This probability version is already operative")
    row = conn.execute(
        "SELECT id,operative FROM model_backtests WHERE candidate=%s AND accepted "
        "ORDER BY id DESC LIMIT 1", (code,),
    ).fetchone()
    if row is None:
        raise DomainError(409, "A passing backtest of this candidate is required before acceptance")
    # Only a comparison made against the version now in use can justify the switch.
    if row["operative"] != reference["code"]:
        raise DomainError(409, "Backtest was scored against a version no longer operative; re-run it")
    conn.execute("UPDATE probability_versions SET is_active=false WHERE code=%s", (reference["code"],))
    switched = conn.execute(
        "UPDATE probability_versions SET is_active=true,accepted_by=%s,accepted_at=now() "
        "WHERE code=%s RETURNING *", (actor, code),
    ).fetchone()
    conn.execute(
        "INSERT INTO model_acceptances(previous,accepted,backtest,approved_by) VALUES(%s,%s,%s,%s)",
        (reference["code"], code, row["id"], actor),
    )
    return {"operative": switched["code"], "previous": reference["code"],
            "comparison_operative": row["operative"], "backtest": row["id"]}
