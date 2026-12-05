"""Boss 游走、远程破绽与精英召唤。"""
from __future__ import annotations

import math
import unittest

from game import balance as B
from game.world import BossBolt, GameWorld


def make_world() -> GameWorld:
    world = GameWorld(seed=41)
    world._spawners = []
    world.enemies = []
    return world


class TestBossAi(unittest.TestCase):
    def _boss(self, world: GameWorld, distance: float = 300.0):
        boss = world.spawn_enemy("boss", B.CORE_X + distance, B.CORE_Y)
        boss.spawn_t = 0.0
        boss.speed = 30.0
        return boss

    def test_boss_moves_toward_wander_anchor(self) -> None:
        world = make_world()
        boss = self._boss(world, 330.0)
        world._boss_anchor = (B.CORE_X + 260.0, B.CORE_Y)
        world._boss_anchor_t = 10.0
        world.boss_qte_cooldown = 999.0
        before = boss.x
        world._update_boss(boss, 0.1, boss.speed)
        self.assertLess(boss.x, before)
        self.assertGreater(boss.x, B.CORE_X + 260.0)

    def test_four_broken_bolts_stagger_boss(self) -> None:
        world = make_world()
        boss = self._boss(world)
        for _ in range(B.BOSS_POISE_MAX):
            world._damage_boss_poise()
        self.assertEqual(boss.state, "stagger")
        self.assertEqual(world.boss_poise, world.boss_poise_max)

    def test_sword_cutting_bolt_reduces_poise(self) -> None:
        world = make_world()
        self._boss(world)
        world.boss_poise = 3
        world.cast_fist(1.0)
        bolt = BossBolt(x=B.CORE_X + 80, y=B.CORE_Y,
                        vx=0.0, vy=0.0, damage=1)
        world.boss_bolts.append(bolt)
        for _ in range(20):
            world.update(1.0 / 60.0)
        self.assertLessEqual(world.boss_poise, 3)

    def test_phase_two_summons_elite(self) -> None:
        world = make_world()
        boss = self._boss(world, 300.0)
        boss.hp = boss.max_hp * 0.5
        boss.boss_phase = 2
        boss.special_t = 0.0
        boss.ranged_t = 999.0
        boss.attack_cd = 999.0
        world.boss_qte_cooldown = 999.0
        world._boss_summon_count = 1
        world._update_boss(boss, 0.01, boss.speed)
        self.assertEqual(world.alive_count("shell"), 1)
        summoned = next(e for e in world.enemies if e.kind == "shell")
        self.assertGreaterEqual(
            math.hypot(summoned.x - B.CORE_X, summoned.y - B.CORE_Y), 175.0)

    def test_domain_destroys_boss_bolt_and_reduces_poise(self) -> None:
        world = make_world()
        self._boss(world, 300.0)
        world.pips = B.DOMAIN_COST
        self.assertTrue(world.cast_domain(1.0))
        bolt = BossBolt(x=B.CORE_X + 120, y=B.CORE_Y,
                        vx=-10.0, vy=0.0, damage=1)
        world.boss_bolts.append(bolt)
        poise = world.boss_poise
        world._update_boss_bolts(0.1)
        self.assertTrue(bolt.dead)
        self.assertLess(world.boss_poise, poise)


if __name__ == "__main__":
    unittest.main()
