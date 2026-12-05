from core.tasks import ping


def test_ping_task_runs_eagerly():
    assert ping.delay().get() == "pong"
