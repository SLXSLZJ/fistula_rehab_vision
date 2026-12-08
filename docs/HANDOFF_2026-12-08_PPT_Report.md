# 会话交接：PPT 与后续报告

> 交接时间：2026-12-08  
> 上一个会话主要完成了：游戏功能迭代、GitHub 上传、答辩 PPT v1/v2。  
> 下一个会话建议只做 PPT 与报告，不要重做游戏代码。

## 0. 下一会话执行指令（优先）

1. **只改 PPT 和最终报告，不改游戏代码。** 当前 175 个测试、UI/相机冒烟、62 FPS 都是已验证状态。
2. **以 v2 为唯一基底**：`docs/答辩PPT_掌中剑域_v2.pptx`，不要回退到深色 v1。
3. 保留 v2 的四段思路：
   **背景与意义 → 项目设计与技术实现 → 运行效果 → 总结。**
4. 技术部分继续保持深度：总体架构、技术栈职责、手势识别算法、GameWorld 循环、卡池/保底、关键代码。
5. **结果页已经按用户反馈改成“玩法与功能优先”**：
   - 先讲标准模式、无尽模式、三流派构筑、训练记录；
   - 175 测试/62 FPS 只作为页脚工程证据，不要再做成四个大数字占满页面。
6. 下一轮优先修 v2 的小排版：
   - 第 6 页公式行“稳定 15%”仍有换行，建议拆成两行；
   - 第 4 页部分标签拥挤；
   - 第 2 页右侧说明可再精简。
7. 报告部分：按 `5.2` 的结构写最终报告；事实以当前代码、测试和截图为来源，不补造临床数据。
8. 开始前先确认：姓名/学号、课程报告还是毕业设计报告、报告字数/页数、是否需要讲稿备注。

## 1. 下个会话先读什么

按顺序阅读：

1. `D:\Workplace_ds\fistula_rehab_vision\AGENTS.md`
2. 本文件
3. `README.md`
4. `docs/decisions.md`
5. `docs/endless_archetypes.md`
6. `docs/game_design.md`
7. `docs/requirement_v1.1.md`

当前工作目录可能是 `D:\工作区`，但项目实际在：

```text
D:\Workplace_ds\fistula_rehab_vision
```

GitHub 仓库：

```text
https://github.com/SLXSLZJ/fistula_rehab_vision
```

私有仓库，账号 `SLXSLZJ`。最新提交应为 `5cb6a45`，工作区应为 clean。

---

## 2. 项目一句话定位

**《掌中剑域》：基于视觉手势追踪的内瘘术后游戏化训练系统。**

系统用摄像头和 MediaPipe 识别三种手部训练动作，把动作映射为游戏中的飞剑、剑域、结印；动作质量影响战斗收益，训练过程写入结构化记录。

必须保留的边界：

- 研究原型，非医疗器械；
- 不判断内瘘成熟、穿刺、血流量、血栓、感染或通畅；
- 评分只代表动作完成质量与依从性，不代表康复效果；
- 不做临床有效性宣称。

用户明确要求：**真实、克制，不编造患者数据或疗效数据。**

---

## 3. 代码与功能状态

### 3.1 运行环境

游戏与测试使用：

```text
D:\fistula_venv\Scripts\python.exe
```

常用命令：

```powershell
cd D:\Workplace_ds\fistula_rehab_vision
D:\fistula_venv\Scripts\python.exe -m unittest discover -s tests
D:\fistula_venv\Scripts\python.exe tools\run_game.py --check
D:\fistula_venv\Scripts\python.exe tools\smoke_ui.py
D:\fistula_venv\Scripts\python.exe tools\smoke_camera.py
D:\fistula_venv\Scripts\python.exe tools\perf.py
```

最近一次状态：

- **175 个单元测试通过**
- UI 冒烟通过
- 摄像头链路冒烟通过
- 离屏渲染约 **62 FPS**
- `--check` 通过

如果后续改代码，必须重新跑这些验证；PPT 里的数字也要同步。

### 3.2 关键文件

```text
app/                         评估系统
  calibration.py             个体化标定
  camera.py                  OpenCV 采集
  hand_tracker.py            MediaPipe
  pipeline.py                评估链路
  ui.py                      评估界面

game/                        游戏系统
  page.py                    页面/输入/状态切换
  world.py                   纯逻辑 GameWorld
  renderer.py                QPainter 渲染
  gesture_recognizer.py      手势识别与自适应确认
  upgrades.py                卡池/升级/保底
  records.py                 33 字段 CSV 记录
  history.py                 历史页
  balance.py                 数值与 XP
```

