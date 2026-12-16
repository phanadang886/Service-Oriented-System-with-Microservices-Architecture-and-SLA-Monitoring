"""Checks the Prometheus window used for a Locust run.

The summary queries must cover exactly the measurement window. A fixed
"last 20 minutes" picks up traffic from whatever ran after the measurement
and reports it as part of the same run.
"""
from load.prom_report import run_window


CONFIG = {'base_users': 50, 'peak_users': 400, 'ramp_seconds': 120, 'hold_seconds': 300, 'ramp2_seconds': 180}


def test_window_covers_exactly_the_phase_total():
    result = {'config': CONFIG, 'finished_at': '2026-12-03T16:05:50+00:00'}
    start, end = run_window(result)
    assert end - start == 600
    assert end == 1796313950


def test_recorded_start_wins_over_finished_at_arithmetic():
    result = {
        'config': CONFIG,
        'started_at': '2026-12-03T15:50:00+00:00',
        'finished_at': '2026-12-03T16:05:50+00:00',
    }
    start, end = run_window(result)
    assert start == 1796313000
    assert end == 1796313600
