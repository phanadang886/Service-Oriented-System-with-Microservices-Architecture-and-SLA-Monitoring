"""Unit checks for the three-phase Locust load profile."""
from load.shape import PhaseConfig, target_at


CONFIG = PhaseConfig(
    base_users=50,
    peak_users=200,
    ramp_seconds=100,
    hold_seconds=200,
    ramp2_seconds=100,
)


def test_phases_ramp_hold_then_ramp_again():
    # Phase 1: linear ramp from 1 to the base load.
    assert target_at(0, CONFIG)[0] == 1
    assert target_at(50, CONFIG)[0] == 25
    assert target_at(100, CONFIG)[0] == 50
    # Phase 2: flat hold for the configured five minutes.
    assert target_at(101, CONFIG) == (50, 5.0)
    assert target_at(299, CONFIG) == (50, 5.0)
    # Phase 3: ramp again towards the peak.
    assert target_at(350, CONFIG)[0] == 125
    assert target_at(400, CONFIG)[0] == 200
    # Past the last phase Locust stops the run instead of holding forever.
    assert target_at(401, CONFIG) is None


def test_spawn_rate_never_zero_and_profile_never_shrinks():
    previous = 0
    for second in range(0, 401):
        step = target_at(second, CONFIG)
        if step is None:
            continue
        users, spawn_rate = step
        assert spawn_rate > 0
        assert users >= previous
        previous = users


def test_config_from_environment(monkeypatch):
    monkeypatch.setenv("LOAD_BASE_USERS", "80")
    monkeypatch.setenv("LOAD_PEAK_USERS", "320")
    monkeypatch.setenv("LOAD_RAMP_SECONDS", "60")
    monkeypatch.setenv("LOAD_HOLD_SECONDS", "300")
    monkeypatch.setenv("LOAD_RAMP2_SECONDS", "120")
    config = PhaseConfig.from_env()
    assert (config.base_users, config.peak_users) == (80, 320)
    assert (config.ramp_seconds, config.hold_seconds, config.ramp2_seconds) == (60, 300, 120)