### 3.3 当前已实现的重要机制

- 三种动作：握拳/松拳、并掌/分指、拇指对指。
- 标准模式：4 分钟、三波、Boss；普通模式三系卡池全部开放。
- 无尽模式：30 级上限、每 4 分钟提升威胁、循环波次、Boss 再临。
- 三流派：引雷、中毒、惊涛，各 5 张卡。
- 每次三选一至少保底一张当前可解锁流派卡。
- 无尽模式主修流派只决定开局免费第 1 层，其他流派仍可出现，允许兼修和多张流派卡同屏。
- 每 3 级「双重祝福」，连续两次三选一。
- 每 5 级保底一张「两仪剑」；两张两仪剑合成一张「两仪」。
- 「分光」出现权重提高。
- 飞剑直接命中的敌人也会受到一次引雷效果。
- 威胁 2 起，每层开场增援：4 / 6 / 8 / 10 / 12 个墨影。
- 威胁层级敌人经验成长：每层 `+41/170 ≈ +24.1%`。
- 9 级后升级经验成长：每级 `+41`（原来 +51）。
- 生存卡「嗜血」：累计 500 伤害回复 1 守护值。
- 生存卡「气愈」：剑气满后每溢出 5 点回复 1 守护值。
- 标题页普通/无尽按钮纵向排列；普通/无尽都进入正确流程。
- 自适应结印确认：首印 3 帧；熟练强触 1 帧，边缘 2 帧；手部丢失 0.25 s 宽限。
- Boss QTE、破韧、游走、召唤等已实现。

### 3.4 数据与隐私

`data/` 下的真实数据没有进入 GitHub：

- `data/training_records.csv`
- `data/game_records.csv`
- `data/calibration_profiles.json`
- `data/game_ui_settings.json`
- `data/*_backup_*.csv`

仓库只保留 `data/README.md`。不要把患者记录、标定档案、本机设置上传到公开仓库。

---

## 4. 答辩 PPT 当前状态

### 4.1 文件位置

v1（旧版，深色，11 页）：

```text
docs/答辩PPT_掌中剑域.pptx
docs/答辩PPT_掌中剑域.pdf
```

v2（当前新版，浅色，10 页）：

```text
docs/答辩PPT_掌中剑域_v2.pptx
docs/答辩PPT_掌中剑域_v2.pdf
```

**下一版请以 v2 为基底，不要覆盖 v1。**

### 4.2 v2 的结构

1. 封面
2. 背景与意义
3. 项目设计：动作 → 规则 → 记录
4. 总体架构：Camera / MediaPipe / Features / GameWorld / QPainter + CSV
5. 技术栈：Python、PySide6、MediaPipe、OpenCV + NumPy、CSV + unittest 的职责
6. 关键实现一：手势识别
   - 21 个关键点
   - 开合度 D、分指度 S、拇指到四指距离
   - 3/1/2 帧自适应确认
   - 0.25 s 宽限
   - 结阵质量公式
   - 代码片段
7. 关键实现二：游戏世界
   - `GameWorld` 纯逻辑
   - `dt` 截断
   - 可确定性测试
   - 三选一保底 / 两仪剑 / 双重祝福
   - `update` 代码片段
8. 运行效果：战斗、流派选择、Boss QTE
9. 结果：玩法与功能
   - 标准模式完整循环
   - 无尽模式威胁/增援/跨流派
   - 三流派保底、双重祝福、两仪剑
   - 33 字段训练记录
   - 工程测试数字只放页脚，不作为结果页主角
10. 总结与展望

### 4.3 设计决策

v2 相比 v1 的变化：

- 从深色游戏风改为**浅色纸张风**；
- 减少每页文本框和卡片数量；
- 去掉大块医学边界/防御性说明，只在页脚保留一行；
- 技术页允许较长说明段落；
- 保留真实游戏截图，不伪造界面；
- 重点突出「动作识别 → 游戏规则 → 记录」的主线。

用户对 v2 的明确要求是：

> “背景与意义、项目设计与技术实现、运行效果、总结；技术实现要多讲总体架构、各技术栈作用、关键算法或代码；减少文本框和补充性、防御性信息。”

用户进一步强调：

