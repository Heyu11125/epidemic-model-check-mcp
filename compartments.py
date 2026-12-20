"""One-day, closed-population compartment models used by both MCP tools."""
import math

import numpy as np
from scipy.optimize import least_squares

RATES = {
    "SIR": ("beta", "gamma"),
    "SEIR": ("beta", "gamma", "sigma"),
    "SIRS": ("beta", "gamma", "omega"),
    "SEIRS": ("beta", "gamma", "sigma", "omega"),
}

# One row per deterministic restart. Extra coordinates are dropped when unused.
_STARTS = (
    (0.10, 0.15, 0.35, 0.010),
    (0.15, 0.10, 0.20, 0.005),
    (0.30, 0.10, 0.33, 0.020),
    (0.50, 0.25, 0.60, 0.050),
    (0.80, 0.15, 0.25, 0.015),
    (0.70, 0.65, 0.75, 0.120),
    (0.20, 0.65, 0.40, 0.001),
)


def simulate(n: int, initial: int, days: int, beta: float, gamma: float,
             sigma: float | None = None, omega: float = 0.0,
             exposed: int = 0, removed: int = 0) -> dict[str, list[float]]:
    """sigma=None bypasses E entirely. All flows use the same day's state."""
    if sigma is None and exposed != 0:
        raise ValueError("A nonzero initial E requires an exposed compartment.")
    if not (days >= 1 and n > 0 and min(initial, exposed, removed) >= 0
            and initial + exposed + removed <= n):
        raise ValueError("Invalid initial state or day count.")
    if any(not 0 <= v <= 1 for v in (beta, gamma, omega, sigma) if v is not None):
        raise ValueError("Daily rates must be in [0,1].")
    s, e, i, r = float(n - initial - exposed - removed), float(exposed), float(initial), float(removed)
    ss, ee, ii, rr = [s], [e], [i], [r]
    for _ in range(1, days):
        incoming = beta * (s / n) * i
        onset = incoming if sigma is None else sigma * e
        out, back = gamma * i, omega * r
        s = s - incoming + back
        if sigma is not None:
            e = e - onset + incoming
        i = i + onset - out
        r = r - back + out
        ss.append(s)
        ee.append(e)
        ii.append(i)
        rr.append(r)
    return {"S": ss, "E": ee, "I": ii, "R": rr}


def check_states(states: dict, n: int) -> dict:
    total_error = 0.0
    lowest = math.inf
    for row in zip(*states.values(), strict=True):
        if not all(math.isfinite(v) for v in row):
            raise ValueError("Non-finite compartment count.")
        total_error = max(total_error, abs(sum(row) - n))
        lowest = min(lowest, *row)
    if total_error > max(1e-7, 1e-10 * n) or lowest < -1e-8:
        raise ValueError("Mass balance or non-negativity check failed.")
    return {"max_population_error": total_error, "min_count": lowest}


def estimate(model: str, train: list[int], population: int, *,
             exposed: int = 0, removed: int = 0, fixed: dict | None = None) -> dict:
    """Fit only to I(t). Expose diagnostics for weak or constrained estimates."""
    keys = RATES[model]
    fixed = {k: v for k, v in (fixed or {}).items() if k in keys}
    free = [key for key in keys if key not in fixed]
    indices = [RATES["SEIRS"].index(k) for k in free]

    def unpack(x):
        return fixed | dict(zip(free, map(float, x), strict=True))

    def residuals(x):
        curve = simulate(population, train[0], len(train), exposed=exposed,
                         removed=removed, **unpack(x))["I"]
        return [p - a for p, a in zip(curve, train, strict=True)]

    successes = []
    for row in _STARTS:
        start = [row[j] for j in indices]
        result = least_squares(residuals, start, bounds=(0, 1), max_nfev=300)
        if result.success and math.isfinite(result.cost):
            successes.append(result)
    if not successes:
        raise ValueError(f"No optimizer run converged for {model}.")
    best = min(successes, key=lambda res: res.cost)
    rates = unpack(best.x)
    condition = float(np.linalg.cond(best.jac))
    boundary = [key for key in free if min(rates[key], 1 - rates[key]) <= 0.001]
    warnings = []
    if boundary:
        warnings.append("Estimate near a bound: " + ", ".join(boundary) + ".")
    if not math.isfinite(condition) or condition > 1e5:
        warnings.append("Ill-conditioned fit. Rates may be hard to distinguish.")
    if len(successes) < len(_STARTS):
        warnings.append(f"Only {len(successes)}/{len(_STARTS)} restarts converged.")
    return {
        "rates": rates, "estimated": free, "fixed": fixed,
        "jacobian_condition": condition if math.isfinite(condition) else None,
        "converged_starts": len(successes), "warnings": warnings,
    }
