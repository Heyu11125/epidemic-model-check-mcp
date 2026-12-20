"""Build a portable Chinese evidence report. No network, scripts or remote assets."""
from base64 import b64encode
from html import escape

CSS = """
*{box-sizing:border-box}body{margin:0;background:#f4f7f8;color:#173347;font:16px/1.75 "Segoe UI","Microsoft YaHei",sans-serif;
font-variant-numeric:tabular-nums}main{max-width:1050px;margin:auto;padding:48px 26px 72px}h1,h2,h3,p{margin:0 0 12px}
h1{font-size:clamp(26px,4vw,40px);line-height:1.35;letter-spacing:-.02em}h2{font-size:24px;line-height:1.45}
h3{margin-top:26px;font-size:18px}small{font-size:12px;letter-spacing:.12em;font-weight:700;color:#007268}
nav{display:flex;flex-wrap:wrap;gap:9px;margin:16px 0}a{color:#00675f;text-underline-offset:3px}
nav a{border:1px solid #b1d5d1;background:white;border-radius:6px;padding:5px 12px;text-decoration:none;font-size:14px}
nav a:hover,summary:hover{background:#e3f4f1}section{background:white;padding:32px 34px;border-radius:12px;margin-top:24px;
border:1px solid #d9e4e8}img{width:100%;display:block;margin:18px auto 20px}strong{color:#006b64}
aside{padding:14px 17px;background:#e9f5f2;border-left:3px solid #098278;margin:18px 0}
.note,footer{color:#526979;font-size:14px}.scroll{overflow:auto;margin:14px 0 16px}
table{border-collapse:collapse;width:100%;font-size:14px;white-space:nowrap;text-align:right}
th,td{padding:9px 12px;border-bottom:1px solid #e3ecef}th{background:#edf4f6;color:#385163;font-weight:600}
td:first-child,th:first-child{text-align:left}tbody tr:hover{background:#f0f9f7}
summary{cursor:pointer;color:#00675f;font-weight:600;padding:8px 0}details{border-top:1px solid #dce7e9;margin-top:12px}
footer{margin-top:24px}section,details{scroll-margin:20px}code{overflow-wrap:anywhere}
@media(max-width:720px){main{padding:22px 12px}section{padding:18px 14px}h2{font-size:20px}th,td{padding:7px}}
@media print{body{background:white}nav{display:none}section{break-before:page;border:none;padding:0}img,tr{break-inside:avoid}}
"""


def table(headers, rows):
    def cells(values, cell):
        return "".join(f"<{cell}>{escape(str(v))}</{cell}>" for v in values)
    body = "".join("<tr>" + cells(values, "td") + "</tr>" for values in rows)
    return '<div class="scroll"><table><thead><tr>' + cells(headers, "th") + \
        "</tr></thead><tbody>" + body + "</tbody></table></div>"


def number(x):
    return "—" if x is None else f"{x:,.2f}"


def pct(x):
    return "—" if x is None else f"{x:+.1%}"


