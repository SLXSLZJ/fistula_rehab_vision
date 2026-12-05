"""Boss 近战 QTE：无接触伤害、四指格挡、失败撤退与暂停。"""
from __future__ import annotations

import math
import unittest

from game import balance as B
from game.world import GameWorld


def make_world() -> GameWorld:
    world = GameWorld(seed=31)
    world._spawners = []
    world.enemies = []
    return world


class TestBossQte(unittest.TestCase):
    def _boss(self, world: GameWorld, distance: float = 100.0):
        boss = world.spawn_enemy("boss", B.CORE_X + distance, B.CORE_Y)
        boss.spawn_t = 0.0
        boss.attack_cd = 0.0
        boss.ranged_t = 999.0
        boss.special_t = 999.0
        return boss

    def test_boss_contact_does_not_damage_outside_qte(self) -> None:
        world = make_world()
        self._boss(world, 20.0)
        world.boss_qte_cooldown = 999.0
        hearts = world.hearts
        world._update_enemies(1.0 / 60.0)
        self.assertEqual(world.hearts, hearts)
        self.assertFalse(world.boss_qte_active)

    def test_boss_enters_qte_near_core(self) -> None:
        world = make_world()
        boss = self._boss(world, 100.0)
        world._update_boss(boss, 1.0 / 60.0, boss.speed)
        self.assertTrue(world.boss_qte_active)
        self.assertEqual(boss.state, "melee_windup")

    def test_four_distinct_touches_block_and_counter(self) -> None:
        world = make_world()
        boss = self._boss(world, 100.0)
        world._update_boss(boss, 1.0 / 60.0, boss.speed)
        hp = boss.hp
        pips = world.pips
        for target in ("pinky", "index", "ring", "middle"):
            self.assertTrue(world.qte_touch(target, 0.9))
        self.assertFalse(world.qte_touch("index", 0.9))
        self.assertFalse(world.boss_qte_active)
        self.assertTrue(world.boss_qte_success)
        self.assertLess(boss.hp, hp)
        self.assertGreaterEqual(world.pips, pips)
        self.assertEqual(world.reps["seal"], 1)
        self.assertGreater(math.hypot(boss.x - B.CORE_X, boss.y - B.CORE_Y), 200.0)

    def test_timeout_costs_one_heart_and_retreats(self) -> None:
        world = make_world()
        boss = self._boss(world, 100.0)
        world._update_boss(boss, 1.0 / 60.0, boss.speed)
        hearts = world.hearts
        world.boss_qte_timer = 0.01
        world._update_boss_qte(0.02)
        self.assertFalse(world.boss_qte_active)
        self.assertEqual(world.hearts, hearts - 1)
        self.assertGreater(math.hypot(boss.x - B.CORE_X, boss.y - B.CORE_Y), 200.0)

    def test_pause_freezes_timer(self) -> None:
        world = make_world()
        boss = self._boss(world, 100.0)
        world._update_boss(boss, 1.0 / 60.0, boss.speed)
        before = world.boss_qte_timer
        world.set_boss_qte_paused(True)
        world._update_boss_qte(0.5)
        self.assertAlmostEqual(world.boss_qte_timer, before, places=4)
        world.set_boss_qte_paused(False)
        world._update_boss_qte(0.5)
        self.assertLess(world.boss_qte_timer, before)


if __name__ == "__main__":
    unittest.main()
