"""Run: python audit.py demo, model, or archive. All analyses run offline."""
import argparse
import csv
import json
from pathlib import Path

from audit_charts import audit_plot
from compartments import RATES
from forecast_audit import forecast_summary, score_forecasts
from model_audit import audit_model, model_summary
from review import page

ROOT = Path(__file__).resolve().parent
CDC = "https://github.com/cdcepi/FluSight-forecast-hub"
SHA = "6218ff52b7a0cb607d20fdc3ec0f04eb7c6df98b"
FOOTER = (
    f'<p>历史样例选自 <a href="{CDC}/tree/{SHA}">CDC FluSight 预测归档</a>。'
    f'<a href="{CDC}/blob/{SHA}/model-metadata/FluSight-ensemble.yml">FluSight-ensemble 团队</a>与'
    f'<a href="{CDC}/blob/{SHA}/model-metadata/FluSight-baseline.yml">FluSight-baseline 团队</a>'
    '提供预测，采用 <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>。'
    '本例筛选全国数据、7 个分位点及提前 1 至 3 周的预测，连接该版本归档中的 NHSN 周住院观测，按原始计数评分。'
    '缺少 2025 年 1 月 25 日参考批次，图中留白。'
    '<a href="https://www.cdc.gov/flu-forecasting/evaluation/2024-2025-report.html">CDC 当季正式评估</a>'
    '排除全国预测并采用不同汇总方法，本文数值仅适用于此处的独立复算。</p>'
)


