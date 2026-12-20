"""Offline charts for the two independent reliability tools."""
from datetime import date
from io import BytesIO

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle
from matplotlib.ticker import MaxNLocator, StrMethodFormatter

from chart import INK, MODEL, MUTED, _RENDER

ALERT, FAINT, LINE = "#b74522", "#e3f3f0", "#d9e4eb"


def _number(v):
    if v is None:
        return "—"
    return f"{v:.2e}" if abs(v) >= 1e5 else f"{v:,.2f}"


def _axis(ax):
    ax.spines[:].set_visible(False)
    ax.set_axisbelow(True)
    ax.tick_params(colors=MUTED, length=0, labelsize=9, pad=6)
    ax.grid(axis="y", lw=.7, color=LINE)
    ax.yaxis.set_major_locator(MaxNLocator(5))
    if max(map(abs, ax.get_ylim())) < 1e5:
        precision = 0 if ax.get_ylim()[1] - ax.get_ylim()[0] > 10 else 2
        ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,." + str(precision) + "f}"))
    else:
        ax.ticklabel_format(axis="y", style="sci", scilimits=(0, 0), useOffset=False)
    ax.xaxis.set_major_locator(MaxNLocator(6, integer=True))


class Canvas:
    def __init__(self, zh):
        self.zh = zh
        self.font = "Microsoft YaHei" if zh else "DejaVu Sans"
        self.fig = Figure(figsize=(12.2, 7.4), dpi=135, facecolor="white")
        FigureCanvasAgg(self.fig)

    def t(self, cn, en):
        return cn if self.zh else en

    def label(self, x, y, text, size=10, color=INK, bold=False, right=False):
        self.fig.text(x, y, text, fontsize=size, color=color, weight="bold" if bold else "normal",
                      family=self.font, ha="right" if right else "left", va="center", parse_math=False)

    def stripe(self, x, y, w, height=.048, highlight=False):
        self.fig.add_artist(Rectangle((x, y - height / 2), w, height, ec="none",
                                      fc=FAINT if highlight else "#f3f7fa",
                                      transform=self.fig.transFigure, zorder=0))

    def legend(self, items, pos):
        self.fig.legend(handles=items, loc="center right", bbox_to_anchor=pos, ncol=len(items),
                        handlelength=1.4, columnspacing=1.35, frameon=False,
                        prop={"family": self.font, "size": 9.5})

    def finish(self):
        buf = BytesIO()
        self.fig.savefig(buf, format="png")
        self.fig.clear()
        return buf.getvalue()


def _short(name):
    return name if len(name) <= 24 else name[:23] + "…"


