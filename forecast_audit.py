"""Retrospective evaluation of archived, dated forecasts for one count series."""
import csv
from datetime import date
import io
import math
from statistics import fmean
import re

from validation import errors

LEVELS = (50, 80, 95)
POINT = ["model", "reference_date", "target_date", "observed", "median"]
INTERVAL = POINT + [f"{side}{level}" for level in LEVELS for side in ("lo", "hi")]


def _date(value):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("Dates must be YYYY-MM-DD.")
    return date.fromisoformat(value)


def _count(value):
    if not re.fullmatch(r"(?:\d+\.?\d*|\.\d+)(?:[Ee][+-]?\d+)?", value):
        raise ValueError("Expected a nonnegative count.")
    n = float(value)
    if not 0 <= n <= 1e12:
        raise ValueError("Counts must be between 0 and 1e12.")
    return n


def read_forecasts(csv_text: str) -> tuple[dict, bool]:
    """Reject data ambiguity before matching the model and baseline."""
    if not csv_text or len(csv_text) > 512_000:
        raise ValueError("Supply a nonempty CSV of at most 512,000 characters.")
    reader = csv.reader(io.StringIO(csv_text.removeprefix("\ufeff")), strict=True)
    groups, actual = {}, {}
    try:
        columns = next(reader, [])
        if columns not in (POINT, INTERVAL):
            raise ValueError("Use " + ",".join(POINT) + " with optional ," + ",".join(INTERVAL[5:]))
        for i, row in enumerate(reader, 1):
            if i > 4000:
                raise ValueError("At most 4000 forecast rows per call.")
            if len(row) != len(columns):
                raise ValueError("A row has the wrong number of fields.")
            name, ref, target = row[:3]
            if not re.fullmatch(r"[\w][\w .+-]{0,63}", name) or name != name.strip():
                raise ValueError("Use a short model name starting with a letter, digit or underscore.")
            lead = (_date(target) - _date(ref)).days
            if lead <= 0:
                raise ValueError("Only future targets after the reference date are scored.")
            key = (ref, target)
            series = groups.setdefault(name, {})
            if key in series:
                raise ValueError("Duplicate model, reference date and target date.")
            record = dict(zip(columns[3:], map(_count, row[3:]), strict=True))
            y = record["observed"]
            if not y.is_integer() or actual.setdefault(target, y) != y:
                raise ValueError("Observed counts must be integers and agree for each target date.")
            if columns == INTERVAL:
                q = [record[k] for k in ("lo95", "lo80", "lo50", "median", "hi50", "hi80", "hi95")]
                if q != sorted(q):
                    raise ValueError("Intervals must be nested and contain the median.")
            series[key] = {"reference_date": ref, "target_date": target,
                           "horizon_days": lead} | record
    except (csv.Error, ValueError) as exc:
        raise ValueError(f"CSV line {reader.line_num}: {exc}") from exc
    if not groups:
        raise ValueError("No forecast records.")
    return groups, columns == INTERVAL


def interval_score(y, lower, upper, level):
    """Central interval score. Penalize both width and misses outside the band."""
    return upper - lower + 2 / (1 - level / 100) * max(lower - y, y - upper, 0)


def wis(row):
    """Bracher et al. WIS for the median and three central prediction intervals."""
    y = row["observed"]
    total = .5 * abs(row["median"] - y)
    for level in LEVELS:
        alpha = 1 - level / 100
        total += alpha / 2 * interval_score(y, row[f"lo{level}"], row[f"hi{level}"], level)
    return total / (len(LEVELS) + .5)


def _aggregate(rows, probabilistic):
    y = [r["observed"] for r in rows]
    preds = [r["median"] for r in rows]
    result = errors(y, preds) | {
        "bias": fmean(p - a for p, a in zip(preds, y, strict=True)),
        "under": sum(p < a for p, a in zip(preds, y, strict=True)),
        "over": sum(p > a for p, a in zip(preds, y, strict=True)),
    }
    if probabilistic:
        result["wis"] = fmean(r["loss"] for r in rows)
        result["intervals"] = {}
        for level in LEVELS:
            below = sum(r["observed"] < r[f"lo{level}"] for r in rows)
            above = sum(r["observed"] > r[f"hi{level}"] for r in rows)
            covered = len(rows) - below - above
            result["intervals"][str(level)] = {
                "covered": covered, "coverage": covered / len(rows),
                "below_lower": below, "above_upper": above,
                "mean_width": fmean(r[f"hi{level}"] - r[f"lo{level}"] for r in rows),
            }
    return result


