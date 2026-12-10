from core.tasks import ping


def test_ping_task_runs_eagerly() -> None:
    assert ping.delay().get(timeout=5) == "pong"
