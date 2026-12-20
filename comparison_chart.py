"""Validation leaderboard and final holdout detail. Uses a static PNG backend."""
from io import BytesIO

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from matplotlib.ticker import MaxNLocator, StrMethodFormatter

from chart import FLAT, INK, MODEL, MUTED, _RENDER
from validation import BASE, paths


def score_text(value: float) -> str:
    if value >= 1e5:
        return f"{value:.2e}"
    if 0 < value < 0.005:
        return "<0.01"
    return f"{value:,.2f}"


def comparison_plot(report: dict, zh: bool = False) -> bytes:
    with _RENDER:
        return _draw(report, zh)


def _draw(report: dict, zh: bool) -> bytes:
    def local(cn, en):
        return cn if zh else en

    def name(k):
        return local("沿用末值", "Last value") if k == BASE else k

    font = "Microsoft YaHei" if zh else "DejaVu Sans"
    chosen, rows = report["selected"], report["results"]
    obs, cut = report["observed"], report["train_days"]
    end, horizon = len(obs) - 1, report["holdout_days"]
    nfold = len(report["windows"])
    fig = Figure(figsize=(12, 7.1), dpi=145, facecolor="white")
    FigureCanvasAgg(fig)

    def label(x, y, text, size=10, color=INK, bold=False, ha="left"):
        fig.text(x, y, text, va="center", ha=ha, fontsize=size, color=color, family=font,
                 weight="bold" if bold else "normal")

    label(.046, .943, local("滚动验证选出 ", "Validation pick   ") + name(chosen), 17, INK, True)
    label(.956, .943, local(f"{nfold} 轮验证，每轮 {horizon} 天    /    最后 {horizon} 天单独检验",
                             f"{nfold} validation windows of {horizon} days    /    {horizon} final test days"),
          10, MUTED, ha="right")
    left = fig.add_axes([.081, .51, .47, .286])
    right = fig.add_axes([.650, .51, .301, .286])
    label(.046, .849, local("全程观测与拟合（人）", "Active count over time"), 11.5, INK, True)
    label(.610, .849, local(f"留出期放大   /   第 {cut}–{end} 天", f"Test detail   /   Days {cut}–{end}"),
          11.5, INK, True)
    line = None if chosen == BASE else paths(report, chosen)["I"]
    for ax, start in [(left, 0), (right, cut - 1)]:
        if ax is left:
            ax.axvspan(cut - .5, end + .8, color="#eaf2f8", zorder=0)
            ax.axvline(cut - .5, color="#95a9bb", ls=":", lw=1)
        else:
            ax.axvspan(start - max(.13, horizon * .025), cut - .5, color="#f0f3f5", zorder=0)
        if line:
            ax.plot(range(start, end + 1), line[start:], lw=2.3, color=MODEL)
        ax.plot([cut - 1, end], [obs[cut - 1]] * 2, ls="--", color=FLAT, lw=1.8)
        ax.scatter(range(start, end + 1), obs[start:], s=14 if ax is left else 25,
                   color=INK, edgecolors="white", linewidths=.45, zorder=5)
        pad = .7 if ax is left else max(.13, horizon * .025)
        ax.set_xlim(start - pad, end + pad)
        if ax is left:
            ax.set_ylim(bottom=0)
        elif ax.get_ylim()[0] < 0:
            ax.set_ylim(bottom=0)
        ax.spines[:].set_visible(False)
        ax.tick_params(colors=MUTED, labelsize=9, length=0, pad=6)
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#dce4e8", lw=.65)
        ax.yaxis.set_major_locator(MaxNLocator(5, integer=True))
        if ax.get_ylim()[1] >= 100000:
            ax.ticklabel_format(axis="y", style="sci", scilimits=(0, 0), useOffset=False)
        else:
            ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
        if ax is left:
            ax.xaxis.set_major_locator(MaxNLocator(6, integer=True))
        else:
            ticks = min(5, horizon)
            ax.set_xticks([cut + round((end - cut) * j / max(1, ticks - 1)) for j in range(ticks)])

    legend = [Line2D([], [], color=INK, marker="o", lw=0, ms=5, label=local("观测值", "Observed"))]
    if line:
        legend.append(Line2D([], [], color=MODEL, lw=2.3, label=chosen))
    legend.append(Line2D([], [], color=FLAT, lw=2, ls="--", label=name(BASE)))
    fig.legend(handles=legend, frameon=False, ncol=3, loc="center",
               bbox_to_anchor=(.397, .849), columnspacing=1.3, handlelength=1.7,
               prop={"family": font, "size": 9.5})

    ordered = sorted(rows, key=lambda k: rows[k]["validation"]["rmse"])
    folds = [local(f"第 {w['start']}–{w['end']} 天", f"Days {w['start']}–{w['end']}") for w in report["windows"]]
    cols = [.485 - .124 * (nfold - j - 1) for j in range(nfold)] + [.635, .79, .944]
    headers = folds + [local("验证 RMSE", "CV RMSE"), local("留出 RMSE", "Test RMSE"), local("留出 MAE", "Test MAE")]
    label(.055, .403, local("候选方法", "Method"), 10, MUTED, True)
    for x, title in zip(cols, headers, strict=True):
        label(x, .403, title, 9.8, MUTED, True, "right")
    for j, k in enumerate(ordered):
        y = .346 - j * .058
        pick = k == chosen
        if pick or j % 2 == 0:
            fig.add_artist(Rectangle((.043, y - .026), .918, .052, transform=fig.transFigure,
                                     fc="#dcf3ef" if pick else "#f5f8fa", lw=0, zorder=0))
        color = MODEL if pick else INK
        label(.055, y, name(k), 10.5, color, pick)
        entry = rows[k]
        data = [f["rmse"] for f in entry["folds"]] + [
            entry["validation"]["rmse"], entry["test"]["rmse"], entry["test"]["mae"]]
        for col, val in zip(cols, data, strict=True):
            label(col, y, score_text(val), 10.3, color, pick, "right")
    label(.046, .046, local("各轮列显示 RMSE，单位为人，越小越好。绿色行在查看留出期前选定。横轴为天数。",
                              "Windows show RMSE in people. Lower is better. The highlighted row was chosen before testing. Time is in days."),
          9.2, MUTED)
    buf = BytesIO()
    fig.savefig(buf, format="png")
    fig.clear()
    return buf.getvalue()
