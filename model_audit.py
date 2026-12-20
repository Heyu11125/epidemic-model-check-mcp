"""Reliability audit of a specified teaching model, with no model selection."""
import math
from statistics import fmean

from compartments import check_states, estimate, simulate
from validation import errors, prepare

MAX_WINDOWS = 12
PROFILE_TOLERANCE = .05


def _metrics(actual, predicted):
    residuals = [p - y for p, y in zip(predicted, actual, strict=True)]
    return errors(actual, predicted) | {
        "bias": fmean(residuals), "over": sum(x > 0 for x in residuals),
        "under": sum(x < 0 for x in residuals),
    }


def _score(actual, model_path, last_path, weekly_path):
    metrics = {k: _metrics(actual, p) for k, p in (
        ("model", model_path), ("last_value", last_path), ("weekly", weekly_path))}
    for key in ("last_value", "weekly"):
        denom = metrics[key]["rmse"]
        metrics["skill_vs_" + key] = 1 - metrics["model"]["rmse"] / denom if denom else None
    metrics["beats_both"] = all(metrics["model"]["rmse"] < metrics[k]["rmse"]
                                and not math.isclose(metrics["model"]["rmse"], metrics[k]["rmse"],
                                                     abs_tol=1e-8) for k in ("last_value", "weekly"))
    return metrics


def _residuals(actual, fitted):
    # The day-0 value is fixed by construction and provides no residual evidence.
    residuals = [p - a for p, a in zip(fitted[1:], actual[1:], strict=True)]
    mean = fmean(residuals)
    centered = [v - mean for v in residuals]
    total = sum(v * v for v in centered)

    def acf(k):
        if total == 0 or len(centered) < 2 * k + 1:
            return None
        return sum(a * b for a, b in zip(centered, centered[k:])) / total

    lengths = {"under": 0, "over": 0}
    current = None
    run = 0
    for x in residuals:
        sign = "over" if x > 0 else "under" if x < 0 else None
        run = run + 1 if sign == current else 1
        if sign:
            lengths[sign] = max(lengths[sign], run)
        current = sign
    return {"n": len(residuals), "values": residuals, "bias": mean, "acf1": acf(1), "acf7": acf(7),
            "longest_run": lengths}


def _origin(train, population, horizon, model, initial, fixed):
    """Only this prefix is visible to the estimator and both benchmarks."""
    fit = estimate(model, train, population, **initial, fixed=fixed)
    states = simulate(population, train[0], len(train) + horizon, **initial, **fit["rates"])
    return {
        "cut": len(train), "fit": fit, "checks": check_states(states, population),
        "fitted": states["I"][:-horizon], "predicted": states["I"][-horizon:],
        "last": [train[-1]] * horizon,
        "weekly": [train[-7 + (j % 7)] for j in range(horizon)],
    }


def _profile(model, train, population, initial, final):
    """Probe for alternative rates with comparable training loss. Not an interval estimate."""
    fit = final["fit"]
    original = fit["rates"]
    reference = errors(train, final["fitted"])["rmse"]
    horizon = len(final["predicted"])
    probes = []
    for key in fit["estimated"]:
        step = max(.01, .25 * original[key])
        for multiplier in (-2, -1, 1, 2):
            trial = original[key] + multiplier * step
            if not 0 <= trial <= 1 or (key == "sigma" and trial == 0):
                continue
            params = fit["fixed"] | {key: trial}
            row = {"rate": key, "original": original[key], "trial": trial}
            try:
                alt = estimate(model, train, population, **initial, fixed=params)
                states = simulate(population, train[0], len(train) + horizon, **initial, **alt["rates"])
                check_states(states, population)
            except (ValueError, ArithmeticError) as exc:
                probes.append(row | {"error": str(exc)})
                continue
            alt_rmse = errors(train, states["I"][:-horizon])["rmse"]
            gap = max(abs(a - b) for a, b in zip(states["I"][-horizon:], final["predicted"], strict=True))
            probes.append(row | {
                "rates": alt["rates"], "train_rmse": alt_rmse,
                "comparable": alt_rmse <= (1 + PROFILE_TOLERANCE) * reference + 1e-8,
                "max_path_gap": gap,
                "refit_warnings": alt["warnings"],
            })
    return {
        "train_rmse": reference, "tolerance": PROFILE_TOLERANCE,
        "comparable_rates": sorted({p["rate"] for p in probes if p.get("comparable")}),
        "failed": sum("error" in p for p in probes), "probes": probes,
    }


