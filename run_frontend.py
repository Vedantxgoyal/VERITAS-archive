#!/usr/bin/env python
"""Start the complete VERITAS demo with one command:

    python run_frontend.py [--debug] [--no-browser] [--install] [--api-port N] [--web-port N]

It checks the environment, starts the FastAPI prediction API (real trained Financial + NLP + Fusion
models, ml/serving), waits for GET /health, starts the React/Vite frontend, waits until it answers,
opens the browser and keeps both running until Ctrl+C, then stops every process it started.

Environment: VERITAS_HOST (127.0.0.1), VERITAS_API_PORT (8000), VERITAS_WEB_PORT (5173).
Standard library only. It never touches the research data, the frozen artifacts or the test ledger.
"""

import argparse
import importlib.util
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import re
import tempfile
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent
API_DIR = ROOT / "ml" / "serving"
FRONTEND = ROOT / "frontend"
MODEL = ROOT / "ml" / "data" / "processed" / "models" / "veritas_fusion_v1.joblib"
PY_MODULES = {"fastapi": "fastapi", "uvicorn": "uvicorn", "joblib": "joblib", "sklearn": "scikit-learn",
              "pandas": "pandas", "numpy": "numpy", "scipy": "scipy"}
IS_WINDOWS = os.name == "nt"
LOG_DIR = Path(tempfile.gettempdir()) / "veritas_run_logs"


class StartupError(RuntimeError):
    """A component failed to start; the message says why and what to try."""


@dataclass
class Config:
    host: str = field(default_factory=lambda: os.environ.get("VERITAS_HOST", "127.0.0.1"))
    api_port: int = field(default_factory=lambda: int(os.environ.get("VERITAS_API_PORT", "8000")))
    web_port: int = field(default_factory=lambda: int(os.environ.get("VERITAS_WEB_PORT", "5173")))
    debug: bool = False
    open_browser: bool = True
    install: bool = False
    api_timeout: float = 90.0
    web_timeout: float = 60.0

    @property
    def api_url(self) -> str:
        return f"http://{self.host}:{self.api_port}"

    @property
    def web_url(self) -> str:
        return f"http://localhost:{self.web_port}"

    @property
    def web_probe_url(self) -> str:
        return f"http://{self.host}:{self.web_port}/"


# ----------------------------------------------------------------------------- checks