> 人类对具体玩法、功能设计更有感知，抽象的测试个数不适合做结果页主角；结果部分优先讲已经跑通的玩法与功能，工程测试数字缩小为页脚证据。

### 4.4 v2 已知的小问题

下一会话可优先处理：

1. **第 6 页公式行仍有换行**
   - 当前为：`结阵质量 = 紧密度 55% + 伸展 30% + 稳定 15%`
   - PDF 中“稳定 15%”仍可能被挤到第二行。
   - 建议直接拆成两行，或把字号降到 16。
2. **第 4 页部分结构标签略拥挤**
   - `敌人 / 飞剑 / 剑域 / 升级 / 威胁层级` 可能换行。
   - 可改成 `敌人 / 飞剑 / 剑域 / 升级` 与 `威胁层级 / 出剑结算` 两行。
3. **第 2 页右侧说明文字**
   - 当前是“动作识别 / 关键点”“游戏反馈 / 三种招式”，可再精简。
4. **没有 speaker notes**
   - 当前导出为 `--no-notes`。
   - 如果答辩要求逐页讲稿，可补 notes。
5. **封面署名**
   - 仍使用 `林子章 / 2025220082`，来自项目文件名。
   - 下一会话先让用户确认，不要默认一定正确。

### 4.5 PPT 生成方式与环境

PPT Master：

```text
C:\Users\NewUser\.dsh\skills\ppt-master
```

PPT 项目：

```text
C:\Users\NewUser\.dsh\projects\palm_sword_defense_ppt169_20261208
```

v2 构建脚本：

```text
D:\工作区\ppt_defense\build_deck_v2.py
```

构建脚本直接生成 10 个 SVG 到：

```text
C:\Users\NewUser\.dsh\projects\palm_sword_defense_ppt169_20261208\svg_output
```

图片在：

```text
...\palm_sword_defense_ppt169_20261208\images
```

本版使用 **PPT Master Quick 路径**（SVG → 质量检查 → 原生 PPTX），没有完整 design spec/lock。下一版继续沿用时，直接改 `build_deck_v2.py`，重新跑质量检查与导出即可。

#### 导出命令

用显式 Python（不要依赖 `py` 的脚本解析，之前遇到过依赖路径异常）：

```powershell
$PY = 'C:\Users\NewUser\AppData\Roaming\uv\python\cpython-3.12.13-windows-x86_64-none\python.exe'
$PROJ = 'C:\Users\NewUser\.dsh\projects\palm_sword_defense_ppt169_20261208'

& $PY 'C:\Users\NewUser\.dsh\skills\ppt-master\scripts\svg_quality_checker.py' `
  $PROJ --quick-generate --canonical-authoring --stage final --json

& $PY 'C:\Users\NewUser\.dsh\skills\ppt-master\scripts\svg_to_pptx.py' `
  $PROJ --quick-generate --no-notes --primary-language zh-CN
```

导出后：

```powershell
& 'D:\dev\tools\LibreOffice\program\soffice.com' `
  --headless --convert-to pdf --outdir <output_dir> <pptx_path>
