"""Tests for HA → MemberKey lock state mapping."""

from custom_components.memberkey.bridge import locked_bool_from_state


def test_locked_bool_from_state() -> None:
    assert locked_bool_from_state("locked") is True
    assert locked_bool_from_state("unlocked") is False
    assert locked_bool_from_state("locking") is None
    assert locked_bool_from_state("unlocking") is None
    assert locked_bool_from_state("jammed") is None
    assert locked_bool_from_state(None) is None