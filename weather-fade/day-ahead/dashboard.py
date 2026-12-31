"""Builds docs/weather-fade-day-ahead.html from results/baseline.json. Same look as the other pages."""
from __future__ import annotations

import json
import re

import config as C

STYLE_SOURCE = C.DOCS / "weather-fade.html"     # reuse the site's existing stylesheet


def _style() -> str:
    m = re.search(r"<style>.*?</style>", STYLE_SOURCE.read_text(), re.S) if STYLE_SOURCE.exists() else None
    return m.group(0) if m else "<style>body{font-family:system-ui;margin:24px}</style>"


def _money(x) -> str:
    cls = "pos" if x > 0 else "neg" if x < 0 else ""
    return f'<span class="{cls}">£{x:,.0f}</span>'


def _row(name, s) -> str:
    return (f"<tr><td>{name}</td><td>{_money(s['pnl_gbp'])}</td><td>{s['trades']:,}</td><td>{s['gbp_per_mwh']:+.2f}</td>"
            f"<td>{s['hit_rate']:.0%}</td><td>{s['sharpe']:+.2f}</td><td>{_money(s['max_drawdown_gbp'])}</td></tr>")


HEAD = "<tr><th></th><th>P&amp;L</th><th>Trades (hours)</th><th>£/MWh</th><th>Hit rate</th><th>Sharpe</th><th>Max drawdown</th></tr>"


def _leaderboard(fname="leaderboard.json", title="Variant comparison (rounds 1-2)", intro="") -> str:
    f = C.RESULTS / fname
    if not f.exists():
        return ""
    b = json.loads(f.read_text())
    rows = []
    for v in b["variants"]:
        if "train" not in v:
            rows.append(f"<tr><td>{v['name']}</td><td colspan='5'>{v['reason']}</td></tr>")
            continue
        badge = {"finalist": "green", "survivor": "amber", "cut": "red"}[v["status"]]
        ho = v.get("holdout")
        rows.append(f"<tr><td><b>{v['name']}</b><div class='muted'>{v['thesis']}</div></td>"
                    f"<td>{_money(v['train']['pnl_gbp'])}<div class='muted'>Sharpe {v['train']['sharpe']:+.2f}</div></td>"
                    f"<td>{_money(v['validation']['pnl_gbp'])}<div class='muted'>Sharpe {v['validation']['sharpe']:+.2f}, "
                    f"{v['validation']['trades']} h</div></td>"
                    f"<td>{_money(ho['pnl_gbp']) if ho else '<span class=muted>not run</span>'}</td>"
                    f"<td><span class='badge {badge}'>{v['status']}</span></td><td>{v['reason']}</td></tr>")
    luck = (f" Luck bar: after {b['trials']} trials, a validation Sharpe below {b['luck_bar']:.2f} is consistent with chance."
            if "luck_bar" in b else "")
    return (f"<section><h2>{title}</h2>{intro}<p>Variants of the strategy were built independently and scored "
            f"the same way (10 MW, £{C.COST_GBP_MWH:.0f}/MWh cost). Ranked by validation Sharpe. {b['rule']}{luck}</p>"
            "<table><tr><th>Variant</th><th>Train P&amp;L</th><th>Validation P&amp;L</th><th>Hold-out</th>"
            f"<th>Status</th><th>Reason</th></tr>{''.join(rows)}</table></section>")


R3_INTRO = ("<div class='finding'><b>Round 3</b> used only inputs available to the market before the auction: Elexon published "
            "wind and demand forecasts (latest vintage by 09:00 UK on D-1, from 2021), gas prices, the previous day's auction "
            "prices and recent intraday spreads. Two ridge models passed validation, below the luck bar, and both were profitable on "
            "the untouched Jul-Dec 2026 hold-out, mainly from selling day-ahead. <b>Limitation:</b> most hold-out profit came from a "
            "small number of tight days in late 2026, so live paper trading is required before the result can be relied on.</div>")


def _live() -> str:
    f = C.RESULTS / "live" / "summary.json"
    if not f.exists():
        return ""
    s = json.loads(f.read_text())
    cards, opens = [], []
    for name, m in s["models"].items():
        hit = f"{m['hit_rate']:.0%}" if m["hit_rate"] is not None else "n/a"
        cards.append(f"<tr><td><b>{name}</b></td><td>{_money(m['pnl_gbp'])}</td><td>{m['days_settled']}</td>"
                     f"<td>{m['hours_traded']}</td><td>{hit}</td><td>{len(m['open_positions'])}</td></tr>")
        opens += [f"<tr><td>{name}</td><td>{o['hour_uk']}</td><td>{o['side']}</td><td>{o['da']:.2f}</td></tr>"
                  for o in m["open_positions"][:24]]
    return (f"<section><h2>Live paper trading</h2><p>Both round-3 finalists trade every delivery day from "
            f"{s['live_start']} with inputs public by 09:00 UK on the day before. Positions settle at the intraday index once Elexon "
            f"publishes it. Updated {s['updated_utc']} UTC.</p><table><tr><th>Model</th><th>Live P&amp;L</th>"
            "<th>Days settled</th><th>Hours traded</th><th>Hit rate</th><th>Open hours</th></tr>" + "".join(cards) +
            "</table>" + ("<h3>Open positions</h3><table><tr><th>Model</th><th>Hour (UK)</th><th>Side</th>"
                          "<th>Day-ahead £</th></tr>" + "".join(opens) + "</table>" if opens else "") + "</section>")


