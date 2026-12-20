"""Generate two synthetic series independently of the fitter, using a fixed noise seed."""
import random
from pathlib import Path

EXAMPLES = Path(__file__).parent / "examples"


def sample(change: bool, seed: int = 1618) -> str:
    rng = random.Random(seed)
    s, i = 9970.0, 30.0
    lines = ["day,active"]
    for day in range(50):
        observed = i if day == 0 else i * (1 + rng.gauss(0, 0.018))
        lines.append(f"{day},{round(observed)}")
        # Only the transition into day 40 and subsequent steps can differ.
        removal = 0.04 if change and day >= 39 else 0.12
        flow = 0.32 * s * i / 10000
        i += flow - removal * i
        s -= flow
    return "\n".join(lines) + "\n"


def compartment_sample(model: str, seed: int = 1618, noise: float = 0.018) -> str:
    """Independent synthetic reference using a flow balance for each state."""
    if model not in ("SIR", "SEIR", "SIRS", "SEIRS"):
        raise ValueError("Unknown scenario.")
    rng = random.Random(seed)
    s, e, i, r = 9970.0, 0.0, 30.0, 0.0
    lines = ["day,active"]
    for day in range(100):
        observation = i if not day else i * (1 + rng.gauss(0, noise))
        lines.append(f"{day},{round(observation)}")
        flow = 0.38 * i * s / 10000
        onset = 0.25 * e if "E" in model else flow
        out = 0.13 * i
        back = 0.035 * r if model.endswith("S") else 0.0
        s, e, i, r = s + (back - flow), e + (flow - onset), i + (onset - out), r + (out - back)
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    EXAMPLES.mkdir(exist_ok=True)
    for scenario, changed in [("steady", False), ("shift", True)]:
        (EXAMPLES / f"{scenario}.csv").write_text(sample(changed), encoding="utf-8", newline="\n")
    for name in ("SIR", "SEIR", "SIRS", "SEIRS"):
        (EXAMPLES / f"{name.lower()}.csv").write_text(compartment_sample(name), encoding="utf-8", newline="\n")
