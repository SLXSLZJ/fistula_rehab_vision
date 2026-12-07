"""《掌中剑域》—— 平衡参数（集中管理，方便调参）。

设计原则（与 docs 中的游戏设计一致）：
- 每个游戏事件 = 一次有效训练动作（出剑=握拳循环；剑域收束=张开/并拢；
  结印成阵=拇指对指一组），保证游戏日志可回读为训练记录。
- 动作永不锁定，剑气只放大强度：没有剑气时剑域/结印仍可释放弱化版。
- 最优解 = 标准动作：伤害与剑气收益都由动作质量缩放。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Tuple

# ---------------------------------------------------------------- 世界
WORLD_W = 1280
WORLD_H = 720
CORE_X = 640.0
CORE_Y = 360.0
CORE_R = 30.0
ARENA_R = 320.0
SPAWN_R = 524.0
FPS = 60
DT_MAX = 0.05

# ---------------------------------------------------------------- 玩家
HEARTS_BASE = 5
INVULN_TIME = 1.2

# ---------------------------------------------------------------- 剑气
PIP_CAP_BASE = 10
PERFECT_Q = 0.85
DAMAGE_Q_MIN = 0.55          # 伤害倍率 = DAMAGE_Q_MIN + DAMAGE_Q_RANGE * q
DAMAGE_Q_RANGE = 1.35
FIST_HOLD_FULL = 1.05        # 满蓄势秒数（原 1.5 秒，再缩短 30%）

# ---------------------------------------------------------------- 飞剑（常态攻击）
SWORD_BASE_DAMAGE = 9.0
SWORD_COUNT_BASE = 1
SWORD_COUNT_MAX = 4
SWORD_SPEED = 697.0          # 原 820 × 0.85：飞剑速度降低 15%
SWORD_RETURN_SPEED = 867.0   # 原 1020 × 0.85：回收速度同步降低 15%
SWORD_OUT_TIME = 1.0         # 保持原最大射程约 700 px
SWORD_LINGER_TIME = 2.0      # 到达最远距离后等待 2 秒才自动回收
SWORD_PERFECT_WINDOW = 0.7   # 到达最远距离后的完美收剑窗口
SWORD_PERFECT_RETURN_MULT = 1.5   # 完美收剑的返航伤害倍率
SWORD_PERFECT_RETURN_PIPS = 1     # 完美收剑额外获得 1 格剑气
SWORD_PIERCE_BASE = 2
SWORD_PIERCE_MAX = 7
SWORD_RETURN_PIERCE = 3
SWORD_RETURN_RATIO = 0.5
SWORD_ORBIT_R = 62.0
SWORD_HIT_R = 13.0
SWORD_EXPLODE_RADIUS = 58.0
SWORD_FAN_DEG = 9.0

# ---------------------------------------------------------------- 剑域（特殊技能）
DOMAIN_COST = 2
DOMAIN_RADIUS = 150.0
DOMAIN_DURATION = 3.5
DOMAIN_SLOW = 0.45
DOMAIN_DOT = 5.0
DOMAIN_DOT_INTERVAL = 0.5
DOMAIN_BURST_BASE = 25.0
DOMAIN_BURST_PER_ENEMY = 12.0
DOMAIN_MICRO_RADIUS = 88.0
DOMAIN_MICRO_DURATION = 1.6
DOMAIN_MICRO_SLOW = 0.25
DOMAIN_MICRO_DOT = 2.0
DOMAIN_MICRO_BURST = 10.0
DOMAIN_LOCK = 0.8            # 收束后短时间内不能再次结阵
DOMAIN_MIN_HOLD = 0.30       # 五指张开至少保持这么久，并拢时才视为一次结阵
DOMAIN_CAST_QUALITY_KEYBOARD = 0.78  # 键盘演示模式按下 G 的模拟质量

# ---------------------------------------------------------------- 结印（终结技）
SEAL_TARGETS: Tuple[str, ...] = ("index", "middle", "ring", "pinky")
SEAL_LABELS = {
    "index": "食指",
    "middle": "中指",
    "ring": "无名指",
    "pinky": "小指",
}
SEAL_BOLT_DAMAGE = 8.0
SEAL_ULT_BASE = 30.0
SEAL_ULT_PER_PIP = 25.0
SEAL_ULT_RADIUS = 380.0
SEAL_MIN_INTERVAL = 0.32
SEAL_ULT_LOCK = 1.6          # 成阵后的一段调息，避免键盘快速连打
SEAL_TIMEOUT = 8.0
SEAL_TIME_SLOW = 0.35        # 结下第一枚印后，敌人动作时间减缓到 35%（结印时缓）

# ---------------------------------------------------------------- 难度
DIFFICULTY_ORDER = ("rehab", "array", "guardian")
DIFFICULTIES = {
    "rehab": {
        "name": "康复者", "xp_mult": 1.2, "enemy_speed_mult": 0.8,
        "desc": "星火 +20% · 敌速 -20% · 波次更缓",
    },
    "array": {
        "name": "入阵者", "xp_mult": 1.2, "enemy_speed_mult": 1.0,
        "desc": "星火 +20% · 波次稍缓",
    },
    "guardian": {
        "name": "大守护者", "xp_mult": 1.0, "enemy_speed_mult": 1.0,
        "desc": "当前标准难度",
    },
}
DEFAULT_DIFFICULTY = "guardian"

# ---------------------------------------------------------------- 无尽模式
ENDLESS_LEVEL_CAP = 30
ENDLESS_THREAT_INTERVAL = 240.0
ENDLESS_HP_GROWTH = 0.22
ENDLESS_DAMAGE_GROWTH = 0.08
ENDLESS_SPEED_GROWTH = 0.03
ENDLESS_XP_GROWTH = 41 / 170  # 与 9 级后每级 +41 / 170 的经验成长同比例（约 +24.1%）

ENDLESS_BOSS_HP_GROWTH = 0.35
THREAT_OPENING_BASE = 4          # 第 2 层初始增援
THREAT_OPENING_STEP = 2          # 每层额外增援
THREAT_OPENING_CAP = 12

# ---------------------------------------------------------------- 星火 / 升级
XP_TABLE: Tuple[int, ...] = (7, 17, 30, 47, 68, 94, 128, 170)
XP_ORB_DELAY = 0.18
XP_ORB_SPEED = 620.0

# ---------------------------------------------------------------- 敌人
MAX_ENEMIES = 46
BOSS_TIME = 180.0
RUN_TIME = 240.0
ENEMY_SPEED_SCALE = 0.8       # 敌人移动/冲锋速度整体降低 20%

# 敌人属性：hp / speed / radius / xp / damage / 其它
ENEMY_STATS = {
    "blob": dict(hp=12.0, speed=44.0, radius=16.0, xp=1, damage=1),
    "shell": dict(hp=46.0, speed=27.0, radius=21.0, xp=3, damage=1, armor=0.55),
    "charger": dict(
        hp=24.0, speed=42.0, radius=17.0, xp=2, damage=1,
        telegraph_dist=290.0, telegraph=0.70,
        dash_speed=540.0, dash_time=0.30, recover=0.85,
    ),
    "boss": dict(
        hp=760.0, speed=20.0, radius=48.0, xp=50, damage=2,
        summon_interval=6.5, dash_interval=10.0,
        dash_telegraph=1.0, dash_speed=430.0, dash_time=0.55,
    ),
}

# Boss 攻击节奏与远程攻击
BOSS_ATTACK_COOLDOWN = 2.6       # 任意一次 Boss 攻击后的全局冷却
BOSS_RANGED_INTERVAL = 4.8       # 远程攻击尝试间隔
BOSS_RANGED_WINDUP = 0.65        # 远程攻击前摇
BOSS_RANGED_SPEED = 120.0      # 给玩家留出飞剑/剑域拦截窗口
BOSS_RANGED_DAMAGE = 1
BOSS_RANGED_RADIUS = 13.0
BOSS_RANGED_LIFE = 5.0

# Boss 近战 QTE：不是主要输出，只作为阶段性压迫与结印训练窗口。
BOSS_QTE_TRIGGER_DIST = 150.0
BOSS_QTE_COOLDOWN = 12.0
BOSS_QTE_WINDOWS = {"rehab": 5.0, "array": 4.2, "guardian": 3.5}
BOSS_QTE_COUNTER_DAMAGE = 70.0
BOSS_QTE_RETREAT_DIST = 300.0
BOSS_QTE_LOST_GRACE = 0.12

# Boss 游走与远程破绽
BOSS_WANDER_MIN = 230.0
BOSS_WANDER_MAX = 330.0
BOSS_WANDER_NEAR = 120.0
BOSS_WANDER_INTERVAL = 3.5
BOSS_POISE_MAX = 4
BOSS_POISE_STAGGER = 1.6


@dataclass(frozen=True)
class WaveSpec:
    """一波刷怪规则：在 [start, end) 内，每 interval 秒生成一只 kind，场上最多 cap 只。"""
    start: float
    end: float
    kind: str
    interval: float
    cap: int


WAVES: Tuple[WaveSpec, ...] = (
    WaveSpec(0.0, 40.0, "blob", 2.4, 6),
    WaveSpec(40.0, 70.0, "blob", 2.0, 8),
    WaveSpec(40.0, 70.0, "shell", 7.0, 2),
    WaveSpec(70.0, 100.0, "blob", 1.75, 10),
    WaveSpec(70.0, 100.0, "charger", 5.5, 2),
    WaveSpec(100.0, 140.0, "blob", 1.6, 11),
    WaveSpec(100.0, 140.0, "shell", 6.0, 3),
    WaveSpec(100.0, 140.0, "charger", 5.0, 2),
    WaveSpec(140.0, 178.0, "blob", 1.5, 12),
    WaveSpec(140.0, 178.0, "shell", 5.0, 3),
    WaveSpec(140.0, 178.0, "charger", 4.5, 2),
    WaveSpec(178.0, 240.0, "blob", 4.0, 10),
)

# 各难度的局内波次曲线：大守护者使用上面的标准 WAVES。
DIFFICULTY_WAVES: dict = {
    "guardian": WAVES,
    "array": (
        WaveSpec(0.0, 40.0, "blob", 2.5, 6),
        WaveSpec(40.0, 70.0, "blob", 2.1, 7),
        WaveSpec(40.0, 70.0, "shell", 7.5, 2),
        WaveSpec(70.0, 110.0, "blob", 1.85, 9),
        WaveSpec(70.0, 110.0, "charger", 5.8, 2),
        WaveSpec(110.0, 150.0, "blob", 1.7, 10),
        WaveSpec(110.0, 150.0, "shell", 6.5, 2),
        WaveSpec(110.0, 150.0, "charger", 5.3, 2),
        WaveSpec(150.0, 178.0, "blob", 1.6, 11),
        WaveSpec(150.0, 178.0, "shell", 5.8, 3),
        WaveSpec(150.0, 178.0, "charger", 5.0, 2),
        WaveSpec(178.0, 240.0, "blob", 4.5, 8),
    ),
    "rehab": (
        WaveSpec(0.0, 45.0, "blob", 2.8, 5),
        WaveSpec(45.0, 75.0, "blob", 2.4, 6),
        WaveSpec(45.0, 75.0, "shell", 8.0, 1),
        WaveSpec(75.0, 115.0, "blob", 2.1, 7),
        WaveSpec(75.0, 115.0, "charger", 7.0, 1),
        WaveSpec(115.0, 155.0, "blob", 1.9, 8),
        WaveSpec(115.0, 155.0, "shell", 7.0, 2),
        WaveSpec(115.0, 155.0, "charger", 6.0, 1),
        WaveSpec(155.0, 178.0, "blob", 1.8, 8),
        WaveSpec(155.0, 178.0, "shell", 6.0, 2),
        WaveSpec(155.0, 178.0, "charger", 5.5, 1),
        WaveSpec(178.0, 240.0, "blob", 5.0, 6),
    ),
}

# 各难度的 Boss 参数：生命倍率、攻击冷却、远程数量偏移、接触伤害、召唤系数。
DIFFICULTY_BOSS: dict = {
    "guardian": {
        "hp_mult": 1.0, "attack_cd": 2.6, "ranged_count_delta": 0,
        "contact_damage": 2, "summon_scale": 1.0,
    },
    "array": {
        "hp_mult": 0.92, "attack_cd": 2.9, "ranged_count_delta": -1,
        "contact_damage": 2, "summon_scale": 0.8,
    },
    "rehab": {
        "hp_mult": 0.80, "attack_cd": 3.3, "ranged_count_delta": -2,
        "contact_damage": 1, "summon_scale": 0.7,
    },
}

WAVE_LABELS = (
    (40.0, "第一阵 · 墨涌"),
    (70.0, "第二阵 · 甲影"),
    (100.0, "第三阵 · 疾影"),
    (140.0, "第四阵 · 合围"),
    (178.0, "第五阵 · 潮涌"),
    (999.0, "终阵 · 巨影"),
)


def wave_label(t: float) -> str:
    for limit, label in WAVE_LABELS:
        if t < limit:
            return label
    return WAVE_LABELS[-1][1]


XP_GROWTH_STEP = 41  # 原每级 +51，降低 20% 后约为 +41


def xp_need(level: int) -> int:
    """升到下一级需要的星火（level 从 1 开始）。"""
    idx = level - 1
    if idx < len(XP_TABLE):
        return XP_TABLE[idx]
    return XP_TABLE[-1] + (idx - len(XP_TABLE) + 1) * XP_GROWTH_STEP
