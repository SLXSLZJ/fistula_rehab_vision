"""Project validation, headless simulation, and offscreen screenshot checks.

Usage:
    python tools/run_game.py --check
    python tools/run_game.py --simulate --runs 5 --difficulty guardian
    python tools/run_game.py --shot title out/title.png
    python tools/run_game.py --shot history out/history.png

`--check` and `--simulate` do not need Qt. `--shot` sets the offscreen Qt
platform and verifies one real click on interactive screens.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Tuple

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from game import balance as B  # noqa: E402
from game.records import FIELDS, game_records_path  # noqa: E402
from game.upgrades import (  # noqa: E402
    UPGRADES, UPGRADE_BY_ID, available_upgrades,
)
from game.world import GameWorld  # noqa: E402

ARCHETYPE_CARD_IDS = {
    "lightning": (
        "lightning_chain", "lightning_chain_plus", "lightning_stun",
        "lightning_bomb", "lightning_death",
    ),
    "poison": (
        "poison_touch", "poison_slow", "poison_burst",
        "poison_spread", "poison_domain",
    ),
    "tide": (
        "tide_hit", "tide_aoe", "tide_collision", "tide_second", "tide_wet",
    ),
}
LIGHTNING_CARD_IDS = ARCHETYPE_CARD_IDS["lightning"]

SMART_PRIORITY = [
    "sword_directions", "sword_storm", "sword_explode", "sword_count",
    "sword_size", "perfect_pip", "sword_return", "perfect_damage",
    "domain_sky", "domain_burst", "domain_radius", "domain_slow",
    "domain_duration", "domain_sword", "heart", "seal_shield",
    "pip_cap", "seal_ult", "seal_heaven", "seal_damage",
    "sword_damage", "sword_pierce", "xp_bonus", "heal_kill",
]
RANK = {key: i for i, key in enumerate(SMART_PRIORITY)}


def check_project(root: Path) -> List[str]:
    issues: List[str] = []
    data_dir = root / "data"

    # 1) Difficulty, waves, boss profiles
    if tuple(B.DIFFICULTY_ORDER) != ("rehab", "array", "guardian"):
        issues.append("难度顺序不是 康复者 → 入阵者 → 大守护者")
    if set(B.DIFFICULTIES) != set(B.DIFFICULTY_ORDER):
        issues.append("DIFFICULTIES 与 DIFFICULTY_ORDER 不一致")
    for key in B.DIFFICULTY_ORDER:
        specs = B.DIFFICULTY_WAVES.get(key)
        if not specs:
            issues.append(f"难度 {key} 没有波次配置")
            continue
        for spec in specs:
            if spec.start >= spec.end:
                issues.append(f"{key}: 波次 {spec.start}-{spec.end} 区间非法")
            if spec.interval <= 0 or spec.cap <= 0:
                issues.append(f"{key}: 波次间隔/上限非法")
            if spec.kind not in B.ENEMY_STATS:
                issues.append(f"{key}: 未定义的敌人类型 {spec.kind}")
        if key not in B.DIFFICULTY_BOSS:
            issues.append(f"难度 {key} 没有 Boss 配置")

    # 2) Upgrades
    ids = [u.id for u in UPGRADES]
    if len(ids) != len(set(ids)):
        issues.append("升级 ID 有重复")
    if set(ids) != set(UPGRADE_BY_ID):
        issues.append("UPGRADES 与 UPGRADE_BY_ID 不一致")
    for upgrade in UPGRADES:
        if upgrade.archetype:
            if upgrade.tier <= 0:
                issues.append(f"流派卡 {upgrade.id} 缺少层级")
            if upgrade.requires and upgrade.requires not in UPGRADE_BY_ID:
                issues.append(f"流派卡 {upgrade.id} 的前置卡不存在")

    # 3) Settings / calibration
    settings_path = data_dir / "game_ui_settings.json"
    if settings_path.exists():
        try:
            settings = json.loads(settings_path.read_text(encoding="utf-8"))
            diff = settings.get("difficulty", B.DEFAULT_DIFFICULTY)
            if diff not in B.DIFFICULTIES:
                issues.append(f"设置中的难度非法: {diff}")
        except Exception as exc:
            issues.append(f"game_ui_settings.json 无法解析: {exc}")
    cal_path = data_dir / "calibration_profiles.json"
    if cal_path.exists():
        try:
            json.loads(cal_path.read_text(encoding="utf-8"))
        except Exception as exc:
            issues.append(f"calibration_profiles.json 无法解析: {exc}")

    # 4) Game record schema
    path = game_records_path(root)
    if not path.exists():
        issues.append("data/game_records.csv 不存在")
    else:
        with path.open(encoding="utf-8-sig", newline="") as f:
            header = next(csv.reader(f), [])
        if header != FIELDS:
            issues.append("game_records.csv 表头与 game/records.py 不一致")
        else:
            try:
                with path.open(encoding="utf-8-sig", newline="") as f:
                    for i, row in enumerate(csv.DictReader(f), start=2):
                        diff = row.get("difficulty", "")
                        if diff not in set(B.DIFFICULTIES) | {"unknown", ""}:
                            issues.append(f"第 {i} 行难度非法: {diff}")
                        if row.get("mode") not in ("camera", "keyboard"):
                            issues.append(f"第 {i} 行 mode 非法: {row.get('mode')}")
            except Exception as exc:
                issues.append(f"game_records.csv 读取失败: {exc}")

    return issues


def _apply_pending_upgrades(world: GameWorld) -> None:
    while world.pending_upgrades > 0:
        choices = world.draw_upgrade_choices(3)
        if not choices:
            break
        world.apply_upgrade(choices[0])


def _apply_pending(world: GameWorld, archetype: str, build: str) -> None:
    while world.pending_upgrades > 0:
        if archetype in ARCHETYPE_CARD_IDS and build == "natural":
            path_cards = [
                u for u in available_upgrades(world)
                if u.archetype == archetype
            ]
            if path_cards:
                world.apply_upgrade(min(path_cards, key=lambda u: u.tier))
                continue
        choices = world.draw_upgrade_choices(3)
        if not choices:
            break
        world.apply_upgrade(min(choices, key=lambda u: RANK.get(u.id, 999)))


def simulate(root: Path, runs: int, difficulty: str,
             archetype: str = "none", run_mode: str = "standard",
             build: str = "natural") -> int:
    """A deliberately simple headless baseline policy, not a player model."""
    if difficulty not in B.DIFFICULTIES:
        print(f"unknown difficulty: {difficulty}", file=sys.stderr)
        return 2
    runs = max(1, min(int(runs), 100))
    results: List[dict] = []
    starters = {"lightning": "lightning_chain",
                "poison": "poison_touch", "tide": "tide_hit"}
    for i in range(runs):
        world = GameWorld(seed=1000 + i, mode="keyboard",
                          run_mode=run_mode, archetype=archetype if archetype != "none" else "")
        world.set_difficulty(difficulty)
        if archetype in ARCHETYPE_CARD_IDS:
            world.enabled_archetypes = {archetype}
            if build == "forced":
                for cid in ARCHETYPE_CARD_IDS[archetype]:
                    world.pending_upgrades = 1
                    world.apply_upgrade(UPGRADE_BY_ID[cid])
            else:
                starter = starters[archetype]
                world.pending_upgrades = 1
                world.apply_upgrade(UPGRADE_BY_ID[starter])
        next_fist = 0.0
        next_domain = 0.0
        domain_cast_at = None
        steps = 0
        limit = (B.ENDLESS_THREAT_INTERVAL * 4 if run_mode == "endless"
                 else B.RUN_TIME + 1.0)
        while not world.finished and world.time < limit and steps < 80_000:
            now = world.time
            if now >= next_fist:
                world.cast_fist(1.0, B.FIST_HOLD_FULL)
                next_fist = now + 1.2
            if (now >= next_domain and not world.domain.active
                    and world.domain_lock <= 0.0 and world.pips >= B.DOMAIN_COST):
                if world.cast_domain(1.0):
                    next_domain = now + 5.0
                    domain_cast_at = now
            if world.domain.active and domain_cast_at is not None and now - domain_cast_at >= 1.0:
                world.detonate_domain()
                domain_cast_at = None
            _apply_pending(world, archetype, build)
            world.update(1.0 / 60.0)
            _apply_pending(world, archetype, build)
            steps += 1
        summary = world.result_summary()
        results.append({
            "run": i + 1,
            "outcome": summary.get("outcome", "") or "timeout",
            "duration": round(float(summary.get("duration", 0)), 1),
            "kills": summary.get("kills", 0),
            "level": summary.get("level", 1),
            "fist": summary.get("reps", {}).get("fist", 0),
            "domain": summary.get("reps", {}).get("domain", 0),
            "seal": summary.get("reps", {}).get("seal", 0),
            "boss": bool(summary.get("boss_killed", False)),
        })

    wins = sum(1 for r in results if r["outcome"] == "win")
    print(f"policy=perfect-fist-baseline difficulty={difficulty} "
          f"run_mode={run_mode} archetype={archetype} build={build} runs={len(results)}")
    for r in results:
        print(
            f"#{r['run']:02d} {r['outcome']:7s} duration={r['duration']:5.1f}s "
            f"level={r['level']:2d} kills={r['kills']:3d} "
            f"fist={r['fist']:3d} domain={r['domain']:2d} seal={r['seal']:2d} "
            f"boss={'Y' if r['boss'] else 'N'}"
        )
    if results:
        avg = lambda key: sum(float(r[key]) for r in results) / len(results)  # noqa: E731
        print(
            f"summary: win_rate={wins / len(results) * 100:.1f}% "
            f"avg_duration={avg('duration'):.1f}s avg_kills={avg('kills'):.1f} "
            f"avg_fist={avg('fist'):.1f} avg_domain={avg('domain'):.1f}"
        )
    return 0


def _prepare_shot_root(source_root: Path, temp_root: Path) -> Path:
    data_dir = temp_root / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    for name in ("game_records.csv", "game_ui_settings.json", "calibration_profiles.json"):
        src = source_root / "data" / name
        if src.exists():
            shutil.copy2(src, data_dir / name)
    return temp_root


def shot(root: Path, screen: str, output: Path) -> int:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QFontDatabase
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from game import renderer as R
    from game.page import GamePage

    screen = screen.lower()
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="zhangzhong_shot_") as td:
        temp_root = _prepare_shot_root(root, Path(td))
        app = QApplication.instance() or QApplication([])
        for path in (
            "C:/Windows/Fonts/msyh.ttc",
            "C:/Windows/Fonts/msyhbd.ttc",
            "C:/Windows/Fonts/STKAITI.TTF",
            "C:/Windows/Fonts/STZHONGS.TTF",
            "C:/Windows/Fonts/bahnschrift.ttf",
        ):
            try:
                QFontDatabase.addApplicationFont(path)
            except Exception:
                pass
        page = GamePage(project_root=temp_root)
        page._timer.stop()
        page.resize(B.WORLD_W, B.WORLD_H)
        page.show()
        app.processEvents()

        def click(rect) -> None:
            QTest.mouseClick(page, Qt.LeftButton, Qt.NoModifier, rect.center().toPoint())
            app.processEvents()

        if screen == "title":
            page.state = page.STATE_TITLE
            page.mouse_pos = QPointF(640, 546)
        elif screen == "settings":
            click(R.TITLE_BUTTONS["settings"])
            if page.state != page.STATE_SETTINGS:
                print("FAIL: 设置按钮点击后状态没有改变", file=sys.stderr)
                return 1
        elif screen == "history":
            click(R.TITLE_BUTTONS["history"])
            if page.state != page.STATE_HISTORY or not page.history_panel.isVisible():
                print("FAIL: 对局记录点击后没有进入历史页", file=sys.stderr)
                return 1
            page.history_panel.refresh()
            app.processEvents()
        elif screen == "combat":
            page.start_game("keyboard")
            page._timer.stop()
            if page.state != page.STATE_PLAYING:
                print("FAIL: 键盘模式没有进入战斗", file=sys.stderr)
                return 1
        elif screen == "qte":
            page.start_game("keyboard")
            page._timer.stop()
            world = page.world
            world._spawners = []
            boss = world.spawn_enemy("boss", B.CORE_X + 100.0, B.CORE_Y)
            boss.spawn_t = 0.0
            boss.attack_cd = 0.0
            boss.ranged_t = 999.0
            boss.special_t = 999.0
            world._update_boss(boss, 1.0 / 60.0, boss.speed)
            if not world.boss_qte_active:
                print("FAIL: Boss 没有进入 QTE", file=sys.stderr)
                return 1
        elif screen in ("archetype", "endless"):
            click(R.TITLE_BUTTONS["endless"])
            if page.state != page.STATE_ARCHETYPE:
                print("FAIL: 无尽试炼没有进入流派选择", file=sys.stderr)
                return 1
            if screen == "endless":
                page._start_camera = lambda: False
                click(R.ARCHETYPE_BUTTONS["lightning"])
                if page.state != page.STATE_PLAYING or page.run_mode != "endless":
                    print("FAIL: 无尽模式没有开始", file=sys.stderr)
                    return 1
        elif screen in ("lightning", "poison", "tide"):
            page.start_game("keyboard")
            page._timer.stop()
            world = page.world
            archetype = screen
            world.enabled_archetypes = {archetype}
            for cid in ARCHETYPE_CARD_IDS[archetype]:
                world.pending_upgrades = 1
                world.apply_upgrade(UPGRADE_BY_ID[cid])
            world._spawners = []
            for i in range(6):
                angle = math.tau * i / 6.0
                enemy = world.spawn_enemy(
                    "blob",
                    B.CORE_X + math.cos(angle) * 105.0,
                    B.CORE_Y + math.sin(angle) * 105.0,
                )
                enemy.spawn_t = 0.0
                enemy.hp = 80.0
                enemy.max_hp = 80.0
            world.cast_fist(1.0)
            for _ in range(12):
                world.update(1.0 / 60.0)
            if archetype == "lightning" and not world.lightning_arcs:
                print("FAIL: 引雷没有产生可见电弧", file=sys.stderr)
                return 1
            if archetype == "poison" and not any(e.poison_dps > 0 for e in world.enemies):
                print("FAIL: 中毒没有附加到敌人", file=sys.stderr)
                return 1
            if archetype == "tide" and not any(e.wet_t > 0 for e in world.enemies):
                print("FAIL: 潮湿没有附加到敌人", file=sys.stderr)
                return 1
        else:
            print(f"unknown screen: {screen}", file=sys.stderr)
            return 2

        app.processEvents()
        pixmap = page.grab()
        if not pixmap.save(str(output)):
            print(f"FAIL: 无法保存截图 {output}", file=sys.stderr)
            return 1
        print(f"[OK] {screen} -> {output} ({pixmap.width()}x{pixmap.height()})")
        page.close()
        app.processEvents()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="掌中剑域项目自检工具")
    parser.add_argument("--check", action="store_true", help="静态数据和配置检查")
    parser.add_argument("--simulate", action="store_true", help="无窗口模型模拟")
    parser.add_argument("--runs", type=int, default=3, help="模拟局数")
    parser.add_argument("--difficulty", default=B.DEFAULT_DIFFICULTY)
    parser.add_argument("--archetype",
                        choices=("none", "lightning", "poison", "tide"), default="none")
    parser.add_argument("--run-mode", choices=("standard", "endless"), default="standard")
    parser.add_argument("--build", choices=("natural", "forced"), default="natural")
    parser.add_argument("--shot", nargs=2, metavar=("SCREEN", "OUTPUT"),
                        help="离屏截图；支持 title/settings/history/combat/qte/archetype/endless/lightning/poison/tide")
    args = parser.parse_args()

    if args.check:
        issues = check_project(ROOT)
        if issues:
            for issue in issues:
                print(f"[FAIL] {issue}", file=sys.stderr)
            return 1
        print("[OK] project check passed")
        return 0
    if args.simulate:
        return simulate(ROOT, args.runs, args.difficulty, args.archetype,
                        args.run_mode, args.build)
    if args.shot:
        return shot(ROOT, args.shot[0], Path(args.shot[1]))
    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
