"""引雷流第一期：链式伤害、眩晕、延迟爆炸、死亡传播与卡池门控。"""
from __future__ import annotations

import unittest

from game import balance as B
from game.upgrades import UPGRADE_BY_ID, available_upgrades
from game.world import GameWorld


def make_world() -> GameWorld:
    world = GameWorld(seed=7)
    world._spawners = []
    world.enemies = []
    return world


def add_enemy(world: GameWorld, x: float, hp: float = 1000.0):
    enemy = world.spawn_enemy("blob", x, B.CORE_Y)
    enemy.spawn_t = 0.0
    enemy.hp = hp
    enemy.max_hp = hp
    return enemy


class TestLightningArchetype(unittest.TestCase):
    def test_chain_hits_multiple_targets_and_marks_them(self) -> None:
        world = make_world()
        enemies = [add_enemy(world, B.CORE_X + 60 + i * 75) for i in range(3)]
        world.enabled_archetypes = {"lightning"}
        world.pending_upgrades = 1
        self.assertTrue(world.apply_upgrade(UPGRADE_BY_ID["lightning_chain"]))
        world.cast_fist(1.0)
        for _ in range(12):
            world.update(1.0 / 60.0)
        self.assertGreater(len(world.lightning_arcs), 0)
        self.assertTrue(any(e.lightning_tag for e in enemies[1:]))
        self.assertTrue(any(e.hp < 1000.0 for e in enemies[1:]))

    def test_chain_upgrade_raises_jump_cap(self) -> None:
        world = make_world()
        world.enabled_archetypes = {"lightning"}
        for cid in ("lightning_chain", "lightning_chain_plus"):
            world.pending_upgrades = 1
            self.assertTrue(world.apply_upgrade(UPGRADE_BY_ID[cid]))
        self.assertEqual(world.stats["lightning_jumps"], 4)
        self.assertEqual(world.stats["lightning_range"], 260.0)

    def test_lightning_default_radius_is_220(self) -> None:
        world = make_world()
        self.assertEqual(world.stats["lightning_range"], 220.0)

    def test_direct_sword_hit_also_gets_lightning(self) -> None:
        world = make_world()
        enemy = add_enemy(world, B.CORE_X + 60)
        world.pending_upgrades = 1
        world.apply_upgrade(UPGRADE_BY_ID["lightning_chain"])
        world.cast_fist(1.0)
        for _ in range(12):
            world.update(1.0 / 60.0)
        self.assertTrue(enemy.lightning_tag)
        self.assertGreater(len(world.lightning_arcs), 0)

    def test_two_yi_swords_merge_into_two_yi(self) -> None:
        world = make_world()
        for _ in range(2):
            world.pending_upgrades = 1
            self.assertTrue(world.apply_upgrade(
                UPGRADE_BY_ID["sword_directions_sword"]))
        self.assertEqual(world.upgrade_levels.get("sword_directions_sword", 0), 0)
        self.assertEqual(world.stats["sword_extra_directions"], 1)
        ids = {u.id for u in available_upgrades(world)}
        self.assertNotIn("sword_directions", ids)
        self.assertIn("sword_directions_sword", ids)

    def test_every_five_levels_guarantees_two_yi_sword(self) -> None:
        from game.upgrades import pick_choices
        world = make_world()
        world.level = 5
        for _ in range(30):
            ids = {u.id for u in pick_choices(world, world.rng, 3)}
            self.assertIn("sword_directions_sword", ids)

    def test_double_blessing_every_three_levels(self) -> None:
        world = make_world()
        for level, expected in ((2, 2), (3, 1), (5, 2), (6, 1)):
            world.level = level
            world.xp = B.xp_need(level)
            world.pending_upgrades = 0
            world._update_orbs(0.0)
            self.assertEqual(world.pending_upgrades, expected)

    def test_stun_is_applied_by_chain(self) -> None:
        world = make_world()
        enemies = [add_enemy(world, B.CORE_X + 60 + i * 75) for i in range(3)]
        world.enabled_archetypes = {"lightning"}
        for cid in ("lightning_chain", "lightning_chain_plus", "lightning_stun"):
            world.pending_upgrades = 1
            world.apply_upgrade(UPGRADE_BY_ID[cid])
        world.cast_fist(1.0)
        for _ in range(12):
            world.update(1.0 / 60.0)
        self.assertTrue(any(e.stun_t > 0.0 for e in enemies[1:]))

    def test_delayed_bomb_spawns_and_explodes(self) -> None:
        world = make_world()
        enemies = [add_enemy(world, B.CORE_X + 60 + i * 75) for i in range(3)]
        world.enabled_archetypes = {"lightning"}
        for cid in ("lightning_chain", "lightning_chain_plus", "lightning_stun",
                    "lightning_bomb"):
            world.pending_upgrades = 1
            world.apply_upgrade(UPGRADE_BY_ID[cid])
        world.stats["lightning_bomb_chance"] = 1.0
        world.cast_fist(1.0)
        for _ in range(12):
            world.update(1.0 / 60.0)
        self.assertGreater(len(world.lightning_bombs), 0)
        for _ in range(75):
            world.update(1.0 / 60.0)
        self.assertEqual(len(world.lightning_bombs), 0)
        self.assertTrue(any(e.hp < 1000.0 for e in enemies))

    def test_death_chain_is_bounded(self) -> None:
        world = make_world()
        source = add_enemy(world, B.CORE_X + 60, hp=1000.0)
        near = add_enemy(world, B.CORE_X + 140, hp=5.0)
        far = add_enemy(world, B.CORE_X + 220, hp=1000.0)
        world.enabled_archetypes = {"lightning"}
        for cid in ("lightning_chain", "lightning_chain_plus", "lightning_stun",
                    "lightning_bomb", "lightning_death"):
            world.pending_upgrades = 1
            world.apply_upgrade(UPGRADE_BY_ID[cid])
        world.stats["lightning_bomb_chance"] = 0.0
        world._chain_lightning(source.x, source.y, 100.0, source.uid, generation=0)
        self.assertTrue(near.dead)
        self.assertLess(far.hp, 1000.0)
        self.assertTrue(far.lightning_tag)

    def test_standard_pool_offers_only_unlocked_archetype_tier(self) -> None:
        world = make_world()
        ids = {u.id for u in available_upgrades(world)}
        self.assertIn("lightning_chain", ids)
        self.assertNotIn("lightning_chain_plus", ids)
        world.pending_upgrades = 1
        world.apply_upgrade(UPGRADE_BY_ID["lightning_chain"])
        ids = {u.id for u in available_upgrades(world)}
        self.assertIn("lightning_chain_plus", ids)

    def test_every_offer_contains_a_path_card(self) -> None:
        from game.upgrades import pick_choices
        world = make_world()
        for _ in range(30):
            choices = pick_choices(world, world.rng, 3)
            self.assertTrue(any(u.archetype for u in choices))
            self.assertEqual(len({u.id for u in choices}), len(choices))

    def test_endless_can_offer_other_archetypes(self) -> None:
        from game.upgrades import pick_choices
        world = GameWorld(seed=12, run_mode="endless", archetype="poison")
        world.pending_upgrades = 1
        world.apply_upgrade(UPGRADE_BY_ID["poison_touch"])
        ids = {u.id for u in available_upgrades(world)}
        self.assertIn("lightning_chain", ids)
        self.assertIn("tide_hit", ids)
        for _ in range(20):
            choices = pick_choices(world, world.rng, 3)
            self.assertTrue(any(u.archetype for u in choices))


if __name__ == "__main__":
    unittest.main()
