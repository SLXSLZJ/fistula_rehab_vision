"""升级卡池（三选一随机增强）。"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Sequence

from . import balance as B


RARITY_LABEL = {"common": "凡品", "rare": "珍品", "epic": "绝品"}
RARITY_WEIGHT = {"common": 4.0, "rare": 2.4, "epic": 1.0}
# 个别卡牌的额外出现权重；两仪剑和分光需要比普通卡更常见。
CARD_WEIGHT_MULT = {
    "sword_directions_sword": 3.0,
    "sword_count": 2.0,
}


@dataclass(frozen=True)
class Upgrade:
    id: str
    name: str
    desc: str
    rarity: str
    max_level: int
    icon: str
    tag: str
    archetype: str = ""
    tier: int = 0
    requires: str = ""
    hidden: bool = False


UPGRADES: Sequence[Upgrade] = (
    # ---------------- 飞剑
    Upgrade("sword_damage", "剑心", "飞剑伤害 +15%", "common", 5, "sword", "飞剑"),
    Upgrade("sword_count", "分光", "每次出剑额外 +1 把飞剑", "rare", 3, "sword_many", "飞剑"),
    Upgrade("sword_pierce", "穿云", "飞剑穿透 +1", "common", 3, "pierce", "飞剑"),
    Upgrade("sword_return", "回风", "返航伤害 +35%", "rare", 2, "return", "飞剑"),
    Upgrade("perfect_pip", "剑鸣", "完美出剑额外 +1 剑气", "epic", 1, "gem", "飞剑"),
    Upgrade("perfect_damage", "剑意凝", "完美出剑伤害 +20%", "rare", 2, "spark", "飞剑"),
    Upgrade("sword_storm", "一气化三清", "飞剑 +3 把（上限 4）", "epic", 1, "storm", "飞剑"),
    Upgrade("sword_directions_sword", "两仪剑", "集齐 2 张合成两仪；可重复获得",
            "common", 999, "split", "飞剑"),
    Upgrade("sword_directions", "两仪", "出剑时向另一个方向额外发射 1 把飞剑",
            "epic", 1, "split", "飞剑", hidden=True),
    Upgrade("sword_size", "巨阙", "飞剑体积 +20%，更容易命中", "common", 3, "sword", "飞剑"),
    Upgrade("sword_explode", "裂空", "飞剑命中时产生小范围爆炸，造成 25% 飞剑伤害", "rare", 2, "burst", "飞剑"),
    # ---------------- 剑域
    Upgrade("domain_radius", "剑域·广", "剑域半径 +20%", "common", 3, "ring", "剑域"),
    Upgrade("domain_duration", "剑域·久", "剑域持续 +1 秒", "common", 2, "clock", "剑域"),
    Upgrade("domain_slow", "剑域·沉", "剑域减速 +15%", "rare", 2, "snow", "剑域"),
    Upgrade("domain_burst", "剑域·爆", "收束爆发伤害 +40%", "rare", 3, "burst", "剑域"),
    Upgrade("domain_sword", "域中剑", "剑域内飞剑伤害 +20%", "rare", 2, "link", "剑域"),
    Upgrade("domain_sky", "剑域·天幕", "剑域半径 +40%，减速 +20%", "epic", 1, "dome", "剑域"),
    # ---------------- 结印
    Upgrade("seal_damage", "印·锋", "每枚剑印伤害 +50%", "common", 3, "seal", "结印"),
    Upgrade("seal_ult", "印·劫", "万剑归宗伤害 +30%", "rare", 3, "thunder", "结印"),
    Upgrade("seal_shield", "印·护", "成阵时获得 1 层护盾", "rare", 1, "shield", "结印"),
    Upgrade("seal_heaven", "印·天劫", "万剑归宗伤害 +80%", "epic", 1, "heaven", "结印"),
    # ---------------- 资源 / 生存
    Upgrade("pip_cap", "剑气盈", "剑气上限 +2", "common", 2, "pip", "通用"),
    Upgrade("xp_bonus", "星火", "星火获取 +25%", "common", 3, "star", "通用"),
    Upgrade("heart", "心灯", "守护值 +1，并回复 1 点", "rare", 3, "heart", "通用"),
    Upgrade("heal_kill", "回春", "每击杀 15 个敌人回复 1 点守护值", "rare", 2, "heal", "通用"),
    Upgrade("bloodthirst", "嗜血", "累计造成 500 点伤害回复 1 点守护值",
            "rare", 1, "heart", "通用"),
    Upgrade("qi_heal", "气愈", "剑气回满后，每溢出 5 点剑气回复 1 点守护值",
            "rare", 1, "pip", "通用"),
    # ---------------- 引雷流（第一期）
    Upgrade("lightning_chain", "雷引", "飞剑命中后向最近敌人引雷，最多跳跃 2 次",
            "rare", 1, "storm", "引雷", "lightning", 1),
    Upgrade("lightning_chain_plus", "雷引·续", "引雷次数 +2，跳跃距离略微增加",
            "rare", 1, "storm", "引雷", "lightning", 2, "lightning_chain"),
    Upgrade("lightning_stun", "雷缚", "被引雷命中的敌人短暂眩晕",
            "rare", 1, "spark", "引雷", "lightning", 3, "lightning_chain_plus"),
    Upgrade("lightning_bomb", "雷爆", "被引雷命中的敌人有概率延迟爆炸",
            "epic", 1, "spark", "引雷", "lightning", 4, "lightning_stun"),
    Upgrade("lightning_death", "雷殒", "被引雷命中过的敌人死亡时向附近释放引雷",
            "epic", 1, "storm", "引雷", "lightning", 5, "lightning_bomb"),
    # ---------------- 中毒流（第二期）
    Upgrade("poison_touch", "淬毒", "飞剑命中附加中毒，持续到敌人死亡",
            "rare", 1, "seal", "中毒", "poison", 1),
    Upgrade("poison_slow", "滞毒", "中毒敌人移动速度降低 40%",
            "rare", 1, "snow", "中毒", "poison", 2, "poison_touch"),
    Upgrade("poison_burst", "毒爆", "中毒敌人死亡时爆炸，并把毒传给周围敌人",
            "epic", 1, "burst", "中毒", "poison", 3, "poison_slow"),
    Upgrade("poison_spread", "毒传", "中毒会向附近敌人缓慢传播",
            "rare", 1, "link", "中毒", "poison", 4, "poison_burst"),
    Upgrade("poison_domain", "毒域", "毒传范围扩大，毒伤提高",
            "epic", 1, "dome", "中毒", "poison", 5, "poison_spread"),
    # ---------------- 惊涛流（第二期）
    Upgrade("tide_hit", "惊涛", "飞剑命中击退敌人并造成额外伤害",
            "common", 1, "split", "惊涛", "tide", 1),
    Upgrade("tide_aoe", "惊涛·环", "击退变成范围效果",
            "rare", 1, "burst", "惊涛", "tide", 2, "tide_hit"),
    Upgrade("tide_collision", "撞涛", "被击退的敌人相撞时造成额外伤害",
            "rare", 1, "link", "惊涛", "tide", 3, "tide_aoe"),
    Upgrade("tide_second", "再起", "短暂延迟后追加一次较弱击退",
            "rare", 1, "clock", "惊涛", "tide", 4, "tide_collision"),
    Upgrade("tide_wet", "潮湿", "被惊涛命中的敌人潮湿，受到引雷伤害提高",
            "epic", 1, "snow", "惊涛", "tide", 5, "tide_second"),
)

UPGRADE_BY_ID: Dict[str, Upgrade] = {u.id: u for u in UPGRADES}


def upgrade_level(world, upgrade_id: str) -> int:
    return int(getattr(world, "upgrade_levels", {}).get(upgrade_id, 0))


def available_upgrades(world) -> List[Upgrade]:
    enabled = getattr(world, "enabled_archetypes", set())
    out: List[Upgrade] = []
    for u in UPGRADES:
        if u.hidden:
            continue
        if u.archetype and u.archetype not in enabled:
            continue
        if u.requires and upgrade_level(world, u.requires) <= 0:
            continue
        if upgrade_level(world, u.id) < u.max_level:
            out.append(u)
    return out


def _weighted_pick(pool: List[Upgrade], weights: List[float], rng) -> int:
    total = sum(weights)
    if total <= 0:
        return 0
    roll = rng.uniform(0.0, total)
    acc = 0.0
    for i, w in enumerate(weights):
        acc += w
        if roll <= acc:
            return i
    return len(pool) - 1


def pick_choices(world, rng, n: int = 3) -> List[Upgrade]:
    """按稀有度权重抽取 n 张；有可用流派卡时至少保底一张。"""
    pool = available_upgrades(world)
    if not pool:
        return []
    target = min(n, len(pool))
    choices: List[Upgrade] = []
    weights = [
        RARITY_WEIGHT.get(u.rarity, 1.0) * CARD_WEIGHT_MULT.get(u.id, 1.0)
        for u in pool
    ]

    def take(index: int) -> None:
        choices.append(pool.pop(index))
        weights.pop(index)

    # 先放入一张当前可解锁的流派卡，再填满其余选项。
    path_indices = [i for i, u in enumerate(pool) if u.archetype]
    if path_indices:
        path_pick = _weighted_pick(
            [pool[i] for i in path_indices],
            [weights[i] for i in path_indices],
            rng,
        )
        take(path_indices[path_pick])

    # 每 5 级保底一张两仪剑。
    if (int(getattr(world, "level", 1)) % 5 == 0
            and len(choices) < target):
        for i, u in enumerate(pool):
            if u.id == "sword_directions_sword":
                take(i)
                break

    while len(choices) < target and pool:
        idx = _weighted_pick(pool, weights, rng)
        take(idx)
    return choices


def apply_upgrade(world, upgrade: Upgrade) -> None:
    """把一张升级应用到世界。由 world.apply_upgrade 调用。"""
    level = upgrade_level(world, upgrade.id)
    if level >= upgrade.max_level:
        return
    world.upgrade_levels[upgrade.id] = level + 1

    stats = world.stats
    if upgrade.id == "sword_damage":
        stats["sword_damage_mult"] *= 1.15
    elif upgrade.id == "sword_count":
        stats["sword_count"] = min(4, stats["sword_count"] + 1)
    elif upgrade.id == "sword_pierce":
        stats["sword_pierce"] = min(B.SWORD_PIERCE_MAX, stats["sword_pierce"] + 1)
    elif upgrade.id == "sword_return":
        stats["sword_return_mult"] += 0.35
    elif upgrade.id == "perfect_pip":
        stats["perfect_pip_bonus"] += 1
    elif upgrade.id == "perfect_damage":
        stats["perfect_damage_mult"] *= 1.2
    elif upgrade.id == "sword_storm":
        stats["sword_count"] = min(4, stats["sword_count"] + 3)
    elif upgrade.id == "sword_directions_sword":
        # 两张两仪剑自动合成一张两仪；两仪剑本身可继续无限获取。
        if world.upgrade_levels.get(upgrade.id, 0) >= 2:
            world.upgrade_levels[upgrade.id] = 0
            stats["sword_extra_directions"] += 1
            world.upgrade_names.append("两仪")
    elif upgrade.id == "sword_directions":
        stats["sword_extra_directions"] += 1
    elif upgrade.id == "sword_size":
        stats["sword_size_mult"] *= 1.2
    elif upgrade.id == "sword_explode":
        stats["sword_explode_ratio"] += 0.25
    elif upgrade.id == "domain_radius":
        stats["domain_radius_mult"] *= 1.2
    elif upgrade.id == "domain_duration":
        stats["domain_duration_bonus"] += 1.0
    elif upgrade.id == "domain_slow":
        stats["domain_slow_bonus"] += 0.15
    elif upgrade.id == "domain_burst":
        stats["domain_burst_mult"] *= 1.4
    elif upgrade.id == "domain_sword":
        stats["domain_sword_mult"] += 0.2
    elif upgrade.id == "domain_sky":
        stats["domain_radius_mult"] *= 1.4
        stats["domain_slow_bonus"] += 0.2
    elif upgrade.id == "seal_damage":
        stats["seal_damage_mult"] *= 1.5
    elif upgrade.id == "seal_ult":
        stats["seal_ult_mult"] *= 1.3
    elif upgrade.id == "seal_shield":
        stats["seal_shield"] = True
    elif upgrade.id == "seal_heaven":
        stats["seal_ult_mult"] *= 1.8
    elif upgrade.id == "pip_cap":
        stats["pip_cap"] += 2
    elif upgrade.id == "xp_bonus":
        stats["xp_mult"] *= 1.25
    elif upgrade.id == "heart":
        world.max_hearts += 1
        world.hearts = min(world.max_hearts, world.hearts + 1)
    elif upgrade.id == "heal_kill":
        stats["heal_kill"] += 15
    elif upgrade.id == "bloodthirst":
        stats["bloodthirst_threshold"] = 500.0
    elif upgrade.id == "qi_heal":
        stats["qi_heal"] = True
    elif upgrade.id == "lightning_chain":
        stats["lightning_jumps"] = 2
        stats["lightning_ratio"] = 0.55
    elif upgrade.id == "lightning_chain_plus":
        stats["lightning_jumps"] = 4
        stats["lightning_range"] += 40.0
    elif upgrade.id == "lightning_stun":
        stats["lightning_stun"] = 0.4
    elif upgrade.id == "lightning_bomb":
        stats["lightning_bomb_chance"] = 0.25
    elif upgrade.id == "lightning_death":
        stats["lightning_death_chain"] = True
    elif upgrade.id == "poison_touch":
        stats["poison_dps"] = 3.0
    elif upgrade.id == "poison_slow":
        stats["poison_slow"] = 0.4
    elif upgrade.id == "poison_burst":
        stats["poison_burst"] = True
    elif upgrade.id == "poison_spread":
        stats["poison_spread"] = True
        stats["poison_spread_interval"] = 1.5
        stats["poison_spread_radius"] = 140.0
        stats["poison_spread_targets"] = 1
    elif upgrade.id == "poison_domain":
        stats["poison_spread_radius"] = 220.0
        stats["poison_spread_targets"] = 2
        stats["poison_dps"] += 1.0
    elif upgrade.id == "tide_hit":
        stats["tide_knockback"] = 45.0
        stats["tide_damage"] = 8.0
    elif upgrade.id == "tide_aoe":
        stats["tide_aoe"] = True
    elif upgrade.id == "tide_collision":
        stats["tide_collision"] = True
    elif upgrade.id == "tide_second":
        stats["tide_second"] = True
    elif upgrade.id == "tide_wet":
        stats["tide_wet"] = True
    world.upgrade_names.append(upgrade.name)


def default_stats() -> dict:
    """世界初始化时使用的属性表。"""
    return {
        "sword_damage_mult": 1.0,
        "sword_count": 1,
        "sword_pierce": 2,
        "sword_return_mult": 1.0,
        "sword_extra_directions": 0,
        "sword_size_mult": 1.0,
        "sword_explode_ratio": 0.0,
        "perfect_pip_bonus": 0,
        "perfect_damage_mult": 1.0,
        "domain_radius_mult": 1.0,
        "domain_duration_bonus": 0.0,
        "domain_slow_bonus": 0.0,
        "domain_burst_mult": 1.0,
        "domain_sword_mult": 1.0,
        "seal_damage_mult": 1.0,
        "seal_ult_mult": 1.0,
        "seal_shield": False,
        "pip_cap": 10,
        "xp_mult": 1.0,
        "heal_kill": 0,
        "bloodthirst_threshold": 0.0,
        "qi_heal": False,
        "lightning_jumps": 0,
        "lightning_ratio": 0.0,
        "lightning_range": 220.0,
        "lightning_stun": 0.0,
        "lightning_bomb_chance": 0.0,
        "lightning_bomb_ratio": 0.6,
        "lightning_bomb_radius": 90.0,
        "lightning_death_chain": False,
        "poison_dps": 0.0,
        "poison_slow": 0.0,
        "poison_burst": False,
        "poison_burst_damage": 20.0,
        "poison_burst_radius": 100.0,
        "poison_spread": False,
        "poison_spread_interval": 1.5,
        "poison_spread_radius": 140.0,
        "poison_spread_targets": 1,
        "tide_knockback": 0.0,
        "tide_damage": 0.0,
        "tide_aoe": False,
        "tide_aoe_radius": 90.0,
        "tide_collision": False,
        "tide_second": False,
        "tide_wet": False,
    }
