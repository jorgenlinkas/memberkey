"""Tests for HA → MemberKey lock state mapping."""

from __future__ import annotations

import unittest

from ha_stubs import install_homeassistant_stubs

install_homeassistant_stubs()

from custom_components.memberkey.bridge import locked_bool_from_state


class BridgeStateTests(unittest.TestCase):
    def test_locked_bool_from_state(self) -> None:
        self.assertIs(locked_bool_from_state("locked"), True)
        self.assertIs(locked_bool_from_state("unlocked"), False)
        self.assertIsNone(locked_bool_from_state("locking"))
        self.assertIsNone(locked_bool_from_state("unlocking"))
        self.assertIsNone(locked_bool_from_state("jammed"))
        self.assertIsNone(locked_bool_from_state(None))
