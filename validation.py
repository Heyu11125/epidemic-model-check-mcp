"""Compare models on chronological windows. Seal the choice before final scoring."""
import math

from compartments import RATES, check_states, estimate, simulate
from sir_check import parse_daily, rmse

BASE = "last_value"
TOLERANCE = 0.01  # Prefer fewer fitted rates within 1% of the lowest pooled RMSE.


def errors(actual, predicted):
    return {
        "rmse": rmse(actual, predicted),
        "mae": sum(abs(a - p) for a, p in zip(actual, predicted, strict=True)) / len(actual),
    }


def windows(size: int, horizon: int, limit: int = 3) -> list[int]:
    """Return the first validation day for each non-overlapping fold."""
    count = min(limit, (size - 14) // horizon)
    if count < 2:
        raise ValueError(f"Need at least {14 + 3 * horizon} rows for holdout={horizon}. "
                         "Use a smaller holdout or provide more daily observations.")
    return [size - k * horizon for k in range(count, 0, -1)]


def choose(scores: dict) -> tuple[str, list[str]]:
    best = min(v["validation"]["rmse"] for v in scores.values())
    near = [name for name, v in scores.items()
            if v["validation"]["rmse"] <= best * (1 + TOLERANCE) + 1e-10]
    top = min(near, key=lambda k: (len(scores[k]["estimated"]),
                                   scores[k]["validation"]["rmse"], k))
    return top, sorted(near)


def _candidate(model, train, population, cuts, horizon, fixed, exposed, removed):
    predictions = []
    folds = []
    if model != BASE:
        initial = {"exposed": exposed if "sigma" in RATES[model] else 0, "removed": removed}
    for cut in cuts:
        notes = []
        if model == BASE:
            predicted = [train[cut - 1]] * horizon
        else:
            fit = estimate(model, train[:cut], population, fixed=fixed, **initial)
            path = simulate(population, train[0], cut + horizon, **fit["rates"], **initial)
            check_states(path, population)
            predicted = path["I"][cut:]
            notes = fit["warnings"]
        folds.append(errors(train[cut:cut + horizon], predicted) | {"warnings": notes})
        predictions.extend(predicted)
    row = {"validation": errors(train[cuts[0]:], predictions), "folds": folds}
    if model == BASE:
        return row | {"estimated": [], "rates": {}, "warnings": [],
                      "test_path": [train[-1]] * horizon}
    fit = estimate(model, train, population, fixed=fixed, **initial)
    path = simulate(population, train[0], len(train) + horizon, **fit["rates"], **initial)
    return row | fit | {
        "initial": initial, "checks": check_states(path, population),
        "train": errors(train, path["I"][:len(train)]),
        "test_path": path["I"][len(train):],
    }


def _select(train: list[int], population: int, cuts: list[int], horizon: int,
            models: list[str], fixed: dict, exposed: int, removed: int) -> dict:
    # This function never receives holdout observations.
    scores, excluded = {}, {}
    for name in [BASE, *models]:
        try:
            scores[name] = _candidate(name, train, population, cuts, horizon, fixed, exposed, removed)
        except (ValueError, ArithmeticError) as exc:
            excluded[name] = str(exc)
    if BASE not in scores:
        raise ValueError("Failed to evaluate the baseline.")
    selected, close = choose(scores)
    fold_best = [choose({k: {"estimated": row["estimated"], "validation": row["folds"][j]}
                         for k, row in scores.items()})[0] for j in range(len(cuts))]
    warnings = []
    if excluded:
        warnings.append("Excluded failed fits: " + ", ".join(excluded) + ".")
    if len(close) > 1:
        warnings.append("Validation scores within 1%: " + ", ".join(close) + ". Prefer fewer free rates.")
    if len(set(fold_best)) > 1:
        warnings.append("The preferred method changes across validation windows.")
    if selected == BASE:
        warnings.append("Validation retained the last-value baseline.")
    else:
        warnings.extend(scores[selected]["warnings"])
        if any(f["warnings"] for f in scores[selected]["folds"]):
            warnings.append("At least one validation fit raised a diagnostic. Inspect folds.")
    if train.index(max(train)) in (0, len(train) - 1):
        warnings.append("The training maximum is at an endpoint. Rate estimates may be unstable.")
    if exposed and any("sigma" not in RATES[k] for k in models):
        warnings.append("Models without E include the initial exposed count in S.")
    return {
        "selected": selected, "within_one_percent": close,
        "windows": [{"start": c, "end": c + horizon - 1, "preferred": w}
                    for c, w in zip(cuts, fold_best, strict=True)],
        "results": scores, "excluded": excluded, "warnings": warnings,
    }


def prepare(csv_text: str, population: int, holdout: int, models: list[str] | None,
            initial_exposed: int, initial_removed: int, sigma: float | None,
            omega: float | None, *, limit: int = 3) -> tuple:
    """Validate inputs and seal the final block for both evaluation modes."""
    values = parse_daily(csv_text, population)
    if type(holdout) is not int or not 1 <= holdout <= 180:
        raise ValueError("holdout must be a positive integer up to 180.")
    if models is None:
        models = list(RATES)
    if (not isinstance(models, list) or not models
            or any(not isinstance(m, str) or m not in RATES for m in models)
            or len(set(models)) != len(models)):
        raise ValueError("Choose distinct names from SIR, SEIR, SIRS, SEIRS.")
    models = [key for key in RATES if key in models]
    for v in (initial_exposed, initial_removed):
        if type(v) is not int or v < 0:
            raise ValueError("Initial E and R must be nonnegative integers.")
    if initial_exposed + initial_removed + values[0] > population:
        raise ValueError("Initial E + I + R exceeds population.")
    if initial_exposed and not any("sigma" in RATES[m] for m in models):
        raise ValueError("A positive initial E needs at least one model with E.")
    fixed = {}
    for key, v in [("sigma", sigma), ("omega", omega)]:
        if v is None:
            continue
        if type(v) not in (int, float) or not 0 <= v <= 1 or (key == "sigma" and v == 0):
            raise ValueError("Fixed sigma must be in (0,1] and omega in [0,1].")
        if not any(key in RATES[m] for m in models):
            raise ValueError(f"No requested model uses {key}.")
        fixed[key] = v

    train, test = values[:-holdout], values[-holdout:]
    cuts = windows(len(train), holdout, limit)
    if len(set(train[:cuts[0]])) == 1:
        raise ValueError("The first training window is constant. Cannot compare rate estimates.")
    return train, test, cuts, models, fixed


def compare(csv_text: str, population: int, holdout: int = 10,
            models: list[str] | None = None, initial_exposed: int = 0, initial_removed: int = 0,
            sigma: float | None = None, omega: float | None = None) -> dict:
    """Evaluate teaching models against a baseline and score the locked choice once."""
    train, test, cuts, models, fixed = prepare(csv_text, population, holdout, models,
                                              initial_exposed, initial_removed, sigma, omega)
    report = _select(train, population, cuts, holdout, models, fixed, initial_exposed, initial_removed)
    # Report all test scores for auditing. Never re-rank or refit here.
    for row in report["results"].values():
        row["test"] = errors(test, row["test_path"])
    selected = report["selected"]
    selected_error = report["results"][selected]["test"]["rmse"]
    baseline_error = report["results"][BASE]["test"]["rmse"]
    beat = selected_error < baseline_error and not math.isclose(selected_error, baseline_error,
                                                               abs_tol=1e-8)
    if selected != BASE and not beat:
        report["warnings"].append("The locked choice did not beat the baseline on the final holdout.")
    report["warnings"].append("Teaching data only. A single holdout cannot establish predictive validity.")
    return report | {
        "population": population, "train_days": len(train), "holdout_days": holdout,
        "observed": train + test, "beat_baseline": beat,
        "initial_exposed": initial_exposed, "initial_removed": initial_removed,
    }


def paths(report: dict, model: str) -> dict:
    """Reconstruct compartment histories without re-fitting or using held-out values."""
    row = report["results"][model]
    if model == BASE:
        raise ValueError("The baseline has no compartment states.")
    obs = report["observed"]
    return simulate(report["population"], obs[0], len(obs), **row["rates"], **row["initial"])


def summary(report: dict) -> str:
    rows = [f"Selected by validation: {report['selected']} ({len(report['windows'])} windows)",
            "Method       CV RMSE   Test RMSE    Test MAE"]
    for k, v in report["results"].items():
        rows.append(f"{k:11} {v['validation']['rmse']:8.2f} {v['test']['rmse']:11.2f} "
                    f"{v['test']['mae']:11.2f}")
    return "\n".join(rows + report["warnings"])