def port_in_use(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


def frontend_installed() -> bool:
    return (FRONTEND / "node_modules" / "vite").is_dir()


def check_environment(cfg: Config) -> list[str]:
    """Problems that stop the demo from starting, each with a way to fix it."""
    problems = []
    if sys.version_info < (3, 10):
        problems.append(f"Python 3.10 or newer is required (found {sys.version.split()[0]}).")
    missing = [pip for mod, pip in PY_MODULES.items() if importlib.util.find_spec(mod) is None]
    if missing:
        problems.append(f"Missing Python packages: {', '.join(missing)}. Install them with: pip install {' '.join(missing)}")
    if not MODEL.exists():
        problems.append(f"Trained model artifact not found: {MODEL}\n    Create it once with: python ml/serving/build_artifact.py")
    if not (API_DIR / "api.py").exists():
        problems.append(f"API code not found: {API_DIR / 'api.py'}")
    if not shutil.which("node") or not shutil.which("npm"):
        problems.append("Node.js and npm were not found on PATH. Install Node 22.12 or newer from https://nodejs.org")
    if not (FRONTEND / "package.json").exists():
        problems.append(f"Frontend not found: {FRONTEND}")
    for name, port in (("API", cfg.api_port), ("frontend", cfg.web_port)):
        if port_in_use(cfg.host, port):
            env = "VERITAS_API_PORT" if name == "API" else "VERITAS_WEB_PORT"
            problems.append(f"Port {port} ({name}) is already in use. Stop the other program or choose another port "
                            f"(--{'api' if name == 'API' else 'web'}-port N or {env}).")
    return problems


# ----------------------------------------------------------------------------- processes


def tail(path: Path, n: int = 15) -> str:
    try:
        return "\n".join(path.read_text(errors="replace").splitlines()[-n:])
    except OSError:
        return ""


def start_process(cmd: list[str], cwd: Path, env: dict, log: Path, debug: bool) -> subprocess.Popen:
    """Start a child in its own process group/session so Ctrl+C in the terminal does not reach it
    directly and it can be stopped as a tree."""
    if debug:
        print(f"    $ {' '.join(cmd)}   (cwd {cwd})")
    log.parent.mkdir(parents=True, exist_ok=True)
    out = None if debug else open(log, "w", encoding="utf-8", errors="replace")
    kwargs = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if IS_WINDOWS else {"start_new_session": True}
    try:
        return subprocess.Popen(cmd, cwd=cwd, env={**os.environ, **env}, stdout=out, stderr=subprocess.STDOUT if out else None,
                                stdin=subprocess.DEVNULL, **kwargs)
    finally:
        if out:
            out.close()


def terminate_tree(proc: subprocess.Popen, grace: float = 4.0, graceful: bool = True) -> None:
    """Stop a process and everything it started. Windows uses a Ctrl+Break first (if `graceful`) then
    `taskkill /T /F`; POSIX uses SIGTERM to the process group then SIGKILL."""
    if proc.poll() is not None and not IS_WINDOWS:
        return
    if IS_WINDOWS:
        if graceful and proc.poll() is None:
            try:
                proc.send_signal(signal.CTRL_BREAK_EVENT)
                proc.wait(grace)
                return
            except (subprocess.TimeoutExpired, OSError):
                pass
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, check=False)
        try:
            proc.wait(grace)
        except subprocess.TimeoutExpired:
            pass
        return
    try:
        os.killpg(proc.pid, signal.SIGTERM)
        proc.wait(grace)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait(grace)
    except (ProcessLookupError, PermissionError):
        pass


def _fetch(url: str, timeout: float = 2.0) -> tuple[int, str]:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:  # noqa: S310 (local URL)
            return r.status, r.read(65536).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except (urllib.error.URLError, OSError, TimeoutError):
        return 0, ""


def wait_for_http(url: str, timeout: float, proc: subprocess.Popen | None = None, log: Path | None = None,
                  name: str = "service", health: bool = False, interval: float = 0.25) -> None:
    """Block until GET `url` succeeds. With `health`, the body must report model_loaded. Raises
    StartupError if the process exits first or the timeout passes."""
    deadline = time.monotonic() + timeout
    last = ""
    while time.monotonic() < deadline:
        if proc is not None and proc.poll() is not None:
            raise StartupError(f"{name} exited during startup (exit code {proc.returncode}).\n{tail(log) if log else ''}".rstrip())
        status, body = _fetch(url)
        if status == 200:
            if not health:
                return
            try:
                data = json.loads(body)
            except ValueError:
                data = {}
            if data.get("model_loaded"):
                return
            last = f"model not loaded: {data.get('error', 'unknown reason')}"
            if data.get("status") == "model_unavailable":
                raise StartupError(f"{name} started but the model failed to load: {data.get('error', 'unknown reason')}")
        time.sleep(interval)
    detail = f" Last response: {last}." if last else ""
    raise StartupError(f"{name} did not become ready within {timeout:.0f}s ({url}).{detail}\n{tail(log) if log else ''}".rstrip())


# ----------------------------------------------------------------------------- orchestration