def _archive(c, report):
    t = c.t
    groups = report["horizons"]
    longest = groups[-1]
    h = longest["days"]
    loss = report["loss"]
    bands = loss == "wis"
    rows = [r for r in report["records"] if r["horizon_days"] == h and r["model"] == report["model"]]
    name = _short(report["model"])
    c.label(.049, .944, t("历史预测回测    /    ", "Forecast audit    /    ") + name, 16.5, INK, True)
    c.label(.955, .942, t("参考日期   ", "Reference dates   ") + report["first_reference"] +
            "   –   " + report["last_reference"], 9.5, MUTED, right=True)
    c.label(.049, .853, t(f"提前 {h} 天的预测与观测", f"Forecasts and observations at +{h} days"),
            12, INK, True)
    x = [date.fromisoformat(r["target_date"]).toordinal() for r in rows]
    dates = [r["target_date"] for r in rows]
    ax = c.fig.add_axes([.097, .477, .848, .313])
    obs = [r["observed"] for r in rows]
    med = [r["median"] for r in rows]
    legend = [
        Line2D([], [], c=INK, marker="o", lw=0, markersize=5, label=t("实际值", "Observed")),
        Line2D([], [], c=MODEL, lw=2.2, label=t("预测中位数", "Median")),
    ]
    if bands:
        legend += [
            Patch(color="#c8e5e0", label=t("95% 预测区间", "95% interval")),
            Line2D([], [], c=ALERT, marker="o", lw=0, markersize=5, label=t("区间外", "Outside")),
        ]
    c.legend(legend, (.958, .85))
    # Do not draw an unobserved forecast across a missing week.
    gap = min((b - a for a, b in zip(x, x[1:])), default=1)
    starts = [0] + [j for j in range(1, len(x)) if x[j] - x[j-1] > 1.5 * gap] + [len(x)]
    for a, b in zip(starts, starts[1:]):
        if bands:
            lo, hi = [[r[k] for r in rows[a:b]] for k in ("lo95", "hi95")]
            ax.fill_between(x[a:b], lo, hi, color="#c8e5e0", lw=0)
            if b - a == 1:
                ax.vlines(x[a], lo[0], hi[0], color="#c8e5e0", lw=5)
        ax.plot(x[a:b], med[a:b], lw=2, c=MODEL, marker="." if b-a == 1 else None, markersize=9)
    colors = [ALERT if bands and not r["lo95"] <= r["observed"] <= r["hi95"] else INK for r in rows]
    ax.scatter(x, obs, c=colors, edgecolors="white", lw=.7, s=35 if len(x) <= 90 else 10, zorder=4)
    margin = max(1, (x[-1] - x[0]) * .016)
    ax.set_xlim(x[0] - margin, x[-1] + margin)
    ax.set_ylim(bottom=0)
    _axis(ax)
    ticks = [0]
    for j in range(1, len(x) - 1):
        if min(x[j] - x[ticks[-1]], x[-1] - x[j]) >= (x[-1] - x[0]) * .115:
            ticks.append(j)
    if len(x) > 1:
        ticks.append(len(x)-1)
    ax.set_xticks([x[j] for j in ticks], [dates[j] for j in ticks])
    cols = [.061, .218, .365, .494, .638, .79, .937]
    colnames = [t("提前天数", "Lead"), t("批次", "Cases"), "MAE", t("平均偏差", "Bias"),
                t("95% 覆盖", "95% covered") if bands else "RMSE",
                "WIS" if bands else t("低估次数", "Under"),
                t("相对基线改善", "Skill vs base")]
    for j, (p, s) in enumerate(zip(cols, colnames)):
        c.label(p, .358, s, 10, MUTED, True, j != 0)
    display = groups if len(groups) <= 4 else groups[:3] + [longest]
    for i, g in enumerate(display):
        y = .300 - .054 * i
        a = g["model"]
        skill = g.get("paired", {}).get("skill")
        if g is longest or i % 2 == 0:
            c.stripe(.048, y, .904, highlight=g is longest)
        cells = [f"+{g['days']} d", str(g["n"]), _number(a["mae"]), _number(a["bias"]),
                 f"{a['intervals']['95']['covered']}/{g['n']}" if bands else _number(a["rmse"]),
                 _number(a["wis"]) if bands else str(a["under"]),
                 "—" if skill is None else f"{skill:+.1%}"]
        for j, (p, s) in enumerate(zip(cols, cells)):
            c.label(p, y, s, 10.4, MODEL if g is longest else INK, g is longest, j != 0)
    base = _short(report["baseline"]) if report["baseline"] else t("未提供", "none")
    c.label(.049, .079, t(f"基线为 {base}。改善按平均 {loss.upper()} 计算，正值表示误差更低。负偏差表示平均低估。",
                          f"Baseline: {base}. Positive skill means lower mean {loss.upper()}. Negative bias means average underprediction."),
            9.5, MUTED)
    footer = t("横轴为目标日期。各批次可能相关，覆盖次数只描述这段历史样本。",
               "Dates refer to targets. Forecasts can overlap. Coverage describes this sample only.")
    if len(groups) > 4:
        footer += t("   表中仅列前三档和最远一档。", "   First three and longest leads shown.")
    c.label(.049, .039, footer, 9.5, MUTED)


