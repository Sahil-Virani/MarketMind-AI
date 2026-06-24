import json
import os
import sqlite3
from datetime import datetime

_DB_PATH = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "marketmind.db"))


def _conn() -> sqlite3.Connection:
    return sqlite3.connect(_DB_PATH)


def init_db() -> None:
    with _conn() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS memo_history (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                ticker       TEXT NOT NULL,
                generated_at TEXT NOT NULL,
                memo         TEXT NOT NULL,
                created_at   TEXT DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS research_history (
                id                     INTEGER PRIMARY KEY AUTOINCREMENT,
                question               TEXT NOT NULL,
                generated_at           TEXT NOT NULL,
                report                 TEXT NOT NULL,
                research_trace_json    TEXT NOT NULL,
                final_confidence_score INTEGER,
                created_at             TEXT DEFAULT (datetime('now'))
            );
        """)


def _to_iso(value: datetime | str) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    return value


def save_memo(ticker: str, generated_at: datetime | str, memo: str) -> None:
    try:
        with _conn() as db:
            db.execute(
                "INSERT INTO memo_history (ticker, generated_at, memo) VALUES (?, ?, ?)",
                (ticker, _to_iso(generated_at), memo),
            )
    except Exception:
        pass


def get_memo_history() -> list[dict]:
    with _conn() as db:
        db.row_factory = sqlite3.Row
        rows = db.execute(
            "SELECT id, ticker, generated_at, substr(memo, 1, 200) AS preview "
            "FROM memo_history ORDER BY id DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def get_memo_by_id(id_: int) -> dict | None:
    with _conn() as db:
        db.row_factory = sqlite3.Row
        row = db.execute(
            "SELECT id, ticker, generated_at, memo FROM memo_history WHERE id = ?", (id_,)
        ).fetchone()
    return dict(row) if row else None


def save_research(
    question: str,
    generated_at: datetime | str,
    report: str,
    research_trace: dict,
) -> None:
    try:
        score = None
        fc = research_trace.get("final_confidence")
        if isinstance(fc, dict):
            score = fc.get("confidence_score")
        with _conn() as db:
            db.execute(
                "INSERT INTO research_history "
                "(question, generated_at, report, research_trace_json, final_confidence_score) "
                "VALUES (?, ?, ?, ?, ?)",
                (question, _to_iso(generated_at), report, json.dumps(research_trace), score),
            )
    except Exception:
        pass


def get_research_history() -> list[dict]:
    with _conn() as db:
        db.row_factory = sqlite3.Row
        rows = db.execute(
            "SELECT id, question, generated_at, final_confidence_score "
            "FROM research_history ORDER BY id DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def get_research_by_id(id_: int) -> dict | None:
    with _conn() as db:
        db.row_factory = sqlite3.Row
        row = db.execute(
            "SELECT id, question, generated_at, report, research_trace_json, final_confidence_score "
            "FROM research_history WHERE id = ?",
            (id_,),
        ).fetchone()
    if not row:
        return None
    r = dict(row)
    r["research_trace"] = json.loads(r.pop("research_trace_json"))
    return r
