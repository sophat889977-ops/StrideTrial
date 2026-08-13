# StrideTrial 中文用户手册

StrideTrial 用来复核一项机器人改动能否跨多次实验稳定重现。它读取多份 StrideLIO `report.json` 和一份实验清单，检查配对、场景、顺序、时长和主指标，随后给出一份离线比较报告。

这个工具不读取原始 ROS bag，也不负责判断单次点云为什么变差。每一份 bag 应先由 StrideLIO 生成报告。StrideTrial 从这些报告开始工作，不连接机器人，不发送运动命令，也不会批准扩大运动范围。

## 这份手册能帮你完成什么

一轮完整使用会得到下面两个结果。

- `report.html` 供人查看实验设计审查、配对差异和最终判定
- `report.json` 保存同样的结构化结果，适合归档和后续程序处理

它适合比较雷达安装方式、减振材料、FAST-LIO 参数或固定速度方案。每轮实验只改一个因素。几项改动一起更换时，报告只能评价整套方案，无法分清哪一项起作用。

## 开始前需要准备什么

电脑需要 Python 3.10 或更新版本。正式分析还要准备下面的材料。

- 至少五组完整 A/B 配对，建议从六组开始
- 每次运行对应的一份 StrideLIO `report.json`
- 一份提前写好的实验清单
- 已经确定的主指标和最小实际改善量

主指标和门槛应在查看结果前确定。演示中的 `0.004 m` 只服务合成示例，不代表 Unitree L2 或你的六足机器人的通用标准。

## 安装

Ubuntu 或常见开发机可以使用下面的命令。

```bash
git clone https://github.com/sophat889977-ops/StrideTrial.git
cd StrideTrial

python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install .

stridetrial --version
```

Windows PowerShell 使用下面的命令。

```powershell
git clone https://github.com/sophat889977-ops/StrideTrial.git
Set-Location StrideTrial

py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install .

stridetrial --version
```

## 先运行自带演示

```bash
stridetrial demo --out demo-output
```

打开 `demo-output/report.html`。页面应当显示六组配对和 `SUPPORTED_IMPROVEMENT`。这份数据由程序生成，只用于确认安装、统计和报告流程能够运行。

## 准备 StrideLIO 报告