def _archive(r):
    loss = r["loss"]
    gs = r["horizons"]
    longest = gs[-1]
    m = longest["model"]
    text = f"提前 {longest['days']} 天，共 {longest['n']} 批。"
    if r["baseline"]:
        text += (f"相对 {escape(r['baseline'])}，平均 {loss.upper()} 改善"
                 f" <strong>{pct(longest['paired']['skill'])}</strong>。")
    if loss == "wis":
        q = m["intervals"]["95"]
        text += (f"标称 95% 的区间覆盖 <strong>{q['covered']}/{longest['n']}（{q['coverage']:.1%}）</strong>。"
                 f"实际值高于上限 {q['above_upper']} 次，低于下限 {q['below_lower']} 次。")
    detail = "<h3>预测提前量与误差</h3>" + table(
        ["提前天数", "批次", "MAE", "RMSE", "平均偏差", "模型 " + loss.upper(),
         "基线 " + loss.upper(), "相对改善", "最高损失日"],
        [[g["days"], g["n"], number(g["model"]["mae"]), number(g["model"]["rmse"]),
          number(g["model"]["bias"]), number(g["model"][loss]), number(g.get("baseline", {}).get(loss)),
          pct(g.get("paired", {}).get("skill")), g["worst_target"]] for g in gs])
    detail += ('<p class="note">偏差按预测中位数减实际值计算，负数表示平均低估。正改善表示相对基线的平均损失更低。'
               '未提供基线或基线损失为零时不计算相对改善。各批次的目标可能重叠。</p>')
    if loss == "wis":
        counts = [[g["days"], p + "%", f"{v['covered']}/{g['n']}", f"{v['coverage']:.1%}",
                   v["above_upper"], v["below_lower"], number(v["mean_width"])]
                  for g in gs for p, v in g["model"]["intervals"].items()]
        detail += "<h3>预测区间覆盖与宽度</h3>" + table(
            ["提前天数", "标称水平", "覆盖次数", "覆盖率", "实际高于上限", "实际低于下限", "平均宽度"], counts)
        detail += ('<p class="note">宽区间通常更容易覆盖观测。加权区间得分 WIS 同时惩罚宽度与漏出区间的距离，'
                   '分数越低越好。这里使用中位数及 50%、80%、95% 三档中心区间。覆盖率只描述本批历史记录。</p>')
        misses = [[p["reference_date"], p["target_date"], p["horizon_days"], number(p["observed"]),
                   number(p["median"]), number(p["lo95"]), number(p["hi95"])]
                  for p in r["records"] if p["model"] == r["model"] and not p["lo95"] <= p["observed"] <= p["hi95"]]
        if misses:
            detail += f"<details><summary>逐条核对 {len(misses)} 次落在 95% 区间外的观测</summary>" + table(
                ["参考日期", "目标日期", "提前天数", "实际值", "中位数", "下限", "上限"], misses) + "</details>"
    if r["baseline"]:
        rows = []
        for g in gs:
            x = g["paired"]
            d = x["delete_four"]
            span = f"{number(d['min_delta'])} 至 {number(d['max_delta'])}" if d else "样本不足"
            reversal = ("出现反转" if d["reversal"] else "未出现反转") if d else "—"
            rows.append([g["days"], x["wins"], x["ties"], g["n"] - x["wins"] - x["ties"], span, reversal])
        detail += "<details><summary>去掉连续四批记录后，表现排名会改变吗？</summary>" + table(
            ["提前天数", "胜", "平", "负", "平均损失差的变化范围", "排序"], rows)
        detail += ('<p class="note">按参考日期排序，同步去掉连续四个批次，逐个位置重算模型减基线的平均损失。'
                   '负数表示模型更好。至少需要 12 批，批次间可能有缺周。这只是敏感性检查，不能充当置信区间。</p></details>')
    return text, detail


