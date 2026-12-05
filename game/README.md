# 掌中剑域

> 内瘘术后手功能训练的 Roguelite 演示游戏 —— 「基于视觉手势追踪的内瘘术后游戏化训练系统」的课程设计延伸。

**定位：研究演示原型，非医疗器械，不能替代医生、护士或超声对内瘘的医学评估。**

## 快速开始

环境与主程序一致（Python 3.12 + MediaPipe 0.10.14，推荐虚拟环境 `D:\fistula_venv`）：

```bat
:: 双击运行，标题页点击「开始训练」
启动游戏.bat

:: 或者
D:\fistula_venv\Scripts\python.exe main_game.py
D:\fistula_venv\Scripts\python.exe main_game.py --camera   :: 直接进入摄像头手势模式
D:\fistula_venv\Scripts\python.exe main_game.py --demo     :: 直接进入键盘演示（开发调试用）
```

> 标题页左上角「对局记录」可查看已完成对局、筛选模式和难度、展开单局详情；记录来自 `data/game_records.csv`。
>
> 默认输入是**摄像头手势**。没有摄像头或识别环境不理想时，可以在标题页右上角「设置」
> 选择键盘演示作为课堂兜底；摄像头启动失败时也会自动回退并提示。

## 操作

### 摄像头手势（默认）

| 手势 | 游戏行为 | 对应训练动作 |
|---|---|---|
| 握拳 → 松拳 | 出剑（蓄势时长 = 握拳保持时长） | 握拳/松拳（核心） |
| 飞剑悬停期间再次握拳 | 提前收剑；到达最远距离后的前 0.7 秒为完美收剑：返航伤害 ×1.5、额外 +1 剑气 | 握拳/松拳（核心） |
| 五指并拢伸直（从任意姿态进入） | 进入该姿态即结阵，展开剑域 | 手指张开/并拢（辅助） |
| 深度分指（剑域展开期间） | 张开引爆剑域（不张开则到时自动收束） | 手指张开/并拢（辅助） |
| 拇指依次触碰食指、中指、无名指、小指 | 逐枚结印，四印成阵释放"万剑归宗"；结下第一枚印后敌人时缓 | 拇指对指（精细） |

- 首次使用建议先在原评估系统中完成个体化标定；启动摄像头模式时会自动载入 `data/calibration_profiles.json` 中最近一次有效标定阈值。
- 游戏里的"分指"采用比评估系统更严格的**深度分指**阈值（约个体最大张开幅度的 70%），普通松拳的自然张开会被识别为"开掌"，避免与握拳/松拳混淆。
- **分指状态只在剑域展开期间启用**：剑域未展开时，即使手张得很开也只算"开掌"；展开后再深度张开才引爆剑域。这样从时间上把"松拳的自然张开"和"分指引爆"错开。
- 游戏里的"并拢"判定比评估系统的 together 阈值放宽（约个体并拢→完全张开跨度的 45%）。实机若识别不到并拢，可重新标定或在 `Thresholds` 里调整 `skill_together_ratio`。
- 并拢已经被识别、但没有结阵时，会用短提示说明原因：剑域已展开（需先张开引爆）、剑域收束调息中、出剑后抑制窗内、首次/恢复后的第一次并拢、或开局准备中。
- 画面右上角只显示当前手势结果（并拢/握拳/开掌/分指/捏合/未识别）与暂停图标；不再显示摄像头预览和调试数值，减少对战斗画面的遮挡。手部丢失或图像质量不足时游戏自动暂停，恢复后继续。
- 右上角有暂停图标，手势模式下不需要键盘也能暂停/退出。
- **设置 → 输入与显示**中新增「战斗中显示摄像头画面」开关，默认关闭；打开后右上角会显示一个小窗预览，方便确认手部是否在画面内，关闭则保持极简战斗 HUD。
- **设置页顶部可切换难度**（默认「大守护者」）：
  - **大守护者**：当前标准波次曲线与 Boss 参数；
  - **入阵者**：星火获取 +20%；波次峰值略低，Boss 生命/攻击频率/墨雨数量都略降；
  - **康复者**：星火获取 +20%，敌人移动速度 ×0.8；波次峰值明显更低，Boss 生命、接触伤害和攻击频率进一步降低。
  难度会保存到本机设置；低难度保留完整机制，但给玩家更长的反应和完美循环窗口。
