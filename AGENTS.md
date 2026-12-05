# AGENTS.md — 掌中剑域项目约定

> 本项目运行在 DeepSeek Harness（DSH）中。DSH 的项目指令文件是 `AGENTS.md`；
> 本项目**不维护** Claude Code 专用的 `CLAUDE.md`。如果未来使用 Claude Code，
> 再加一行 `CLAUDE.md` → `@AGENTS.md` 的兼容入口即可，不要把规则复制成两份。

## 1. 一句话

《掌中剑域》是一个基于摄像头手势识别的内瘘术后手功能训练游戏化原型：
握拳/松拳出飞剑，张开/并拢展开剑域，拇指对指结印，用一局 4 分钟的
Roguelite 结构把训练动作变成可反馈的游戏行为。

## 2. 目录地图

- `main.py`：原评估系统入口，保持独立。
- `main_game.py`：游戏入口。
- `app/`：评估系统（摄像头、标定、动作识别、UI、记录、安全问卷）。
- `game/`：游戏逻辑、渲染、输入、页面状态、记录、对局历史。
  - `world.py`：纯逻辑 World，不依赖 Qt。
  - `renderer.py`：QPainter 绘制。
  - `page.py`：QWidget 页面/输入/摄像头接入。
  - `records.py`：`data/game_records.csv` 读写与旧表头迁移。
  - `history.py`：对局记录页。
  - `tools/render_preview.py`：旧的离屏截图脚本；新入口见 `tools/run_game.py`。
- `config/`：评估系统配置。
- `data/`：运行时数据；不提交真实患者视频。
- `docs/`：需求、游戏设计、算法、开题报告。
- `tests/`：单元测试。
- `tools/`：项目级开发与自检工具（新增）。
- `启动.bat` / `启动游戏.bat`：Windows 快速入口。

## 3. 硬约定

### 架构

1. `game/world.py` 必须保持纯逻辑：不 import Qt、不读 UI、不直接写 CSV。
2. `game/renderer.py` 只绘制；`game/page.py` 负责状态、输入和摄像头连接。
3. 新页面优先抽成独立模块（参考 `history.py`），不要继续把所有绘制堆进 `renderer.py`。
4. 不在没有确认的情况下做“大爆炸式”目录重构。

### 训练语义

1. **一个游戏事件 = 一次有效训练动作**：
   - 出剑 = 握拳/松拳；
   - 剑域 = 张开/并拢；
   - 结印 = 拇指对指。
2. 不加入自动攻击、挂机收益或“减少动作次数换强度”的机制。
3. 完美出剑/收剑属于**节律/时机判定**，不要当作康复水平或动作质量总分。
4. 游戏记录只记录当前游戏真实产生的数据；没有数据来源的训练方案、目标次数、
   完成率、停止原因、患者编号等字段不要写进 CSV。

### 数据与隐私

1. 默认不保存视频、音频和原始手部关键点。
2. `game_records.csv` 的字段和迁移逻辑以 `game/records.py` 为准；
   改表头必须保留备份并做迁移测试。
3. 新旧数据中的 `difficulty` 缺失值用 `unknown`，`app_version` 缺失值用 `legacy`。
4. 旧评估系统的 `data/training_records.csv` 与游戏记录保持分离，不混表。

### UI 与交付物

1. 游戏 UI 默认中文；当前不做 i18n。
2. 不覆盖用户手工改过的 Office 交付物；修改前先读当前文件并备份。
3. 医学安全边界仍保留，但不要在游戏 UI 里反复堆叠防御性声明。

## 4. 验证命令

项目虚拟环境：`D:\fistula_venv\Scripts\python.exe`。

