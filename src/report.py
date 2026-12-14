"""One static, dependency-free HTML report per exchange (ranked table, sentiment bars, price charts)."""
import html
import math

import pandas as pd

CSS = """
:root{--bg:#fff;--fg:#1a1a1a;--mut:#666;--line:#ddd;--card:#f6f6f7;--up:#1a8f4c;--dn:#c8372d;--ne:#8a8a8a;--warn:#fff3cd;--warnfg:#664d03}
@media(prefers-color-scheme:dark){:root{--bg:#121212;--fg:#eee;--mut:#aaa;--line:#333;--card:#1c1c1e;--up:#4cc77f;--dn:#ff6b60;--ne:#999;--warn:#4a3b00;--warnfg:#ffe08a}}
body{font:15px/1.45 system-ui,sans-serif;background:var(--bg);color:var(--fg);margin:0;padding:12px;max-width:1100px;margin-inline:auto}
h1{font-size:1.3rem;margin:.2rem 0}h2{font-size:1.05rem;margin:1.4rem 0 .5rem}
.banner{background:var(--warn);color:var(--warnfg);padding:10px 12px;border-radius:8px;font-weight:600;margin:8px 0}
.mut{color:var(--mut);font-size:.85rem}.wrap{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:.85rem}th,td{padding:6px 8px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}
th{cursor:pointer;color:var(--mut);position:sticky;top:0;background:var(--bg)}td:first-child,th:first-child,td.l,th.l{text-align:left}
.up{color:var(--up)}.down{color:var(--dn)}.neutral{color:var(--ne)}
.bar{position:relative;width:110px;height:10px;background:var(--card);border-radius:5px;display:inline-block;vertical-align:middle}
.bar i{position:absolute;top:0;height:10px;border-radius:5px}.bar b{position:absolute;left:50%;top:-2px;width:1px;height:14px;background:var(--mut)}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:10px}
.card{background:var(--card);border-radius:10px;padding:10px}.card h3{margin:0 0 4px;font-size:.95rem}
svg{width:100%;height:auto}svg text{fill:var(--mut);font-size:10px}
"""
JS = """document.querySelectorAll('th').forEach((th,i)=>th.onclick=()=>{const t=th.closest('table'),b=t.tBodies[0],
d=th.dataset.d=th.dataset.d==='1'?'-1':'1';[...b.rows].sort((x,y)=>{const a=x.cells[i].dataset.v??x.cells[i].textContent,
c=y.cells[i].dataset.v??y.cells[i].textContent,n=parseFloat(a)-parseFloat(c);return d*(isNaN(n)?String(a).localeCompare(c):n)}).forEach(r=>b.appendChild(r))});"""


def _e(x):
    return html.escape(str(x))


def _f(x, nd=2):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "–"
    return f"{x:,.{nd}f}"


def _bar(score):
    if score is None or (isinstance(score, float) and math.isnan(score)):
        return "–"
    w = abs(score) * 50
    left, col = (50, "var(--up)") if score >= 0 else (50 - w, "var(--dn)")
    return f'<span class="bar"><b></b><i style="left:{left}%;width:{w}%;background:{col}"></i></span> {score:+.2f}'


def _chart(px, row, n=90):
    px = px.sort_values("date").tail(n)
    vals = list(px["close"]) + [v for v in (row["support_20d"], row["resistance_20d"], row.get("pred_price")) if v]
    lo, hi = min(vals), max(vals)
    W, H, pad = 320, 130, 4
    sx = lambda i: pad + i * (W - 2 * pad) / max(len(px) - 1, 1)
    sy = lambda v: H - pad - (v - lo) / (hi - lo or 1) * (H - 2 * pad)
    pts = " ".join(f"{sx(i):.1f},{sy(v):.1f}" for i, v in enumerate(px["close"]))
    g = f'<polyline points="{pts}" fill="none" stroke="currentColor" stroke-width="1.5"/>'
    for v, c, lab in ((row["resistance_20d"], "var(--dn)", "R"), (row["support_20d"], "var(--up)", "S")):
        g += f'<line x1="0" x2="{W}" y1="{sy(v):.1f}" y2="{sy(v):.1f}" stroke="{c}" stroke-dasharray="4 3"/><text x="2" y="{sy(v)-2:.1f}">{lab} {_f(v)}</text>'
    if row.get("pred_price"):
        g += f'<circle cx="{W-pad}" cy="{sy(row["pred_price"]):.1f}" r="3.5" fill="var(--mut)"/>'
    return f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="price chart {_e(row["ticker"])}">{g}</svg>'


