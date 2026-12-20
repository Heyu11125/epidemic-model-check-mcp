"""Render the same report for MCP clients and local use. No GUI required."""
from io import BytesIO
from threading import Lock

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator, StrMethodFormatter

INK, MUTED, MODEL, FLAT = "#172d42", "#52697a", "#007f78", "#bc511c"
_RENDER = Lock()


def plot(panels: list[tuple[str, dict]], zh: bool = False) -> bytes:
    with _RENDER:
        return _render(panels, zh)


def _render(panels: list[tuple[str, dict]], zh: bool) -> bytes:
    font = "Microsoft YaHei" if zh else "DejaVu Sans"
    labels = (["观测值", "SIR 模型", "沿用最后一天"] if zh
              else ["Observed", "SIR model", "Last value"])
    count = len(panels)
    fig = Figure(figsize=(6.25 * count, 4.9), dpi=150, facecolor="white")
    FigureCanvasAgg(fig)
    axlist = fig.subplots(1, count, squeeze=False, sharey=True)[0]
    fig.subplots_adjust(left=0.112 / count, right=1 - 0.045 / count,
                        top=0.70, bottom=0.235, wspace=0.155)
    legend = [
        Line2D([], [], marker="o", ms=5, color=INK, lw=0),
        Line2D([], [], color=MODEL, lw=2.5),
        Line2D([], [], color=FLAT, lw=2, ls="--"),
    ]
    fig.legend(legend, labels, loc="upper center", bbox_to_anchor=(0.5, 0.996),
               frameon=False, ncol=3, columnspacing=2, prop={"family": font, "size": 10})
    for ax, (title, r) in zip(axlist, panels, strict=True):
        cut = r["train_days"]
        obs = r["observed"]
        end = len(obs) - 1
        ax.axvspan(cut - 0.5, end + 0.6, color="#e8f0f5", zorder=0)
        ax.axvline(cut - 0.5, color="#9aafbf", ls=":", lw=1)
        ax.plot(r["sir"], color=MODEL, lw=2.4, zorder=3)
        ax.plot([cut - 1, end], [r["last_value"]] * 2, lw=1.9, color=FLAT, ls="--", zorder=4)
        ax.scatter(range(len(obs)), obs, color=INK, ec="white",
                   linewidths=0.45, s=21 if len(obs) < 90 else 11, zorder=5)
        ax.set_xlim(-0.6, end + 0.6)
        ax.set_ylim(bottom=0)
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#dce4e8", lw=0.65)
        ax.spines[:].set_visible(False)
        ax.tick_params(colors=MUTED, labelsize=9, length=0, pad=6)
        ax.yaxis.set_major_locator(MaxNLocator(5, integer=True))
        ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
        ax.xaxis.set_major_locator(MaxNLocator(6, integer=True))
        if end == 49:
            ax.set_xticks([0, 10, 20, 30, 40, 49])
        style = {"fontfamily": font, "transform": ax.transAxes}
        ax.text(0, 1.23, title, fontsize=14, weight="bold", color=INK, **style)
        context = (f"现存感染人数    /    阴影为留出的第 {cut}–{end} 天" if zh else
                   f"Active count    /    Shaded holdout: days {cut}–{end}")
        ax.text(0, 1.075, context, fontsize=9.5, color=MUTED, **style)
        ax.text(0, -0.26, "留出期 RMSE（人）" if zh else "HOLDOUT RMSE",
                fontsize=9, color=MUTED, weight="bold", **style)
        ax.text(0, -0.414, f"SIR   {r['holdout_rmse']:,.2f}", fontsize=12,
                color=MODEL, weight="bold", **style)
        ax.text(0.47, -0.414, f"{labels[2]}   {r['baseline_rmse']:,.2f}", fontsize=12,
                color=FLAT, weight="bold", **style)
    buf = BytesIO()
    fig.savefig(buf, format="png")
    fig.clear()
    return buf.getvalue()