每个 bag 都要用相同版本的 StrideLIO、相同话题选择和相同配置生成报告。具体录制和分析方法见 [StrideLIO 中文用户手册](https://github.com/sophat889977-ops/StrideLIO/blob/main/docs/USER_GUIDE.zh-CN.md)。

整理完成后，每次运行应当有一个独立目录。

```text
reports/
  pair-01-original/report.json
  pair-01-damped/report.json
  pair-02-original/report.json
  pair-02-damped/report.json
```

StrideLIO 报告出现错误级发现时，这次记录会被排除。先打开对应的 `report.html` 处理数据问题，再决定是否补录。

## 正式比较前先做 A/A 检查

A/A 检查让两组使用完全相同的机器人配置，只给它们不同的条件名称。路线、速度、时长和操作方式保持一致，两种条件交替先测。

结果应当接近 `INCONCLUSIVE`。相同配置被稳定判为改善，说明现场顺序、路线、电池、温度或操作者动作可能带来了系统偏差。先处理这类偏差，再测试实际候选方案。

## 设计一轮 A/B 实验

下面用原始雷达安装和减振安装作示例。至少需要五组完整配对，六组更适合作为第一次正式测试的起点。

| 配对 | 先记录 | 后记录 |
| --- | --- | --- |
| `pair-01` | 原始安装 | 减振安装 |
| `pair-02` | 减振安装 | 原始安装 |
| `pair-03` | 原始安装 | 减振安装 |
| `pair-04` | 减振安装 | 原始安装 |
| `pair-05` | 原始安装 | 减振安装 |
| `pair-06` | 减振安装 | 原始安装 |

每组配对尽量在短时间内完成，并保持场景、路线、步态命令、速度、载荷和记录时长一致。两条记录的时长差超过 25% 会触发设计警告。

保存原始 bag、安装照片、参数文件和固件版本。报告出现意外结果时，这些记录决定了结果能否复核。

## 选择主指标和门槛

检查行走点云稳定性时，可以先考虑 `icp_rmse_median_m`。它越小，代表相邻扫描的中位配准残差越低。

最小实际改善量应来自同配置重复试验的正常波动，或者来自项目能够感知的工程差异。门槛必须大于零，并在看候选结果前写进清单。

当前还支持这些指标。

| 指标 | 方向 | 用途 |
| --- | --- | --- |
| `icp_rmse_median_m` | 越小越好 | 相邻扫描中位配准残差 |
| `icp_rmse_p95_m` | 越小越好 | 较差扫描段的高分位残差 |
| `icp_fitness_median` | 越大越好 | 相邻扫描中位匹配度 |
| `time_offset_abs_ms` | 越小越好 | IMU 与扫描估计偏移的绝对值 |
| `pose_jump_rate_per_min` | 越小越好 | 每分钟位姿跳变次数 |
| `structural_energy_ratio` | 越小越好 | IMU 结构振动频段的能量占比 |

## 填写实验清单

仓库里的 [六组实验模板](experiment.example.json) 已经放好 12 次运行。把它复制到实验目录，再修改实验名称、条件名称、场景和报告路径。

Ubuntu 或 macOS 可以使用下面的命令。

```bash
cp docs/experiment.example.json experiment.json
```

Windows PowerShell 可以使用下面的命令。

```powershell
Copy-Item .\docs\experiment.example.json .\experiment.json
```

清单中的 `scene` 是实验分组标签，同一配对必须完全一致。`order` 记录该组中的实际先后顺序。`report` 路径以 `experiment.json` 所在目录为起点。

准备好所有报告后检查清单。

```bash
stridetrial inspect experiment.json
```

六组模板应当显示 12 条运行记录和 6 个实验块。命令找不到报告时，先检查相对路径和文件名。

## 生成比较报告

```bash
stridetrial analyze experiment.json --out result
```

打开 `result/report.html`，按下面的顺序查看。

1. 查看实验设计审查，出现 `error` 时停止采用本轮结论
2. 核对纳入了多少组完整配对，少于五组时证据不足
3. 查看主指标的基线中位数、候选中位数和中位改善量
4. 核对多数配对的变化方向，并查看置信区间是否跨过零
5. 阅读判定代码和下一轮建议

默认退出码只表示程序有没有成功运行。持续集成需要把不确定判定视为失败时，可以运行下面的命令。

```bash
stridetrial analyze experiment.json --out result --fail-on-inconclusive
```

## 判定代码怎么理解

| 判定代码 | 用户应该怎样处理 |
| --- | --- |
| `SUPPORTED_IMPROVEMENT` | 当前数据支持候选方案更好，保留原始数据并安排独立复测 |
| `PROMISING_BUT_CONFOUNDED` | 数字有所改善，顺序或时长仍能解释结果，重做受影响的配对 |
| `PROMISING` | 出现改善迹象，继续增加配对或降低现场波动 |
| `INCONCLUSIVE` | 当前差异太小或不稳定，暂时不要宣称方案有效 |
| `INSUFFICIENT_EVIDENCE` | 有效配对不足或主指标缺失，补录数据 |
| `SUPPORTED_REGRESSION` | 候选方案稳定变差，停止扩大测试并检查改动 |
| `INVALID_DESIGN` | 重复 bag、场景不匹配或配置不一致使比较失效，修正后重新分析 |

`SUPPORTED_IMPROVEMENT` 只适用于这批实验。它不能证明某个机械原因是唯一原因，也不能替机器人批准更高速度、更大坡度或无人值守测试。

## 常见问题

### StrideTrial 排除了某些记录

打开对应的 StrideLIO 报告，先处理错误级发现。主指标缺失或单次分析失败时，排除记录比强行比较更可靠。

### 报告提示固定顺序混杂

候选方案总在基线之后记录时，电池、温度和熟悉路线都可能随时间变化。下一轮交替或随机安排先后顺序。

### 同一个 bag 被判为重复数据

StrideTrial 根据 StrideLIO 保存的来源哈希识别重复记录。检查清单路径，不要把同一份报告的复制文件当成新的实验。

### 场景标签不匹配

同一配对的两条记录需要使用相同 `scene`。标签相同也要保证实际路线、速度和现场状态接近，工具无法仅凭名称看见现场差异。

### 结果一直是证据不足

先检查完整配对数量和主指标是否存在。有效配对至少需要五组。现场波动很大时，增加配对以前应先固定路线、速度和操作方法。

## 第一次实机验收

第一轮可以按下面的顺序验收。

- 自带演示能够生成预期报告
- 六组 A/A 配对没有得到莫名的稳定改善
- 六组真实 A/B 配对通过设计审查
- 被排除的记录能够追溯到对应 StrideLIO 报告
- 原始 bag、参数、安装记录和清单能够对应到最终判定

完成这些检查以后，StrideTrial 可以用于日常改动复测。新的场地、速度或硬件版本仍要保留独立记录，避免把旧结论直接套到新的运行条件上。
