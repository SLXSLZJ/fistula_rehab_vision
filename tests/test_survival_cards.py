"""生存卡：嗜血（伤害转守护）与气愈（满剑气溢出转守护）。"""
from __future__ import annotations

import unittest

from game import balance as B
from game.upgrades import UPGRADE_BY_ID, available_upgrades
from game.world import GameWorld


class TestSurvivalCards(unittest.TestCase):
    def setUp(self) -> None:
        self.world = GameWorld(seed=51)
        self.world._spawners = []
        self.world.enemies = []

    def _grant(self, cid: str) -> None:
        self.world.pending_upgrades = 1
        self.assertTrue(self.world.apply_upgrade(UPGRADE_BY_ID[cid]))

    def test_bloodthirst_heals_after_threshold_damage(self) -> None:
        self._grant("bloodthirst")
        self.world.hearts = 4
        enemy = self.world.spawn_enemy("blob", 700, 360)
        enemy.spawn_t = 0.0
        enemy.hp = 1000.0
        self.world._deal_damage(enemy, 500.0, "sword")
        self.assertEqual(self.world.hearts, 5)
        self.assertAlmostEqual(self.world.bloodthirst_acc, 0.0)

    def test_qi_heal_heals_on_capped_overflow(self) -> None:
        self._grant("qi_heal")
        self.world.hearts = 4
        self.world.pips = self.world.pip_cap
        self.world._gain_pips(5)
        self.assertEqual(self.world.hearts, 5)
        self.assertEqual(self.world.pip_overflow, 0)

    def test_survival_cards_are_available_in_standard_pool(self) -> None:
        ids = {u.id for u in available_upgrades(self.world)}
        self.assertIn("bloodthirst", ids)
        self.assertIn("qi_heal", ids)


if __name__ == "__main__":
    unittest.main()