def _window(origin, actual):
    return {
        "start": origin["cut"], "end": origin["cut"] + len(actual) - 1,
        "rates": origin["fit"]["rates"], "fit_warnings": origin["fit"]["warnings"],
        "checks": origin["checks"],
    } | _score(actual, origin["predicted"], origin["last"], origin["weekly"])


def _rows(origin, actual, split):
    for j, observed in enumerate(actual):
        yield {
            "split": split, "day": origin["cut"] + j, "origin": origin["cut"] - 1,
            "lead": j + 1, "observed": observed, "predicted": origin["predicted"][j],
            "last": origin["last"][j], "weekly": origin["weekly"][j],
            "error": origin["predicted"][j] - observed,
        }


def _pool(rows):
    return _score(*[[r[k] for r in rows] for k in ("observed", "predicted", "last", "weekly")])


def _history(train, population, horizon, cuts, model, initial, fixed):
    """Construct all diagnostics, rates and paths before opening the holdout."""
    folds, records = [], []
    for cut in cuts:
        try:
            origin = _origin(train[:cut], population, horizon, model, initial, fixed)
        except (ValueError, ArithmeticError) as exc:
            raise ValueError(f"Failed fit before day {cut}. No window was dropped. {exc}") from exc
        observations = train[cut:cut + horizon]
        folds.append(_window(origin, observations))
        records.extend(_rows(origin, observations, "validation"))
    final = _origin(train, population, horizon, model, initial, fixed)
    profile = _profile(model, train, population, initial, final)
    series = {}
    for k in final["fit"]["estimated"]:
        estimates = [w["rates"][k] for w in folds] + [final["fit"]["rates"][k]]
        series[k] = {"min": min(estimates), "max": max(estimates), "final": estimates[-1]}
    history = {
        "fit": final["fit"], "profile": profile, "rate_range": series,
        "train_residual": _residuals(train, final["fitted"]),
        "windows": folds, "validation": _pool(records),
        "wins": sum(f["beats_both"] for f in folds),
        "by_lead": [{"lead": j, "n": len(folds)} | _pool([r for r in records if r["lead"] == j])
                    for j in range(1, horizon + 1)],
    }
    return history, final, records


def audit_model(csv_text: str, population: int, model: str, holdout: int = 10,
                initial_exposed: int = 0, initial_removed: int = 0,
                sigma: float | None = None, omega: float | None = None) -> dict:
    """Audit a fixed model on daily synthetic or public teaching counts."""
    train, test, cuts, _, fixed = prepare(csv_text, population, holdout, [model], initial_exposed,
                                         initial_removed, sigma, omega, limit=MAX_WINDOWS)
    initial = {"exposed": initial_exposed, "removed": initial_removed}
    history, final, records = _history(train, population, holdout, cuts, model, initial, fixed)
    held = _window(final, test)
    records.extend(_rows(final, test, "test"))
    notes = list(history["fit"]["warnings"])
    if history["wins"] != len(cuts):
        notes.append("The model did not beat both benchmarks in every historical window.")
    if not held["beats_both"]:
        notes.append("The final holdout did not establish a gain over both benchmarks.")
    if len(cuts) < 5:
        notes.append("Fewer than five historical windows. Per-lead evidence is limited.")
    if history["profile"]["comparable_rates"]:
        notes.append("Alternative values fit almost as well for: " +
                     ", ".join(history["profile"]["comparable_rates"]) + ".")
    if history["profile"]["failed"]:
        notes.append("Some profile probes failed. Inspect the missing refits.")
    if any(w["fit_warnings"] for w in history["windows"]):
        notes.append("At least one rolling fit raised an optimizer or parameter warning.")
    if any(abs(history["train_residual"][key] or 0) >= .4 for key in ("acf1", "acf7")):
        notes.append("Training residuals show lag dependence. Inspect their time pattern.")
    if train.index(max(train)) in (0, len(train) - 1):
        notes.append("Training maximum lies at an endpoint. Rate estimates can be fragile.")
    notes.append("Profile grid and residual checks are descriptive. No confidence level or clinical validity is implied.")
    return history | {
        "model": model, "population": population, "train_days": len(train),
        "holdout_days": holdout, "initial": initial, "test": held,
        "records": records, "notes": notes,
    }


def model_summary(report):
    test = report["test"]
    lines = [
        f"{report['model']}: beat both benchmarks in {report['wins']}/{len(report['windows'])} historical windows.",
        f"Final RMSE: model {test['model']['rmse']:.2f}, last value {test['last_value']['rmse']:.2f}, "
        f"weekly repeat {test['weekly']['rmse']:.2f}. Bias {test['model']['bias']:+.2f}.",
    ]
    return "\n".join(lines + report["notes"])