- 键盘快捷键在摄像头模式下不生效；键盘操作只在「设置 → 键盘演示模式」中启用。

鼠标用于菜单：点击升级卡、右上角暂停图标、暂停/结算按钮；升级窗口同时是组间休息。

### 键盘演示（设置 → 键盘演示模式）

键盘操作只用于调试或摄像头不可用时的兜底，正常界面不展示。

| 按键 | 动作 |
|---|---|
| 按住 `F` 后松开 | 出剑（按住越久蓄势越高）；飞剑悬停时按 `F` 可提前收剑 |
| `G` | 第一次结阵；剑域展开后再次按下引爆 |
| `T` | 结印（每次一枚，四枚成阵） |
| `1` / `2` / `3` | 升级选卡 |
| `Esc` | 暂停 / 继续 |
| `R` | 重新开始（暂停或结算界面） |

## 核心规则

- **动作越标准，伤害越高、剑气越多**（完美出剑 = 质量 ≥ 85；满蓄势时间为 1.5 秒，演示版由 3 秒缩短）。
- **每个游戏事件 = 一次有效训练动作**：出剑 = 一次握拳/松拳，剑域收束 = 一次张开/并拢，结印成阵 = 一组拇指对指。结算会分别记录次数与平均质量。
- **剑气**（初始上限 10，升级可到 14）：**只有完美出剑 +2**；非完美出剑不产生剑气。完美收剑额外 +1。剑域结阵消耗 2 点，结印消耗全部并增伤。
- **飞剑**：飞行速度降低 15%；到达最远距离后悬停 2 秒，不会立刻自动回收。悬停后的前 0.7 秒，画面中心会出现金色倒计时环；此时握拳可完美收剑（返航伤害 ×1.5、剑气 +1）。窗口外握拳是普通提前收剑，2 秒后自动回收也是普通返航。
- **敌人**：移动/冲锋速度整体降低 20%；后期波次同屏上限略降、刷怪间隔略放宽，避免几波后敌人数量陡增，给观察、收剑和走位留出时间。
- **升级池 24 项**：新增绝品「两仪」（出剑向另一个方向额外发射 1 把飞剑）、凡品「巨阙」（飞剑体积 +20%）、珍品「裂空」（飞剑命中时产生小范围爆炸）。飞剑单体伤害加成（剑心/剑意凝/回风）略降，价值更多转向覆盖与控场。
- **剑域**：手指伸直并拢到"五指并拢"姿态即结阵（从任意姿态进入；初始摆位/手部丢失恢复后的第一次识别、开局 1.2 秒内不算）；出剑后 1 秒内不结阵，避免松拳误触；剑域展开期间进入深度分指 = 张开引爆；不引爆则 3.5 秒自动收束；没有剑气时变为弱化"微域"。
- **结印时缓**：结下第一枚剑印后，敌人移动/冲锋/召唤等动作减速至 35%，成阵或超时后恢复，给精细动作留出安全窗口。
- **星火**：击杀掉落 → 升级三选一；升级暂停即组间休息。升级所需星火较上一版降低约 15%，升级来得略快。
- **巨影（Boss）**：生命 950→760；新增 2.6 秒全局攻击冷却，近身、冲锋、远程不会在几秒内连续爆发；新增「墨雨」远程攻击，向核心发射随阶段增加（3/4/5 枚）的墨弹，单发伤害 1，可被飞剑或结印剑印击落。
- **守护值**：初始 5 点，敌人接触扣 1 点；耗尽则本局结束。
- 动作永不锁定：没有剑气时剑域会变成弱化"微域"，结印也能释放基础伤害，保证三种训练动作都能做。
- 单局约 4 分钟（3 波 + 巨影 Boss），击杀 Boss 或守到 4:00 即胜利。

## 数据记录

每局结束自动追加到 `data/game_records.csv`（与评估系统的 `data/training_records.csv` 分开，互不污染），字段包括：

