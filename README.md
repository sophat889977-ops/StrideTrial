# StrideTrial

[中文用户手册](docs/USER_GUIDE.zh-CN.md) · [六组实验清单模板](docs/experiment.example.json)

StrideTrial 是一个给腿式机器人实验做复核的小工具。它读取多份 StrideLIO 报告，检查某次安装、参数或速度调整，是否在多次配对试验中稳定改善了行走时的点云质量。

它想解决的是一个很朴素的问题。

> 这次点云看起来更稳，究竟是改动有效，还是场景、顺序和运气刚好站在了候选方案一边？

当前版本是 `0.1.0` 原型。它只处理离线报告，不连接 ROS 图，不修改 FAST-LIO 参数，不向机器人发送运动命令，也不把统计相关写成物理因果。

## 为什么从这里继续

[StrideLIO](https://github.com/sophat889977-ops/StrideLIO) 已经能回答单个 bag 里发生了什么。它会检查时间同步、逐点时间、IMU 周期振动、扫描一致性和位姿跳变。可是一项修改是否真的有效，至少还要看它能不能跨多次试验重复出现。

直接再做一个地形可通行模型，眼下很容易走得太快。开源社区已有基于高程图计算坡度、粗糙度和台阶的 [traversability_estimation](https://github.com/leggedrobotics/traversability_estimation)，也有围绕高程图规划的 [ART planner](https://github.com/leggedrobotics/art_planner)。在坐标系、地面真值和机器人越障边界尚未实机核准时，给每块地面贴上“能走”的标签，风险会落到执行端。

StrideTrial 把突破点放在实验可信度上。先让每次改动留下能复核的证据，再决定下一步值得训练什么模型。

两者只在报告接口和指标名称上相接，做的工作分得很开。

| 项目 | 输入 | 核心工作 | 回答的问题 |
| --- | --- | --- | --- |
| StrideLIO | 原始 ROS bag | 计算步态周期代理、ICP、时间偏移和位姿异常 | 这一段行走数据哪里出了问题 |
| StrideTrial | 多份 StrideLIO 报告和实验清单 | 审计配对设计、估计重复效应并阻止过早结论 | 这项改动经过复测后是否值得保留 |

StrideLIO 自带的 `compare` 命令负责把若干报告并排展示。StrideTrial 会进一步要求 A/B 配对、场景记录、顺序平衡、预先声明的主指标和实用门槛，然后才给出可复核的实验判定。

## 它怎样拦住一个过早的结论

每项实验都要事先声明一个主指标和最小实际改善量。工具随后逐项检查。

- 同一个 bag 有没有被重复计算
- 每个实验块是否恰好包含一条基线和一条候选记录
- 配对记录是否来自同一场景
- A/B 顺序是否交替或随机
- StrideLIO 版本、话题选择和记录时长是否可比
- 主指标是否在足够多的完整配对中出现
- 改善是否跨多数配对保持同一方向
- 改善幅度是否越过事先声明的实用门槛

只要出现重复数据、场景不匹配或配置不一致，结论会被判为实验设计无效。顺序固定、记录时长失衡这类问题会降低证据强度。图表再漂亮也绕不过这些检查。

## 先看一个完整结果

需要 Python 3.10 或更高版本。

```bash
python -m venv .venv
python -m pip install -e .
stridetrial demo --out demo-output
```

命令会生成一组确定性的合成数据，以及下面三个文件。

- `demo-output/experiment.json`　实验清单
- `demo-output/report.json`　可供程序读取的判定结果
- `demo-output/report.html`　完全离线的可视报告

合成示例包含六组配对，A/B 记录顺序交替。主指标使用点云 ICP 中位残差，最小实际改善量预先设为 `0.004 m`。这份示例只证明程序能工作，不能证明任何真实安装方案有效。

## 用自己的 StrideLIO 报告

先让 StrideLIO 分析每个 bag。一次 A/B 配对最好在同一地点、同一动作、相近时长和相近设备状态下完成。下一组配对再交换记录顺序。

```bash
stridelio analyze bags/pair-01-baseline --profile unitree-l2 --out reports/pair-01-baseline
stridelio analyze bags/pair-01-candidate --profile unitree-l2 --out reports/pair-01-candidate
```

然后编写实验清单。

```json
{
  "schema_version": "1.0",
  "experiment": {
    "name": "减振安装复测",
    "baseline": "original-mount",
    "candidate": "damped-mount",
    "primary_metric": "icp_rmse_median_m",
    "minimum_practical_effect": 0.004,
    "design": "blocked-paired-alternating-order"
  },
  "runs": [
    {
      "condition": "original-mount",
      "block": "pair-01",
      "scene": "indoor-corridor-a",
      "order": 1,
      "report": "reports/pair-01-baseline/report.json"
    },
    {
      "condition": "damped-mount",
      "block": "pair-01",
      "scene": "indoor-corridor-a",
      "order": 2,
      "report": "reports/pair-01-candidate/report.json"
    }
  ]
}
```

一组配对远远不够。当前版本至少要求五组完整配对。较稳妥的起点是做六到十组，并让两种方案轮流先测。

```bash
stridetrial inspect experiment.json
stridetrial analyze experiment.json --out result
```

默认退出码只表示程序有没有成功运行。在持续集成里需要把不确定结论当成失败时，可以使用下面的命令。

```bash
stridetrial analyze experiment.json --out result --fail-on-inconclusive
```

## 结果应该怎么读

| 判定代码 | 简单解释 |
| --- | --- |
| `SUPPORTED_IMPROVEMENT` | 改善越过实用门槛，并且跨配对保持一致，当前设计没有明显混杂 |
| `PROMISING_BUT_CONFOUNDED` | 数字支持改善，但固定顺序或时长失衡仍能解释结果 |
| `PROMISING` | 改善量看起来够大，样本一致性或统计证据还不够 |
| `INCONCLUSIVE` | 差异太小、方向反复或区间跨过零 |
| `INSUFFICIENT_EVIDENCE` | 有效配对不足五组，或主指标缺失 |
| `SUPPORTED_REGRESSION` | 候选方案在主指标上稳定退步 |
| `INVALID_DESIGN` | 重复 bag、场景不匹配或配置不一致使比较失效 |

`SUPPORTED_IMPROVEMENT` 也只表示这批数据支持候选方案更好。它不证明机械减振、时间同步或某个参数就是唯一原因，更不等于机器人已经可以安全放开运动范围。

## 当前支持的主指标

| 指标 | 越小或越大越好 | 用途 |
| --- | --- | --- |
| `icp_rmse_median_m` | 越小越好 | 相邻扫描配准残差的中位数 |
| `icp_rmse_p95_m` | 越小越好 | 较差扫描段的高分位残差 |
| `icp_fitness_median` | 越大越好 | 相邻扫描的中位匹配度 |
| `time_offset_abs_ms` | 越小越好 | IMU 与扫描估计偏移的绝对值 |
| `pose_jump_rate_per_min` | 越小越好 | 每分钟位姿跳变次数 |
| `structural_energy_ratio` | 越小越好 | IMU 结构振动频段的能量占比 |

统计部分采用配对改善量的中位数、固定种子的百分位自助区间和单侧精确符号检验。它们适合小样本下的保守复核。报告给出的建议配对数只是按当前波动估算的实验规划提示，不承诺统计功效。

## 这个原型仍然会被什么骗过

- 场景标签相同，实际路线和速度却不同
- 候选方案总在电池更满或机器温度更低时测试
- 操作者知道方案后无意中改变了步态
- StrideLIO 指标本身受失败配准或错误 TF 影响，但没有产生错误级发现
- 多个指标都试过，最后才挑一个看起来最好的当主指标

这些问题有些能靠元数据发现，有些只能靠实验纪律解决。主指标和实用门槛必须在看结果前写进清单。实机结论还应保留原始 bag、参数、安装照片、固件版本和操作记录。

## 开发检查

```bash
python -m pip install -e ".[dev]"
ruff check .
mypy src/stridetrial
pytest
python -m build
```

项目采用 Apache 2.0 许可证。公开数据、真实机器人数据和控制权限都不随仓库分发。
