"""Saved investigation cases, kept in a local SQLite file on this computer.

A case holds the exact inputs, the result as computed by the server when it was saved, a status, notes,
passages quoted as evidence and a timeline written by the server. A closed case cannot be changed until it
is reopened. The file's layout is versioned (PRAGMA user_version); upgrading only adds tables.
"""

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

STATUSES = ("open", "in_review", "closed")
STATUS_NAMES = {"open": "Open", "in_review": "In review", "closed": "Closed"}
SUMMARY = ("id", "title", "company", "status", "risk_level", "fusion_percentile", "created_at", "updated_at")
SCHEMA_VERSION = 1
MAX_EVIDENCE = 200


class CaseClosed(Exception):
    pass


class DuplicateEvidence(Exception):
    pass


class EvidenceLimit(Exception):
    pass


def _migrate(con: sqlite3.Connection) -> None:
    """Version 1 adds evidence and the timeline. Existing case rows are not changed."""
    if con.execute("PRAGMA user_version").fetchone()[0] >= SCHEMA_VERSION:
        return
    con.execute("BEGIN IMMEDIATE")  # only one connection upgrades
    try:
        if con.execute("PRAGMA user_version").fetchone()[0] < SCHEMA_VERSION:
            con.execute("""CREATE TABLE IF NOT EXISTS case_evidence (
                id INTEGER PRIMARY KEY AUTOINCREMENT, case_id INTEGER NOT NULL, start INTEGER NOT NULL, "end" INTEGER NOT NULL,
                quote TEXT NOT NULL, text_sha256 TEXT NOT NULL, note TEXT NOT NULL, created_at TEXT NOT NULL,
                UNIQUE (case_id, start, "end"))""")
            con.execute("""CREATE TABLE IF NOT EXISTS case_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT, case_id INTEGER NOT NULL, kind TEXT NOT NULL, detail TEXT NOT NULL,
                at TEXT NOT NULL)""")
            # the one thing known about older cases is when they were created
            con.execute("""INSERT INTO case_events (case_id, kind, detail, at)
                SELECT id, 'created', 'Case saved before the timeline was introduced; later changes before then are not recorded.',
                       created_at FROM cases""")
            con.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        con.commit()
    except Exception:
        con.rollback()
        raise


@contextmanager
def _db(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=10)
    try:
        con.row_factory = sqlite3.Row
        with con:
            con.execute("""CREATE TABLE IF NOT EXISTS cases (
                id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, company TEXT NOT NULL, status TEXT NOT NULL,
                notes TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, risk_level TEXT NOT NULL,
                fusion_percentile REAL NOT NULL, request TEXT NOT NULL, snapshot TEXT NOT NULL)""")
        _migrate(con)
        with con:  # commits on success, rolls back on error
            yield con
    finally:
        con.close()


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _full(row: sqlite3.Row) -> dict:
    out = dict(row)
    out["request"], out["snapshot"] = json.loads(out["request"]), json.loads(out["snapshot"])
    return out


def _log(con: sqlite3.Connection, case_id: int, kind: str, detail: str, at: str) -> None:
    con.execute("INSERT INTO case_events (case_id, kind, detail, at) VALUES (?, ?, ?, ?)", (case_id, kind, detail, at))


def listing(path: Path, text_sha256: str | None = None) -> list[dict]:
    """Case summaries, newest change first; optionally only the cases built on one exact filing text."""
    if not path.exists():
        return []
    with _db(path) as con:
        rows = con.execute(f"SELECT {', '.join(SUMMARY)}, request FROM cases ORDER BY updated_at DESC, id DESC").fetchall()
    out = []
    for row in rows:
        case = dict(row)
        text = json.loads(case.pop("request")).get("mda_text", "")
        if text_sha256 is None or hashlib.sha256(text.encode()).hexdigest() == text_sha256:
            out.append(case)
    return out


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
        _log(con, cur.lastrowid, "created", f"Case created: {title}", now)
        _log(con, cur.lastrowid, "analyzed",
             f"Filing analyzed: {snapshot['risk_level']} risk rank, model {snapshot.get('model_version', 'not recorded')}", now)
        if notes:
            _log(con, cur.lastrowid, "notes", "Notes written", now)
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
            now = edits["updated_at"] = _now()
            con.execute(f"UPDATE cases SET {', '.join(f'{k} = ?' for k in edits)} WHERE id = ?", (*edits.values(), case_id))
            if "title" in edits:
                _log(con, case_id, "title", f"Title changed to: {edits['title']}", now)
            if "notes" in edits:
                _log(con, case_id, "notes", "Notes edited", now)
            if "status" in edits:
                _log(con, case_id, "status", f"Status changed from {STATUS_NAMES[row['status']]} to {STATUS_NAMES[edits['status']]}", now)
        row = con.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
    return _full(row)


