"""Tests for run_frontend.py: readiness detection, timeouts, port conflicts and clean shutdown.
Fake servers stand in for uvicorn and Vite so no Node, model or research data is needed."""

import json
import os
import socket
import subprocess
import sys
import textwrap
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import run_frontend as rf  # noqa: E402


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def pid_alive(pid: int) -> bool:
    if os.name == "nt":
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
        return str(pid) in out
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def serve(body: dict | str, status: int = 200):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            payload = (json.dumps(body) if isinstance(body, dict) else body).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *a):
            pass

    server = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, server.server_address[1]


FAKE_SERVER = textwrap.dedent("""
    import json, sys
    from http.server import BaseHTTPRequestHandler, HTTPServer
    port = int(sys.argv[1])
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            b = json.dumps({"status": "ok", "model_loaded": True}).encode()
            self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        def log_message(self, *a): pass
    HTTPServer(("127.0.0.1", port), H).serve_forever()
""")


# ------------------------------------------------------------------ readiness detection


def test_wait_for_http_detects_a_ready_backend_and_frontend():
    api, api_port = serve({"status": "ok", "model_loaded": True})
    web, web_port = serve("<html></html>")
    try:
        rf.wait_for_http(f"http://127.0.0.1:{api_port}/health", 5, name="The API", health=True)
        rf.wait_for_http(f"http://127.0.0.1:{web_port}/", 5, name="The frontend")
    finally:
        api.shutdown()
        web.shutdown()


def test_health_timeout_is_reported_with_the_service_name():
    started = time.monotonic()
    with pytest.raises(rf.StartupError, match=r"The API did not become ready within 1s"):
        rf.wait_for_http(f"http://127.0.0.1:{free_port()}/health", 1, name="The API", health=True, interval=0.1)
    assert time.monotonic() - started < 5


def test_a_server_whose_model_failed_to_load_is_not_ready():
    api, port = serve({"status": "model_unavailable", "model_loaded": False, "error": "FileNotFoundError: model.joblib"})
    try:
        with pytest.raises(rf.StartupError, match="model failed to load: FileNotFoundError"):
            rf.wait_for_http(f"http://127.0.0.1:{port}/health", 5, name="The API", health=True)
    finally:
        api.shutdown()


def test_a_process_that_exits_during_startup_is_reported_with_its_log(tmp_path):
    log = tmp_path / "api.log"
    proc = rf.start_process([sys.executable, "-c", "import sys; print('boom: missing dependency'); sys.exit(3)"], tmp_path, {}, log, False)
    with pytest.raises(rf.StartupError, match=r"exited during startup \(exit code 3\)") as e:
        rf.wait_for_http(f"http://127.0.0.1:{free_port()}/health", 10, proc, log, "The API", health=True)
    assert "boom: missing dependency" in str(e.value)


# ------------------------------------------------------------------ port conflicts and environment


def test_port_conflict_is_detected_and_named():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        port = s.getsockname()[1]
        assert rf.port_in_use("127.0.0.1", port)
        problems = rf.check_environment(rf.Config(api_port=port, web_port=free_port()))
    assert any(f"Port {port} (API) is already in use" in p for p in problems)


def test_missing_model_and_node_are_reported_with_the_fix(monkeypatch, tmp_path):
    monkeypatch.setattr(rf, "MODEL", tmp_path / "missing.joblib")
    monkeypatch.setattr(rf.shutil, "which", lambda name: None)
    problems = " ".join(rf.check_environment(rf.Config(api_port=free_port(), web_port=free_port())))
    assert "build_artifact.py" in problems and "Node.js" in problems


def test_a_healthy_environment_reports_no_problems_for_free_ports():
    problems = rf.check_environment(rf.Config(api_port=free_port(), web_port=free_port()))
    assert not [p for p in problems if "Port" in p]


def test_ports_are_configurable_through_the_environment(monkeypatch):
    monkeypatch.setenv("VERITAS_API_PORT", "9123")
    monkeypatch.setenv("VERITAS_WEB_PORT", "9124")
    cfg = rf.Config()
    assert (cfg.api_port, cfg.web_port) == (9123, 9124)
    assert cfg.api_url == "http://127.0.0.1:9123" and cfg.web_url == "http://localhost:9124"


# ------------------------------------------------------------------ orchestration and clean shutdown


def test_full_start_and_clean_shutdown_leave_no_processes_or_open_ports(tmp_path, monkeypatch):
    monkeypatch.setattr(rf, "LOG_DIR", tmp_path)
    cfg = rf.Config(api_port=free_port(), web_port=free_port(), open_browser=False)
    script = tmp_path / "fake.py"
    script.write_text(FAKE_SERVER)
    launcher = rf.Launcher(cfg, api_cmd=[sys.executable, str(script), str(cfg.api_port)], web_cmd=[sys.executable, str(script), str(cfg.web_port)])
    launcher.api_log, launcher.web_log = tmp_path / "api.log", tmp_path / "web.log"
    launcher.start_api()
    launcher.start_frontend()
    pids = [p.pid for _, p, _ in launcher.procs]
    assert rf.port_in_use(cfg.host, cfg.api_port) and rf.port_in_use(cfg.host, cfg.web_port)
    assert launcher.watch(should_stop=lambda: True) is None
    launcher.shutdown()
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and any(pid_alive(p) for p in pids):
        time.sleep(0.2)
    assert not any(pid_alive(p) for p in pids)
    assert not rf.port_in_use(cfg.host, cfg.api_port) and not rf.port_in_use(cfg.host, cfg.web_port)


def test_terminate_tree_also_stops_grandchildren(tmp_path):
    pid_file = tmp_path / "grandchild.pid"
    code = textwrap.dedent(f"""
        import subprocess, sys, time
        g = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
        open(r"{pid_file}", "w").write(str(g.pid))
        time.sleep(120)
    """)
    proc = rf.start_process([sys.executable, "-c", code], tmp_path, {}, tmp_path / "log", False)
    deadline = time.monotonic() + 10
    while not pid_file.exists() and time.monotonic() < deadline:
        time.sleep(0.1)
    grandchild = int(pid_file.read_text())
    assert pid_alive(proc.pid) and pid_alive(grandchild)
    rf.terminate_tree(proc, graceful=False)
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and (pid_alive(proc.pid) or pid_alive(grandchild)):
        time.sleep(0.2)
    assert not pid_alive(proc.pid) and not pid_alive(grandchild)


def test_watch_reports_a_child_that_dies(tmp_path, monkeypatch):
    monkeypatch.setattr(rf, "LOG_DIR", tmp_path)
    launcher = rf.Launcher(rf.Config(api_port=free_port(), web_port=free_port()))
    proc = rf.start_process([sys.executable, "-c", "import sys; sys.exit(5)"], tmp_path, {}, tmp_path / "x.log", False)
    launcher.procs.append(("API", proc, True))
    assert "API stopped unexpectedly (exit code 5)" in launcher.watch(poll=0.1)


def test_startup_failure_is_a_clean_message_not_a_traceback(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(rf, "LOG_DIR", tmp_path)
    monkeypatch.setattr(rf, "check_environment", lambda cfg: [])
    monkeypatch.setattr(rf, "maybe_install", lambda cfg: None)
    monkeypatch.setattr(rf, "start_process", lambda cmd, cwd, env, log, debug: subprocess.Popen([sys.executable, "-c", "import sys; sys.exit(2)"]))
    code = rf.main(["--no-browser", "--api-port", str(free_port()), "--web-port", str(free_port())])
    out = capsys.readouterr().out
    assert code == 1 and "ERROR:" in out and "Possible causes" in out and "Traceback" not in out