```

用 `py` + PyMuPDF 渲染页面检查：

```python
import fitz
doc = fitz.open(pdf_path)
doc[5].get_pixmap(matrix=fitz.Matrix(1.4, 1.4)).save(png_path)
```

#### 已知导出行为

- `<image>` 后面如果叠一个 **不透明/透明度未被正确导出的深色矩形**，图片会变成黑块。v2 已经去掉这类覆盖层。
- 文本框宽度在 PPTX 中可能自动收窄，长行容易换行；**关键长句要么手动拆行，要么使用更短文案**。
- `<text>` 的 `tspan` 多行文本宽度也不完全可靠；稳妥做法是每行一个 `<text>`。
- 字体使用 `Microsoft YaHei` 与 `Consolas`；本机 PDF 渲染正常。
- PPT Master 质量检查当前为 `passed-with-warnings`，无阻塞错误。

---

## 5. 后续报告任务

用户明确说下一阶段是「改 PPT 和后续的报告」。当前**还没有写最终课程报告**，只有开题报告和项目文档。

### 5.1 可复用材料

```text
docs/开题报告_掌中剑域.docx / .pdf
docs/开题报告_演示_掌中剑域_7页.pptx / .pdf
docs/requirement_v1.1.md
docs/game_design.md
docs/decisions.md
docs/endless_archetypes.md
docs/algorithm.md
docs/game_screenshots/
```

开题报告和开题 PPT 可以复用背景、研究目标、技术路线和截图，但**不要把开题报告原样当最终报告**。

### 5.2 建议的最终报告结构

1. 绪论
   - 内瘘术后手功能训练背景
   - 训练依从性与动作反馈问题
   - 项目意义与目标
2. 需求分析与医学边界
   - 三种训练动作
   - 用户与使用场景
   - 非诊断/非疗效边界
3. 系统总体设计
   - 评估系统 + 游戏系统 + 数据层
   - 模块划分
   - 数据流
4. 关键技术实现
   - OpenCV + MediaPipe 关键点
   - 特征归一化与动作分类
   - 自适应确认与质量评分
   - GameWorld 纯逻辑与帧循环
   - 三流派、卡池保底、双重祝福
   - 无尽威胁与经验缩放
   - 33 字段记录与迁移
5. 系统实现与界面
   - 标题页、战斗、升级、QTE、历史页
   - 摄像头与键盘双输入
6. 测试与结果
   - 175 单元测试
   - UI/相机冒烟
   - 约 62 FPS
   - 模拟结果说明其局限
7. 讨论与局限
   - 无临床对照、小样本
   - 光照/遮挡/手型差异
   - 平衡仍在迭代
8. 总结与展望
   - 已完成的工程闭环
   - 后续临床协作、可用性评估、样本扩大

### 5.3 报告写作边界

- 不写“临床有效”“促进内瘘成熟”“替代医生”等结论；
- 工程测试数字必须能追溯到当前代码；
- 模拟数据只能作为工程验证，不包装成临床试验；
- 患者数据、标定档案、真实训练记录不得出现在公开材料里；
- 用户偏好中文、结构化、真实数据。

---

## 6. Git / GitHub 注意事项

项目是独立 Git 仓库：

```text
D:\Workplace_ds\fistula_rehab_vision
```

父目录 `D:\Workplace_ds` 也是一个 Git 仓库，但**不要把父仓库的内容整体推送**。

当前远端：

```text
origin https://github.com/SLXSLZJ/fistula_rehab_vision.git
```

最近提交：

```text
685435a docs: revise defense deck with technical deep dive
8409caf docs: add course defense presentation
be31d54 feat: open all archetypes in endless and add threat opening waves
182a533 balance: scale endless threat xp with late xp growth
8436e16 feat: add survival cards and flatten late xp growth
```

推送时如果代理导致失败，使用：

```powershell
$env:HTTP_PROXY=''
$env:HTTPS_PROXY=''
$env:ALL_PROXY=''
git -c http.https://github.com/.proxy= push
```

本地已配置：

```text
http.sslCAInfo = C:/msys64/usr/ssl/certs/ca-bundle.crt
```

不要强制推送，不要覆盖远端用户改过的 docs。

---

## 7. 下一个会话的建议开场

可以直接把下面这段发给下一个会话：

```text
先读 D:\Workplace_ds\fistula_rehab_vision\docs\HANDOFF_2026-12-08_PPT_Report.md，
再读 AGENTS.md、docs/decisions.md。
这次只做 PPT 和最终报告，不改游戏代码。

以 docs/答辩PPT_掌中剑域_v2.pptx 为基底，不要回退深色 v1。
结构保持：背景与意义 → 项目设计与技术实现 → 运行效果 → 总结。
技术部分继续讲清总体架构、技术栈职责、手势识别算法、GameWorld 循环、
卡池保底和关键代码，不要只放截图。

结果页已经是“玩法与功能优先”：标准模式、无尽模式、三流派构筑、训练记录；
175 测试/62 FPS 只放页脚作工程证据，不要重新做成四个大数字当主角。
先修第 6 页公式换行、第 4 页标签拥挤、第 2 页右侧说明，再继续优化整体排版。

报告复用开题材料和当前 175 测试/62 FPS 的真实数据，
不编造临床结论，不使用患者真实数据。
开始前先问我姓名/学号、报告类型、字数和是否需要讲稿备注。
```

## 8. 需要用户确认的问题

下一个会话开始前最好确认：

1. 封面署名是否仍为「林子章 / 2025220082」；
2. 最终报告是课程报告还是毕业设计报告；
3. 报告字数/页数要求；
4. 是否需要教师姓名、课程名称、日期；
5. 是否需要提交源码附录、系统演示视频或答辩讲稿；
6. PPT 是否需要讲稿备注（speaker notes）。
