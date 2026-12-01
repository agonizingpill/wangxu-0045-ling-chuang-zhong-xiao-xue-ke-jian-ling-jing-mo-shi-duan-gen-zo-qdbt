"""Register probability versions, score candidates and accept one with a pinned comparison."""
from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from core.errors import DomainError
from domain import model_backtest
from domain.contracts import VersionInput
from domain.probability_versions import activate, catalogue, find, lock_switch, operative, register
from domain.transition_archive import intake

router = APIRouter(tags=["概率平滑版本"])


@router.get("/probability-versions")
def versions(_actor=Depends(allow())):
    with transaction() as conn:
        return {"operative": operative(conn)["code"], "versions": catalogue(conn)}


@router.post("/probability-versions", status_code=201)
def add(body: VersionInput, actor=Depends(allow("admin"))):
    with transaction() as conn:
        campus = conn.execute("SELECT code FROM school_campuses ORDER BY code LIMIT 1").fetchone()
        if campus is None:
            raise DomainError(409, "No campus is registered")
        existing = conn.execute("SELECT 1 FROM probability_versions WHERE code=%s", (body.code,)).fetchone()
        if existing:
            raise DomainError(409, "Probability version already exists")
        sample = intake(conn, campus["code"])
        if not sample:
            raise DomainError(409, "No archived hearings are available to pin the candidate to")
        return register(conn, body, actor["username"], sample, campus["code"])


@router.post("/probability-versions/{code}/backtest", status_code=201)
def backtest(code: str, actor=Depends(allow("admin"))):
    with transaction() as conn:
        # Freeze the operative version while scoring, so the recorded comparison stays true.
        lock_switch(conn)
        operative(conn)
        candidate = find(conn, code)
        if candidate["is_active"]:
            raise DomainError(409, "The operative version cannot be scored against itself")
        if not candidate["sample"]:
            raise DomainError(409, "Candidate has no pinned archived hearings to score")
        report = model_backtest.scores(conn, code)
        row = conn.execute(
            "INSERT INTO model_backtests(candidate,operative,accepted,report,run_by) "
            "VALUES(%s,%s,%s,%s,%s) RETURNING id,ran_at",
            (code, report["operative"], report["accepted"], report, actor["username"]),
        ).fetchone()
        return {**report, "backtest": row["id"], "ran_at": row["ran_at"]}


@router.post("/probability-versions/{code}/acceptance", status_code=201)
def accept(code: str, actor=Depends(allow("admin"))):
    with transaction() as conn:
        return activate(conn, code, actor["username"])