class Launcher:
    def __init__(self, cfg: Config, api_cmd: list[str] | None = None, web_cmd: list[str] | None = None, say=print) -> None:
        self.cfg, self.say = cfg, say
        self.api_cmd = api_cmd or [sys.executable, "-m", "uvicorn", "api:app", "--host", cfg.host, "--port", str(cfg.api_port),
                                   "--app-dir", str(API_DIR), "--log-level", "info"]
        vite = FRONTEND / "node_modules" / "vite" / "bin" / "vite.js"
        node = shutil.which("node") or "node"
        self.web_cmd = web_cmd or ([node, str(vite)] if vite.exists() else [shutil.which("npm") or "npm", "run", "dev", "--"]) + \
            ["--host", cfg.host, "--port", str(cfg.web_port), "--strictPort"]
        self.procs: list[tuple[str, subprocess.Popen, bool]] = []
        self.api_log, self.web_log = LOG_DIR / "api.log", LOG_DIR / "frontend.log"

    def start_api(self) -> None:
        env = {"PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
        proc = start_process(self.api_cmd, API_DIR, env, self.api_log, self.cfg.debug)
        self.procs.append(("API", proc, True))
        wait_for_http(f"{self.cfg.api_url}/health", self.cfg.api_timeout, proc, self.api_log, "The API", health=True)

    def start_frontend(self) -> None:
        env = {"VERITAS_API_URL": self.cfg.api_url, "VERITAS_WEB_PORT": str(self.cfg.web_port), "BROWSER": "none"}
        proc = start_process(self.web_cmd, FRONTEND, env, self.web_log, self.cfg.debug)
        self.procs.append(("frontend", proc, False))
        wait_for_http(self.cfg.web_probe_url, self.cfg.web_timeout, proc, self.web_log, "The frontend")

    def shutdown(self) -> None:
        for name, proc, graceful in reversed(self.procs):
            terminate_tree(proc, graceful=graceful)
        self.procs.clear()

    def watch(self, should_stop=lambda: False, poll: float = 0.5) -> str | None:
        """Keep running; return a message if a child dies, None when stopped."""
        while not should_stop():
            for name, proc, _ in self.procs:
                if proc.poll() is not None:
                    return f"The {name} stopped unexpectedly (exit code {proc.returncode})."
            time.sleep(poll)
        return None


class RequestLog(threading.Thread):
    """Echo the API's prediction requests (and any error responses) so the user can see what the system is doing."""
    LINE = re.compile(r'"(GET|POST) (/[^ ]*) HTTP/[\d.]+" (\d{3})')

    def __init__(self, path: Path, say=print) -> None:
        super().__init__(daemon=True)
        self.path, self.say, self.stopping = path, say, threading.Event()

    def run(self) -> None:
        pos = 0
        while not self.stopping.is_set():
            try:
                with open(self.path, encoding="utf-8", errors="replace") as f:
                    f.seek(pos)
                    for line in f:
                        m = self.LINE.search(line)
                        if m and (m.group(2) == "/predict" or int(m.group(3)) >= 400):
                            self.say(f"  [API] {m.group(1)} {m.group(2)} -> {m.group(3)}", flush=True)
                    pos = f.tell()
            except OSError:
                pass
            self.stopping.wait(0.5)


def describe_system(cfg: Config, launcher: "Launcher", say=print) -> None:
    """Print what is running, read from the live API (not assumed)."""
    status, body = _fetch(f"{cfg.api_url}/system", timeout=5)
    if status == 200:
        info = json.loads(body)
        m = info.get("model") or {}
        fit = m.get("fit_set") or {}
        say("System:")
        say(f"  Models      {m.get('version')} (financial + NLP + fusion), loaded in {info['api'].get('model_load_s')}s")
        if fit:
            say(f"  Trained on  {fit['rows']:,} firm-years, {fit['positives']} labelled positives; "
                f"{m.get('financial_features')} financial features ({m.get('model_inputs')} model inputs), {m.get('vocabulary_terms', 0):,} text terms")
        say(f"  Python      {info['api'].get('python')}   (API process pid {launcher.procs[0][1].pid})")
    say(f"  API docs    {cfg.api_url}/docs")
    say(f"  Logs        {launcher.api_log}")
    say(f"              {launcher.web_log}")
    say("  Privacy     nothing is stored unless you save a case (kept on this computer); never used for training")
    say("  Research    prototype; scores are not probabilities and are not a determination of fraud")
    say("")


def banner(text: str) -> None:
    print("=" * 40 + f"\n {text}\n" + "=" * 40 + "\n")


def maybe_install(cfg: Config) -> None:
    if frontend_installed():
        return
    npm = shutil.which("npm") or "npm"
    if not cfg.install:
        if sys.stdin.isatty():
            answer = input("Frontend dependencies are not installed. Run 'npm install' in frontend/ now? [y/N] ").strip().lower()
            cfg.install = answer in ("y", "yes")
        if not cfg.install:
            raise StartupError("Frontend dependencies are not installed.\n    Run:  cd frontend && npm install\n"
                               "    or re-run:  python run_frontend.py --install")
    print("    installing frontend dependencies (npm install)...")
    result = subprocess.run([npm, "install", "--no-audit", "--no-fund"], cwd=FRONTEND, check=False)
    if result.returncode != 0 or not frontend_installed():
        raise StartupError("npm install failed; see the output above.")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Start the VERITAS demo (API + frontend).")
    ap.add_argument("--debug", action="store_true", help="show commands, process output and full errors")
    ap.add_argument("--no-browser", action="store_true", help="do not open the browser")
    ap.add_argument("--install", action="store_true", help="run npm install automatically if needed")
    ap.add_argument("--api-port", type=int)
    ap.add_argument("--web-port", type=int)
    args = ap.parse_args(argv)
    cfg = Config(debug=args.debug, open_browser=not args.no_browser, install=args.install)
    if args.api_port:
        cfg.api_port = args.api_port
    if args.web_port:
        cfg.web_port = args.web_port

    try:  # show progress immediately even when stdout is a pipe (Git Bash without a TTY)
        sys.stdout.reconfigure(line_buffering=True)
    except (AttributeError, ValueError):
        pass
    banner("VERITAS - Financial Intelligence")
    stop = {"flag": False}

    def on_signal(signum, _frame):
        stop["flag"] = True

    for name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), on_signal)

    launcher = Launcher(cfg)
    try:
        print("[1/4] Checking environment...")
        problems = check_environment(cfg)
        if problems:
            print("\nERROR: VERITAS cannot start.\n")
            for p in problems:
                print(f"  - {p}")
            return 1
        maybe_install(cfg)
        print("[2/4] Starting API (loading trained models)...")
        launcher.start_api()
        print("[3/4] Starting frontend...")
        launcher.start_frontend()
        print("[4/4] Opening browser..." if cfg.open_browser else "[4/4] Browser opening skipped (--no-browser)")
        if cfg.open_browser:
            webbrowser.open(cfg.web_url)
        print(f"\nBackend:\n{cfg.api_url}\n\nFrontend:\n{cfg.web_url}\n")
        describe_system(cfg, launcher)
        tail_log = RequestLog(launcher.api_log)
        tail_log.start()
        print("Press Ctrl+C to stop VERITAS. Live API requests appear below.\n")
        message = launcher.watch(lambda: stop["flag"])
        tail_log.stopping.set()
        if message:
            print(f"\nERROR: {message}")
            if not cfg.debug:
                print(f"Logs: {launcher.api_log} / {launcher.web_log}")
            return 1
        print("\nStopping VERITAS...")
        return 0
    except StartupError as exc:
        print(f"\nERROR: {exc}\n")
        print("Possible causes:\n- missing Python or npm dependency\n- model artifact missing\n"
              f"- port {cfg.api_port} or {cfg.web_port} already in use\n- invalid configuration")
        if not cfg.debug:
            print(f"\nLogs: {launcher.api_log} / {launcher.web_log}   (re-run with --debug for details)")
        return 1
    except KeyboardInterrupt:
        print("\nStopping VERITAS...")
        return 0
    finally:
        launcher.shutdown()
        if launcher.procs == [] and stop["flag"]:
            print("VERITAS stopped.")


if __name__ == "__main__":
    sys.exit(main())