- 对局信息：日期、起止时间、输入模式、对局类型（标准/无尽）、流派、威胁层级、难度、时长、结果、波次、等级、击杀、Boss 是否击杀、最高连势、守护值
- 动作统计（1:1）：出剑次数/平均质量/完美次数、剑域次数/质量、结印组数/质量
- 资源与成长：剑气生成/消耗、本局升级列表
- 运行上下文：是否使用个体化标定、摄像头 FPS、应用版本

旧版 CSV 在首次读取或写入时自动备份并迁移到新表头；旧记录的难度显示为「未记录（旧数据）」。

## 代码结构

```
main_game.py              # 游戏入口（原 main.py 不动）
game/
├── balance.py            # 平衡参数（数值集中管理）
├── world.py              # 纯逻辑世界：三招、敌人、波次、资源、升级（无 Qt 依赖）
├── upgrades.py           # 升级卡池
├── gesture_recognizer.py # 摄像头手势 → 游戏事件（互斥姿态仲裁）
├── renderer.py           # QPainter 矢量渲染（无外部素材）
├── page.py               # 页面状态机、输入、摄像头接入、游戏循环
├── records.py            # game_records.csv 记录与旧表头迁移
├── history.py            # 对局记录页：列表、筛选、单局详情
└── tools/render_preview.py  # 离屏截图工具（开发/验收）
tests/
├── test_game_world.py
└── test_gesture_recognizer.py
```

设计文档见 [`docs/game_design.md`](../docs/game_design.md)。

## 测试与自检

```bat
:: 单元测试
D:\fistula_venv\Scripts\python.exe -m unittest discover -s tests -v

:: 数据/配置检查
D:\fistula_venv\Scripts\python.exe tools\run_game.py --check

:: 无窗口模型模拟（简单基线策略，不是玩家模型）
D:\fistula_venv\Scripts\python.exe tools\run_game.py --simulate --runs 5
D:\fistula_venv\Scripts\python.exe tools\run_game.py --simulate --runs 5 --archetype lightning
D:\fistula_venv\Scripts\python.exe tools\run_game.py --simulate --runs 5 --archetype poison
D:\fistula_venv\Scripts\python.exe tools\run_game.py --simulate --runs 5 --archetype tide
D:\fistula_venv\Scripts\python.exe tools\run_game.py --simulate --runs 5 --archetype poison --run-mode endless --build natural

:: 离屏截图 + 点击验证（history / 三流派 / 无尽 / Boss QTE）
D:\fistula_venv\Scripts\python.exe tools\run_game.py --shot history out\history.png
D:\fistula_venv\Scripts\python.exe tools\run_game.py --shot lightning out\lightning.png
D:\fistula_venv\Scripts\python.exe tools\run_game.py --shot poison out\poison.png
D:\fistula_venv\Scripts\python.exe tools\run_game.py --shot tide out\tide.png
D:\fistula_venv\Scripts\python.exe tools\run_game.py --shot archetype out\archetype.png
D:\fistula_venv\Scripts\python.exe tools\run_game.py --shot endless out\endless.png
D:\fistula_venv\Scripts\python.exe tools\run_game.py --shot qte out\qte.png

:: UI 冒烟（临时 project_root，不读写真实数据）
D:\fistula_venv\Scripts\python.exe tools\smoke_ui.py

:: 摄像头链路无硬件冒烟
D:\fistula_venv\Scripts\python.exe tools\smoke_camera.py

:: 离屏渲染/实时 tick 性能
D:\fistula_venv\Scripts\python.exe tools\perf.py
```

旧的 `game\tools\render_preview.py` 仍保留作为逐页截图工具，新的项目级入口是
`tools/run_game.py`。

## 已知限制 / 后续可做

- 暂无音效；可在 `page.py` 中接入 QSoundEffect。
- 摄像头模式需要实际硬件与光照验证；阈值已复用评估系统的标定，但不同患者仍需在真实环境中调参。
- Boss 的"三手势连招破防"、更多敌人类型、跨天成长（掌心星图）、对照实验与 SUS 量表属于后续版本。
- 本演示版以"可玩、可演示、数据可回读"为目标，不宣称任何康复疗效。