def render(ex_key, ex_cfg, rows, prices, model_out, stats, sample, asof, out_path):
    rank = {"up": 2, "neutral": 1, "down": 0}
    rows = sorted(rows, key=lambda r: (-r["mentions"], -(r["sentiment"] if r["sentiment"] is not None else -9),
                                       -rank.get(r["direction"], 1)))
    cur = ex_cfg["currency"]
    h = [f"<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
         f"<title>{_e(ex_cfg['label'])} sentiment report{' (SAMPLE DATA)' if sample else ''}</title><style>{CSS}</style><body>"]
    h.append(f"<h1>{_e(ex_cfg['label'])}: sentiment &amp; next-day outlook</h1>")
    if sample:
        h.append("<div class=banner>SAMPLE DATA: synthetic prices and posts. Not live, not market data.</div>")
    h.append(f"<p class=mut>As of last bar {_e(asof)}. Sorted by social mentions, then sentiment score, then direction. "
             "Click a header to re-sort. Not investment advice.</p>")
    h.append("<div class=wrap><table><thead><tr><th class=l>Ticker</th><th class=l>Asset</th><th>Price ("
             f"{_e(cur)})</th><th>Mentions</th><th>News</th><th>Sentiment</th><th class=l>Direction</th><th class=l>Position</th>"
             "<th>Support</th><th>Resistance</th><th>Crowd S / R</th><th>n+1 price</th><th class=l>n+1 dir</th></tr></thead><tbody>")
    for r in rows:
        s = r["sentiment"]
        h.append(
            f"<tr><td>{_e(r['ticker'])}</td><td class=l>{_e(r['name'])}</td><td>{_f(r['price'])}</td>"
            f"<td>{r['mentions']}</td><td>{r['news_n']}</td><td data-v='{s if s is not None else -9}'>{_bar(s)}</td>"
            f"<td class='l {r['direction']}' data-v='{rank.get(r['direction'],1)}'>{_e(r['direction'])}</td>"
            f"<td class=l>{_e(r['position'])}</td><td>{_f(r['support_20d'])}</td><td>{_f(r['resistance_20d'])}</td>"
            f"<td>{_f(r['crowd_support'])} ({_e(r['sup_cmp'])}) / {_f(r['crowd_resistance'])} ({_e(r['res_cmp'])})</td>"
            f"<td>{_f(r['pred_price'])}</td><td class='l {r['pred_dir'] or 'neutral'}'>{_e(r['pred_dir'] or '–')}</td></tr>")
    h.append("</tbody></table></div>")
    h.append("<p class=mut>Support/resistance = rolling 20-day low/high; pivot S1/R1 are in the JSON output. "
             "Crowd S/R = median of price levels posts mention, compared with the computed level. "
             "Position = majority of posts that state one. n+1 = next trading day.</p>")
    h.append("<h2>Price charts (90 days; dashed = support/resistance, dot = n+1 prediction)</h2><div class=grid>")
    for r in rows:
        px = prices[prices.ticker == r["ticker"]]
        h.append(f"<div class=card><h3>{_e(r['ticker'])} {_e(r['name'])}</h3>{_chart(px, r)}</div>")
    h.append("</div><h2>Social posts collected per source</h2><p class=mut>")
    h.append(" · ".join(f"{_e(k)}: {v}" for k, v in stats.items()) or "none")
    h.append("</p><h2>Walk-forward validation (out of sample)</h2>")
    h.append(validation_html(model_out))
    h.append(f"<script>{JS}</script></body></html>")
    out_path.write_text("".join(h), encoding="utf-8")


def validation_html(m):
    i = m["info"]
    if not m["metrics"]:
        return f"<p>{_e(m['verdict'])}</p>"
    t = ["<div class=wrap><table><thead><tr><th class=l>Sample</th><th class=l>Method</th><th>n</th><th>MAE (return, pp)</th>"
         "<th>Directional accuracy (95% CI)</th></tr></thead><tbody>"]
    for r in m["metrics"]:
        acc = "n/a" if pd.isna(r["dir_acc"]) else f"{r['dir_acc']:.1%} ({r['dir_lo']:.1%}–{r['dir_hi']:.1%})"
        t.append(f"<tr><td class=l>{_e(r['sample'])}</td><td class=l>{_e(r['method'])}</td><td>{r['n']}</td>"
                 f"<td>{r['mae_pct']:.3f}</td><td>{acc}</td></tr>")
    t.append("</tbody></table></div>")
    t.append(f"<p class=mut>Expanding-window walk-forward, {i['test_days']} test days ({_e(i['from'])} to {_e(i['to'])}), "
             f"{i['rows']} ticker-days, {i['social_rows']} with social posts. Share of up days: {i['up_rate']:.1%}. "
             "MAE in return points equals the n+1 price error as % of price.</p>")
    t.append(f"<p><b>{_e(m['verdict'])}</b></p>")
    return "".join(t)


def validation_md(ex_key, m, sample):
    i = m["info"]
    lines = [f"### {ex_key}{' (SAMPLE DATA)' if sample else ''}", "",
             "| Sample | Method | n | MAE (return, pp) | Directional accuracy (95% CI) |", "|---|---|---|---|---|"]
    for r in m["metrics"]:
        acc = "n/a" if pd.isna(r["dir_acc"]) else f"{r['dir_acc']:.1%} ({r['dir_lo']:.1%}–{r['dir_hi']:.1%})"
        lines.append(f"| {r['sample']} | {r['method']} | {r['n']} | {r['mae_pct']:.3f} | {acc} |")
    if m["metrics"]:
        lines += ["", f"{i['test_days']} test days ({i['from']} to {i['to']}), {i['rows']} ticker-days, "
                      f"{i['social_rows']} with social posts; share of up days {i['up_rate']:.1%}.", ""]
    lines += [f"**Verdict:** {m['verdict']}", ""]
    return "\n".join(lines)
