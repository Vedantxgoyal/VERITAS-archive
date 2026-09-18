from app.jobs.worker import WorkerSettings, on_startup, ping


async def test_ping_job_returns_pong() -> None:
    assert await ping({}) == "pong"


def test_worker_registers_jobs_and_heartbeat() -> None:
    assert ping in WorkerSettings.functions
    assert WorkerSettings.health_check_interval > 0


async def test_startup_hook_runs_in_development() -> None:
    await on_startup({})