def _model(c, report):
    t = c.t
    train = report["train_days"]
    records = report["records"]
    folds = report["windows"]
    held = report["test"]
    c.label(.048, .941, report["model"] + t("    /    预测与参数可靠性", "    /    Reliability audit"),
            17, INK, True)
    c.label(.953, .942, t(f"历史验证中有 {report['wins']}/{len(folds)} 轮胜过两条基线",
                          f"Beat both baselines in {report['wins']}/{len(folds)} validation windows"),
            10, MUTED, right=True)
    c.label(.048, .842, t("留出期检验", "Final holdout"), 11.5, INK, True)
    c.label(.55, .842, t("训练残差    /    拟合值减观测值", "Training residuals    /    Fit minus observed"),
            11.5, INK, True)
    left = c.fig.add_axes([.093, .542, .365, .235])
    right = c.fig.add_axes([.602, .542, .344, .235])
    test = [r for r in records if r["split"] == "test"]
    days = [r["day"] for r in test]
    left.plot(days, [r["predicted"] for r in test], c=MODEL, lw=2.2, marker=".", label=report["model"])
    left.scatter(days, [r["observed"] for r in test], color=INK, s=26, lw=.5, edgecolors="white",
                 zorder=5, label=t("观测值", "Observed"))
    left.plot(days, [r["last"] for r in test], color=ALERT, lw=1.7, ls="--",
              marker="_" if len(days) == 1 else None, label=t("末值", "Last value"))
    left.set_xlim(train - .25, days[-1] + .25)
    if left.get_ylim()[0] < 0:
        left.set_ylim(bottom=0)
    _axis(left)
    c.legend(left.get_lines()[:1] + list(left.collections) + left.get_lines()[1:], (.47, .841))
    residual = report["train_residual"]
    r = residual["values"]
    right.axhline(0, color="#708796", lw=.9)
    right.plot(range(1, train), r, color=INK, lw=1.1)
    right.fill_between(range(1, train), r, 0, color="#c8e5e0")
    _axis(right)
    c.label(.048, .446, t("横轴为天数，纵轴为人数", "Day index and count"), 9, MUTED)
    c.label(.55, .446, t("残差自相关   ", "Residual autocorrelation   ") +
            "lag 1  " + _number(residual["acf1"]) + "      lag 7  " + _number(residual["acf7"]), 9, MUTED)
    c.label(.048, .362, t("两段误差对照    /    RMSE", "RMSE by period"), 11.5, INK, True)
    c.label(.55, .362, t("参数变化与替代拟合", "Rate ranges and alternative fits"), 11.5, INK, True)
    c.label(.316, .3, t("历史验证", "Validation"), 10, MUTED, True, True)
    c.label(.455, .3, t("最终留出", "Holdout"), 10, MUTED, True, True)
    for j, (k, title) in enumerate((("model", report["model"]), ("last_value", t("沿用末值", "Last value")),
                                    ("weekly", t("重复上周", "Repeat week")))):
        y = .243 - .052 * j
        c.stripe(.048, y, .42, .046, j == 0)
        c.label(.062, y, title, 10.5, MODEL if not j else INK, not j)
        for p, sample in ((.316, report["validation"]), (.455, held)):
            c.label(p, y, _number(sample[k]["rmse"]), 10, INK, not j, True)
    c.label(.73, .3, t("最终估计", "Final fit"), 9.5, MUTED, True, True)
    c.label(.94, .3, t("历次估计范围", "Range across fits"), 9.5, MUTED, True, True)
    for j, (rate, info) in enumerate(report["rate_range"].items()):
        y = .243 - .052 * j
        flagged = rate in report["profile"]["comparable_rates"]
        c.label(.555, y, rate + ("  *" if flagged else ""), 10, ALERT if flagged else INK, True)
        c.label(.73, y, f"{info['final']:.4f}", 10, INK, right=True)
        c.label(.94, y, f"{info['min']:.4f} – {info['max']:.4f}", 10, INK, right=True)
    c.label(.048, .032, t("* 表示改变该参数后重估其余参数，仍有训练 RMSE 增幅不超过 5% 的解。估计范围仅描述历史变化。",
                          "* A tested alternative stays within 5% of training RMSE after refitting. Ranges describe past fits only."), 9.5, MUTED)


def audit_plot(report: dict, zh: bool = False) -> bytes:
    with _RENDER:
        canvas = Canvas(zh)
        if "horizons" in report:
            _archive(canvas, report)
        else:
            _model(canvas, report)
        return canvas.finish()
