"""Saved investigation cases, kept in a local SQLite file on this computer.

A case holds the exact inputs, the result as computed by the server when it was saved, a status and notes.
A closed case cannot be edited until it is reopened.
"""

import json
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

STATUSES = ("open", "in_review", "closed")
SUMMARY = ("id", "title", "company", "status", "risk_level", "fusion_percentile", "created_at", "updated_at")


class CaseClosed(Exception):
    pass


@contextmanager
def _db(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=10)
    try:
        con.row_factory = sqlite3.Row
        with con:  # commits on success, rolls back on error
            con.execute("""CREATE TABLE IF NOT EXISTS cases (
                id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, company TEXT NOT NULL, status TEXT NOT NULL,
                notes TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, risk_level TEXT NOT NULL,
                fusion_percentile REAL NOT NULL, request TEXT NOT NULL, snapshot TEXT NOT NULL)""")
            yield con
    finally:
        con.close()


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _full(row: sqlite3.Row) -> dict:
    out = dict(row)
    out["request"], out["snapshot"] = json.loads(out["request"]), json.loads(out["snapshot"])
    return out


def listing(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with _db(path) as con:
        rows = con.execute(f"SELECT {', '.join(SUMMARY)} FROM cases ORDER BY updated_at DESC, id DESC").fetchall()
    return [dict(r) for r in rows]


def get(path: Path, case_id: int) -> dict | None:
    if not path.exists():
        return None
    with _db(path) as con:
        row = con.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
    return None if row is None else _full(row)


def create(path: Path, title: str, company: str, notes: str, request: dict, snapshot: dict) -> dict:
    now = _now()
    with _db(path) as con:
        cur = con.execute(
            "INSERT INTO cases (title, company, status, notes, created_at, updated_at, risk_level, fusion_percentile, request, snapshot) "
            "VALUES (?, ?, 'open', ?, ?, ?, ?, ?, ?, ?)",
            (title, company, notes, now, now, snapshot["risk_level"], snapshot["fusion_percentile"], json.dumps(request), json.dumps(snapshot)))
        row = con.execute("SELECT * FROM cases WHERE id = ?", (cur.lastrowid,)).fetchone()
    return _full(row)


def update(path: Path, case_id: int, changes: dict) -> dict | None:
    """Apply title, notes and status changes. Raises CaseClosed for an edit that does not reopen a closed case."""
    if not path.exists():
        return None
    with _db(path) as con:
        con.execute("BEGIN IMMEDIATE")  # the closed check and the write happen together
        row = con.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
        if row is None:
            return None
        edits = {k: v for k, v in changes.items() if k in ("title", "notes", "status") and v is not None and v != row[k]}
        if row["status"] == "closed" and edits and "status" not in edits:
            raise CaseClosed
        if edits:
            edits["updated_at"] = _now()
            con.execute(f"UPDATE cases SET {', '.join(f'{k} = ?' for k in edits)} WHERE id = ?", (*edits.values(), case_id))
        row = con.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
    return _full(row)


def delete(path: Path, case_id: int) -> bool:
    if not path.exists():
        return False
    with _db(path) as con:
        return con.execute("DELETE FROM cases WHERE id = ?", (case_id,)).rowcount == 1
