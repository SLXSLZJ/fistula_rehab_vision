# 基于视觉手势追踪的内瘘术后游戏化训练系统

基于视觉手势追踪（MediaPipe Hands）的动静脉内瘘术后手部功能锻炼实时评估工具，
用于**动作辅助识别、训练计数与依从性记录**。

> **医学安全边界声明**：本系统仅用于内瘘术后功能锻炼动作辅助识别、训练计数和
> 依从性记录，**不能替代医生、护士或超声检查对动静脉内瘘状态的医学评估**。
> 本系统不得用于判断内瘘是否成熟/可否穿刺/血流量是否充足/是否存在血栓/是否
> 感染/是否通畅，也不替代医护人员制定康复方案。

## 功能范围（MVP+P1）

- 摄像头实时采集与手部 21 关键点识别（MediaPipe Hands）
- 动作识别与计数：
  - 握拳/松拳（核心动作）
  - 手指张开/并拢（辅助动作）
  - 拇指对指（精细功能动作）
- 三种训练方案预设：基础内瘘锻炼、手部功能维护、精细运动协调
- 个体化阈值标定（握拳 + 张开/并拢；拇指对指暂用默认阈值）
- 图像质量评估（亮度/对比度/清晰度）与低质量暂停
- 摄像头摆放与手部位置引导
- 动作质量评分（0-100，仅供训练参考）
- 训练前安全问卷 + 训练后反馈
- CSV 训练记录 + 单次训练报告导出

## 游戏化延伸：《掌中剑域》（课程设计演示版）

原评估系统是"尺子"；本项目额外提供一个可玩的手势 Roguelite 演示，把三种训练动作
映射为三种招式（握拳/松拳 = 飞剑、并拢结阵/张开引爆 = 剑域、拇指对指 = 结印），用动作质量
驱动伤害与剑气资源，并把"升级三选一"做成组间休息。每个游戏事件与一次有效训练动作
1:1 对应，结算自动写入 `data/game_records.csv`；标题页左上角「对局记录」可查看历史对局、按模式和难度筛选并展开单局详情。

- 入口：双击 `启动游戏.bat`，标题页点击「开始训练」；键盘演示在标题页右上角「设置」中启用
- 默认以摄像头手势为主：握拳出剑、并拢结阵/张开引爆、拇指结印；鼠标用于菜单
- 设计文档：[docs/game_design.md](docs/game_design.md)；运行说明：[game/README.md](game/README.md)
- 同样为研究演示原型，非医疗器械，不能替代医生、护士或超声对内瘘的医学评估
- 原有 `main.py`、评估流程、训练记录与安全问卷逻辑均保持不变

## 环境要求

- Windows 10/11
- Python 3.9+（开发验证使用 3.12）
- 一个可用的 USB/内置摄像头

## 安装与运行

```bash
pip install -r requirements.txt
python main.py
```

依赖：`mediapipe==0.10.14`、`opencv-python`、`numpy`、`pandas`、`PyYAML`、`PySide6`。

### Windows 快速启动

直接**双击 `启动.bat`** 即可运行（已内置正确路径）。

> ⚠️ 重要：MediaPipe 的 C++ 底层无法从**含中文的路径**加载模型文件
> （会报 `FileNotFoundError: ...hand_landmark_tracking_cpu.binarypb`）。
> 因此本项目的虚拟环境必须安装在**纯英文路径**（如 `D:\fistula_venv`），
> 不能用 `D:\工作区\...` 下的 `.venv`。源代码目录则不受影响。

## 使用流程

1. **首页**：输入患者编号（可留空，默认匿名）、选择训练侧与训练方案；
   方案会自动给出本次要做的动作组合，可分别调整每个动作的目标次数。
   三个方案分别为：基础内瘘锻炼方案（握拳/松拳）、手部功能维护方案
   （握拳/松拳 + 手指张开/并拢）、精细运动协调方案（前三者 + 拇指对指）。
2. **安全问卷**：每次训练前如实回答 5 个问题；出现异常系统会建议暂停并联系医护。
3. **个体化标定**（首次建议）：按提示依次完成「张开 → 握拳 → 并拢 → 张开」四个姿态，
   每个保持约 3 秒，系统据此生成该患者的识别阈值。
