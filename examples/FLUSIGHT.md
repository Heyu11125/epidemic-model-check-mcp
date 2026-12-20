# 美国流感住院预测样例的来源与处理

[评分输入](flusight-us.csv) · [原始文件清单](flusight-sources.csv) · [复算结果](reliability/flu/scores.csv)

使用 [CDC FluSight 仓库固定快照](https://github.com/cdcepi/FluSight-forecast-hub/tree/6218ff52b7a0cb607d20fdc3ec0f04eb7c6df98b)，提交 `6218ff52b7a0cb607d20fdc3ec0f04eb7c6df98b`。数值保留在本地，离线运行不依赖远程仓库。文件清单列出 54 个预测文件与 1 个观测文件的仓库路径及原始 Git blob 标识。

## 署名与许可

- [FluSight-ensemble 团队](https://github.com/cdcepi/FluSight-forecast-hub/blob/6218ff52b7a0cb607d20fdc3ec0f04eb7c6df98b/model-metadata/FluSight-ensemble.yml)的预测由 Li Shandross、Evan Ray、Alexander Webber、Sarabeth Mathis 和 Rebecca Borchering 贡献。预测采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。
- [FluSight-baseline 团队](https://github.com/cdcepi/FluSight-forecast-hub/blob/6218ff52b7a0cb607d20fdc3ec0f04eb7c6df98b/model-metadata/FluSight-baseline.yml)的预测由 Daniel McDonald、Logan Brooks、Sarabeth Mathis、Alexander Webber 和 Rebecca Borchering 贡献。预测采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。
- 汇总观测取自 CDC NHSN [每周医院呼吸道数据](https://data.cdc.gov/Public-Health-Surveillance/Weekly-Hospital-Respiratory-Data-HRD-Metrics-by-Ju/mpgq-jmmr/about_data)，使用仓库的[目标表](https://github.com/cdcepi/FluSight-forecast-hub/blob/6218ff52b7a0cb607d20fdc3ec0f04eb7c6df98b/target-data/target-hospital-admissions.csv)及其[观测定义](https://github.com/cdcepi/FluSight-forecast-hub/blob/6218ff52b7a0cb607d20fdc3ec0f04eb7c6df98b/target-data/README.md)。
- 样例对原预测做了筛选、转列、重新命名和观测匹配。评分、汇总与图表均由本项目生成。原作者及机构没有为本项目背书。数据许可独立于项目代码许可。

## 复算范围

1. 参考日期为 2024-11-23 至 2025-05-31 的周六。两组归档在 2025-01-25 均缺少相应文件，不补值，共 27 个参考批次。参考日期对应预测约定的周末，并非精确提交时刻。
2. 取 `location=US`、`target=wk inc flu hosp`、`output_type=quantile`、`horizon` 为 1、2、3。目标日期分别是参考日期加 7、14、21 天。仅保留这三个未来时距。
3. 每个模型、每个批次和时距取 0.025、0.10、0.25、0.50、0.75、0.90、0.975 七个分位点，组成中位数和三档中心预测区间。按目标日期连接同一快照的美国全国观测。共 81 对，162 行。一个目标日期可能来自多个预测批次，因此不能把 81 对看作 81 个独立的流行事件。
4. 在原始人数尺度上计算 [WIS 与误差](../AUDIT.md)。用所有匹配批次的算术平均损失计算相对改善。覆盖率为含端点的区间内观测次数除以该时距的批次数。
5. 用同样的七个分位点逐条计算两倍分位数损失的平均值，与 WIS 比对。自动测试覆盖全部 162 行。输入文件统一为 LF 换行后的 SHA-256 为 `ed71b0e71d091e187c45e22a89e18b832d917a90961dd8e2a639beac6628fdcd`。

## 和官方评估的区别

[CDC 当季评估](https://www.cdc.gov/flu-forecasting/evaluation/2024-2025-report.html)排除了全国预测，使用了对数变换，且观测版本截止 2025 年 6 月 25 日。本例只使用全国序列，采用固定仓库快照中的事后修订观测。成绩不应与官方排行榜直接比较。这里只考察已存档的住院预测，不据此判定教学仓室模型的真实预测能力。
