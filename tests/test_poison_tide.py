"""中毒流 / 惊涛流第二期：状态、传播、爆炸、击退与卡池门控。"""
from __future__ import annotations

import unittest

from game import balance as B
from game.upgrades import UPGRADE_BY_ID, available_upgrades
from game.world import GameWorld


def make_world() -> GameWorld:
    world = GameWorld(seed=11)
    world._spawners = []
    world.enemies = []
    return world


def add_enemy(world: GameWorld, x: float, hp: float = 1000.0):
    enemy = world.spawn_enemy("blob", x, B.CORE_Y)
    enemy.spawn_t = 0.0
    enemy.hp = hp
    enemy.max_hp = hp
    return enemy


def grant(world: GameWorld, *ids: str) -> None:
    for cid in ids:
        world.pending_upgrades = 1
        assert world.apply_upgrade(UPGRADE_BY_ID[cid]), cid


class TestPoisonArchetype(unittest.TestCase):
    def test_poison_applies_and_ticks(self) -> None:
        world = make_world()
        enemy = add_enemy(world, B.CORE_X + 60)
        enemy.speed = 0.0
        grant(world, "poison_touch")
        world.cast_fist(1.0)
        for _ in range(12):
            world.update(1.0 / 60.0)
        self.assertGreater(enemy.poison_dps, 0.0)
        hp_before = enemy.hp
        for _ in range(75):
            world.update(1.0 / 60.0)
        self.assertLess(enemy.hp, hp_before)

    def test_poison_slow_is_combined_without_stacking(self) -> None:
        world = make_world()
        enemy = add_enemy(world, B.CORE_X + 60)
        grant(world, "poison_touch", "poison_slow")
        enemy.poison_dps = 3.0
        enemy.poison_slow = 0.4
        enemy.spawn_t = 0.0
        world._update_enemies(1.0 / 60.0)
        self.assertAlmostEqual(enemy.slow, 0.4, places=3)

    def test_poison_death_explodes_and_spreads(self) -> None:
        world = make_world()
        source = add_enemy(world, B.CORE_X + 60, hp=10.0)
        neighbor = add_enemy(world, B.CORE_X + 100)
        grant(world, "poison_touch", "poison_slow", "poison_burst")
        world._apply_poison(source)
        world._deal_damage(source, 100.0, "sword")
        self.assertTrue(source.dead)
        self.assertLess(neighbor.hp, 1000.0)
        self.assertGreater(neighbor.poison_dps, 0.0)

    def test_poison_spreads_to_nearby_enemy(self) -> None:
        world = make_world()
        source = add_enemy(world, B.CORE_X + 60)
        target = add_enemy(world, B.CORE_X + 110)
        grant(world, "poison_touch", "poison_slow", "poison_burst", "poison_spread")
        world._apply_poison(source)
        source.poison_spread_t = 0.01
        world._update_enemies(0.1)
        self.assertGreater(target.poison_dps, 0.0)

    def test_poison_pool_is_gated(self) -> None:
        world = make_world()
        ids = {u.id for u in available_upgrades(world)}
        self.assertIn("poison_touch", ids)
        self.assertNotIn("poison_slow", ids)
        world.pending_upgrades = 1
        world.apply_upgrade(UPGRADE_BY_ID["poison_touch"])
        ids = {u.id for u in available_upgrades(world)}
        self.assertIn("poison_slow", ids)


class TestTideArchetype(unittest.TestCase):
    def test_tide_knockback_and_damage(self) -> None:
        world = make_world()
        enemy = add_enemy(world, B.CORE_X + 100)
        grant(world, "tide_hit")
        before_x = enemy.x
        world.cast_fist(1.0)
        for _ in range(12):
            world.update(1.0 / 60.0)
        self.assertGreater(enemy.x, before_x)
        self.assertLess(enemy.hp, 1000.0)

    def test_tide_aoe_pushes_secondary_target(self) -> None:
        world = make_world()
        primary = add_enemy(world, B.CORE_X + 100)
        other = add_enemy(world, B.CORE_X + 130)
        grant(world, "tide_hit", "tide_aoe")
        other_before = other.x
        world.cast_fist(1.0)
        for _ in range(12):
            world.update(1.0 / 60.0)
        self.assertGreater(primary.x, 0.0)
        self.assertNotEqual(other.x, other_before)

    def test_tide_collision_damages_both(self) -> None:
        world = make_world()
        primary = add_enemy(world, B.CORE_X + 100)
        other = add_enemy(world, B.CORE_X + 130)
        grant(world, "tide_hit", "tide_aoe", "tide_collision")
        world.cast_fist(1.0)
        for _ in range(12):
            world.update(1.0 / 60.0)
        self.assertLess(primary.hp, 1000.0)
        self.assertLess(other.hp, 1000.0)

    def test_tide_second_wave_is_scheduled(self) -> None:
        world = make_world()
        enemy = add_enemy(world, B.CORE_X + 100)
        grant(world, "tide_hit", "tide_aoe", "tide_collision", "tide_second")
        world.cast_fist(1.0)
        for _ in range(12):
            world.update(1.0 / 60.0)
        self.assertGreater(len(world.tide_waves), 0)
        before_x = enemy.x
        for _ in range(30):
            world.update(1.0 / 60.0)
        self.assertGreater(enemy.x, before_x)
        self.assertEqual(len(world.tide_waves), 0)

    def test_tide_wet_marks_target(self) -> None:
        world = make_world()
        enemy = add_enemy(world, B.CORE_X + 100)
        grant(world, "tide_hit", "tide_aoe", "tide_collision", "tide_second", "tide_wet")
        world.cast_fist(1.0)
        for _ in range(12):
            world.update(1.0 / 60.0)
        self.assertGreater(enemy.wet_t, 0.0)

    def test_tide_pool_is_gated(self) -> None:
        world = make_world()
        ids = {u.id for u in available_upgrades(world)}
        self.assertIn("tide_hit", ids)
        self.assertNotIn("tide_aoe", ids)
        world.pending_upgrades = 1
        world.apply_upgrade(UPGRADE_BY_ID["tide_hit"])
        ids = {u.id for u in available_upgrades(world)}
        self.assertIn("tide_aoe", ids)

    def test_wet_increases_lightning_damage(self) -> None:
        world = make_world()
        target = add_enemy(world, B.CORE_X + 70)
        target.wet_t = 6.0
        world.stats["lightning_jumps"] = 1
        world.stats["lightning_ratio"] = 1.0
        world._chain_lightning(B.CORE_X, B.CORE_Y, 100.0, -1,
                               generation=1, jumps_override=1)
        self.assertAlmostEqual(1000.0 - target.hp, 150.0, places=2)

    def test_tide_collision_spreads_poison(self) -> None:
        world = make_world()
        primary = add_enemy(world, B.CORE_X + 100)
        other = add_enemy(world, B.CORE_X + 130)
        grant(world, "poison_touch", "poison_slow", "poison_burst",
              "tide_hit", "tide_aoe", "tide_collision")
        world._apply_poison(primary)
        world._tide_hit(primary, 20.0)
        self.assertGreater(other.poison_dps, 0.0)


if __name__ == "__main__":
    unittest.main()
