# 算法说明

## 1. 整体流程

```
摄像头帧 → 图像质量评估 → MediaPipe Hands 关键点(21点) → 归一化特征
        → 动作状态机(去抖/冷却/丢失冻结) → 计数/状态 → 评分 → 记录(CSV)
```

## 2. 关键点与归一化（需求文档 11.6）

所有用于判定的特征均用手掌尺度归一化，使「手离摄像头远近」不影响判定：

- 掌心中心：`PalmCenter = mean(P0, P5, P9, P13, P17)`
- 手掌尺度：`Scale = ||P0 − P9||`
- 握拳特征：`D_norm = mean(||Pi − PalmCenter||) / Scale`（i ∈ {4,8,12,16,20}）
- 张开特征：`SpreadScore_norm = mean(||Pi − Pj||) / Scale`（指尖两两距离，10 对）
- 对指特征：`d_norm = ||P4 − Pt|| / Scale`（t ∈ {8,12,16,20}，取最小者判定触碰）

## 3. 动作状态机（需求文档 11.7）

- 单帧不计数；状态需保持 `min_hold_time`（默认 0.3s）才确认。
- 计数后进入 `cooldown_time`（默认 0.2s）冷却。
- 单次周期超过 `max_action_time`（默认 10s）判为无效。
- 手连续丢失超过 2s → 冻结计数并复位半个周期，避免「半次动作」被接续计数。

**握拳/松拳**：状态 OPEN / HALF / CLOSED；`HALF` 为半握拳中间态，
不推进周期里程碑，只有明确 `OPEN → CLOSED → OPEN` 才计 1 次。

**手指张开/并拢**：状态 SPREAD / TOGETHER / MOVING / INVALID；
有效周期 `TOGETHER → SPREAD → TOGETHER` 计 1 次。

**拇指对指**：状态 RELEASE / TOUCH_INDEX / TOUCH_MIDDLE / TOUCH_RING / TOUCH_PINKY；
按「食指→中指→无名指→小指」顺序触碰，每次触碰前需先松开；
`d_norm <= touch_threshold` 并持续 `min_touch_time` 判定为触碰，完整序列计 1 组。

## 4. 个体化阈值标定（需求文档 11.5）

依次采集「张开→握拳→并拢→张开」四个姿态约 3 秒，取特征均值：

- `OpenThreshold    = D_closed + 0.55·(D_open − D_closed)`
- `ClosedThreshold  = D_closed + 0.25·(D_open − D_closed)`
- `SpreadThreshold  = S_together + 0.55·(S_spread − S_together)`
- `TogetherThreshold= S_together + 0.25·(S_spread − S_together)`

若某个姿态对的特征跨度非正（如握拳特征均值不小于张开），
该对阈值置空并回退默认阈值，同时提示重新标定。

标定质量以特征变异系数衡量；任一姿态不稳定则建议重新标定。

## 5. 图像质量评估（需求文档 11.2）

- 亮度：`mean(gray)`；对比度：`std(gray)`；清晰度：`Var(Laplacian(gray))`。
- 任一指标低于阈值 → 暂停识别与计数，输出对应改善建议；恢复后继续。

## 6. 动作质量评分（需求文档 14）

`Score = 0.4·C + 0.3·A + 0.2·S + 0.1·T`

- C：完成率评分；A：幅度评分（特征变化幅度/参考范围）；S：节律稳定性（周期时长变异系数）；
  T：追踪稳定性（检测成功率）。
- 评分仅代表动作完成情况，不代表康复效果或内瘘成熟程度。