def delete(path: Path, case_id: int) -> bool:
    if not path.exists():
        return False
    with _db(path) as con:
        con.execute("BEGIN IMMEDIATE")
        con.execute("DELETE FROM case_evidence WHERE case_id = ?", (case_id,))
        con.execute("DELETE FROM case_events WHERE case_id = ?", (case_id,))
        return con.execute("DELETE FROM cases WHERE id = ?", (case_id,)).rowcount == 1


def evidence(path: Path, case_id: int) -> list[dict]:
    """The quoted passages of a case, in the order they appear in the text."""
    if not path.exists():
        return []
    with _db(path) as con:
        rows = con.execute('SELECT * FROM case_evidence WHERE case_id = ? ORDER BY start, "end"', (case_id,)).fetchall()
    return [dict(r) for r in rows]


def events(path: Path, case_id: int) -> list[dict]:
    """The timeline, oldest first."""
    if not path.exists():
        return []
    with _db(path) as con:
        rows = con.execute("SELECT id, kind, detail, at FROM case_events WHERE case_id = ? ORDER BY id", (case_id,)).fetchall()
    return [dict(r) for r in rows]


def _open_case(con: sqlite3.Connection, case_id: int) -> bool:
    """True when the case exists and may be changed; raises CaseClosed when it is closed."""
    row = con.execute("SELECT status FROM cases WHERE id = ?", (case_id,)).fetchone()
    if row is not None and row["status"] == "closed":
        raise CaseClosed
    return row is not None


def _touch(con: sqlite3.Connection, case_id: int, kind: str, detail: str, at: str) -> None:
    con.execute("UPDATE cases SET updated_at = ? WHERE id = ?", (at, case_id))
    _log(con, case_id, kind, detail, at)


def add_evidence(path: Path, case_id: int, start: int, end: int, quote: str, text_sha256: str, note: str) -> dict | None:
    """Store a passage. The caller must have cut `quote` from the case's own text at start..end."""
    if not path.exists():
        return None
    now = _now()
    with _db(path) as con:
        con.execute("BEGIN IMMEDIATE")
        if not _open_case(con, case_id):
            return None
        if con.execute("SELECT COUNT(*) FROM case_evidence WHERE case_id = ?", (case_id,)).fetchone()[0] >= MAX_EVIDENCE:
            raise EvidenceLimit
        try:
            cur = con.execute('INSERT INTO case_evidence (case_id, start, "end", quote, text_sha256, note, created_at) '
                              "VALUES (?, ?, ?, ?, ?, ?, ?)", (case_id, start, end, quote, text_sha256, note, now))
        except sqlite3.IntegrityError:
            raise DuplicateEvidence from None
        _touch(con, case_id, "evidence_added", f"Evidence added: characters {start}-{end}", now)
        row = con.execute("SELECT * FROM case_evidence WHERE id = ?", (cur.lastrowid,)).fetchone()
    return dict(row)


def update_evidence(path: Path, case_id: int, evidence_id: int, note: str) -> dict | None:
    if not path.exists():
        return None
    with _db(path) as con:
        con.execute("BEGIN IMMEDIATE")
        if not _open_case(con, case_id):
            return None
        row = con.execute("SELECT * FROM case_evidence WHERE id = ? AND case_id = ?", (evidence_id, case_id)).fetchone()
        if row is None:
            return None
        if note != row["note"]:
            con.execute("UPDATE case_evidence SET note = ? WHERE id = ?", (note, evidence_id))
            _touch(con, case_id, "evidence_note", f"Note on characters {row['start']}-{row['end']} edited", _now())
        row = con.execute("SELECT * FROM case_evidence WHERE id = ?", (evidence_id,)).fetchone()
    return dict(row)


def remove_evidence(path: Path, case_id: int, evidence_id: int) -> bool:
    if not path.exists():
        return False
    with _db(path) as con:
        con.execute("BEGIN IMMEDIATE")
        if not _open_case(con, case_id):
            return False
        row = con.execute("SELECT * FROM case_evidence WHERE id = ? AND case_id = ?", (evidence_id, case_id)).fetchone()
        if row is None:
            return False
        con.execute("DELETE FROM case_evidence WHERE id = ?", (evidence_id,))
        _touch(con, case_id, "evidence_removed", f"Evidence removed: characters {row['start']}-{row['end']}", _now())
    return True


def record_report(path: Path, case_id: int) -> None:
    """Note on the timeline that a report was produced. Allowed on closed cases; it changes nothing else."""
    with _db(path) as con:
        _log(con, case_id, "report", "Report generated", _now())