def _model(r):
    held, folds = r["test"], r["windows"]
    profile, res = r["profile"], r["train_residual"]
    text = (f"用前 {r['train_days']} 天拟合，最后 {r['holdout_days']} 天单独评分。留出期 RMSE 为 "
            f"<strong>{held['model']['rmse']:,.2f} 人</strong>，"
            + ("低于两条基线。" if held["beats_both"] else "未同时胜过两条基线。"))
    near = [p for p in profile["probes"] if p.get("comparable")]
    if near:
        text += ("改变 <strong>" + "、".join(profile["comparable_rates"]) +
                 "</strong> 并重估其余参数，仍能得到近似拟合。"
                 f"这些替代解与原推算在留出期内最多相差 {max(p['max_path_gap'] for p in near):,.2f} 人。")
    else:
        text += "有限网格内未找到接近的替代解，仍无法证明参数唯一。"
    detail = ("<h3>各时间段的表现</h3>" + table(
        ["阶段", "天数索引", "模型 RMSE", "末值 RMSE", "上周 RMSE", "平均偏差", "低估天数"],
        [["留出" if w is held else "验证", f"{w['start']}–{w['end']}",
          number(w["model"]["rmse"]), number(w["last_value"]["rmse"]), number(w["weekly"]["rmse"]),
          number(w["model"]["bias"]), w["model"]["under"]] for w in folds + [held]]))
    detail += ('<p class="note">每轮仅用该段开始前的数据重新拟合。两条基线分别沿用最后观测值、循环重复最后七天。'
               '误差按预测减观测计算，负偏差表示平均低估。历史验证与最终留出分开计分。</p>')
    if len(folds) < 5:
        detail += '<p class="note">历史窗口少于 5 个，逐提前量比较的样本较少，不能据此认定表现稳定。</p>'
    detail += "<details><summary>按预测提前量查看历史误差</summary>" + table(
        ["提前天数", "样本数", "模型 RMSE", "末值 RMSE", "上周 RMSE", "MAE", "平均偏差"],
        [[g["lead"], g["n"], number(g["model"]["rmse"]), number(g["last_value"]["rmse"]),
          number(g["weekly"]["rmse"]), number(g["model"]["mae"]), number(g["model"]["bias"])]
         for g in r["by_lead"]]) + "</details>"
    detail += (f"<h3>残差是否持续偏向一侧？</h3><p>排除作为初值的第 0 天，训练残差平均为 {number(res['bias'])} 人。"
               f"最长连续低估 {res['longest_run']['under']} 天，连续高估 {res['longest_run']['over']} 天。"
               f"滞后 1 天与 7 天的自相关分别为 {number(res['acf1'])} 和 {number(res['acf7'])}。"
               "这些统计量描述误差的时间结构，无法单独说明原因。</p>")
    if any(abs(res[k] or 0) >= .4 for k in ("acf1", "acf7")):
        detail += "<p><strong>残差存在较强的时间相关信号。</strong>可复查观测口径、周期性和模型结构。</p>"
    warning_count = sum(bool(w["fit_warnings"]) for w in folds)
    keys = list(r["fit"]["rates"])
    detail += (f"<h3>参数估计是否稳定？</h3><p>{warning_count} 个历史窗口出现参数边界或求解提示，"
               f"最终拟合的雅可比矩阵条件数为 {number(r['fit']['jacobian_condition'])}。"
               "条件数受参数尺度影响，不能作为唯一判据。</p>")
    detail += "<details><summary>逐轮估计与拟合警告</summary>" + table(
        ["训练天数", *keys, "诊断信息"],
        [[w["start"], *[f"{w['rates'][key]:.4f}" for key in keys], " ".join(w["fit_warnings"]) or "—"]
         for w in folds + [held]]) + "</details>"
    detail += (f"<p>原训练 RMSE 为 {profile['train_rmse']:.3f} 人。一次只固定一个自由参数的替代值，"
               "再拟合其他自由参数。训练 RMSE 增幅不超过 5% 时记为接近。轨迹差只比较两组推算，不使用留出期实际值。</p>")
    detail += "<details open><summary>参数变化与替代解</summary>" + table(
        ["参数", "原估计", "替代值", "训练 RMSE", "接近原拟合", "最大轨迹差（人）"],
        [[p["rate"], f"{p['original']:.4f}", f"{p['trial']:.4f}", number(p.get("train_rmse")),
          "求解失败" if "error" in p else ("是" if p["comparable"] else "否"),
          number(p.get("max_path_gap"))] for p in profile["probes"]]) + "</details>"
    detail += ('<p class="note">5% 是便于排查的容差。网格检查不提供统计置信区间，'
               '也没有覆盖初值误差、漏报和报告延迟。估计依赖输入的初始状态和固定参数。</p>')
    return text, detail


def page(title, intro, sections, footer="", interpretations=()):
    """sections contain trusted headings, a computed report and an in-memory PNG."""
    links, body = [], []
    for i, (heading, r, png) in enumerate(sections, 1):
        lead, below = _archive(r) if "horizons" in r else _model(r)
        anchor = f"a{i}"
        title_text = escape(heading)
        links.append(f'<a href="#{anchor}">{i:02d}　{title_text}</a>')
        image = b64encode(png).decode("ascii")
        interpretation = (f'<p>{escape(interpretations[i-1])}</p>' if interpretations else "")
        body.append(f'<section id="{anchor}"><small>分析 {i:02d}</small><h2>{title_text}</h2>'
                    f'<aside>{lead}</aside>{interpretation}<img alt="{title_text} 结果图" src="data:image/png;base64,{image}">'
                    f'{below}</section>')
    nav = "<nav>" + "".join(links) + "</nav>" if len(links) > 1 else ""
    return ('<!doctype html><html lang="zh-CN"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{escape(title)}</title><style>{CSS}</style><body><main>'
            '<small>SIR CHECK MCP　 /　 0.3</small>'
            f'<h1>{escape(title)}</h1><p>{escape(intro)}</p>{nav}{"".join(body)}'
            f'<footer>{footer}<p>本地回顾性评估，仅供教学与方法检验。结果不能直接用于医疗或公共卫生决策。</p>'
            '</footer></main></body></html>')
