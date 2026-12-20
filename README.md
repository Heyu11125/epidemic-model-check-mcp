# Epidemic Model Check MCP 0.3

**传染病模型可靠性评估。** 分别检查预测是否优于基线、预测区间是否覆盖观测、参数是否有替代解释，以及模型在不同时段的表现。

[打开离线中文报告](examples/reliability/report.html) · [评估方法与输入格式](AUDIT.md) · [数据来源](examples/FLUSIGHT.md) · [测试记录](TESTS.md)

![SEIR 合成实验中，观察期从 30 天延长至 50 天，峰值日期绝对误差中位数从 4 天降至 1 天](examples/peak-study/peak-study-zh.png)

对同一条 SEIR 合成曲线加入 100 组观测噪声，分别用前 30、40、50 天的数据拟合。峰值日期的绝对误差中位数依次为 **4 天、2 天、1 天**。观察越久，距离峰值也越近。这个结果仅适用于该模拟场景。

![美国 50 州流感住院预测相对基线的加权区间得分降幅及不同预测时距的分布](examples/atlas/states-zh.png)

合并 2023–24 和 2024–25 两个流感季的 **8,544 组配对预测**，集成预测在 50 个州的平均加权区间得分（WIS）均低于基线，各州降幅的中位数为 **31.2%**。逐次比较时，集成预测在 80.1% 的配对中胜出。

![提前一周的美国全国流感住院预测与实际观测，两个流感季的住院峰值均高于 95% 预测区间上限](examples/atlas/peaks-zh.png)

单独看提前 1 周的全国预测，两个流感季的 95% 预测区间分别覆盖了 30 周中的 28 周和 27 周中的 21 周。**两季的住院峰值都高于预测区间上限**，说明平均得分更好仍可能低估高峰。