def build(r: dict) -> str:
    s, st, b = r["summary"], r["stress"], r["benchmarks"]
    tiles = "".join(f'<div class="card" style="margin:0;padding:14px 16px"><div class="muted">{k}</div>'
                    f'<div style="font-size:22px;font-weight:600">{v}</div></div>' for k, v in [
        ("P&L (train + validation)", _money(s["all"]["pnl_gbp"])), ("£ per MWh traded", f"{s['all']['gbp_per_mwh']:+.2f}"),
        ("Hit rate", f"{s['all']['hit_rate']:.0%}"), ("Sharpe", f"{s['all']['sharpe']:+.2f}"),
        ("Max drawdown", _money(s["all"]["max_drawdown_gbp"])), ("Hours traded", f"{s['all']['trades']:,}")])
    params = [("Decision time", "09:00 UK on D-1, before the N2EX auction closes at 09:50"),
              ("Forecast used", "newest model runs public before the auction (Open-Meteo lead 2); lead 3 for momentum"),
              ("Weather models", ", ".join(C.MODELS) + " (100 m wind at 8 GB wind-farm areas)"),
              ("Extreme forecast", f"bottom or top {C.EXTREME_PCT:.0%} versus the previous {C.CLIMATE_WINDOW_DAYS} days"),
              ("Models disagree", "spread across models above its 90-day median"),
              ("Position", f"{C.POSITION_MW} MW per hour, entry N2EX day-ahead, exit Elexon intraday index (MID)"),
              ("Cost hurdle", f"£{C.COST_GBP_MWH:.0f}/MWh (stress test £{C.COST_STRESS_GBP_MWH:.0f})"),
              ("Daily loss limit", f"£{C.DAILY_LOSS_LIMIT_GBP:,}"),
              ("Train / validation / hold-out", f"to {C.TRAIN_END} / to {C.VALID_END} / after (untouched)"),
              ("Model", "Baseline rule, no machine learning")]
    trades = "".join(f"<tr><td>{t['hour']}</td><td>{t['side']}</td><td>{t['wind_pct']:.0%}</td><td>{t['da']:.2f}</td>"
                     f"<td>{t['mid']:.2f}</td><td>{_money(t['pnl'])}</td></tr>" for t in r["recent_trades"][:15])
    data = json.dumps({k: r[k] for k in ["equity", "by_hour", "by_month", "by_side", "by_bucket", "thesis"]})
    cov = r["coverage"]
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Day-ahead weather fade</title><script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"></script>
{_style()}</head><body><script src="site/nav.js"></script><main>
<p class="muted"><a href="index.html">All strategies</a> · <a href="weather-fade.html">Weather fade research</a> · <a href="weather-fade-forward.html">Forward weather fade</a></p>
<h1>Day-ahead weather fade</h1>
<p class="lead">This page tests whether the GB day-ahead auction over-prices extreme and uncertain wind forecasts. When the morning wind forecast
is in the extreme 10% and the weather models disagree, the rule fades it: it sells day-ahead on calm days, buys on windy days and closes the
position in the intraday market. Further variants then tested other weather signals. Paper trading only. Delivery days {cov['first_day']} to {cov['last_day']}.</p>

{_live()}
{_leaderboard("leaderboard3.json", "Round 3: improved inputs (current)", R3_INTRO)}
{_leaderboard()}
<h2 style="margin-top:28px">Baseline rule</h2>
<section><div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px">{tiles}</div></section>

<section><h2>Test for an edge</h2>
<div class="finding">Average intraday minus day-ahead price, all hours, grouped by how extreme the morning wind forecast was
(1 = calmest 10%, 10 = windiest 10%). If the market over-priced extremes, decile 1 would be negative and decile 10
positive. A fade requires more than £{C.COST_GBP_MWH:.0f}/MWh to cover its costs.</div>
<div class="chart"><canvas id="c_thesis"></canvas></div></section>

