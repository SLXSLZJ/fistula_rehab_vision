"""游戏世界纯逻辑测试（不依赖 Qt / 摄像头）。"""
from __future__ import annotations

import unittest

from game import balance as B
from game.upgrades import UPGRADE_BY_ID, available_upgrades, pick_choices
from game.world import GameWorld, Orb, BossBolt


def advance(world: GameWorld, seconds: float) -> None:
    """按 60 FPS 推进（update 内部会把 dt 截断到 DT_MAX，不能一次传大 dt）。"""
    for _ in range(max(1, int(seconds * 60))):
        world.update(1.0 / 60.0)


class GameWorldTest(unittest.TestCase):
    def setUp(self) -> None:
        self.world = GameWorld(seed=42)

    # ---------------------------------------------------------- 飞剑
    def test_perfect_fist_generates_two_pips_and_sword(self) -> None:
        self.world.cast_fist(0.95, hold=3.0)
        self.assertEqual(self.world.reps["fist"], 1)
        self.assertEqual(self.world.pips, 2)
        self.assertEqual(len(self.world.swords), 1)
        self.assertGreater(self.world.swords[0].damage, B.SWORD_BASE_DAMAGE)
        self.assertEqual(self.world.perfect["fist"], 1)

    def test_normal_fist_no_pip_and_low_damage(self) -> None:
        self.world.cast_fist(0.4, hold=0.8)
        self.assertEqual(self.world.pips, 0)
        self.assertLess(self.world.swords[0].damage, self.world.stats["sword_count"] * 20)

    def test_initial_pip_cap_is_ten(self) -> None:
        self.assertEqual(self.world.pip_cap, 10)

    def test_quality_scales_damage(self) -> None:
        world = GameWorld(seed=1)
        world.cast_fist(0.2)
        low = world.swords[0].damage
        world2 = GameWorld(seed=1)
        world2.cast_fist(1.0)
        high = world2.swords[0].damage
        self.assertGreater(high, low * 1.5)

    def test_pip_cap(self) -> None:
        for _ in range(10):
            self.world.cast_fist(0.95)
        self.assertEqual(self.world.pips, self.world.pip_cap)

    def test_sword_lingers_then_auto_returns(self) -> None:
        self.world._spawners = []
        self.world.cast_fist(0.4)
        advance(self.world, B.SWORD_OUT_TIME + 0.05)
        self.assertTrue(any(s.lingering for s in self.world.swords))
        self.assertGreater(self.world.sword_recall_window, 0.0)
        advance(self.world, B.SWORD_LINGER_TIME + 0.15)
        self.assertFalse(any(s.lingering for s in self.world.swords))
        self.assertEqual(self.world.pips, 0)

    def test_perfect_recall_adds_pip_and_return_damage(self) -> None:
        self.world._spawners = []
        self.world.cast_fist(0.4)                 # 非完美出剑：不再产生剑气
        self.assertEqual(self.world.pips, 0)
        advance(self.world, B.SWORD_OUT_TIME + 0.05)
        sword = self.world.swords[0]
        self.assertTrue(sword.lingering)
        self.assertGreater(self.world.sword_recall_window, 0.0)
        base_return = sword.return_damage
        self.world.pose = "fist"
        self.world.update(1.0 / 60.0)
        self.assertEqual(self.world.pips, 1)
        self.assertTrue(sword.returning)
        self.assertAlmostEqual(sword.return_damage,
                               base_return * B.SWORD_PERFECT_RETURN_MULT)
        self.assertTrue(sword.perfect_return)

    def test_late_recall_is_not_perfect(self) -> None:
        self.world._spawners = []
        self.world.cast_fist(0.4)
        advance(self.world, B.SWORD_OUT_TIME + 0.05)
        advance(self.world, B.SWORD_PERFECT_WINDOW + 0.1)
        self.assertEqual(self.world.sword_recall_window, 0.0)
        sword = self.world.swords[0]
        self.assertTrue(sword.lingering)
        base_return = sword.return_damage
        self.world.pose = "fist"
        self.world.update(1.0 / 60.0)
        self.assertTrue(sword.returning)
        self.assertEqual(self.world.pips, 0)
        self.assertAlmostEqual(sword.return_damage, base_return)

    # ---------------------------------------------------------- 剑域
    def test_domain_cast_consumes_pips_and_records_rep(self) -> None:
        self.world.pips = 5
        self.assertTrue(self.world.cast_domain(0.9))
        self.assertTrue(self.world.domain.active)
        self.assertEqual(self.world.pips, 3)
        self.assertEqual(self.world.reps["domain"], 1)
        self.assertEqual(self.world.perfect["domain"], 1)

    def test_domain_auto_collapses(self) -> None:
        self.world.pips = 5
        self.assertTrue(self.world.cast_domain(0.9))
        advance(self.world, B.DOMAIN_DURATION + 0.2)
        self.assertFalse(self.world.domain.active)
        self.assertGreater(self.world.domain_lock, 0.0)
        self.assertEqual(self.world.reps["domain"], 1)

    def test_domain_damages_enemies_inside(self) -> None:
        self.world.pips = 5
        self.world.cast_domain(0.9)
        enemy = self.world.spawn_enemy("blob", B.CORE_X + 100, B.CORE_Y)
        enemy.spawn_t = 0.0
        enemy.speed = 0.0
        hp_before = enemy.hp
        advance(self.world, 0.7)
        enemy2 = [e for e in self.world.enemies if e.uid == enemy.uid]
        self.assertTrue(enemy2)
        self.assertLess(enemy2[0].hp, hp_before)

    def test_domain_without_pips_uses_micro_version(self) -> None:
        self.world.pips = 0
        self.assertTrue(self.world.cast_domain(0.5))
        self.assertFalse(self.world.domain.full)
        self.assertEqual(self.world.reps["domain"], 1)
        self.assertEqual(self.world.pips, 0)

    def test_domain_burst_kills_weak_enemy(self) -> None:
        self.world.pips = 5
        self.world.cast_domain(0.9)
        # 放在域内但不与光核接触的位置；高血量敌人会在收束爆发时被击杀
        enemy = self.world.spawn_enemy("shell", B.CORE_X + 100, B.CORE_Y)
        enemy.spawn_t = 0.0
        enemy.speed = 0.0
        advance(self.world, B.DOMAIN_DURATION + 0.2)
        self.assertEqual(self.world.kills, 1)
        self.assertTrue(enemy.dead)

    def test_domain_manual_detonate(self) -> None:
        self.world.pips = 5
        self.world.cast_domain(0.9)
        enemy = self.world.spawn_enemy("shell", B.CORE_X + 100, B.CORE_Y)
        enemy.spawn_t = 0.0
        enemy.speed = 0.0
        advance(self.world, 0.8)
        self.assertTrue(self.world.detonate_domain())
        self.assertFalse(self.world.domain.active)
        self.assertTrue(enemy.dead)
        self.assertEqual(self.world.kills, 1)
        # 引爆不重复计入训练次数（结阵时已计 1 次）
        self.assertEqual(self.world.reps["domain"], 1)
        # 手动引爆后可以直接结下一发（资源/手势节奏限速）
        self.assertTrue(self.world.cast_domain(0.8))
        self.assertEqual(self.world.reps["domain"], 2)

    def test_detonate_without_active_domain(self) -> None:
        self.assertFalse(self.world.detonate_domain())

    def test_domain_lock_after_collapse(self) -> None:
        self.world.pips = 5
        self.world.cast_domain(0.9)
        advance(self.world, B.DOMAIN_DURATION + 0.2)
        self.assertFalse(self.world.cast_domain(0.9))
        advance(self.world, B.DOMAIN_LOCK + 0.2)
        self.assertTrue(self.world.cast_domain(0.9))

    # ---------------------------------------------------------- 结印
    def test_seal_time_slow_after_first_seal(self) -> None:
        self.assertAlmostEqual(self.world.seal_time_scale, 1.0)
        self.world.tap_seal(0.9)
        self.assertAlmostEqual(self.world.seal_time_scale, B.SEAL_TIME_SLOW)
        for _ in range(3):
            advance(self.world, 0.35)
            self.world.tap_seal(0.9)
        self.assertAlmostEqual(self.world.seal_time_scale, 1.0)

    def test_seal_slow_reduces_enemy_movement(self) -> None:
        normal = GameWorld(seed=1)
        slowed = GameWorld(seed=1)
        for world in (normal, slowed):
            enemy = world.spawn_enemy("blob", B.CORE_X + 200, B.CORE_Y)
            enemy.spawn_t = 0.0
            enemy.speed = 100.0
        slowed.tap_seal(0.9)
        advance(normal, 1.0)
        advance(slowed, 1.0)
        normal_enemy = normal.enemies[0]
        slowed_enemy = slowed.enemies[0]
        normal_moved = (B.CORE_X + 200) - normal_enemy.x
        slowed_moved = (B.CORE_X + 200) - slowed_enemy.x
        self.assertGreater(normal_moved, slowed_moved * 2.0)
    def test_seal_ultimate_consumes_all_pips(self) -> None:
        self.world.pips = 5
        enemy = self.world.spawn_enemy("blob", B.CORE_X + 100, B.CORE_Y)
        enemy.spawn_t = 0.0
        for _ in range(4):
            self.world.tap_seal(0.9)
            advance(self.world, 0.35)
        self.assertEqual(self.world.reps["seal"], 1)
        self.assertEqual(self.world.pips, 0)
        self.assertEqual(self.world.total_pips_spent, 5)
        self.assertGreaterEqual(self.world.kills, 0)

    def test_seal_min_interval(self) -> None:
        self.assertIsNotNone(self.world.tap_seal(0.9))
        self.assertIsNone(self.world.tap_seal(0.9))
        advance(self.world, 0.35)
        self.assertIsNotNone(self.world.tap_seal(0.9))

    # ---------------------------------------------------------- 敌人 / 核心
    def test_enemy_reaching_core_damages_player(self) -> None:
        enemy = self.world.spawn_enemy("blob", B.CORE_X + 10, B.CORE_Y)
        enemy.spawn_t = 0.0
        self.world.update(0.1)
        self.assertEqual(self.world.hearts, B.HEARTS_BASE - 1)

    def test_core_defeat_ends_run(self) -> None:
        self.world.hearts = 1
        self.world.damage_core(1)
        self.assertTrue(self.world.finished)
        self.assertEqual(self.world.outcome, "lose")

    def test_boss_kill_wins(self) -> None:
        self.world.boss_spawned = True
        boss = self.world.spawn_enemy("boss", B.CORE_X + 200, B.CORE_Y)
        boss.spawn_t = 0.0
        self.world._deal_damage(boss, boss.max_hp + 1, "seal")
        self.world.update(0.01)
        self.assertTrue(self.world.boss_killed)
        self.assertTrue(self.world.finished)
        self.assertEqual(self.world.outcome, "win")

    def test_boss_hp_lowered_and_ranged_attack(self) -> None:
        boss = self.world.spawn_enemy("boss", B.CORE_X + 200, B.CORE_Y)
        boss.spawn_t = 0.0
        boss.speed = 0.0
        boss.ranged_t = 0.0
        boss.attack_cd = 0.0
        self.assertEqual(boss.max_hp, 760.0)
        self.world.update(0.1)
        self.assertEqual(boss.state, "ranged_telegraph")
        advance(self.world, B.BOSS_RANGED_WINDUP + 0.1)
        self.assertEqual(len(self.world.boss_bolts), 2 + boss.boss_phase)
        self.assertGreaterEqual(boss.attack_cd, 0.0)

    def test_sword_destroys_boss_bolt(self) -> None:
        self.world._spawners = []
        target = self.world.spawn_enemy("blob", B.CORE_X + 250, B.CORE_Y)
        target.spawn_t = 0.0
        target.speed = 0.0
        bolt = BossBolt(x=B.CORE_X + 100, y=B.CORE_Y,
                        vx=0.0, vy=0.0, damage=1)
        self.world.boss_bolts.append(bolt)
        self.world.cast_fist(0.4)
        advance(self.world, 0.2)
        self.assertTrue(bolt.dead)

    # ---------------------------------------------------------- 成长
    def test_level_up_sets_pending_upgrade(self) -> None:
        self.world.xp = B.xp_need(1)
        self.world.update(0.01)
        self.assertEqual(self.world.level, 2)
        self.assertGreaterEqual(self.world.pending_upgrades, 1)

    def test_apply_upgrade(self) -> None:
        self.world.pending_upgrades = 1
        upgrade = UPGRADE_BY_ID["heart"]
        hearts_before = self.world.max_hearts
        self.assertTrue(self.world.apply_upgrade(upgrade))
        self.assertEqual(self.world.pending_upgrades, 0)
        self.assertEqual(self.world.max_hearts, hearts_before + 1)
        self.assertEqual(self.world.upgrade_levels["heart"], 1)

    def test_upgrade_choices_unique_and_available(self) -> None:
        choices = pick_choices(self.world, self.world.rng, 3)
        self.assertEqual(len({c.id for c in choices}), len(choices))
        for c in choices:
            self.assertIn(c, available_upgrades(self.world))

    def test_sword_count_upgrade(self) -> None:
        self.world.pending_upgrades = 2
        self.world.apply_upgrade(UPGRADE_BY_ID["sword_count"])
        self.world.apply_upgrade(UPGRADE_BY_ID["sword_count"])
        self.world.cast_fist(0.9)
        self.assertEqual(len(self.world.swords), 3)

    def test_sword_directions_upgrade_fires_extra_sword(self) -> None:
        self.world.pending_upgrades = 1
        self.assertTrue(self.world.apply_upgrade(UPGRADE_BY_ID["sword_directions"]))
        e1 = self.world.spawn_enemy("blob", B.CORE_X + 100, B.CORE_Y)
        e2 = self.world.spawn_enemy("blob", B.CORE_X, B.CORE_Y + 150)
        e1.spawn_t = 0.0
        e2.spawn_t = 0.0
        self.world.cast_fist(0.4)
        self.assertEqual(len(self.world.swords), 2)
        angles = sorted(s.angle for s in self.world.swords)
        # 主方向约 0，额外方向约 π/2（第二近敌人）
        self.assertAlmostEqual(angles[0], 0.0, places=3)
        self.assertAlmostEqual(angles[1], 1.5708, places=3)

    def test_sword_size_upgrade(self) -> None:
        self.world.pending_upgrades = 1
        self.assertTrue(self.world.apply_upgrade(UPGRADE_BY_ID["sword_size"]))
        self.assertAlmostEqual(self.world.stats["sword_size_mult"], 1.2)

    def test_sword_explode_upgrade_hits_nearby_enemy(self) -> None:
        self.world._spawners = []
        self.world.pending_upgrades = 1
        self.assertTrue(self.world.apply_upgrade(UPGRADE_BY_ID["sword_explode"]))
        primary = self.world.spawn_enemy("shell", B.CORE_X + 100, B.CORE_Y)
        nearby = self.world.spawn_enemy("shell", B.CORE_X + 100, B.CORE_Y + 50)
        for e in (primary, nearby):
            e.spawn_t = 0.0
            e.speed = 0.0
        hp_before = nearby.hp
        self.world.cast_fist(0.4)
        advance(self.world, 0.25)
        self.assertLess(primary.hp, primary.max_hp)
        self.assertLess(nearby.hp, hp_before)

    def test_upgrade_xp_requirement_reduced(self) -> None:
        self.assertEqual(B.xp_need(1), 7)
        self.assertEqual(B.xp_need(2), 17)
        # 9 级后每级成长从 +51 降到 +41（约 -20%）
        self.assertEqual(B.xp_need(9), 211)
        self.assertEqual(B.xp_need(30), 1072)

    def test_difficulty_modifiers(self) -> None:
        self.world.set_difficulty("guardian")
        self.assertAlmostEqual(self.world.difficulty_xp_mult, 1.0)
        self.assertAlmostEqual(self.world.difficulty_enemy_speed_mult, 1.0)
        self.world.set_difficulty("array")
        self.assertAlmostEqual(self.world.difficulty_xp_mult, 1.2)
        self.assertAlmostEqual(self.world.difficulty_enemy_speed_mult, 1.0)
        self.world.set_difficulty("rehab")
        self.assertAlmostEqual(self.world.difficulty_xp_mult, 1.2)
        self.assertAlmostEqual(self.world.difficulty_enemy_speed_mult, 0.8)
        self.assertAlmostEqual(self.world.enemy_speed_scale,
                               B.ENEMY_SPEED_SCALE * 0.8)

    def test_difficulty_changes_xp_gain(self) -> None:
        baseline = GameWorld(seed=3)
        array = GameWorld(seed=3)
        baseline._spawners = []
        array._spawners = []
        array.set_difficulty("array")
        for w in (baseline, array):
            w.orbs.append(Orb(x=B.CORE_X + 10, y=B.CORE_Y, value=1.0, delay=0.0))
            w.update(0.05)
        self.assertAlmostEqual(baseline.xp, 1.0)
        self.assertAlmostEqual(array.xp, 1.2)

    def test_difficulty_wave_and_boss_profiles(self) -> None:
        guardian = GameWorld(seed=4)
        array = GameWorld(seed=4)
        rehab = GameWorld(seed=4)
        array.set_difficulty("array")
        rehab.set_difficulty("rehab")
        self.assertEqual(guardian._spawners[0]["spec"].cap, 6)
        self.assertEqual(array._spawners[0]["spec"].cap, 6)
        self.assertEqual(rehab._spawners[0]["spec"].cap, 5)
        # 入阵者/康复者的波次上限比大守护者低
        self.assertLess(rehab._spawners[4]["spec"].cap,
                        guardian._spawners[4]["spec"].cap)
        boss_g = guardian.spawn_enemy("boss", B.CORE_X + 200, B.CORE_Y)
        boss_a = array.spawn_enemy("boss", B.CORE_X + 200, B.CORE_Y)
        boss_r = rehab.spawn_enemy("boss", B.CORE_X + 200, B.CORE_Y)
        self.assertAlmostEqual(boss_g.max_hp, 760.0)
        self.assertAlmostEqual(boss_a.max_hp, 760.0 * 0.92)
        self.assertAlmostEqual(boss_r.max_hp, 760.0 * 0.80)
        self.assertEqual(boss_r.damage, 1)
        self.assertAlmostEqual(rehab.boss_attack_cooldown, 3.3)

    # ---------------------------------------------------------- 结算
    def test_result_summary_fields(self) -> None:
        self.world.cast_fist(0.9)
        self.world.outcome = "win"
        summary = self.world.result_summary()
        for key in ("outcome", "reps", "quality", "kills", "upgrades", "max_combo"):
            self.assertIn(key, summary)
        self.assertEqual(summary["reps"]["fist"], 1)

    def test_perfect_sword_parries_telegraphing_charger(self) -> None:
        charger = self.world.spawn_enemy("charger", B.CORE_X + 70, B.CORE_Y)
        charger.spawn_t = 0.0
        charger.state = "telegraph"
        charger.state_t = 1.0
        self.world.cast_fist(0.95)
        for _ in range(40):
            self.world.update(1.0 / 60.0)
        self.assertTrue(charger.dead)
        self.assertEqual(self.world.kills, 1)

    def test_wave_spawns_after_grace_period(self) -> None:
        self.world.time = 2.6
        self.world.update(0.1)
        self.assertGreaterEqual(self.world.alive_count(), 1)


if __name__ == "__main__":
    unittest.main()
