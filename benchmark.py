"""Repeat model selection on four independent sets of synthetic observations."""
import argparse
from collections import Counter
import csv
from pathlib import Path
from statistics import median

from compartments import RATES
from make_examples import compartment_sample
from validation import BASE, compare


def benchmark(count: int):
    for model in RATES:
        subset = []
        for seed in range(count):
            report = compare(compartment_sample(model, seed), 10000)
            choice, scores = report["selected"], report["results"]
            row = {
                "generator": model, "seed": seed, "selected": choice,
                "validation_rmse": scores[choice]["validation"]["rmse"],
                "test_rmse": scores[choice]["test"]["rmse"],
                "baseline_rmse": scores[BASE]["test"]["rmse"],
                "beat_baseline": report["beat_baseline"],
                "excluded": ",".join(report["excluded"]),
            }
            subset.append(row)
            yield row
        print(model, dict(Counter(r["selected"] for r in subset)),
              f"wins vs baseline {sum(r['beat_baseline'] for r in subset)}/{count}",
              f"median test RMSE {median(r['test_rmse'] for r in subset):.2f}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, default=10)
    parser.add_argument("--out", type=Path, default=Path("reports/benchmark.csv"))
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error("--seeds must be positive")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    records = list(benchmark(args.seeds))
    with args.out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
