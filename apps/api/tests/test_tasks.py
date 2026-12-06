from core.tasks import ping


def test_ping_task_eager():
    assert ping.delay().get() == "pong"
