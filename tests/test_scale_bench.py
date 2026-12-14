"""Checks for the Week 4 replica comparison harness.

The harness must scale booking-service only, always bring it back to 1
replica, and refuse to mix a demo stack with a measurement stack.
"""
import pytest

from load.scale_bench import DEMO_PROJECT, replicas_to_restore, scale_command


def test_scale_command_targets_booking_service_only():
    command = scale_command('slo-week4-meas', 3)
    assert command == [
        'docker', 'compose', '-p', 'slo-week4-meas',
        '-f', 'docker-compose.yml', '-f', 'load/docker-compose.load.yml',
        'up', '-d', '--no-deps', '--no-build', '--scale', 'booking-service=3',
        'booking-service',
    ]


def test_replicas_are_always_restored_to_one():
    assert replicas_to_restore(3) == 1


def test_measurement_stack_must_not_be_the_demo_stack():
    with pytest.raises(ValueError):
        scale_command(DEMO_PROJECT, 3)
