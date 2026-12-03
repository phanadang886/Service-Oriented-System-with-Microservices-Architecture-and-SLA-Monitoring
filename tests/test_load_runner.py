"""Checks for the Locust phase runner's request shape."""
from load.run_phases import swarm_fields


def test_swarm_body_never_sends_an_empty_host():
    # An empty host is stored by Locust and breaks every task with
    # "You must specify the base host", so it must be omitted instead.
    body = swarm_fields(12, 2.5)
    assert body == {"user_count": 12, "spawn_rate": 2.5}
    assert "" not in body.values()


def test_swarm_body_sends_a_host_when_given():
    assert swarm_fields(3, 1, "http://127.0.0.1:8080")["host"] == "http://127.0.0.1:8080"
