"""Compare SIR, SEIR, SIRS and SEIRS on a daily teaching series."""
import argparse
import csv
import json
from pathlib import Path

from compartments import RATES
from comparison_chart import comparison_plot
from validation import BASE, compare, paths, summary


def export(report: dict, dest: Path, zh: bool = False):
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n",
                                     encoding="utf-8")
    (dest / "comparison.png").write_bytes(comparison_plot(report, zh))
    with (dest / "scores.csv").open("w", encoding="utf-8", newline="") as fp:
        writer = csv.writer(fp)
        writer.writerow(["model", "selected", "free_rates", "validation_rmse", "validation_mae",
                         "test_rmse", "test_mae", "beta", "gamma", "sigma", "omega"])
        for model, row in report["results"].items():
            writer.writerow([model, model == report["selected"], len(row["estimated"]),
                             row["validation"]["rmse"], row["validation"]["mae"],
                             row["test"]["rmse"], row["test"]["mae"],
                             *(row["rates"].get(key, "") for key in RATES["SEIRS"])])
    with (dest / "compartments.csv").open("w", encoding="utf-8", newline="") as fp:
        writer = csv.writer(fp)
        writer.writerow(["model", "day", "split", "observed_I", "S", "E", "I", "R"])
        for model in report["results"]:
            if model == BASE:
                continue
            history = paths(report, model)
            for d, y in enumerate(report["observed"]):
                split = "train" if d < report["train_days"] else "test"
                writer.writerow([model, d, split, y, *(history[k][d] for k in "SEIR")])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path, help="UTF-8 day,active data")
    parser.add_argument("--population", type=int, required=True)
    parser.add_argument("--holdout", type=int, default=10)
    parser.add_argument("--models", choices=list(RATES), nargs="+")
    parser.add_argument("--initial-exposed", type=int, default=0)
    parser.add_argument("--initial-removed", type=int, default=0)
    parser.add_argument("--sigma", type=float, help="Fix progression fraction in SEIR and SEIRS")
    parser.add_argument("--omega", type=float, help="Fix return fraction in SIRS and SEIRS")
    parser.add_argument("--zh", action="store_true", help="Chinese plot, requires Microsoft YaHei")
    parser.add_argument("--out", type=Path, default=Path("reports/comparison"))
    args = parser.parse_args()
    try:
        report = compare(args.csv.read_text(encoding="utf-8-sig"), args.population, args.holdout,
                         args.models, args.initial_exposed, args.initial_removed, args.sigma, args.omega)
        export(report, args.out, args.zh)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(summary(report))
    print(args.out)


if __name__ == "__main__":
    main()