def _write_rows(file, rows):
    with file.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def export(r, out, zh=False, standalone=True):
    out.mkdir(parents=True, exist_ok=True)
    png = audit_plot(r, zh)
    (out / "summary.png").write_bytes(png)
    (out / "report.json").write_text(json.dumps(r, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    _write_rows(out / "records.csv", r["records"])
    if "horizons" in r:
        rows = []
        for g in r["horizons"]:
            for kind in ("model", "baseline"):
                if kind not in g:
                    continue
                a = g[kind]
                entry = {"model": r[kind], "days": g["days"], "batches": g["n"],
                         "mae": a["mae"], "rmse": a["rmse"], "bias": a["bias"],
                         "wis": a.get("wis"), "under": a["under"], "over": a["over"],
                         "skill": g.get("paired", {}).get("skill") if kind == "model" else None}
                for level, x in a.get("intervals", {}).items():
                    entry.update({f"{k}_{level}": v for k, v in x.items()})
                rows.append(entry)
        _write_rows(out / "scores.csv", rows)
        title = "历史预测的准确性与区间覆盖"
        intro = "按参考日期和目标日期逐条配对。各提前量分别计分，预测中位数和区间可独立检查。"
    else:
        _write_rows(out / "windows.csv", [
            {"split": "test" if g is r["test"] else "validation", "start": g["start"],
             "end": g["end"], **g["rates"], "model_rmse": g["model"]["rmse"],
             "last_rmse": g["last_value"]["rmse"], "weekly_rmse": g["weekly"]["rmse"],
             "bias": g["model"]["bias"], "mae": g["model"]["mae"],
             "beats_both": g["beats_both"], "warnings": " ".join(g["fit_warnings"])}
            for g in [*r["windows"], r["test"]]])
        _write_rows(out / "profiles.csv", [
            {k: p.get(k) for k in ("rate", "original", "trial", "train_rmse",
                                   "comparable", "max_path_gap", "error")} |
            {k: p.get("rates", {}).get(k) for k in RATES[r["model"]]}
            for p in r["profile"]["probes"]])
        title = "仓室模型可靠性检验"
        intro = "固定模型结构，逐轮向后检验。预测表现、残差结构和参数敏感性分别报告。"
    if standalone:
        (out / "report.html").write_text(page(title, intro, [(r["model"], r, png)]), encoding="utf-8")
    return png


def demo(out, zh=False):
    examples = ROOT / "examples"
    flu = (examples / "flusight-us.csv").read_text(encoding="utf-8")
    data = (examples / "seir.csv").read_text(encoding="utf-8")
    prefix = "\n".join(data.splitlines()[:45]) + "\n"
    change = (examples / "shift.csv").read_text(encoding="utf-8")
    cases = [
        ("flu", "历史数据 · 美国流感周住院数", score_forecasts(flu, "FluSight-ensemble", "FluSight-baseline")),
        ("early", "合成数据 · 早期 SEIR", audit_model(prefix, 10000, "SEIR")),
        ("full", "合成数据 · 延长 SEIR 观测", audit_model(data, 10000, "SEIR")),
        ("shift", "合成数据 · SIR 趋势突变", audit_model(change, 10000, "SIR")),
    ]
    sections = []
    for key, heading, r in cases:
        sections.append((heading, r, export(r, out / key, zh, standalone=False)))
        print(key, forecast_summary(r) if key == "flu" else model_summary(r))
    (out / "seir-first44.csv").write_text(prefix, encoding="utf-8", newline="\n")
    title = "传染病模型可靠性评估"
    intro = ("先检验已归档预测的区间覆盖，再用合成数据检查仓室模型的参数与时间稳定性。"
             "第一项使用 2024–25 流感季的历史预测。后面三项单独评估教学模型，不能用来解释第一项的住院数。")
    worst = max((row for row in cases[0][2]["records"]
                 if row["model"] == "FluSight-ensemble" and row["horizon_days"] == 21),
                key=lambda row: row["loss"])
    interpretations = (
        "三个提前量的平均得分都优于基线，但所有落在 95% 区间外的观测都超过了上限。"
        f"在 {worst['target_date']} 结束的一周，提前三周的区间上限为 {worst['hi95']:,.0f} 人，"
        f"归档观测为 {worst['observed']:,.0f} 人。"
        "如果关心住院高峰，单看平均得分会掩盖这类风险。",
        "这组数据只截取了前 44 天。虽然短期推算胜过基线，改变移出率 γ 后，其他参数可以补偿。"
        "因此不能把当前最优 γ 当作唯一合理的解释。",
        "同一条曲线延长到 100 天后，当前网格里的替代参数都无法重现原来的拟合精度。"
        "两次检验所处的流行阶段不同，不能用两段 RMSE 的差值估算增加观测天数带来的收益。",
        "这里特意让第 40 天开始的走势发生改变。模型在两轮历史验证中都表现更好，最终却连续低估。"
        "这说明历史表现无法保证趋势改变后的准确性。",
    )
    (out / "report.html").write_text(page(title, intro, sections, FOOTER, interpretations), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="task", required=True)
    for task in ("model", "archive", "demo"):
        p = sub.add_parser(task)
        p.add_argument("--zh", action="store_true", help="Chinese charts using Microsoft YaHei")
        p.add_argument("--out", type=Path, default=Path("reports") / task)
        if task != "demo":
            p.add_argument("csv", type=Path)
        if task == "model":
            p.add_argument("--model", required=True, choices=list(RATES))
            p.add_argument("--population", type=int, required=True)
            p.add_argument("--holdout", type=int, default=10)
            p.add_argument("--initial-exposed", type=int, default=0)
            p.add_argument("--initial-removed", type=int, default=0)
            p.add_argument("--sigma", type=float)
            p.add_argument("--omega", type=float)
        elif task == "archive":
            p.add_argument("--model", required=True)
            p.add_argument("--baseline")
    args = parser.parse_args()
    try:
        if args.task == "demo":
            demo(args.out, args.zh)
        else:
            data = args.csv.read_text(encoding="utf-8-sig")
            if args.task == "model":
                r = audit_model(data, args.population, args.model, args.holdout, args.initial_exposed,
                                args.initial_removed, args.sigma, args.omega)
                print(model_summary(r))
            else:
                r = score_forecasts(data, args.model, args.baseline)
                print(forecast_summary(r))
            export(r, args.out, args.zh)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(args.out / "report.html")


if __name__ == "__main__":
    main()
