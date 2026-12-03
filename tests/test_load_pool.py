"""Unit checks for the Locust data pool (no database, no HTTP)."""
import pytest

from load.pool import SLOTS_PER_USER, distribute, slots_needed_per_doctor


def test_users_are_spread_over_doctors_and_get_distinct_slot_blocks():
    doctors = [f"doctor-{i}" for i in range(3)]
    plan = distribute(7, doctors)
    assert len(plan) == 7
    assert {item["doctor_id"] for item in plan} == set(doctors)
    # Rank is the pass over the doctor list, so two users of the same doctor
    # never point at the same block of slots.
    for doctor in doctors:
        ranks = sorted(item["slot_index"] for item in plan if item["doctor_id"] == doctor)
        assert len(ranks) == len(set(ranks))


def test_no_shared_slot_between_users_for_the_same_doctor():
    doctors = ["a", "b"]
    plan = distribute(10, doctors)
    pairs = {(item["doctor_id"], item["slot_index"]) for item in plan}
    assert len(pairs) == 10


def test_pool_size_covers_every_user_with_a_rebooking_buffer():
    # 50 users over 12 doctors -> 5 ranks per doctor, and each rank owns
    # SLOTS_PER_USER slots so the user can book, cancel and book again.
    assert slots_needed_per_doctor(50, 12) == 5 * SLOTS_PER_USER
    assert slots_needed_per_doctor(200, 12) == 17 * SLOTS_PER_USER
    assert slots_needed_per_doctor(1, 12) == 1 * SLOTS_PER_USER


def test_empty_doctor_list_is_rejected():
    with pytest.raises(ValueError):
        distribute(5, [])
