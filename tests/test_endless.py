"""无尽模式核心：时间结束、威胁层级、等级上限与刷怪缩放。"""
from __future__ import annotations

import unittest

from game import balance as B
from game.world import GameWorld


class TestEndlessMode(unittest.TestCase):
    def test_endless_does_not_win_at_run_time(self) -> None:
        world = GameWorld(seed=1, run_mode="endless", archetype="poison")
        world._spawners = []
        world.time = B.RUN_TIME - 0.01
        world.update(0.05)
        self.assertFalse(world.finished)
        self.assertEqual(world.threat_tier, 2)
        self.assertEqual(world.run_mode, "endless")
        self.assertEqual(world.archetype, "poison")

    def test_threat_tier_cycles_spawners(self) -> None:
        world = GameWorld(seed=2, run_mode="endless")
        world._spawners = []
        world.time = B.ENDLESS_THREAT_INTERVAL - 0.01
        world.update(0.05)
        self.assertEqual(world.threat_tier, 2)
        self.assertEqual(world._spawn_cycle, 2)
        self.assertTrue(world._spawners)
        self.assertGreaterEqual(len(world.enemies), B.THREAT_OPENING_BASE)

    def test_high_threat_starts_with_more_enemies(self) -> None:
        world = GameWorld(seed=10, run_mode="endless")
        world._spawners = []
        world._spawn_threat_opening(2)
        tier2 = len(world.enemies)
        world.enemies = []
        world._spawn_threat_opening(4)
        tier4 = len(world.enemies)
        self.assertEqual(tier2, 4)
        self.assertEqual(tier4, 8)
        self.assertGreater(tier4, tier2)

    def test_level_cap_is_30(self) -> None:
        world = GameWorld(seed=3, run_mode="endless")
        world.level = 29
        world.xp = 10_000_000
        world._update_orbs(0.0)
        self.assertEqual(world.level, 30)
        self.assertEqual(world.level_cap, 30)

    def test_threat_scales_enemy_stats(self) -> None:
        base = GameWorld(seed=4)
        endless = GameWorld(seed=4, run_mode="endless")
        endless.threat_tier = 5
        e1 = base.spawn_enemy("blob", 700, 360)
        e2 = endless.spawn_enemy("blob", 700, 360)
        self.assertGreater(e2.hp, e1.hp)
        self.assertGreater(e2.xp, e1.xp)

    def test_threat_xp_growth_matches_late_xp_growth(self) -> None:
        self.assertAlmostEqual(B.ENDLESS_XP_GROWTH, 41 / 170, places=6)
        base = GameWorld(seed=9)
        endless = GameWorld(seed=9, run_mode="endless")
        endless.threat_tier = 2
        e1 = base.spawn_enemy("shell", 700, 360)
        e2 = endless.spawn_enemy("shell", 700, 360)
        self.assertEqual(e1.xp, 3)
        self.assertEqual(e2.xp, 4)

    def test_endless_boss_respawns_next_cycle(self) -> None:
        world = GameWorld(seed=5, run_mode="endless")
        world._spawners = []
        world.time = B.BOSS_TIME - 0.01
        world.update(0.05)
        self.assertIsNotNone(world.boss)
        first = world.boss
        first.dead = True
        world.time = B.BOSS_TIME + B.ENDLESS_THREAT_INTERVAL - 0.01
        world.update(0.05)
        self.assertIsNotNone(world.boss)
        self.assertIsNot(world.boss, first)
        self.assertEqual(world._boss_spawn_count, 2)

    def test_summary_contains_run_mode(self) -> None:
        world = GameWorld(seed=6, run_mode="endless", archetype="tide")
        world.threat_tier = 4
        summary = world.result_summary()
        self.assertEqual(summary["run_mode"], "endless")
        self.assertEqual(summary["archetype"], "tide")
        self.assertEqual(summary["threat_tier"], 4)


if __name__ == "__main__":
    unittest.main()
