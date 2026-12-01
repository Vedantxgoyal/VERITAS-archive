"""What the running API can truthfully say about itself: request timings, server errors and which parts exist."""

import sqlite3
import statistics
from collections import deque
from datetime import UTC, datetime
from pathlib import Path

# polled by the interface itself, so they would drown the figures
UNTIMED = ("/system", "/health")


class Requests:
    """The most recent requests, in memory only. Routes are templates, so no identifiers or content are kept."""

    def __init__(self, keep: int = 500) -> None:
        self.recent: deque = deque(maxlen=keep)
        self.errors: deque = deque(maxlen=10)

    def add(self, route: str, method: str, status: int, ms: float) -> None:
        if status >= 500:
            self.errors.append({"at": datetime.now(UTC).isoformat(timespec="seconds"), "method": method, "route": route, "status": status})
        if route not in UNTIMED:
            self.recent.append((route, status, ms))

    def summary(self) -> dict:
        def timing(values: list[float]) -> dict:
            ordered = sorted(values)
            return {"count": len(ordered), "median_ms": round(statistics.median(ordered), 1),
                    "p95_ms": round(ordered[max(0, -(-95 * len(ordered) // 100) - 1)], 1), "max_ms": round(ordered[-1], 1)}

        by_route: dict[str, list[float]] = {}
        for route, _, ms in self.recent:
            by_route.setdefault(route, []).append(ms)
        return {
            "overall": timing([ms for _, _, ms in self.recent]) if self.recent else None,
            "routes": [{"route": r, **timing(v)} for r, v in sorted(by_route.items())],
            "refused": sum(400 <= status < 500 for _, status, _ in self.recent),
            "server_errors": list(reversed(self.errors)),
        }


def component(name: str, status: str, detail: str) -> dict:
    """status: ok, unavailable, not_connected or not_implemented."""
    return {"name": name, "status": status, "detail": detail}


def case_storage(path: Path) -> dict:
    """Checks the case file without creating or upgrading it."""
    name = "Case storage (SQLite)"
    if not path.exists():
        return component(name, "ok", "No case saved yet; the file is created on the first save.")
    try:
        con = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=2)
        try:
            healthy = con.execute("PRAGMA quick_check").fetchone()[0] == "ok"
            version = con.execute("PRAGMA user_version").fetchone()[0]
        finally:
            con.close()
    except sqlite3.Error:
        return component(name, "unavailable", "The case file cannot be read as a database.")
    if not healthy:
        return component(name, "unavailable", "The case file failed its integrity check.")
    return component(name, "ok", f"Readable and passes its integrity check; layout version {version}.")


def data_file(name: str, path: Path, build: str) -> dict:
    if path.exists():
        return component(name, "ok", "Present.")
    return component(name, "unavailable", f"Not built on this computer. {build}")


NOT_PART_OF_THIS_APP = [
    component("Login and PostgreSQL service", "not_connected", "backend/ is a separate service; this app does not use it, so there are no accounts."),
    component("Background jobs", "not_connected", "This app runs no background jobs; every request is handled while you wait."),
    component("Language model and semantic search", "not_implemented",
              "Ask the filing matches words only; no language model or embedding search is part of this app."),
]