def _paired(model, baseline):
    """Sensitivity analysis by deleting four consecutive reference rows at a time."""
    n = len(model)
    a, b = sum(model), sum(baseline)
    output = {"wins": sum(x < y for x, y in zip(model, baseline, strict=True)),
              "ties": sum(x == y for x, y in zip(model, baseline, strict=True)),
              "skill": 1 - a / b if b > 0 else None, "delete_four": None}
    if n >= 12:
        deltas = []
        for i in range(n - 3):
            # Negative means the submitted model has lower mean loss.
            delta = (sum(model[:i] + model[i + 4:]) -
                     sum(baseline[:i] + baseline[i + 4:])) / (n - 4)
            deltas.append(delta)
        output["delete_four"] = {
            "blocks": len(deltas), "min_delta": min(deltas), "max_delta": max(deltas),
            "reversal": any((a - b) * d < 0 for d in deltas),
        }
    return output


def score_forecasts(csv_text: str, model: str, baseline: str | None = None) -> dict:
    """Score a single model, optionally paired one-to-one with an explicit baseline."""
    groups, probabilistic = read_forecasts(csv_text)
    if not model or model not in groups:
        raise ValueError("Requested model is absent.")
    if baseline is not None:
        if baseline not in groups or baseline == model:
            raise ValueError("Choose a distinct baseline present in the CSV.")
        if groups[baseline].keys() != groups[model].keys():
            raise ValueError("Use exactly matching reference and target pairs for both models.")
    keys = sorted(groups[model])
    leads = sorted({r["horizon_days"] for r in groups[model].values()})
    if len(leads) > 31:
        raise ValueError("Limit to 31 distinct forecast horizons.")
    metrics, records = [], []
    for lead in leads:
        names = [model] if baseline is None else [model, baseline]
        ordered = [key for key in keys if groups[model][key]["horizon_days"] == lead]
        group = {"days": lead, "n": len(ordered)}
        losses = []
        for label, name in zip(("model", "baseline"), names):
            subset = [groups[name][key] for key in ordered]
            for row in subset:
                row["error"] = row["median"] - row["observed"]
                row["loss"] = wis(row) if probabilistic else abs(row["error"])
                records.append({"model": name} | row)
            losses.append([r["loss"] for r in subset])
            group[label] = _aggregate(subset, probabilistic)
        if baseline is not None:
            group["paired"] = _paired(*losses)
        worst = max(range(len(ordered)), key=lambda j: losses[0][j])
        group["worst_target"] = ordered[worst][1]
        group["worst_loss"] = losses[0][worst]
        metrics.append(group)
    return {
        "model": model, "baseline": baseline, "n": len(keys),
        "first_reference": keys[0][0], "last_reference": keys[-1][0],
        "loss": "wis" if probabilistic else "mae", "horizons": metrics, "records": records,
        "notes": [
            "Retrospective scores use the supplied observations. Positive bias means overprediction.",
            "Forecasts can overlap. The four-row deletion check is a sensitivity analysis, not a confidence interval.",
            "Dates alone cannot prove that forecasts were frozen before observations became available.",
        ],
    }


def forecast_summary(report):
    loss = report["loss"]
    summary = [f"Archive: {report['model']} | {loss.upper()} (lower is better)"]
    for g in report["horizons"]:
        m = g["model"]
        line = f"+{g['days']}d  n={g['n']}  {loss.upper()}={m[loss]:.2f}  bias={m['bias']:+.2f}"
        if "intervals" in m:
            p = m['intervals']['95']
            line += (f"  95% covered={p['covered']}/{g['n']}"
                     f"  observed above/below={p['above_upper']}/{p['below_lower']}")
        if "paired" in g:
            skill = g["paired"]["skill"]
            line += f"  skill={skill:+.1%}" if skill is not None else "  skill undefined"
            if g["paired"]["delete_four"] and g["paired"]["delete_four"]["reversal"]:
                line += "  ranking can reverse when deleting four rows"
        summary.append(line)
    return "\n".join(summary + report["notes"])