```powershell
# 单元测试
D:\fistula_venv\Scripts\python.exe -m unittest discover -s tests

# 静态数据/配置检查（新增）
D:\fistula_venv\Scripts\python.exe tools\run_game.py --check

# 无窗口模型模拟（简单基线策略，不是玩家模型）
D:\fistula_venv\Scripts\python.exe tools\run_game.py --simulate --runs 5 --difficulty guardian
D:\fistula_venv\Scripts\python.exe tools\run_game.py --simulate --runs 5 --difficulty guardian --archetype lightning
D:\fistula_venv\Scripts\python.exe tools\run_game.py --simulate --runs 5 --difficulty guardian --archetype poison
D:\fistula_venv\Scripts\python.exe tools\run_game.py --simulate --runs 5 --difficulty guardian --archetype tide
D:\fistula_venv\Scripts\python.exe tools\run_game.py --simulate --runs 5 --difficulty guardian --archetype poison --run-mode endless --build natural

# 离屏截图 + 点击验证
D:\fistula_venv\Scripts\python.exe tools\run_game.py --shot title D:\工作区\out\title.png
D:\fistula_venv\Scripts\python.exe tools\run_game.py --shot history D:\工作区\out\history.png
D:\fistula_venv\Scripts\python.exe tools\run_game.py --shot lightning D:\工作区\out\lightning.png
D:\fistula_venv\Scripts\python.exe tools\run_game.py --shot poison D:\工作区\out\poison.png
D:\fistula_venv\Scripts\python.exe tools\run_game.py --shot tide D:\工作区\out\tide.png
D:\fistula_venv\Scripts\python.exe tools\run_game.py --shot archetype D:\工作区\out\archetype.png
D:\fistula_venv\Scripts\python.exe tools\run_game.py --shot endless D:\工作区\out\endless.png
D:\fistula_venv\Scripts\python.exe tools\run_game.py --shot qte D:\工作区\out\qte.png

# UI 冒烟（自动使用临时 project_root，不碰真实数据）
D:\fistula_venv\Scripts\python.exe tools\smoke_ui.py

# 摄像头链路无硬件冒烟（合成特征，不打开摄像头）
D:\fistula_venv\Scripts\python.exe tools\smoke_camera.py

# 离屏渲染/实时 tick 性能
D:\fistula_venv\Scripts\python.exe tools\perf.py
```

验收纪律：

- 截图只能证明画出来了，不能证明点得动；交互页至少做一次真实点击状态断言。
- 修一个 bug，补一条能复现它的测试或检查。
- 只写注释不够：前提被破坏会静默出错时，要有无窗口检查能抓到。
- UI 测试使用临时 `project_root`，不读写真实患者数据/设置。

## 5. 拍板记录

### 已确认

- 2026-11-09：项目名称为「基于视觉手势追踪的内瘘术后游戏化训练系统」。
- 2026-11-09：游戏名称为「掌中剑域」。
- 2026-11-17：游戏记录采用“一局一行”CSV；新增 `difficulty`、`app_version`；
  删除没有数据来源的 `patient_id`、`notes` 及旧评估系统字段。
- 2026-11-17：标题页左上角新增「对局记录」；对局页包含列表、筛选、详情和两张图表。

### 建议（待试玩确认）

- 完美出剑/完美收剑若用于分析，应单独记录为节律指标，不并入动作质量。
- 动作次数/质量图表目前只展示历史；后续可加按难度/模式分组的趋势。
- 是否把 `balance.py`/`upgrades.py` 外置为 JSON，待调参频率上升后再决定。

### 待决定

- 是否增加患者编号输入入口（决定是否重新引入 `patient_id`）。
- 是否把训练会话和游戏对局做统一 `session_id` 关联。
- 是否独立初始化项目 Git 仓库（当前项目在 `D:\Workplace_ds` 父仓库下）。
- 是否做中英双语 UI、HTTP/MCP 调试接口、共享引擎层。

## 6. Git 与交付

- 当前项目位于 `D:\Workplace_ds` 父仓库内，且父仓库有其他项目改动；
  **不要**在没有确认的情况下执行 `git init` 或大规模提交。
- 提交前先确认改动范围，不要把 `__pycache__`、临时截图、真实训练数据一起提交。
- 可复现的验收结果优先落到 `tools/` 和 `tests/`，不要只留在临时脚本里。
- 交付文件路径和是否覆盖旧版，在回复里写清楚。

## 7. 设计文档

- `docs/game_design.md`：游戏设计真相。
- `docs/requirement_v1.1.md`：评估系统需求。
- `docs/algorithm.md`：评估算法说明。
- `docs/decisions.md`：架构与产品决策记录。
- `docs/endless_archetypes.md`：无尽模式、三流派和引雷流第一期实现边界。
- 开题报告和 PPT 在 `docs/` 下，修改前先确认用户是否已手工修改。