<section><h2>Cumulative P&amp;L</h2><p class="muted">After costs, by delivery day. Training runs to {C.TRAIN_END}, validation to {C.VALID_END} (hover to show the period).
The hold-out (after {C.VALID_END}) is not shown because it is reserved for the final test.</p>
<div class="chart"><canvas id="c_equity"></canvas></div></section>

<section><h2>Sources of P&amp;L</h2><div class="two">
<div><h3>By forecast extremity</h3><div class="chart"><canvas id="c_bucket"></canvas></div></div>
<div><h3>By side</h3><div class="chart"><canvas id="c_side"></canvas></div></div>
<div><h3>By hour of day (UK)</h3><div class="chart"><canvas id="c_hour"></canvas></div></div>
<div><h3>By month</h3><div class="chart"><canvas id="c_month"></canvas></div></div></div></section>

<section><h2>Results by period and stress tests</h2><table>{HEAD}
{_row("Train", s["train"])}{_row("Validation", s["validation"])}{_row("Train + validation", s["all"])}
{_row(f"Stress: £{C.COST_STRESS_GBP_MWH:.0f}/MWh cost", st["cost_5"])}{_row("Stress: exit at imbalance price", st["exit_at_imbalance"])}
{_row("Benchmark: always buy day-ahead", b["always_long_da"])}<tr><td>Benchmark: never trade</td><td>£0</td><td colspan="5"></td></tr></table></section>

<section><h2>Latest trades</h2><table><tr><th>Hour (UK)</th><th>Side</th><th>Wind percentile</th><th>Day-ahead £</th>
<th>Intraday £</th><th>P&amp;L</th></tr>{trades}</table></section>

<section><h2>Parameters</h2><table>{"".join(f"<tr><td>{k}</td><td>{v}</td></tr>" for k, v in params)}</table>
<p class="muted">Data: N2EX day-ahead prices (NESO Data Portal), intraday index and imbalance prices (Elexon Insights API),
archived weather forecasts (Open-Meteo previous-runs API). Code: weather-fade/day-ahead.</p></section>
</main><script>
const D = {data};
const css = v => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const axes = {{x: {{ticks: {{color: css('--muted'), maxTicksLimit: 12, maxRotation: 0}}, grid: {{display: false}}}},
              y: {{ticks: {{color: css('--muted')}}, grid: {{color: css('--border')}}}}}};
const base = {{responsive: true, maintainAspectRatio: false, animation: false, plugins: {{legend: {{display: false}}}}, scales: axes}};
function bars(id, rows, key, label, fmt) {{
  new Chart(document.getElementById(id), {{type: 'bar', data: {{labels: rows.map(r => r.label ?? r.key),
    datasets: [{{label, data: rows.map(r => r[key]), borderRadius: 4, borderSkipped: false,
      backgroundColor: rows.map(r => r[key] >= 0 ? css('--pos') : css('--neg'))}}]}},
    options: {{...base, plugins: {{legend: {{display: false}}, tooltip: {{callbacks: {{label: c => fmt(c.raw, rows[c.dataIndex])}}}}}}}}}});
}}
const gbp = v => '£' + Math.round(v).toLocaleString();
const pnlTip = (v, r) => `${{gbp(v)}} from ${{r.trades}} hours, ${{Math.round(r.hit * 100)}}% won`;
bars('c_thesis', D.thesis.map(r => ({{...r, key: 'Decile ' + r.decile}})), 'spread', 'Avg spread',
     (v, r) => `${{v.toFixed(2)}} £/MWh over ${{r.n.toLocaleString()}} hours; avg day-ahead £${{r.da}}`);
const order = ['0-5%', '5-10%', '10-90%', '90-95%', '95-100%'];
bars('c_bucket', D.by_bucket.sort((a, b) => order.indexOf(a.key) - order.indexOf(b.key)), 'pnl', 'P&L', pnlTip);
bars('c_side', D.by_side, 'pnl', 'P&L', pnlTip);
bars('c_hour', D.by_hour.map(r => ({{...r, key: r.key.padStart(2, '0') + ':00'}})), 'pnl', 'P&L', pnlTip);
bars('c_month', D.by_month, 'pnl', 'P&L', pnlTip);
new Chart(document.getElementById('c_equity'), {{type: 'line', data: {{labels: D.equity.map(r => r.day),
  datasets: [{{label: 'Cumulative P&L', data: D.equity.map(r => r.equity), borderColor: css('--accent'), borderWidth: 2,
    pointRadius: 0, tension: 0}}]}}, options: {{...base, interaction: {{mode: 'index', intersect: false}},
    plugins: {{legend: {{display: false}}, tooltip: {{callbacks: {{label: c => `${{gbp(c.raw)}} (${{D.equity[c.dataIndex].period}})`}}}}}}}}}});
</script></body></html>"""


def write(r: dict):
    out = C.DOCS / "weather-fade-day-ahead.html"
    out.write_text(build(r))
    return out
