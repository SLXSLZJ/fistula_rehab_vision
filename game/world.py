"""《掌中剑域》游戏世界：纯逻辑，不依赖 Qt，可离线测试。

世界只接收"动作事件"（出剑 / 剑域展开·收束 / 结印），不关心输入来自
键盘还是摄像头。这样：
- 键盘演示模式：页面把按键换算成质量分数后调用同样的方法；
- 摄像头模式：手势识别器把识别结果换算成质量分数后调用同样的方法；
- 单元测试：直接调用方法即可验证战斗逻辑。
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Set, Tuple

from . import balance as B
from .mathutil import circle_hit, clamp, dist, unit
from .upgrades import Upgrade, apply_upgrade as _apply_upgrade, default_stats, pick_choices


# ------------------------------------------------------------------ 实体
@dataclass
class Enemy:
    uid: int
    kind: str
    x: float
    y: float
    hp: float
    max_hp: float
    speed: float
    radius: float
    xp: int
    damage: int
    armor: float = 1.0
    vx: float = 0.0
    vy: float = 0.0
    phase: float = 0.0
    wobble: float = 0.0
    state: str = "move"
    state_t: float = 0.0
    special_t: float = 0.0
    flash: float = 0.0
    slow: float = 0.0
    spawn_t: float = 0.55
    hit_cd: float = 0.0
    attack_cd: float = 0.0
    ranged_t: float = 0.0
    boss_phase: int = 1
    dead: bool = False
    stun_t: float = 0.0
    stun_cd: float = 0.0
    wet_t: float = 0.0
    poison_dps: float = 0.0
    poison_slow: float = 0.0
    poison_tick: float = 0.0
    poison_spread_t: float = 0.0
    poison_burst_used: bool = False
    lightning_tag: bool = False
    lightning_damage: float = 0.0
    lightning_death_used: bool = False
    tide_cd: float = 0.0
    collision_cd: float = 0.0


@dataclass
class Sword:
    x: float
    y: float
    vx: float
    vy: float
    damage: float
    return_damage: float
    pierce: int
    life: float
    returning: bool = False
    lingering: bool = False
    linger_t: float = 0.0
    perfect_return: bool = False
    dead: bool = False
    perfect: bool = False
    hit_ids: Set[int] = field(default_factory=set)
    trail: List[Tuple[float, float]] = field(default_factory=list)
    angle: float = 0.0


@dataclass
class Bolt:
    x: float
    y: float
    vx: float
    vy: float
    damage: float
    life: float = 0.9
    dead: bool = False
    hit_ids: Set[int] = field(default_factory=set)


@dataclass
class BossBolt:
    x: float
    y: float
    vx: float
    vy: float
    damage: int
    life: float = B.BOSS_RANGED_LIFE
    radius: float = B.BOSS_RANGED_RADIUS
    dead: bool = False


@dataclass
class Orb:
    x: float
    y: float
    value: float
    delay: float = B.XP_ORB_DELAY
    dead: bool = False
    phase: float = 0.0


@dataclass
class Particle:
    x: float
    y: float
    vx: float
    vy: float
    life: float
    max_life: float
    size: float
    color: str
    kind: str = "spark"
    angle: float = 0.0


@dataclass
class FloatText:
    x: float
    y: float
    text: str
    life: float
    color: str = "gold"
    size: int = 16


@dataclass
class LightningArc:
    points: List[Tuple[float, float]]
    life: float = 0.22
    max_life: float = 0.22


@dataclass
class LightningBomb:
    x: float
    y: float
    timer: float
    damage: float
    radius: float


@dataclass
class TideWave:
    uid: int
    distance: float
    damage: float
    timer: float


@dataclass
class DomainState:
    active: bool = False
    radius: float = 0.0
    duration: float = 0.0
    timer: float = 0.0
    slow: float = 0.0
    dot: float = 0.0
    dot_t: float = 0.0
    full: bool = True
    quality: float = 0.6
    age: float = 0.0


# ------------------------------------------------------------------ 世界
class GameWorld:
    """一局游戏的全部状态与规则。"""

    def __init__(self, seed: Optional[int] = None, mode: str = "keyboard",
                 run_mode: str = "standard", archetype: str = ""):
        self.rng = random.Random(seed)
        self.mode = mode
        self.run_mode = run_mode if run_mode in ("standard", "endless") else "standard"
        self.archetype = archetype
        self.endless = self.run_mode == "endless"
        self.threat_tier = 1
        self.level_cap = B.ENDLESS_LEVEL_CAP if self.endless else None
        self._spawn_cycle = 1
        self._boss_spawn_count = 0
        self.time = 0.0
        self.finished = False
        self.outcome = ""                     # "win" / "lose"
        self.difficulty_key = B.DEFAULT_DIFFICULTY
        self.difficulty_xp_mult = 1.0
        self.difficulty_enemy_speed_mult = 1.0
        self.boss_profile = B.DIFFICULTY_BOSS[B.DEFAULT_DIFFICULTY]
        self.boss_attack_cooldown = float(self.boss_profile["attack_cd"])

        self._uid = 0
        self.enemies: List[Enemy] = []
        self.swords: List[Sword] = []
        self.bolts: List[Bolt] = []
        self.boss_bolts: List[BossBolt] = []
        self.orbs: List[Orb] = []
        self.particles: List[Particle] = []
        self.texts: List[FloatText] = []
        self.lightning_arcs: List[LightningArc] = []
        self.lightning_bombs: List[LightningBomb] = []
        self.tide_waves: List[TideWave] = []
        self.lightning_cd = 0.0
        # 所选主修只决定免费起始卡；其他流派卡仍可在升级时出现，
        # 这样高威胁阶段可以转型、兼修并触发跨流派联动。
        self.enabled_archetypes: Set[str] = {"lightning", "poison", "tide"}
        self.boss: Optional[Enemy] = None
        self.boss_spawned = False
        self.boss_killed = False
        self._boss_last_dash = -999.0
        self.boss_qte_active = False
        self.boss_qte_paused = False
        self.boss_qte_timer = 0.0
        self.boss_qte_total = 0.0
        self.boss_qte_fingers: Set[str] = set()
        self.boss_qte_qualities: List[float] = []
        self.boss_qte_cooldown = 0.0
        self.boss_qte_success = False
        self.boss_poise = B.BOSS_POISE_MAX
        self.boss_poise_max = B.BOSS_POISE_MAX
        self._boss_anchor = (B.CORE_X, B.CORE_Y - 300.0)
        self._boss_anchor_t = 0.0
        self._boss_summon_count = 0
        self._boss_ranged_count = 0

        # 玩家
        self.hearts = B.HEARTS_BASE
        self.max_hearts = B.HEARTS_BASE
        self.invuln = 0.0
        self.shields = 0
        self.pips = 0
        self.xp = 0.0
        self.level = 1
        self.pending_upgrades = 0
        self.combo = 0
        self.max_combo = 0
        self.kills = 0

        # 战机
        self.pose = "open"                    # 供渲染的手势姿态
        self.fist_charge = 0.0                # 0~1 蓄势（供渲染）
        self.fist_charging = False
        self.camera_hand = False              # 摄像头模式：是否检测到手
        self.camera_quality = 1.0
        self.domain = DomainState()
        self.domain_lock = 0.0
        self.sword_recall_window = 0.0       # 到达最远距离后的完美收剑窗口
        self.seal_index = 0
        self.seal_qualities: List[float] = []
        self.seal_lock = 0.0
        self.seal_last_time = -999.0
        self.announce_text = ""
        self.announce_t = 0.0
        self.screen_flash = 0.0
        self.flash_color = "gold"

        # 成长
        self.upgrade_levels: Dict[str, int] = {}
        self.upgrade_names: List[str] = []
        self.stats: Dict[str, float] = default_stats()
        self.pip_cap = int(self.stats["pip_cap"])

        # 动作次数统计（与评估系统 1:1 对应）
        self.reps = {"fist": 0, "domain": 0, "seal": 0}
        self.quality_sum = {"fist": 0.0, "domain": 0.0, "seal": 0.0}
        self.perfect = {"fist": 0, "domain": 0, "seal": 0}
        self.total_pips_generated = 0
        self.total_pips_spent = 0
        self.heal_counter = 0
        self.bloodthirst_acc = 0.0
        self.pip_overflow = 0
        self.last_action: Dict[str, object] = {}
        self.last_action_t = 0.0

        # 波次
        self._spawners = self._make_spawners(self.difficulty_key)

    def _make_spawners(self, key: str) -> List[dict]:
        specs = B.DIFFICULTY_WAVES.get(key, B.WAVES)
        return [{"spec": s, "timer": 0.0} for s in specs]

    def set_difficulty(self, key: str) -> None:
        """设置难度：影响经验、敌人速度、波次曲线与 Boss 参数。"""
        spec = B.DIFFICULTIES.get(key)
        if spec is None:
            key = B.DEFAULT_DIFFICULTY
            spec = B.DIFFICULTIES[key]
        self.difficulty_key = key
        self.difficulty_xp_mult = float(spec["xp_mult"])
        self.difficulty_enemy_speed_mult = float(spec["enemy_speed_mult"])
        self.boss_profile = B.DIFFICULTY_BOSS.get(key, B.DIFFICULTY_BOSS[B.DEFAULT_DIFFICULTY])
        self.boss_attack_cooldown = float(self.boss_profile["attack_cd"])
        self._spawners = self._make_spawners(key)

    @property
    def enemy_speed_scale(self) -> float:
        return B.ENEMY_SPEED_SCALE * self.difficulty_enemy_speed_mult

    @property
    def cycle_time(self) -> float:
        if not self.endless:
            return self.time
        return self.time % B.ENDLESS_THREAT_INTERVAL

    def _threat_mults(self) -> Tuple[float, float, float, float]:
        tier = max(1, self.threat_tier)
        return (
            1.0 + B.ENDLESS_HP_GROWTH * (tier - 1),
            1.0 + B.ENDLESS_DAMAGE_GROWTH * (tier - 1),
            1.0 + B.ENDLESS_SPEED_GROWTH * (tier - 1),
            1.0 + B.ENDLESS_XP_GROWTH * (tier - 1),
        )

    # -------------------------------------------------------------- 对外事件
    def update(self, dt: float) -> None:
        if self.finished:
            return
        dt = min(max(dt, 0.0), B.DT_MAX)
        self.time += dt
        self.domain_lock = max(0.0, self.domain_lock - dt)
        self.seal_lock = max(0.0, self.seal_lock - dt)
        self.lightning_cd = max(0.0, self.lightning_cd - dt)
        self.sword_recall_window = max(0.0, self.sword_recall_window - dt)
        self.invuln = max(0.0, self.invuln - dt)
        self.last_action_t = max(0.0, self.last_action_t - dt)
        self.announce_t = max(0.0, self.announce_t - dt)
        self.screen_flash = max(0.0, self.screen_flash - dt * 2.2)

        self._spawn(dt)
        self._update_enemies(dt)
        self._update_boss_bolts(dt)
        self._update_swords(dt)
        self._update_bolts(dt)
        self._update_orbs(dt)
        self._update_domain(dt)
        self._update_lightning(dt)
        self._update_tide_waves(dt)
        self._update_effects(dt)
        self._update_seals(dt)
        self._update_boss_spawn()
        self._update_boss_qte(dt)

        if self.finished:
            return
        if self.endless:
            # 无尽模式只由守护值归零结束；Boss 击杀不会结束本局。
            return
        if self.boss_killed:
            self._finish("win")
        elif self.time >= B.RUN_TIME:
            self._finish("win")

    # 出剑：一次有效握拳/松拳循环
    def cast_fist(self, quality: float, hold: float = 0.0) -> None:
        if self.finished:
            return
        q = clamp(quality)
        perfect = q >= B.PERFECT_Q
        mult = B.DAMAGE_Q_MIN + B.DAMAGE_Q_RANGE * q
        damage = B.SWORD_BASE_DAMAGE * mult * self.stats["sword_damage_mult"]
        if perfect:
            damage *= self.stats["perfect_damage_mult"]
        count = int(self.stats["sword_count"])
        target = self.nearest_enemy()
        if target is not None:
            base_angle = math.atan2(target.y - B.CORE_Y, target.x - B.CORE_X)
        else:
            base_angle = self.rng.uniform(0.0, math.tau)

        for i in range(count):
            fan = math.radians(B.SWORD_FAN_DEG) * (i - (count - 1) / 2.0)
            ang = base_angle + fan
            self.swords.append(Sword(
                x=B.CORE_X, y=B.CORE_Y,
                vx=math.cos(ang) * B.SWORD_SPEED,
                vy=math.sin(ang) * B.SWORD_SPEED,
                damage=damage,
                return_damage=damage * B.SWORD_RETURN_RATIO * self.stats["sword_return_mult"],
                pierce=int(self.stats["sword_pierce"]),
                life=B.SWORD_OUT_TIME,
                angle=ang,
                perfect=perfect,
            ))

        # 两仪：额外攻击方向（优先第二近敌人，无目标时反向）
        extra_dirs = int(self.stats.get("sword_extra_directions", 0))
        if extra_dirs > 0:
            extra_angle = self._extra_sword_angle(base_angle)
            for _ in range(extra_dirs):
                self.swords.append(Sword(
                    x=B.CORE_X, y=B.CORE_Y,
                    vx=math.cos(extra_angle) * B.SWORD_SPEED,
                    vy=math.sin(extra_angle) * B.SWORD_SPEED,
                    damage=damage,
                    return_damage=damage * B.SWORD_RETURN_RATIO * self.stats["sword_return_mult"],
                    pierce=int(self.stats["sword_pierce"]),
                    life=B.SWORD_OUT_TIME,
                    angle=extra_angle,
                    perfect=perfect,
                ))

        # 只有完美出剑才产生剑气；完美收剑另有一次额外收益
        gain = (1 + 1 + int(self.stats["perfect_pip_bonus"])) if perfect else 0
        if gain > 0:
            self._gain_pips(gain)
        self._record_rep("fist", q, perfect)
        self._set_last_action("fist", q, perfect)
        self._burst(B.CORE_X, B.CORE_Y, 8 if perfect else 5,
                    "gold" if perfect else "cyan", 90.0)
        if perfect:
            self.announce("剑鸣 · 完美出剑", 0.9)
            self.screen_flash = 0.35
            self.flash_color = "gold"

    def recall_swords(self) -> bool:
        """收剑：飞剑到达最远距离悬停时，握拳可提前回收。

        最远距离后的前 0.7 秒为完美收剑窗口：
        - 返航伤害 × SWORD_PERFECT_RETURN_MULT；
        - 额外获得 1 格剑气。
        窗口外提前收剑或 2 秒自动收剑均为普通收剑。
        """
        if self.finished:
            return False
        lingering = [s for s in self.swords
                     if s.lingering and not s.returning and not s.dead]
        if not lingering:
            return False
        perfect = self.sword_recall_window > 0.0
        for s in lingering:
            if perfect:
                s.return_damage *= B.SWORD_PERFECT_RETURN_MULT
                s.perfect_return = True
            self._start_return(s)
        if perfect:
            self.sword_recall_window = 0.0
            before = self.pips
            self._gain_pips(B.SWORD_PERFECT_RETURN_PIPS)
            self.announce("完美收剑 · 剑气 +1" if self.pips > before else "完美收剑", 1.1)
            self.screen_flash = max(self.screen_flash, 0.32)
            self.flash_color = "gold"
            self._burst(B.CORE_X, B.CORE_Y, 16, "gold", 180.0)
        return True

    # 剑域：五指并拢结阵（一次施放，剑域自动收束；不再由张手触发）
    def cast_domain(self, quality: float = 0.7) -> bool:
        if self.finished or self.domain.active or self.domain_lock > 0.0:
            return False
        q = clamp(quality)
        full = self.pips >= B.DOMAIN_COST
        if full:
            self.pips -= B.DOMAIN_COST
            self.total_pips_spent += B.DOMAIN_COST
        radius_mult = self.stats["domain_radius_mult"]
        if full:
            radius = B.DOMAIN_RADIUS * radius_mult
            duration = B.DOMAIN_DURATION + self.stats["domain_duration_bonus"]
            slow = B.DOMAIN_SLOW + self.stats["domain_slow_bonus"]
            dot = B.DOMAIN_DOT
        else:
            radius = B.DOMAIN_MICRO_RADIUS * radius_mult
            duration = B.DOMAIN_MICRO_DURATION
            slow = B.DOMAIN_MICRO_SLOW
            dot = B.DOMAIN_MICRO_DOT
        self.domain = DomainState(
            active=True, radius=radius, duration=duration, timer=duration,
            slow=slow, dot=dot, dot_t=B.DOMAIN_DOT_INTERVAL, full=full,
            quality=q,
        )
        self._record_rep("domain", q, q >= B.PERFECT_Q)
        self._set_last_action("domain", q, q >= B.PERFECT_Q, label="剑域结阵")
        self.screen_flash = 0.3
        self.flash_color = "cyan"
        self._burst(B.CORE_X, B.CORE_Y, 22, "cyan", 220.0)
        return True

    # 剑域：张开引爆（手动收束）
    def detonate_domain(self) -> bool:
        if self.finished or not self.domain.active:
            return False
        self.announce("剑域 · 引爆", 0.8)
        self.screen_flash = max(self.screen_flash, 0.35)
        self.flash_color = "cyan"
        self._collapse_domain(auto=False)
        # 手动引爆不进入长调息：本轮并拢可以直接结下一发，资源与手势节奏自然限速
        self.domain_lock = 0.0
        return True

    # 结印：每次触碰推进一枚印
    def tap_seal(self, quality: float = 0.85) -> Optional[str]:
        if self.finished or self.seal_lock > 0.0:
            return None
        self.seal_lock = B.SEAL_MIN_INTERVAL
        q = clamp(quality)
        target = B.SEAL_TARGETS[min(self.seal_index, 3)]
        if self.seal_index == 0:
            # 结下第一枚印后进入"时缓"：敌人动作时间减缓，给精细动作留出安全窗口
            self.announce("结印 · 时缓", 1.0)
            self.screen_flash = max(self.screen_flash, 0.2)
            self.flash_color = "violet"
        bolt_damage = B.SEAL_BOLT_DAMAGE * self.stats["seal_damage_mult"] * (0.65 + 0.7 * q)
        enemy = self.nearest_enemy()
        if enemy is not None:
            ang = math.atan2(enemy.y - B.CORE_Y, enemy.x - B.CORE_X)
        else:
            ang = self.rng.uniform(0.0, math.tau)
        self.bolts.append(Bolt(
            x=B.CORE_X, y=B.CORE_Y,
            vx=math.cos(ang) * 700.0, vy=math.sin(ang) * 700.0,
            damage=bolt_damage,
        ))
        self._burst(B.CORE_X, B.CORE_Y, 4, "violet", 70.0)
        self.seal_index += 1
        self.seal_qualities.append(q)
        self.seal_last_time = self.time
        self._set_last_action("seal_part", q, False, label=f"剑印·{B.SEAL_LABELS.get(target, '')}")
        if self.seal_index >= len(B.SEAL_TARGETS):
            self._cast_ultimate()
        return target

    def apply_upgrade(self, upgrade: Upgrade) -> bool:
        if self.finished or self.pending_upgrades <= 0:
            return False
        if self.upgrade_levels.get(upgrade.id, 0) >= upgrade.max_level:
            return False
        _apply_upgrade(self, upgrade)
        self.pip_cap = int(self.stats["pip_cap"])
        self.pending_upgrades -= 1
        return True

    def draw_upgrade_choices(self, n: int = 3) -> List[Upgrade]:
        return pick_choices(self, self.rng, n)

    # -------------------------------------------------------------- 查询
    def nearest_enemy(self, x: float = B.CORE_X, y: float = B.CORE_Y) -> Optional[Enemy]:
        best: Optional[Enemy] = None
        best_d = float("inf")
        for e in self.enemies:
            if e.dead or e.spawn_t > 0.2:
                continue
            d = dist(x, y, e.x, e.y)
            if d < best_d:
                best, best_d = e, d
        return best

    def enemies_within(self, x: float, y: float, radius: float) -> List[Enemy]:
        return [e for e in self.enemies
                if not e.dead and dist(x, y, e.x, e.y) <= radius + e.radius]

    def _extra_sword_angle(self, primary_angle: float) -> float:
        """两仪：优先瞄准第二近的敌人；没有第二目标时向反方向发射。"""
        candidates = [e for e in self.enemies if not e.dead and e.spawn_t <= 0.2]
        if len(candidates) >= 2:
            candidates.sort(key=lambda e: dist(e.x, e.y, B.CORE_X, B.CORE_Y))
            target = candidates[1]
            return math.atan2(target.y - B.CORE_Y, target.x - B.CORE_X)
        return primary_angle + math.pi

    def alive_count(self, kind: Optional[str] = None) -> int:
        if kind is None:
            return sum(1 for e in self.enemies if not e.dead)
        return sum(1 for e in self.enemies if not e.dead and e.kind == kind)

    @property
    def seal_time_scale(self) -> float:
        """结印时缓：结下第一枚印后敌人动作变慢；成阵/超时后恢复。"""
        if 0 < self.seal_index < len(B.SEAL_TARGETS):
            return B.SEAL_TIME_SLOW
        return 1.0

    def xp_need(self) -> int:
        return B.xp_need(self.level)

    def quality_avg(self, gesture: str) -> float:
        reps = self.reps.get(gesture, 0)
        if reps <= 0:
            return 0.0
        return 100.0 * self.quality_sum[gesture] / reps

    def result_summary(self) -> dict:
        wave = B.wave_label(self.cycle_time)
        if self.endless:
            wave = f"威胁{self.threat_tier} · {wave}"
        return {
            "outcome": self.outcome,
            "mode": self.mode,
            "run_mode": self.run_mode,
            "archetype": self.archetype,
            "threat_tier": self.threat_tier,
            "duration": round(self.time, 1),
            "wave": wave,
            "level": self.level,
            "kills": self.kills,
            "boss_killed": self.boss_killed,
            "max_combo": self.max_combo,
            "hearts": self.hearts,
            "max_hearts": self.max_hearts,
            "reps": dict(self.reps),
            "quality": {g: round(self.quality_avg(g), 1) for g in ("fist", "domain", "seal")},
            "perfect": dict(self.perfect),
            "upgrades": list(self.upgrade_names),
            "pips_generated": self.total_pips_generated,
            "pips_spent": self.total_pips_spent,
        }

    # -------------------------------------------------------------- 刷怪 / 波次
    def _spawn_point(self) -> Tuple[float, float]:
        angle = self.rng.uniform(0.0, math.tau)
        rx = B.WORLD_W / 2.0 - 46.0
        ry = B.WORLD_H / 2.0 - 40.0
        return (B.CORE_X + math.cos(angle) * rx,
                B.CORE_Y + math.sin(angle) * ry)

    def spawn_enemy(self, kind: str, x: Optional[float] = None,
                    y: Optional[float] = None) -> Optional[Enemy]:
        if kind not in B.ENEMY_STATS:
            return None
        if kind != "boss" and self.alive_count() >= B.MAX_ENEMIES:
            return None
        st = B.ENEMY_STATS[kind]
        if x is None or y is None:
            x, y = self._spawn_point()
        hp_mult, damage_mult, speed_mult, xp_mult = self._threat_mults()
        hp = float(st["hp"]) * hp_mult
        damage = max(1, int(round(float(st["damage"]) * damage_mult)))
        speed = float(st["speed"]) * speed_mult
        xp = max(1, int(round(float(st["xp"]) * xp_mult)))
        if kind == "boss":
            hp *= float(self.boss_profile["hp_mult"])
            if self.endless:
                hp *= 1.0 + B.ENDLESS_BOSS_HP_GROWTH * (self.threat_tier - 1)
            damage = max(1, int(round(
                float(self.boss_profile["contact_damage"]) * damage_mult
            )))
        self._uid += 1
        enemy = Enemy(
            uid=self._uid, kind=kind, x=x, y=y,
            hp=hp, max_hp=hp,
            speed=speed, radius=float(st["radius"]),
            xp=xp, damage=damage,
            armor=float(st.get("armor", 1.0)),
            spawn_t=1.0 if kind == "boss" else 0.55,
            special_t=2.5, boss_phase=1,
            ranged_t=B.BOSS_RANGED_INTERVAL if kind == "boss" else 0.0,
        )
        self.enemies.append(enemy)
        if kind == "boss":
            self.boss = enemy
            self._reset_boss_ai(enemy)
        return enemy

    def _reset_boss_ai(self, boss: Enemy) -> None:
        self.boss_poise = B.BOSS_POISE_MAX
        self.boss_poise_max = B.BOSS_POISE_MAX
        self._boss_anchor_t = 0.0
        self._boss_summon_count = 0
        self._boss_ranged_count = 0
        self._pick_boss_anchor(boss)

    def _pick_boss_anchor(self, boss: Enemy) -> None:
        # QTE 冷却结束时主动靠近核心；其余时间在外圈游走，制造远程输出空间。
        if self.boss_qte_cooldown <= 0.0:
            radius = B.BOSS_QTE_TRIGGER_DIST - 30.0
        else:
            radius = self.rng.uniform(B.BOSS_WANDER_MIN, B.BOSS_WANDER_MAX)
        angle = self.rng.uniform(0.0, math.tau)
        self._boss_anchor = (B.CORE_X + math.cos(angle) * radius,
                             B.CORE_Y + math.sin(angle) * radius)
        self._boss_anchor_t = B.BOSS_WANDER_INTERVAL

    def _spawn(self, dt: float) -> None:
        local_t = self.cycle_time
        if self.endless:
            new_cycle = int(self.time // B.ENDLESS_THREAT_INTERVAL) + 1
            if new_cycle != self._spawn_cycle:
                self._spawn_cycle = new_cycle
                self.threat_tier = new_cycle
                self._spawners = self._make_spawners(self.difficulty_key)
                if new_cycle >= 2:
                    self._spawn_threat_opening(new_cycle)
                self.announce(f"威胁提升 · 第 {new_cycle} 层", 2.6)
                self.screen_flash = 0.5
                self.flash_color = "red"
        if local_t < 2.5:
            return
        for spawner in self._spawners:
            spec: B.WaveSpec = spawner["spec"]
            if not (spec.start <= local_t < spec.end):
                continue
            if self.alive_count(spec.kind) >= spec.cap:
                continue
            spawner["timer"] -= dt
            if spawner["timer"] <= 0.0:
                self.spawn_enemy(spec.kind)
                spawner["timer"] = spec.interval

    def _spawn_threat_opening(self, tier: int) -> None:
        """高威胁开始时的增援：让新层级一开场就有压迫感。"""
        if tier < 2:
            return
        count = min(
            B.THREAT_OPENING_CAP,
            B.THREAT_OPENING_BASE + B.THREAT_OPENING_STEP * (tier - 2),
        )
        for _ in range(count):
            x, y = self._spawn_point()
            self.spawn_enemy("blob", x, y)
        self._burst(B.CORE_X, B.CORE_Y, 20, "red", 220.0)

    def _update_boss_spawn(self) -> None:
        if self.endless:
            next_boss = B.BOSS_TIME + B.ENDLESS_THREAT_INTERVAL * self._boss_spawn_count
            if ((self.boss is None or self.boss.dead)
                    and self.time >= next_boss):
                self._boss_spawn_count += 1
                self.spawn_enemy("boss")
                self.announce("巨影再临 · 守住光核", 3.0)
                self.screen_flash = 0.6
                self.flash_color = "violet"
            return
        if not self.boss_spawned and self.time >= B.BOSS_TIME:
            self.boss_spawned = True
            self.spawn_enemy("boss")
            self.announce("巨影降临 · 守住光核", 3.0)
            self.screen_flash = 0.6
            self.flash_color = "violet"

    # -------------------------------------------------------------- 敌人
    def _update_enemies(self, dt: float) -> None:
        # 结印时缓只作用于敌人动作（移动、冲锋、Boss 计时器），不影响玩家与技能
        edt = dt * self.seal_time_scale
        for e in self.enemies:
            if e.dead:
                continue
            e.flash = max(0.0, e.flash - dt)
            e.spawn_t = max(0.0, e.spawn_t - dt)
            e.hit_cd = max(0.0, e.hit_cd - dt)
            e.stun_t = max(0.0, e.stun_t - dt)
            e.stun_cd = max(0.0, e.stun_cd - dt)
            e.wet_t = max(0.0, e.wet_t - dt)
            e.tide_cd = max(0.0, e.tide_cd - dt)
            e.collision_cd = max(0.0, e.collision_cd - dt)
            if e.spawn_t > 0.0:
                continue
            if e.poison_dps > 0.0:
                e.poison_tick -= dt
                if e.poison_tick <= 0.0:
                    e.poison_tick += 0.5
                    self._deal_damage(e, e.poison_dps * 0.5, "poison")
                    if e.dead:
                        continue
                if self.stats.get("poison_spread"):
                    e.poison_spread_t -= dt
                    if e.poison_spread_t <= 0.0:
                        self._spread_poison(e)
            if e.stun_t > 0.0:
                continue
            e.phase += edt
            e.slow = max(0.0, e.poison_slow if e.poison_dps > 0.0 else 0.0)
            if self.domain.active and dist(e.x, e.y, B.CORE_X, B.CORE_Y) <= self.domain.radius:
                e.slow = max(e.slow, self.domain.slow)
            e.slow = min(0.65, e.slow)
            speed = e.speed * (1.0 - e.slow) * self.enemy_speed_scale
            if e.kind == "charger":
                self._update_charger(e, edt, speed)
            elif e.kind == "boss":
                self._update_boss(e, edt, speed)
            else:
                self._move_toward_core(e, edt, speed)

            if not e.dead and dist(e.x, e.y, B.CORE_X, B.CORE_Y) < e.radius + B.CORE_R:
                if e.kind != "boss":
                    self.damage_core(e.damage)
                    e.dead = True
        self.enemies = [e for e in self.enemies if not e.dead]

    def _move_toward_core(self, e: Enemy, dt: float, speed: float) -> None:
        ux, uy = unit(B.CORE_X - e.x, B.CORE_Y - e.y)
        e.x += ux * speed * dt
        e.y += uy * speed * dt

    def _update_charger(self, e: Enemy, dt: float, speed: float) -> None:
        st = B.ENEMY_STATS["charger"]
        if e.state == "move":
            self._move_toward_core(e, dt, speed)
            if dist(e.x, e.y, B.CORE_X, B.CORE_Y) < st["telegraph_dist"]:
                e.state = "telegraph"
                e.state_t = st["telegraph"]
        elif e.state == "telegraph":
            e.state_t -= dt
            if e.state_t <= 0.0:
                ux, uy = unit(B.CORE_X - e.x, B.CORE_Y - e.y)
                e.vx, e.vy = ux * st["dash_speed"] * self.enemy_speed_scale, uy * st["dash_speed"] * self.enemy_speed_scale
                e.state = "dash"
                e.state_t = st["dash_time"]
        elif e.state == "dash":
            e.x += e.vx * dt * (1.0 - e.slow)
            e.y += e.vy * dt * (1.0 - e.slow)
            e.state_t -= dt
            if e.state_t <= 0.0:
                e.state = "recover"
                e.state_t = st["recover"]
        else:
            e.state_t -= dt
            if e.state_t <= 0.0:
                e.state = "move"

    def _update_boss(self, e: Enemy, dt: float, speed: float) -> None:
        if self.boss_qte_active:
            return
        st = B.ENEMY_STATS["boss"]
        phase = 1 if e.hp / e.max_hp > 0.66 else (2 if e.hp / e.max_hp > 0.33 else 3)
        if phase != e.boss_phase:
            e.boss_phase = phase
            self.announce(f"巨影 · 第 {phase} 阶段", 2.0)
            self.screen_flash = 0.35
            self.flash_color = "violet"
        e.attack_cd = max(0.0, e.attack_cd - dt)
        e.ranged_t -= dt
        e.special_t -= dt
        if e.state == "stagger":
            e.state_t -= dt
            if e.state_t <= 0.0:
                e.state = "recover"
                e.state_t = 0.5
            return
        if e.state == "move":
            self._boss_anchor_t -= dt
            ax, ay = self._boss_anchor
            if self._boss_anchor_t <= 0.0 or dist(e.x, e.y, ax, ay) < 24.0:
                self._pick_boss_anchor(e)
                ax, ay = self._boss_anchor
            ux, uy = unit(ax - e.x, ay - e.y)
            e.x = clamp(e.x + ux * speed * dt * (1.0 + 0.12 * (phase - 1)),
                        -60.0, B.WORLD_W + 60.0)
            e.y = clamp(e.y + uy * speed * dt * (1.0 + 0.12 * (phase - 1)),
                        -60.0, B.WORLD_H + 60.0)
            if (dist(e.x, e.y, B.CORE_X, B.CORE_Y) <= B.BOSS_QTE_TRIGGER_DIST
                    and self.boss_qte_cooldown <= 0.0 and e.attack_cd <= 0.0):
                self._start_boss_qte(e)
                return
            if e.special_t <= 0.0:
                e.special_t = max(3.0, st["summon_interval"] - 0.9 * (phase - 1))
                self._boss_summon_count += 1
                if phase >= 2 and self._boss_summon_count % 2 == 0:
                    elite_kind = "shell" if phase == 2 else "charger"
                    if self.alive_count(elite_kind) < 2:
                        sx, sy = self._boss_summon_position(e)
                        self.spawn_enemy(elite_kind, sx, sy)
                        self.announce(
                            f"巨影呼唤{'甲影' if elite_kind == 'shell' else '疾影'}",
                            1.4,
                        )
                    else:
                        sx, sy = self._boss_summon_position(e)
                        self.spawn_enemy("blob", sx, sy)
                else:
                    summon_count = max(1, int(round(
                        phase * float(self.boss_profile.get("summon_scale", 1.0))
                    )))
                    for _ in range(summon_count):
                        sx, sy = self._boss_summon_position(e)
                        self.spawn_enemy("blob", sx, sy)
                    self.announce("巨影呼唤墨影", 1.4)
            if e.ranged_t <= 0.0 and e.attack_cd <= 0.0:
                e.state = "ranged_telegraph"
                e.state_t = B.BOSS_RANGED_WINDUP
                e.ranged_t = B.BOSS_RANGED_INTERVAL
            elif (dist(e.x, e.y, B.CORE_X, B.CORE_Y) < 440.0
                  and self.time - self._boss_last_dash > st["dash_interval"]
                  and e.attack_cd <= 0.0):
                e.state = "telegraph"
                e.state_t = st["dash_telegraph"]
                e.attack_cd = self.boss_attack_cooldown
                self._boss_last_dash = self.time
        elif e.state == "ranged_telegraph":
            e.state_t -= dt
            if e.state_t <= 0.0:
                self._fire_boss_bolts(e)
                e.attack_cd = self.boss_attack_cooldown
                e.state = "recover"
                e.state_t = 0.45
        elif e.state == "telegraph":
            e.state_t -= dt
            if e.state_t <= 0.0:
                ux, uy = unit(B.CORE_X - e.x, B.CORE_Y - e.y)
                e.vx, e.vy = ux * st["dash_speed"] * self.enemy_speed_scale, uy * st["dash_speed"] * self.enemy_speed_scale
                e.state = "dash"
                e.state_t = st["dash_time"]
        elif e.state == "dash":
            e.x += e.vx * dt * (1.0 - e.slow)
            e.y += e.vy * dt * (1.0 - e.slow)
            e.state_t -= dt
            if e.state_t <= 0.0:
                e.state = "recover"
                e.state_t = 1.0
        else:
            e.state_t -= dt
            if e.state_t <= 0.0:
                e.state = "move"

    def _boss_summon_position(self, boss: Enemy) -> Tuple[float, float]:
        """召唤物从 Boss 外侧、核心至少 180 像素的位置出现。"""
        base_angle = math.atan2(boss.y - B.CORE_Y, boss.x - B.CORE_X)
        angle = base_angle + self.rng.uniform(-0.95, 0.95)
        radius = max(180.0, min(360.0,
                                dist(boss.x, boss.y, B.CORE_X, B.CORE_Y) + 80.0))
        return (
            clamp(B.CORE_X + math.cos(angle) * radius, -60.0, B.WORLD_W + 60.0),
            clamp(B.CORE_Y + math.sin(angle) * radius, -60.0, B.WORLD_H + 60.0),
        )

    # -------------------------------------------------------------- Boss QTE
    def _start_boss_qte(self, boss: Enemy) -> None:
        if self.boss_qte_active or boss.dead:
            return
        window = float(B.BOSS_QTE_WINDOWS.get(self.difficulty_key, 3.5))
        self.boss_qte_active = True
        self.boss_qte_paused = False
        self.boss_qte_timer = window
        self.boss_qte_total = window
        self.boss_qte_fingers = set(B.SEAL_TARGETS[:min(self.seal_index, 4)])
        self.boss_qte_qualities = list(self.seal_qualities)
        self.boss_qte_success = False
        boss.state = "melee_windup"
        boss.state_t = window
        boss.vx = boss.vy = 0.0
        self.announce("巨影 · 镇压之爪 // 结印格挡", 2.2)
        self.screen_flash = 0.35
        self.flash_color = "violet"

    def set_boss_qte_paused(self, paused: bool) -> None:
        if self.boss_qte_active:
            self.boss_qte_paused = bool(paused)

    def qte_touch(self, target: str, quality: float) -> bool:
        """QTE 四指格挡：任意顺序，每根手指只计一次。"""
        if not self.boss_qte_active or target not in B.SEAL_TARGETS:
            return False
        if target in self.boss_qte_fingers:
            return False
        self.boss_qte_fingers.add(target)
        self.boss_qte_qualities.append(clamp(quality))
        self._burst(B.CORE_X, B.CORE_Y, 6, "violet", 90.0)
        if len(self.boss_qte_fingers) >= len(B.SEAL_TARGETS):
            self._finish_boss_qte(True)
        return True

    def _update_boss_qte(self, dt: float) -> None:
        self.boss_qte_cooldown = max(0.0, self.boss_qte_cooldown - dt)
        if not self.boss_qte_active or self.boss_qte_paused:
            return
        self.boss_qte_timer -= dt
        if self.boss_qte_timer <= 0.0:
            self._finish_boss_qte(False)

    def _finish_boss_qte(self, success: bool) -> None:
        if not self.boss_qte_active:
            return
        self.boss_qte_active = False
        self.boss_qte_paused = False
        self.boss_qte_timer = 0.0
        self.boss_qte_cooldown = B.BOSS_QTE_COOLDOWN
        boss = self.boss
        quality = (sum(self.boss_qte_qualities) / len(self.boss_qte_qualities)
                   if self.boss_qte_qualities else 0.0)
        if success:
            self.boss_qte_success = True
            self._record_rep("seal", quality, quality >= B.PERFECT_Q)
            self._gain_pips(1)
            if boss is not None and not boss.dead:
                self._deal_damage(boss, B.BOSS_QTE_COUNTER_DAMAGE, "qte")
                boss.stun_t = max(boss.stun_t, 1.2)
            self.announce("结印格挡 · 巨影破势", 1.8)
            self.screen_flash = 0.45
            self.flash_color = "gold"
            self._burst(B.CORE_X, B.CORE_Y, 24, "gold", 280.0)
        else:
            self.damage_core(1)
            self.announce("格挡失败 · 光核受创", 1.6)
            self.screen_flash = 0.5
            self.flash_color = "red"
        self.seal_index = 0
        self.seal_qualities = []
        self.seal_lock = 0.0
        if boss is not None and not boss.dead:
            self._retreat_boss(boss)

    def _retreat_boss(self, boss: Enemy) -> None:
        ux, uy = unit(boss.x - B.CORE_X, boss.y - B.CORE_Y)
        if abs(ux) < 1e-6 and abs(uy) < 1e-6:
            ux, uy = 0.0, -1.0
        boss.x = clamp(B.CORE_X + ux * B.BOSS_QTE_RETREAT_DIST,
                       -60.0, B.WORLD_W + 60.0)
        boss.y = clamp(B.CORE_Y + uy * B.BOSS_QTE_RETREAT_DIST,
                       -60.0, B.WORLD_H + 60.0)
        boss.state = "recover"
        boss.state_t = 1.2
        boss.attack_cd = max(boss.attack_cd, 1.0)
        self._boss_anchor = (boss.x, boss.y)
        self._boss_anchor_t = B.BOSS_WANDER_INTERVAL

    def _damage_boss_poise(self) -> None:
        """击落 Boss 远程攻击会削减韧性；破韧后短暂硬直。"""
        boss = self.boss
        if boss is None or boss.dead or self.boss_qte_active:
            return
        self.boss_poise = max(0, self.boss_poise - 1)
        if self.boss_poise > 0:
            return
        self.boss_poise = self.boss_poise_max
        boss.state = "stagger"
        boss.state_t = B.BOSS_POISE_STAGGER
        boss.vx = boss.vy = 0.0
        boss.flash = 0.2
        self.announce("巨影破绽 · 远程被截断", 1.8)
        self.screen_flash = 0.4
        self.flash_color = "gold"
        self._burst(boss.x, boss.y, 18, "gold", 220.0)

    def _fire_boss_bolts(self, boss: Enemy) -> None:
        """巨影远程攻击：向核心方向扇形发射可被攻击破坏的墨弹。"""
        count = max(2, 2 + boss.boss_phase + int(self.boss_profile.get("ranged_count_delta", 0)))
        base = math.atan2(B.CORE_Y - boss.y, B.CORE_X - boss.x)
        spread = math.radians(10.0)
        for i in range(count):
            ang = base + (i - (count - 1) / 2.0) * spread
            self.boss_bolts.append(BossBolt(
                x=boss.x + math.cos(ang) * boss.radius * 0.7,
                y=boss.y + math.sin(ang) * boss.radius * 0.7,
                vx=math.cos(ang) * B.BOSS_RANGED_SPEED,
                vy=math.sin(ang) * B.BOSS_RANGED_SPEED,
                damage=B.BOSS_RANGED_DAMAGE,
            ))
        self._burst(boss.x, boss.y, 12 + count * 2, "violet", 180.0)
        self.announce("巨影 · 墨雨", 1.0)

    def _update_boss_bolts(self, dt: float) -> None:
        for b in self.boss_bolts:
            if b.dead:
                continue
            b.x += b.vx * dt
            b.y += b.vy * dt
            b.life -= dt
            # 剑域的持续伤害同样能侵蚀飞行物，不只是减速地面敌人。
            if (self.domain.active
                    and dist(b.x, b.y, B.CORE_X, B.CORE_Y) <= self.domain.radius):
                b.dead = True
                self._burst(b.x, b.y, 8, "cyan", 130.0)
                self._damage_boss_poise()
                continue
            if dist(b.x, b.y, B.CORE_X, B.CORE_Y) < B.CORE_R + b.radius:
                b.dead = True
                self.damage_core(b.damage)
                self._burst(b.x, b.y, 8, "violet", 120.0)
            elif (b.life <= 0.0 or b.x < -80 or b.x > B.WORLD_W + 80
                  or b.y < -80 or b.y > B.WORLD_H + 80):
                b.dead = True
        self.boss_bolts = [b for b in self.boss_bolts if not b.dead]

    def _knockback(self, e: Enemy, distance: float) -> None:
        ux, uy = unit(e.x - B.CORE_X, e.y - B.CORE_Y)
        e.x = clamp(e.x + ux * distance, -60.0, B.WORLD_W + 60.0)
        e.y = clamp(e.y + uy * distance, -60.0, B.WORLD_H + 60.0)

    # -------------------------------------------------------------- 飞剑
    def _enter_linger(self, s: Sword) -> None:
        """到达最大射程后悬停等待，并开启完美收剑窗口。"""
        s.lingering = True
        s.linger_t = B.SWORD_LINGER_TIME
        s.vx = 0.0
        s.vy = 0.0
        if self.sword_recall_window <= 0.0:
            self.sword_recall_window = B.SWORD_PERFECT_WINDOW

    def _sword_explosion(self, x: float, y: float, damage: float,
                         primary_uid: int) -> None:
        """裂空：飞剑命中时对周围敌人造成范围伤害（不重复结算被直接命中的目标）。"""
        ratio = float(self.stats.get("sword_explode_ratio", 0.0))
        if ratio <= 0.0:
            return
        for e in list(self.enemies):
            if e.dead or e.spawn_t > 0.05 or e.uid == primary_uid:
                continue
            if dist(x, y, e.x, e.y) <= B.SWORD_EXPLODE_RADIUS + e.radius:
                self._deal_damage(e, damage * ratio, "sword")
        self._burst(x, y, 7, "gold", 150.0)
        self.particles.append(Particle(
            x=x, y=y, vx=0.0, vy=0.0, life=0.35, max_life=0.35,
            size=6.0, color="gold", kind="ring",
        ))

    # -------------------------------------------------------------- 引雷
    def _on_sword_hit(self, enemy: Enemy, sword: Sword, damage: float) -> None:
        """飞剑命中后的机制入口；链式伤害不会再次进入这里。"""
        if not enemy.dead:
            self._apply_poison(enemy)
            self._tide_hit(enemy, damage)
        if self.stats.get("lightning_jumps", 0) <= 0 or self.lightning_cd > 0.0:
            return
        self.lightning_cd = 0.35
        ratio = float(self.stats.get("lightning_ratio", 0.0))
        if not enemy.dead and ratio > 0.0:
            direct = damage * ratio
            died = self._lightning_apply(
                enemy, direct,
                arc_from=(enemy.x - 36.0, enemy.y),
            )
            if (died and self.stats.get("lightning_death_chain")
                    and not enemy.lightning_death_used):
                enemy.lightning_death_used = True
                self._chain_lightning(
                    enemy.x, enemy.y, direct * 0.45, enemy.uid,
                    generation=1, jumps_override=2,
                )
        self._chain_lightning(enemy.x, enemy.y, damage, enemy.uid, generation=0)

    def _lightning_apply(self, target: Enemy, damage: float,
                         arc_from: Optional[Tuple[float, float]] = None) -> bool:
        """对单个目标施加一次引雷；返回目标是否因此死亡。"""
        if target.dead:
            return False
        if target.wet_t > 0.0:
            damage *= 1.5
        self._deal_damage(target, damage, "lightning")
        target.lightning_tag = True
        target.lightning_damage = max(target.lightning_damage, damage)
        if arc_from is not None:
            self._add_lightning_arc(arc_from[0], arc_from[1], target.x, target.y)
        stun = float(self.stats.get("lightning_stun", 0.0))
        if stun > 0.0 and target.stun_cd <= 0.0:
            target.stun_t = max(
                target.stun_t,
                stun * (0.45 if target.kind == "boss" else 1.0),
            )
            target.stun_cd = 1.2
        chance = float(self.stats.get("lightning_bomb_chance", 0.0))
        if chance > 0.0 and len(self.lightning_bombs) < 4 and self.rng.random() <= chance:
            self.lightning_bombs.append(LightningBomb(
                x=target.x, y=target.y, timer=1.0,
                damage=damage * float(self.stats.get("lightning_bomb_ratio", 0.6)),
                radius=float(self.stats.get("lightning_bomb_radius", 90.0)),
            ))
        return target.dead

    def _nearest_lightning_target(self, x: float, y: float,
                                  radius: float, visited: Set[int]) -> Optional[Enemy]:
        candidates = [
            e for e in self.enemies
            if not e.dead and e.spawn_t <= 0.05 and e.uid not in visited
            and dist(x, y, e.x, e.y) <= radius
        ]
        if not candidates:
            return None
        wet = [e for e in candidates if e.wet_t > 0.0]
        return min(wet or candidates, key=lambda e: dist(x, y, e.x, e.y))

    def _chain_lightning(self, x: float, y: float, base_damage: float,
                         source_uid: int, generation: int = 0,
                         jumps_override: Optional[int] = None) -> None:
        jumps = int(jumps_override if jumps_override is not None
                    else self.stats.get("lightning_jumps", 0))
        if jumps <= 0:
            return
        ratio = float(self.stats.get("lightning_ratio", 0.0))
        radius = float(self.stats.get("lightning_range", 150.0))
        if ratio <= 0.0:
            return
        visited = {source_uid}
        cx, cy = x, y
        for jump in range(jumps):
            target = self._nearest_lightning_target(cx, cy, radius, visited)
            if target is None:
                break
            damage = base_damage * ratio * (0.88 ** jump)
            self._lightning_apply(target, damage, arc_from=(cx, cy))
            visited.add(target.uid)
            cx, cy = target.x, target.y
            if target.dead:
                if (generation == 0 and self.stats.get("lightning_death_chain")
                        and not target.lightning_death_used):
                    target.lightning_death_used = True
                    self._chain_lightning(
                        target.x, target.y, damage * 0.45, target.uid,
                        generation=1, jumps_override=2,
                    )
                break

    def _add_lightning_arc(self, x1: float, y1: float, x2: float, y2: float) -> None:
        dx, dy = x2 - x1, y2 - y1
        length = max(1.0, math.hypot(dx, dy))
        nx, ny = -dy / length, dx / length
        points: List[Tuple[float, float]] = [(x1, y1)]
        for i in range(1, 4):
            t = i / 4.0
            # 视觉抖动不能消耗 gameplay RNG，否则会改变刷怪/升级序列。
            jitter = math.sin(x1 * 0.11 + y1 * 0.07 + i * 1.7) * 9.0
            points.append((x1 + dx * t + nx * jitter, y1 + dy * t + ny * jitter))
        points.append((x2, y2))
        self.lightning_arcs.append(LightningArc(points=points))
        if len(self.lightning_arcs) > 24:
            self.lightning_arcs = self.lightning_arcs[-24:]

    def _update_lightning(self, dt: float) -> None:
        for arc in self.lightning_arcs:
            arc.life -= dt
        self.lightning_arcs = [a for a in self.lightning_arcs if a.life > 0.0]
        for bomb in list(self.lightning_bombs):
            bomb.timer -= dt
            if bomb.timer > 0.0:
                continue
            for e in list(self.enemies):
                if e.dead or e.spawn_t > 0.05:
                    continue
                if dist(bomb.x, bomb.y, e.x, e.y) <= bomb.radius + e.radius:
                    damage = bomb.damage * (0.5 if e.kind == "boss" else 1.0)
                    if e.wet_t > 0.0:
                        damage *= 1.5
                    self._deal_damage(e, damage, "lightning")
                    e.lightning_tag = True
            self._burst(bomb.x, bomb.y, 14, "gold", 240.0)
            self.lightning_bombs.remove(bomb)

    # -------------------------------------------------------------- 中毒
    def _apply_poison(self, enemy: Enemy) -> None:
        dps = float(self.stats.get("poison_dps", 0.0))
        if dps <= 0.0 or enemy.dead:
            return
        if enemy.kind == "boss":
            dps *= 0.5
        enemy.poison_dps = max(enemy.poison_dps, dps)
        enemy.poison_slow = max(
            enemy.poison_slow,
            float(self.stats.get("poison_slow", 0.0)) * (0.5 if enemy.kind == "boss" else 1.0),
        )
        if enemy.poison_tick <= 0.0:
            enemy.poison_tick = 0.5
        if enemy.poison_spread_t <= 0.0:
            enemy.poison_spread_t = float(self.stats.get("poison_spread_interval", 1.5))

    def _spread_poison(self, source: Enemy) -> None:
        if not self.stats.get("poison_spread") or source.dead:
            return
        source.poison_spread_t = float(self.stats.get("poison_spread_interval", 1.5))
        radius = float(self.stats.get("poison_spread_radius", 140.0))
        targets = int(self.stats.get("poison_spread_targets", 1))
        candidates = sorted(
            (e for e in self.enemies
             if not e.dead and e.spawn_t <= 0.05 and e is not source
             and e.poison_dps <= 0.0
             and dist(source.x, source.y, e.x, e.y) <= radius),
            key=lambda e: dist(source.x, source.y, e.x, e.y),
        )
        for target in candidates[:max(0, targets)]:
            self._apply_poison(target)
            self._burst(target.x, target.y, 4, "violet", 80.0)

    def _poison_burst(self, enemy: Enemy) -> None:
        if (not self.stats.get("poison_burst") or enemy.kind == "boss"
                or enemy.poison_burst_used):
            return
        enemy.poison_burst_used = True
        radius = float(self.stats.get("poison_burst_radius", 100.0))
        damage = float(self.stats.get("poison_burst_damage", 20.0)) + enemy.max_hp * 0.03
        for other in list(self.enemies):
            if other.dead or other.spawn_t > 0.05:
                continue
            if dist(enemy.x, enemy.y, other.x, other.y) <= radius + other.radius:
                self._deal_damage(other, damage, "poison")
                self._apply_poison(other)
        self._burst(enemy.x, enemy.y, 18, "#7FE08A", 260.0)
        self.particles.append(Particle(
            x=enemy.x, y=enemy.y, vx=0.0, vy=0.0, life=0.5, max_life=0.5,
            size=7.0, color="#7FE08A", kind="ring",
        ))

    # -------------------------------------------------------------- 惊涛
    def _apply_wet(self, enemy: Enemy, duration: float) -> None:
        if enemy.dead:
            return
        enemy.wet_t = max(enemy.wet_t, duration * (0.5 if enemy.kind == "boss" else 1.0))

    def _tide_hit(self, enemy: Enemy, base_damage: float) -> None:
        knock = float(self.stats.get("tide_knockback", 0.0))
        if knock <= 0.0 or enemy.dead or enemy.tide_cd > 0.0:
            return
        enemy.tide_cd = 0.8
        origin = (enemy.x, enemy.y)
        collision_damage = 12.0 + 0.2 * base_damage
        self._tide_push(enemy, knock, float(self.stats.get("tide_damage", 0.0)),
                        collision_damage)
        aoe_radius = float(self.stats.get("tide_aoe_radius", 90.0))
        if self.stats.get("tide_aoe"):
            for other in list(self.enemies):
                if other is enemy or other.dead or other.spawn_t > 0.05:
                    continue
                if dist(origin[0], origin[1], other.x, other.y) <= aoe_radius + other.radius:
                    self._tide_push(
                        other, knock * 0.55,
                        float(self.stats.get("tide_damage", 0.0)) * 0.5,
                        collision_damage,
                    )
        if self.stats.get("tide_second") and not enemy.dead:
            self.tide_waves.append(TideWave(
                uid=enemy.uid,
                distance=knock * 0.5,
                damage=float(self.stats.get("tide_damage", 0.0)) * 0.5,
                timer=0.35,
            ))

    def _tide_push(self, enemy: Enemy, distance: float, damage: float,
                   collision_damage: float = 0.0) -> None:
        if enemy.dead:
            return
        if enemy.kind == "boss":
            distance *= 0.5
        self._knockback(enemy, distance)
        if damage > 0.0:
            self._deal_damage(enemy, damage, "tide")
        if enemy.dead:
            return
        if self.stats.get("tide_wet"):
            self._apply_wet(enemy, 6.0)
        if self.stats.get("tide_collision") and enemy.collision_cd <= 0.0:
            for other in list(self.enemies):
                if other is enemy or other.dead or other.spawn_t > 0.05:
                    continue
                if dist(enemy.x, enemy.y, other.x, other.y) <= enemy.radius + other.radius + 6.0:
                    enemy.collision_cd = 0.4
                    other.collision_cd = 0.4
                    self._deal_damage(enemy, collision_damage, "tide")
                    self._deal_damage(other, collision_damage, "tide")
                    if self.stats.get("poison_dps", 0.0) > 0.0:
                        if enemy.poison_dps > 0.0:
                            self._apply_poison(other)
                        if other.poison_dps > 0.0:
                            self._apply_poison(enemy)
                    self._burst(enemy.x, enemy.y, 8, "cyan", 160.0)
                    break

    def _update_tide_waves(self, dt: float) -> None:
        for wave in list(self.tide_waves):
            wave.timer -= dt
            if wave.timer > 0.0:
                continue
            target = next((e for e in self.enemies if e.uid == wave.uid), None)
            if target is not None and not target.dead:
                self._tide_push(target, wave.distance, wave.damage)
            self.tide_waves.remove(wave)

    def _update_swords(self, dt: float) -> None:
        sword_r = B.SWORD_HIT_R * float(self.stats.get("sword_size_mult", 1.0))
        for s in self.swords:
            if s.dead:
                continue
            # 飞剑可以斩落巨影的远程墨弹
            for b in self.boss_bolts:
                if b.dead:
                    continue
                if circle_hit(s.x, s.y, sword_r, b.x, b.y, b.radius):
                    b.dead = True
                    self._burst(b.x, b.y, 8, "cyan", 150.0)
                    self._damage_boss_poise()
            if s.returning:
                ux, uy = unit(B.CORE_X - s.x, B.CORE_Y - s.y)
                s.vx, s.vy = ux * B.SWORD_RETURN_SPEED, uy * B.SWORD_RETURN_SPEED
                s.x += s.vx * dt
                s.y += s.vy * dt
                s.angle = math.atan2(s.vy, s.vx)
                s.trail.append((s.x, s.y))
                if len(s.trail) > 9:
                    s.trail.pop(0)
                for e in self.enemies:
                    if e.dead or e.spawn_t > 0.1 or e.uid in s.hit_ids:
                        continue
                    if circle_hit(s.x, s.y, sword_r, e.x, e.y, e.radius):
                        self._deal_damage(e, s.return_damage, "sword")
                        s.hit_ids.add(e.uid)
                        s.pierce -= 1
                        self._burst(s.x, s.y, 4, "cyan", 100.0)
                        self._sword_explosion(s.x, s.y, s.return_damage, e.uid)
                        self._on_sword_hit(e, s, s.return_damage)
                        if s.pierce < 0:
                            s.dead = True
                            break
                if not s.dead and dist(s.x, s.y, B.CORE_X, B.CORE_Y) < B.CORE_R + 8.0:
                    s.dead = True
                continue

            if s.lingering:
                s.linger_t -= dt
                if s.linger_t <= 0.0:
                    self._start_return(s)
                continue

            s.x += s.vx * dt
            s.y += s.vy * dt
            s.angle = math.atan2(s.vy, s.vx)
            s.trail.append((s.x, s.y))
            if len(s.trail) > 9:
                s.trail.pop(0)
            s.life -= dt
            for e in self.enemies:
                if e.dead or e.spawn_t > 0.1 or e.uid in s.hit_ids:
                    continue
                if circle_hit(s.x, s.y, sword_r, e.x, e.y, e.radius):
                    # 完美出剑命中正在蓄力/冲锋的冲刺影 = 以剑格挡（破势）
                    parry = (s.perfect and e.kind == "charger"
                             and e.state in ("telegraph", "dash"))
                    hit_damage = s.damage * (2.2 if parry else 1.0)
                    self._deal_damage(e, hit_damage, "sword")
                    s.hit_ids.add(e.uid)
                    s.pierce -= 1
                    self._burst(s.x, s.y, 5, "gold", 120.0)
                    self._sword_explosion(s.x, s.y, hit_damage, e.uid)
                    self._on_sword_hit(e, s, hit_damage)
                    if parry:
                        self.announce("以剑格挡 · 破势", 1.1)
                        self.screen_flash = 0.3
                        self.flash_color = "gold"
                        self._burst(e.x, e.y, 14, "gold", 260.0)
                    if s.pierce < 0:
                        self._start_return(s)
                        break
            if not s.returning and s.life <= 0.0:
                self._enter_linger(s)

        # 悬停期间检测到握拳：提前收剑（窗口内为完美收剑）
        if self.pose == "fist":
            self.recall_swords()
        self.swords = [s for s in self.swords if not s.dead]

    def _start_return(self, s: Sword) -> None:
        s.returning = True
        s.lingering = False
        s.linger_t = 0.0
        s.pierce = B.SWORD_RETURN_PIERCE
        s.hit_ids.clear()

    # -------------------------------------------------------------- 剑印 / 结印
    def _update_bolts(self, dt: float) -> None:
        for b in self.bolts:
            if b.dead:
                continue
            b.x += b.vx * dt
            b.y += b.vy * dt
            b.life -= dt
            for bb in self.boss_bolts:
                if not bb.dead and circle_hit(b.x, b.y, 12.0, bb.x, bb.y, bb.radius):
                    bb.dead = True
                    b.dead = True
                    self._burst(b.x, b.y, 7, "violet", 130.0)
                    self._damage_boss_poise()
                    break
            if b.dead:
                continue
            for e in self.enemies:
                if e.dead or e.spawn_t > 0.1 or e.uid in b.hit_ids:
                    continue
                if circle_hit(b.x, b.y, 12.0, e.x, e.y, e.radius):
                    self._deal_damage(e, b.damage, "seal")
                    b.hit_ids.add(e.uid)
                    self._burst(b.x, b.y, 6, "violet", 120.0)
                    b.dead = True
                    break
            if b.life <= 0.0:
                b.dead = True
        self.bolts = [b for b in self.bolts if not b.dead]

    def _update_seals(self, dt: float) -> None:
        if self.seal_index > 0 and self.time - self.seal_last_time > B.SEAL_TIMEOUT:
            self.seal_index = 0
            self.seal_qualities = []

    def _cast_ultimate(self) -> None:
        q = sum(self.seal_qualities) / max(1, len(self.seal_qualities))
        pips_used = self.pips
        self.pips = 0
        self.total_pips_spent += pips_used
        damage = ((B.SEAL_ULT_BASE + B.SEAL_ULT_PER_PIP * pips_used)
                  * (0.65 + 0.5 * q) * self.stats["seal_ult_mult"])
        for e in self.enemies_within(B.CORE_X, B.CORE_Y, B.SEAL_ULT_RADIUS):
            self._deal_damage(e, damage, "seal_ult")
            self._knockback(e, 46.0)
        if self.stats["seal_shield"]:
            self.shields += 1
        self._record_rep("seal", q, q >= B.PERFECT_Q)
        self._set_last_action("seal", q, q >= B.PERFECT_Q, label="万剑归宗")
        self._burst(B.CORE_X, B.CORE_Y, 34, "violet", 380.0)
        for i in range(16):
            ang = math.tau * i / 16.0
            self.particles.append(Particle(
                x=B.CORE_X + math.cos(ang) * 30.0,
                y=B.CORE_Y + math.sin(ang) * 30.0,
                vx=math.cos(ang) * 360.0, vy=math.sin(ang) * 360.0,
                life=0.8, max_life=0.8, size=3.0, color="violet",
                kind="rain", angle=ang,
            ))
        self.announce("万剑归宗", 1.4)
        self.screen_flash = 0.7
        self.flash_color = "violet"
        self.seal_index = 0
        self.seal_qualities = []
        self.seal_lock = max(self.seal_lock, B.SEAL_ULT_LOCK)

    # -------------------------------------------------------------- 剑域
    def _update_domain(self, dt: float) -> None:
        d = self.domain
        if not d.active:
            return
        d.age += dt
        d.timer -= dt
        d.dot_t -= dt
        if d.dot_t <= 0.0:
            d.dot_t = B.DOMAIN_DOT_INTERVAL
            for e in self.enemies_within(B.CORE_X, B.CORE_Y, d.radius):
                self._deal_damage(e, d.dot, "domain")
        if d.timer <= 0.0:
            self._collapse_domain(auto=True)

    def _collapse_domain(self, auto: bool = False) -> None:
        d = self.domain
        if not d.active:
            return
        inside = self.enemies_within(B.CORE_X, B.CORE_Y, d.radius)
        base = B.DOMAIN_BURST_BASE if d.full else B.DOMAIN_MICRO_BURST
        burst = ((base + B.DOMAIN_BURST_PER_ENEMY * len(inside))
                 * (0.6 + 0.8 * d.quality) * self.stats["domain_burst_mult"])
        for e in inside:
            self._deal_damage(e, burst, "domain")
            self._knockback(e, 44.0)
        for i in range(18):
            ang = math.tau * i / 18.0
            self.particles.append(Particle(
                x=B.CORE_X + math.cos(ang) * d.radius,
                y=B.CORE_Y + math.sin(ang) * d.radius,
                vx=math.cos(ang) * 120.0, vy=math.sin(ang) * 120.0,
                life=0.55, max_life=0.55, size=2.6, color="cyan", kind="ring",
            ))
        self.domain = DomainState()
        self.domain_lock = B.DOMAIN_LOCK

    def _heal_core(self, reason: str) -> bool:
        if self.finished or self.hearts >= self.max_hearts:
            return False
        self.hearts = min(self.max_hearts, self.hearts + 1)
        self.announce(f"{reason} · 守护值 +1", 1.4)
        self._burst(B.CORE_X, B.CORE_Y, 9, "#7FE08A", 150.0)
        return True

    def _record_player_damage(self, amount: float) -> None:
        threshold = float(self.stats.get("bloodthirst_threshold", 0.0))
        if threshold <= 0.0 or amount <= 0.0:
            return
        self.bloodthirst_acc += amount
        while self.bloodthirst_acc >= threshold:
            if not self._heal_core("嗜血"):
                # 满守护时只保留一次可立即触发的进度。
                self.bloodthirst_acc = min(self.bloodthirst_acc, threshold - 1.0)
                break
            self.bloodthirst_acc -= threshold

    def _gain_pips(self, amount: int) -> None:
        amount = max(0, int(amount))
        if amount <= 0:
            return
        before = self.pips
        self.pips = min(self.pip_cap, before + amount)
        actual = self.pips - before
        self.total_pips_generated += actual
        overflow = amount - actual
        if overflow <= 0 or not self.stats.get("qi_heal"):
            return
        self.pip_overflow += overflow
        while self.pip_overflow >= 5:
            if not self._heal_core("气愈"):
                self.pip_overflow = min(self.pip_overflow, 4)
                break
            self.pip_overflow -= 5

    # -------------------------------------------------------------- 伤害 / 死亡
    def _deal_damage(self, e: Enemy, amount: float, source: str) -> None:
        if e.dead or e.spawn_t > 0.05:
            return
        if source == "sword":
            amount *= e.armor
            if self.domain.active and dist(e.x, e.y, B.CORE_X, B.CORE_Y) <= self.domain.radius:
                amount *= self.stats["domain_sword_mult"]
        before_hp = e.hp
        e.hp -= amount
        self._record_player_damage(max(0.0, before_hp - max(0.0, e.hp)))
        e.flash = 0.12
        if amount >= 10.0 or source in ("seal_ult", "domain"):
            self.texts.append(FloatText(
                x=e.x + self.rng.uniform(-8.0, 8.0), y=e.y - e.radius - 6.0,
                text=str(int(round(amount))),
                life=0.75,
                color="violet" if source.startswith("seal") else (
                    "cyan" if source == "domain" else "gold"),
                size=18 if source == "seal_ult" else 15,
            ))
        if e.hp <= 0.0:
            self._kill_enemy(e)
            if e.poison_dps > 0.0:
                self._poison_burst(e)
            # 雷殒：被引雷标记过的敌人死于其他来源时也能释放一次传播；
            # 引雷伤害自身由 _chain_lightning 处理，避免重复。
            if (e.dead and source != "lightning"
                    and self.stats.get("lightning_death_chain")
                    and e.lightning_tag and not e.lightning_death_used):
                e.lightning_death_used = True
                self._chain_lightning(
                    e.x, e.y, max(1.0, e.lightning_damage) * 0.45, e.uid,
                    generation=1, jumps_override=2,
                )

    def _kill_enemy(self, e: Enemy) -> None:
        if e.dead:
            return
        e.dead = True
        self.kills += 1
        self.orbs.append(Orb(x=e.x, y=e.y, value=float(e.xp)))
        self._burst(e.x, e.y, 8 if e.kind != "boss" else 46,
                    "violet" if e.kind == "boss" else "ink",
                    150.0 if e.kind != "boss" else 420.0)
        if e.kind == "boss":
            self.boss_qte_active = False
            self.boss_qte_paused = False
            self.boss_killed = True
            self.announce("巨影已斩 · 光核安然", 3.0)
            self.screen_flash = 0.9
            self.flash_color = "gold"
        if self.stats["heal_kill"] > 0:
            self.heal_counter += 1
            if self.heal_counter >= int(self.stats["heal_kill"]):
                self.heal_counter = 0
                if self.hearts < self.max_hearts:
                    self.hearts += 1
                    self.announce("回春 · 守护值 +1", 1.2)

    def damage_core(self, amount: int) -> None:
        if self.invuln > 0.0 or self.finished:
            return
        if self.shields > 0:
            self.shields -= 1
            self.invuln = 0.7
            self.announce("护盾抵消", 0.9)
            self._burst(B.CORE_X, B.CORE_Y, 10, "violet", 160.0)
            return
        self.hearts -= amount
        self.invuln = B.INVULN_TIME
        self.combo = 0
        self.screen_flash = 0.6
        self.flash_color = "red"
        self._burst(B.CORE_X, B.CORE_Y, 14, "red", 220.0)
        self.announce("光核受创", 1.0)
        if self.hearts <= 0:
            self.hearts = 0
            self._finish("lose")

    def _finish(self, outcome: str) -> None:
        if self.finished:
            return
        self.finished = True
        self.outcome = outcome

    # -------------------------------------------------------------- 星火 / 升级
    def _update_orbs(self, dt: float) -> None:
        for o in self.orbs:
            if o.dead:
                continue
            o.phase += dt
            if o.delay > 0.0:
                o.delay -= dt
                continue
            ux, uy = unit(B.CORE_X - o.x, B.CORE_Y - o.y)
            o.x += ux * B.XP_ORB_SPEED * dt
            o.y += uy * B.XP_ORB_SPEED * dt
            if dist(o.x, o.y, B.CORE_X, B.CORE_Y) < B.CORE_R + 6.0:
                o.dead = True
                self.xp += o.value * self.stats["xp_mult"] * self.difficulty_xp_mult
        self.orbs = [o for o in self.orbs if not o.dead]
        while (self.level_cap is None or self.level < self.level_cap) \
                and self.xp >= self.xp_need():
            need = self.xp_need()
            self.xp -= need
            self.level += 1
            # 每 3 级触发一次“双重祝福”：连续进行两次三选一。
            self.pending_upgrades += 2 if self.level % 3 == 0 else 1

    # -------------------------------------------------------------- 特效
    def _update_effects(self, dt: float) -> None:
        for p in self.particles:
            p.x += p.vx * dt
            p.y += p.vy * dt
            p.vx *= 0.94
            p.vy *= 0.94
            p.life -= dt
        self.particles = [p for p in self.particles if p.life > 0.0]
        for t in self.texts:
            t.y -= 34.0 * dt
            t.life -= dt
        self.texts = [t for t in self.texts if t.life > 0.0]

    def _burst(self, x: float, y: float, count: int, color: str, speed: float) -> None:
        for _ in range(count):
            ang = self.rng.uniform(0.0, math.tau)
            sp = speed * self.rng.uniform(0.35, 1.0)
            life = self.rng.uniform(0.25, 0.6)
            self.particles.append(Particle(
                x=x, y=y, vx=math.cos(ang) * sp, vy=math.sin(ang) * sp,
                life=life, max_life=life, size=self.rng.uniform(1.5, 3.4),
                color=color, kind="spark",
            ))

    def announce(self, text: str, seconds: float = 1.5) -> None:
        self.announce_text = text
        self.announce_t = seconds

    # -------------------------------------------------------------- 统计
    def _record_rep(self, gesture: str, quality: float, perfect: bool) -> None:
        self.reps[gesture] = self.reps.get(gesture, 0) + 1
        self.quality_sum[gesture] = self.quality_sum.get(gesture, 0.0) + clamp(quality)
        if perfect:
            self.perfect[gesture] = self.perfect.get(gesture, 0) + 1
        self.combo += 1
        self.max_combo = max(self.max_combo, self.combo)

    def _set_last_action(self, kind: str, q: float, perfect: bool,
                         label: str = "") -> None:
        if not label:
            label = {"fist": "出剑", "domain": "剑域收束", "seal": "万剑归宗",
                     "seal_part": "剑印"}.get(kind, "")
        self.last_action = {
            "kind": kind,
            "quality": round(q * 100.0, 1),
            "perfect": perfect,
            "label": label,
        }
        self.last_action_t = 1.2