4. **训练**：将手掌朝向摄像头、距离约 30-60 cm，按提示完成动作；系统实时计数。
5. **结果**：查看总结，填写训练后反馈，保存结果/导出报告。

## 数据保存位置

- 训练记录：`data/training_records.csv`
- 标定档案：`data/calibration_profiles.json`
- 单次报告：`data/report_<id>.md`

默认**不保存视频**，仅保存训练统计数据；患者身份默认匿名。

## 配置

所有阈值与参数位于 `config/default_config.yaml`（摄像头、MediaPipe、图像质量、
状态机、标定、动作、安全、数据目录等），可按需调整。

## 常见问题

- **未检测到摄像头**：检查设备连接，关闭占用摄像头的其他程序，或修改
  `config/default_config.yaml` 中的 `camera.index`。
- **识别不准/计数抖动**：保持手掌朝向摄像头、光线充足、背景简洁，并先完成个体化标定。
- **画面模糊/光线不足**：系统会实时提示，按提示调整后自动恢复计数。

## 测试与自检

```powershell
# 单元测试
D:\fistula_venv\Scripts\python.exe -m unittest discover -s tests

# 静态数据/配置检查
D:\fistula_venv\Scripts\python.exe tools\run_game.py --check

# 无窗口模型模拟（简单基线策略，不是玩家模型）
D:\fistula_venv\Scripts\python.exe tools\run_game.py --simulate --runs 5 --archetype lightning
D:\fistula_venv\Scripts\python.exe tools\run_game.py --simulate --runs 5 --archetype poison
D:\fistula_venv\Scripts\python.exe tools\run_game.py --simulate --runs 5 --archetype tide
D:\fistula_venv\Scripts\python.exe tools\run_game.py --simulate --runs 5 --archetype poison --run-mode endless --build natural

# 离屏截图 + 点击验证
D:\fistula_venv\Scripts\python.exe tools\run_game.py --shot history out\history.png
D:\fistula_venv\Scripts\python.exe tools\run_game.py --shot lightning out\lightning.png
D:\fistula_venv\Scripts\python.exe tools\run_game.py --shot poison out\poison.png
D:\fistula_venv\Scripts\python.exe tools\run_game.py --shot tide out\tide.png
D:\fistula_venv\Scripts\python.exe tools\run_game.py --shot archetype out\archetype.png
D:\fistula_venv\Scripts\python.exe tools\run_game.py --shot endless out\endless.png
D:\fistula_venv\Scripts\python.exe tools\run_game.py --shot qte out\qte.png

# UI 冒烟（临时 project_root，不碰真实数据）
D:\fistula_venv\Scripts\python.exe tools\smoke_ui.py

# 摄像头链路无硬件冒烟
D:\fistula_venv\Scripts\python.exe tools\smoke_camera.py

# 离屏渲染/实时 tick 性能
D:\fistula_venv\Scripts\python.exe tools\perf.py
```

## 项目结构

```
fistula_rehab_vision/
├── main.py                 # 评估系统入口
├── main_game.py            # 游戏入口
├── config/                 # 评估系统配置
├── app/                    # 评估系统模块
├── game/                   # 游戏逻辑、渲染、记录、历史页
├── docs/                   # 需求、游戏设计、决策记录、开题材料
├── tests/                  # 单元测试
├── tools/                  # 自检、模拟、离屏截图、UI 冒烟
└── data/                   # 本地运行数据（不提交真实训练/标定数据）
```

## 数据与仓库

`data/*.csv`、`data/*.json` 和迁移备份默认被 `.gitignore` 排除；
仓库只保留 `data/README.md`。请勿把患者记录、标定档案或本机设置上传到公开仓库。

## 医学边界（再次强调）

动作评分与计数仅代表动作完成质量与依从性，**不代表康复效果或内瘘成熟程度**。
训练中出现疼痛、麻木、发凉、发紫、出血时，请立即停止训练并联系医生、护士或透析中心。
