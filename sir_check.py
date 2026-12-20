"""Discrete-time SIR teaching model with a chronological holdout."""
import argparse
import csv
import io
import json
import math
import re
from pathlib import Path

from compartments import estimate, simulate


def parse_daily(csv_text: str, population: int) -> list[int]:
    if type(population) is not int or not 2 <= population <= 1_000_000_000:
        raise ValueError("population must be an integer between 2 and 1,000,000,000.")
    if len(csv_text) > 16_384:
        raise ValueError("CSV is too large. Limit to 16,384 characters.")
    try:
        rows = csv.reader(io.StringIO(csv_text.removeprefix("\ufeff")), strict=True)
        if next(rows, None) != ["day", "active"]:
            raise ValueError("Expected day,active. Use current active counts, never new or cumulative cases.")
        values = []
        for day, row in enumerate(rows):
            if day >= 180:
                raise ValueError("Limit to 180 daily observations.")
            if len(row) != 2 or row[0] != str(day):
                raise ValueError(f"Expected day {day} in order, starting at 0, with exactly two fields.")
            if not re.fullmatch(r"[0-9]{1,10}", row[1]) or int(row[1]) > population:
                raise ValueError(f"Day {day} requires an integer active count between 0 and population.")
            values.append(int(row[1]))
    except csv.Error as exc:
        raise ValueError("Malformed CSV.") from exc
    if not values or not 0 < values[0] < population:
        raise ValueError("Day 0 must have a positive active count below population.")
    return values


def trajectory(n: int, initial: int, days: int, beta: float, gamma: float) -> list[float]:
    """Euler steps of one day, closed population, zero initially removed."""
    return simulate(n, initial, days, beta, gamma)["I"]


def fit(train: list[int], population: int) -> tuple[float, float]:
    """Bounded, multi-start least squares on levels. No held-out values here."""
    rates = estimate("SIR", train, population)["rates"]
    return rates["beta"], rates["gamma"]


def rmse(actual, predicted) -> float:
    return math.sqrt(sum((a - p) ** 2 for a, p in zip(actual, predicted, strict=True)) / len(actual))


def backtest(csv_text: str, population: int, holdout: int = 10) -> dict:
    active = parse_daily(csv_text, population)
    if type(holdout) is not int or not 1 <= holdout <= len(active) - 14:
        raise ValueError("Reserve at least 1 holdout day and keep at least 14 training days.")
    train, test = active[:-holdout], active[-holdout:]
    if len(set(train)) == 1:
        raise ValueError("The training series is constant. Two rates cannot be reliably inferred.")
    beta, gamma = fit(train, population)
    path = trajectory(population, train[0], len(active), beta, gamma)
    model_rmse = rmse(test, path[-holdout:])
    baseline_rmse = rmse(test, [train[-1]] * holdout)
    if math.isclose(model_rmse, baseline_rmse, abs_tol=1e-8):
        winner = "tie"
    else:
        winner = "sir" if model_rmse < baseline_rmse else "last_value"
    warnings = ["Teaching example only. A single split cannot establish predictive validity."]
    if winner != "sir":
        warnings.append("SIR did not beat the last-value baseline on the withheld days.")
    if train.index(max(train)) in (0, len(train) - 1):
        warnings.append("The training maximum is at an endpoint. Treat both rate estimates with caution.")
    if min(beta, gamma, 1 - beta, 1 - gamma) <= 0.001:
        warnings.append("A parameter is near a search bound. Inspect model assumptions.")
    return {
        "population": population,
        "train_days": len(train),
        "holdout_days": holdout,
        "beta": beta,
        "gamma": gamma,
        "train_rmse": rmse(train, path[:len(train)]),
        "holdout_rmse": model_rmse,
        "baseline_rmse": baseline_rmse,
        "winner": winner,
        "warnings": warnings,
        "observed": active,
        "sir": path,
        "last_value": train[-1],
    }


def summary(report: dict) -> str:
    return (f"Train RMSE {report['train_rmse']:.2f} | "
            f"Holdout RMSE: SIR {report['holdout_rmse']:.2f}, "
            f"last value {report['baseline_rmse']:.2f} | Winner: {report['winner']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--population", type=int, required=True)
    parser.add_argument("--holdout", type=int, default=10)
    parser.add_argument("--out", type=Path, default=Path("reports/run"))
    args = parser.parse_args()
    try:
        result = backtest(args.csv.read_text(encoding="utf-8-sig"), args.population, args.holdout)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    from chart import plot
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "report.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    (args.out / "backtest.png").write_bytes(plot([("SIR backtest", result)]))
    print(summary(result))
    print(*result["warnings"], sep="\n")
