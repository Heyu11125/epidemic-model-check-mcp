"""Repeat the paired experiment with 30 observation noise draws."""
from statistics import median

from make_examples import sample
from sir_check import backtest


def repeat():
    for changed, name in [(False, "steady"), (True, "shift")]:
        results = [backtest(sample(changed, seed), 10000, 10) for seed in range(30)]
        wins = sum(r["winner"] == "sir" for r in results)
        ties = sum(r["winner"] == "tie" for r in results)
        sir = median(r["holdout_rmse"] for r in results)
        flat = median(r["baseline_rmse"] for r in results)
        print(f"{name:6s} | SIR wins {wins}/30, ties {ties}/30 | "
              f"median RMSE: SIR {sir:.2f}, last value {flat:.2f}")


if __name__ == "__main__":
    repeat()
