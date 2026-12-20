"""Write paired reports and a comparison image from the checked-in fixtures."""
import argparse
import json
from pathlib import Path

from chart import plot
from sir_check import backtest, summary

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zh", action="store_true", help="Chinese plot, requires Microsoft YaHei")
    parser.add_argument("--out", type=Path, default=ROOT / "reports")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    titles = (["A   原有趋势延续", "B   第 40 天起趋势改变"] if args.zh else
              ["A   Stable dynamics", "B   Dynamics change on day 40"])
    panels = []
    for name, title in zip(["steady", "shift"], titles, strict=True):
        data = (ROOT / "examples" / f"{name}.csv").read_text(encoding="utf-8")
        r = backtest(data, population=10000, holdout=10)
        panels.append((title, r))
        print(f"{name:6s} | {summary(r)}")
        (args.out / f"{name}.json").write_text(json.dumps(r, indent=2) + "\n", encoding="utf-8")
    dest = args.out / ("comparison-zh.png" if args.zh else "comparison.png")
    dest.write_bytes(plot(panels, args.zh))
    print(dest)


if __name__ == "__main__":
    main()