历史预测来自 [CDC FluSight 归档](https://github.com/cdcepi/FluSight-forecast-hub/tree/6218ff52b7a0cb607d20fdc3ec0f04eb7c6df98b)，由 [FluSight-ensemble 和 FluSight-baseline 团队](examples/FLUSIGHT.md#署名与许可)按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 提供。本项目按原始住院人数独立配对、评分和制图，统计口径与 CDC 官方评估不同。

## 实验结果示例

**合成数据：趋势变化对 SIR 预测的影响**

![合成数据趋势变化](examples/comparison-zh.png)

**早期数据：SEIR 预测与参数可靠性**

![SEIR 早期数据的预测与参数可靠性](examples/reliability/early/summary.png)

**趋势变化：SIR 预测与参数可靠性**

![趋势变化下 SIR 的预测与参数可靠性](examples/reliability/shift/summary.png)

两图展示留出期检验、训练残差、误差对照和参数变化，便于比较不同条件下的预测表现。

## 选择评估入口

| 要回答的问题 | MCP 工具 | 输入 |
| --- | --- | --- |
| 已经发布或存档的模型，实际预测得怎样？ | `score_forecasts` | 同一地区、同一指标的历史预测与后续观测，可含预测区间 |
| 固定某一种仓室模型后，结论有多稳定？ | `audit_model` | 每日现存感染人数、人口与预先指定的模型 |
| 四种模型中哪一种在验证期更好？ | `compare_models` | 每日现存感染人数、人口 |
| 只做一次 SIR 留出检验 | `backtest_sir` | 每日现存感染人数、人口 |

解压进入项目目录，使用 [uv](https://docs.astral.sh/uv/) 运行。首次运行需要联网下载锁定的依赖，之后评估可离线完成。示例报告中的预测和观测已打包。所有命令在 Windows 和 Python 3.12 下验证。

```sh
uv run --locked python audit.py demo
uv run --locked python audit.py archive examples/flusight-us.csv --model FluSight-ensemble --baseline FluSight-baseline
uv run --locked python audit.py model examples/seir.csv --population 10000 --model SEIR --holdout 10
uv run --locked python -m unittest
```

前三条命令分别生成 `reports/demo/report.html`、`reports/archive/report.html` 和 `reports/model/report.html`。中文报告内置图表，可直接用浏览器打开。默认图内使用英文。装有微软雅黑时可在命令末尾添加 `--zh` 生成中文图。指定 `--out` 可改变目录，重复运行会更新同名文件。

历史住院数只通过 `score_forecasts` 评分。请勿将新增住院、每日新增病例或累计病例改名为 `active`。四种仓室模型的随附示例均为合成数据。

## 原有多模型选择流程

**一份 CSV，四种仓室模型。先用历史窗口选模型，再用最后一段数据检查是否胜过简单基线。**

[SEIR 示例结果](examples/seir-report/scores.csv) · [SEIRS 结果图](examples/seirs-report/comparison.png) · [40 次实验明细](examples/benchmark.csv) · [测试记录](TESTS.md)

![前 90 天的滚动验证选出 SEIR，最后 10 天另行评分](examples/seir-report/comparison.png)

## 运行多模型比较

以下命令在含 `pyproject.toml` 的目录执行，项目要求 Python 3.11 或更高版本。

```sh
uv run --locked python compare.py examples/seir.csv --population 10000 --holdout 10
```

默认输出到 `reports/comparison/`。若已安装微软雅黑字体，添加 `--zh` 可生成中文图表。以下示例限定候选集合、固定 σ，并将结果写到另一个目录。

```sh
uv run --locked python compare.py examples/seirs.csv --population 10000 --models SEIR SEIRS --sigma 0.25 --out reports/pair
```

| 文件 | 可以检查什么 |
| --- | --- |
| [comparison.png](examples/seir-report/comparison.png) | 选中的模型、分轮误差、留出期放大图 |
| [scores.csv](examples/seir-report/scores.csv) | 各方法的拟合参数、验证和留出期的 RMSE 与 MAE |
| [compartments.csv](examples/seir-report/compartments.csv) | 各模型重新拟合后的每日 S、E、I、R 轨迹和实际观测 I |
| [report.json](examples/seir-report/report.json) | 窗口范围、各轮得分、参数诊断、数值检查和排除原因 |

### 模型与数据

输入为连续的 `day,active` 两列，首日为 0。观测的是当日 I 舱人数。S 为易感状态，E 为已暴露但尚未进入 I 的状态，I 为感染且有传染性的状态，R 为移出状态。示例均为合成数据。

| 模型 | 状态变化 | 默认拟合参数 | 示例 |
| --- | --- | --- | --- |
| SIR | S → I → R | β、γ | [sir.csv](examples/sir.csv) |
| SEIR | S → E → I → R | β、γ、σ | [seir.csv](examples/seir.csv) |
| SIRS | S → I → R → S | β、γ、ω | [sirs.csv](examples/sirs.csv) |
| SEIRS | S → E → I → R → S | β、γ、σ、ω | [seirs.csv](examples/seirs.csv) |

每日同步更新一次。S 的流出量为 βSI/N，经过 E 时每天有 σE 转入 I。I 每天有 γI 进入 R。允许回流时，每天有 ωR 返回 S。没有 E 的模型在导出表里把 E 记为 0。结构说明可参阅 [SIR 与 SIRS](https://docs.idmod.org/modeling-hub/models/compartmental/sir/) 和 [SEIR 与 SEIRS](https://docs.idmod.org/modeling-hub/models/compartmental/seir/)。

- 默认初始 E 和 R 均为 0。用 `--initial-exposed` 和 `--initial-removed` 指定已知值。没有 E 的模型把这部分人计入 S。若需保持非零 E 的假设一致，选择 `--models SEIR SEIRS`。
- 可以用 `--sigma` 和 `--omega` 固定相应参数。缺省时从训练窗口估计。仅观察一条 I 序列可能无法区分多组参数，E 和 R 轨迹属于模型推算值。
- 每个模型从七个初值开始有界最小二乘拟合，以训练期的平方误差作为目标。每日转移比例限制在 [0, 1]。固定 σ 需大于 0。

### 如何选模型

以 100 天数据、留出 10 天为例。先把第 90 至 99 天封存。之后按[滚动起点交叉验证](https://otexts.com/fpptr/tscv.html)的方式，分别用前 60、70、80 天拟合，每轮检验紧接着的 10 天。基线在每轮都沿用该轮训练期最后一天的观测。各轮验证区间互不重叠。

1. 合并各轮验证残差，计算均方根误差（RMSE）。在最低 RMSE 的 1% 范围内，优先选自由参数更少的方法。自由参数个数相同则选 RMSE 更低的。1% 是工程取舍，无法用它判断统计显著性。
2. 按同一规则比较四个候选模型和基线。各候选用全部 90 天重新拟合，无法完成拟合或数值检查的候选会列入 `excluded`。
3. 固定选择后才对最后 10 天评分。报告同时列出所有方法在留出期的 RMSE 和平均绝对误差（MAE），单位为人。请勿用这组分数重新调参后继续当作独立测试结果。

在示例中，SEIR 和 SEIRS 的留出期 RMSE 四舍五入后都是 3.86 人，但滚动验证 RMSE 分别为 16.69 和 47.33 人。差别主要来自第一轮。只看最后一段会漏掉这个差异。

**可靠性提示**　训练窗口至少含 14 天，使用 2 或 3 轮验证。留出 H 天时总行数至少为 14 + 3H，默认至少 44 行。程序检查人数守恒、非负性和拟合收敛，并标出估计值接近边界、残差雅可比矩阵条件数超过 100,000 或非有限、各轮选择不同等情况。这些诊断只是提醒，无法证明参数唯一或模型正确。

## 复现两种实验

```sh
uv run --locked python benchmark.py
uv run --locked python -m unittest -v
```

第一条命令对 4 种数据生成方式各换 10 个噪声种子，输出 `reports/benchmark.csv`。第二条命令运行包括真实 MCP 通信在内的自动化测试。下面的旧版配对实验也可独立复现。

[中文对照图](examples/comparison-zh.png) · [English chart](examples/comparison.png) · [测试记录](TESTS.md)

![两组数据有完全相同的前 40 天，阴影内的最后 10 天走势不同。](examples/comparison-zh.png)

### 原有 SIR 反例

两个样例的人口都是 10,000。第 0 至 39 天用于拟合，第 40 至 49 天用于检验。两组的训练期均方根误差（RMSE）都是 29.47 人。下表比较留出期 RMSE，数值越小越好。

| 合成场景 | SIR | 沿用最后一天 | 误差较小的方法 |
| --- | ---: | ---: | --- |
| [A　原有趋势延续](examples/steady.csv) | **23.42** | 699.20 | SIR |
| [B　第 40 天开始改变](examples/shift.csv) | 976.02 | **278.16** | 沿用最后一天 |

模型只看到了同一段下降趋势，两次都继续向下推算。场景 B 的观测随后回升，停在约 2,600 人附近。这时，固定报出最后一次观测的 2,295 人反而更接近真实的合成值。**回测能在后续观测到手后揭示失准，无法提前发现拐点。**

```sh
uv run --locked python demo.py
uv run --locked python repeat.py
```

第一条命令将两份 JSON 报告和英文对照图写入 `reports/`，加 `--zh` 可输出中文图。第二条命令更换观测噪声，重复 30 组配对实验。

单独检验一个样例可运行

```sh
uv run --locked python sir_check.py examples/shift.csv --population 10000 --holdout 10 --out reports/shift
```

结果包含 `report.json` 和 `backtest.png`。重新使用同一输出目录会更新同名文件。

## 接到 MCP 客户端

这是本地标准输入输出（stdio）服务。支持 `mcpServers` 格式的客户端可以使用以下配置，将示例目录替换为解压后的绝对路径。若客户端无法发现 `uv`，将 `command` 改成它的完整路径。

```json
{
  "mcpServers": {
    "sir-check": {
      "command": "uv",
      "args": ["--directory", "D:/projects/epidemic-model-check-mcp", "run", "--locked", "python", "server.py"]
    }
  }
}
```

将 `examples/flusight-us.csv` 的内容交给客户端，试用历史评分工具

> 用 score_forecasts 检查 FluSight-ensemble，以 FluSight-baseline 为对照，分别列出各提前量的 WIS、95% 区间覆盖次数和实际值超出上限的次数。

将 `examples/seir.csv` 的内容交给客户端，试用参数与时间稳定性检查

> 用 audit_model 固定评估 SEIR。总人口 10000，留出最后 10 天。请区分预测误差、残差结构和参数敏感性，解释哪些结论证据不足。

如需选择候选模型，可继续使用原入口

> 请用 compare_models 比较四种模型，总人口为 10000，留出最后 10 天。先说明滚动验证选了哪一种，然后报告留出期误差、基线表现与参数警告，显示图表。

`compare_models` 的必需参数是 `csv_text` 和 `population`。可选参数为 `holdout`、`models`（模型名称列表）、`initial_exposed`、`initial_removed`、`sigma` 和 `omega`。服务仅返回结构化结果、文字和图片。需要本地 CSV 文件时使用命令行。

原工具仍可单独运行。用 `examples/shift.csv` 的内容试用

> 请用 backtest_sir 检验这段合成数据。总人口为 10000，留出最后 10 天。请报告两种方法的留出期 RMSE，解释哪种更准，并显示对照图。

工具 `backtest_sir(csv_text, population, holdout=10)` 只接收内联 CSV 文本和整数参数。它返回摘要、PNG 和结构化结果，包括拟合参数、每日曲线、误差、胜出方法及警告。服务本身不读取用户指定的文件路径，也不上传数据。客户端可能会将对话内容发送给模型服务，请只使用合成或公开教学数据。

## 输入约定和限制

- CSV 表头必须是 `day,active`。日期从 0 开始，每天一行且连续。`active` 表示当天处于感染状态的人数，需为非负整数。首日数值必须大于 0 且小于总人口。
- 工具会拒绝 `new`、`cumulative`、`cases` 等表头。**它无法识别已经被错标为 active 的新增或累计数据。** 请先核实数据定义。
- 三个仓室工具均要求至少留出 1 天，支持最多 180 天、16,384 个字符。原工具 `backtest_sir` 只需留出期前有 14 天训练数据，其余两种还需至少两段验证数据。`score_forecasts` 有[单独的数据格式](AUDIT.md)。
- 模型采用一天步长、总人口固定的离散更新。没有估计参数置信区间，也没有建模漏报、延迟或随时间变化的参数。
- 本例仅演示如何检验模型。不能用作真实疫情预测、医疗或公共卫生决策依据。

## 文件索引

| 文件 | 用途 |
| --- | --- |
| [audit.py](audit.py) 和 [review.py](review.py) | 可靠性评估命令、离线报告与表格导出 |
| [forecast_audit.py](forecast_audit.py) 和 [model_audit.py](model_audit.py) | 历史预测评分和固定模型检验 |
| [audit_charts.py](audit_charts.py) 和 [test_audits.py](test_audits.py) | 评估图表与新测试 |
| [compartments.py](compartments.py) 和 [validation.py](validation.py) | 统一状态更新、参数估计、滚动验证和选模 |
| [compare.py](compare.py) 和 [comparison_chart.py](comparison_chart.py) | 多模型比较、图表和结果导出 |
| [benchmark.py](benchmark.py) 和 [test_comparison.py](test_comparison.py) | 40 次合成实验和多模型自动化测试 |
| [sir_check.py](sir_check.py) | 输入校验、拟合、时间切分、基线和评分 |
| [server.py](server.py) | MCP 工具入口 |
| [chart.py](chart.py) 和 [demo.py](demo.py) | 生成对照图和 JSON 报告 |
| [make_examples.py](make_examples.py) 和 [repeat.py](repeat.py) | 再生成示例与重复实验 |
| [test_sir.py](test_sir.py) | 验证数值、异常输入和实际 MCP 调用 |

本项目采用 [MIT 许可证](LICENSE)。
