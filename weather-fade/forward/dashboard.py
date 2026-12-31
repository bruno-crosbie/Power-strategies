"""Builds docs/weather-fade-forward.html from results/leaderboard.json, plus the finalists' P&L over all periods."""
from __future__ import annotations

import importlib
import json
import re
from pathlib import Path

import swarm

DOCS = Path(__file__).resolve().parents[2] / "docs"


def _style() -> str:
    src = DOCS / "weather-fade.html"
    m = re.search(r"<style>.*?</style>", src.read_text(), re.S) if src.exists() else None
    return m.group(0) if m else ""


def _money(x) -> str:
    cls = "pos" if x > 0 else "neg" if x < 0 else ""
    return f'<span class="{cls}">£{x:,.0f}</span>'


def _cell(s, key="pnl_gbp"):
    if not s:
        return "<span class='muted'>not run</span>"
    return f"{_money(s[key])}<div class='muted'>Sharpe {s['sharpe']:+.2f}, {s['active_weeks']} wks</div>"


def build() -> str:
    b = json.loads((swarm.RESULTS / "leaderboard.json").read_text())
    df = swarm.features()
    curves = {}
    for v in b["variants"]:
        if v["status"] == "finalist":
            mod = importlib.import_module(f"variants.{v['name']}")
            t = swarm.score(df, mod.positions(df.copy()))
            curves[v["name"]] = {"x": [w.strftime("%Y-%m-%d") for w in t.week], "y": [round(float(x)) for x in t.pnl.cumsum()]}
    rows = "".join(
        f"<tr><td><b>{v['name']}</b><div class='muted'>{v['thesis']}</div></td><td>{_cell(v.get('train'))}</td>"
        f"<td>{_cell(v.get('validation'))}</td><td>{_cell(v.get('holdout'))}</td>"
        f"<td><span class='badge {dict(finalist='green', survivor='amber', cut='red')[v['status']]}'>{v['status']}</span></td>"
        f"<td>{v['reason']}</td></tr>" for v in b["variants"] if "train" in v)
    p = b["periods"]
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Forward weather fade</title><script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"></script>
{_style()}</head><body><script src="site/nav.js"></script><main>
<p class="muted"><a href="index.html">All strategies</a> · <a href="weather-fade-day-ahead.html">Day-ahead weather fade</a> ·
<a href="weather-fade.html">Weather fade research</a></p>
<h1>Forward weather fade: variants against real quotes</h1>
<p class="lead">This page tests whether GB quarterly power and gas forwards over-react to recent weather and recent spot prices. Independently built variants
trade Ofgem's weekly forward prices. Each decision is made on Sunday with data public at that time, and positions are marked to market weekly.
Sizes: 10 MW baseload power and 15,000 therms/day of gas for one quarter. Costs £1/MWh and 0.5p/therm round trip. Paper trading only.</p>
<div class="finding"><b>Result:</b> no weather variant shows a robust edge. Two of nine variants passed validation. On the
untouched hold-out the non-weather control lost heavily and the best weather rule approximately broke even.</div>
<section><h2>Variant comparison</h2><p class="muted">Train {p['train']} · validation {p['validation']} · hold-out {p['holdout']}.
{b['rule']}</p><table><tr><th>Variant</th><th>Train</th><th>Validation</th><th>Hold-out</th><th>Status</th><th>Reason</th></tr>
{rows}</table></section>
<section><h2>Finalists: cumulative P&amp;L, all periods</h2><p class="muted">Hold-out starts 2025-01-01. Each finalist was
scored on the hold-out once only.</p><div class="chart"><canvas id="c"></canvas></div></section>
<section><h2>Data</h2><p>Forward prices: Ofgem wholesale market indicators, "forward delivery contracts - weekly average",
Ofgem analysis of broker data (volume-weighted quarterly contracts). Ofgem does not state which quarter is quoted each week, so contract
rolls may introduce jumps. Spot, wind and temperature: Elexon Insights API. Code: weather-fade/forward.</p></section>
</main><script>
const C = {json.dumps(curves)};
const css = v => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const names = Object.keys(C), colors = [css('--accent'), '#d97706'];
new Chart(document.getElementById('c'), {{type: 'line', data: {{labels: names.length ? C[names[0]].x : [],
  datasets: names.map((n, i) => ({{label: n, data: C[n].y, borderColor: colors[i], backgroundColor: colors[i],
    borderWidth: 2, pointRadius: 0, tension: 0}}))}},
  options: {{responsive: true, maintainAspectRatio: false, animation: false, interaction: {{mode: 'index', intersect: false}},
    plugins: {{legend: {{labels: {{color: css('--muted'), boxWidth: 12}}}},
      tooltip: {{callbacks: {{label: c => `${{c.dataset.label}}: £${{Math.round(c.raw).toLocaleString()}}`}}}}}},
    scales: {{x: {{ticks: {{color: css('--muted'), maxTicksLimit: 10, maxRotation: 0}}, grid: {{display: false}}}},
             y: {{ticks: {{color: css('--muted')}}, grid: {{color: css('--border')}}}}}}}}}});
</script></body></html>"""


if __name__ == "__main__":
    out = DOCS / "weather-fade-forward.html"
    out.write_text(build())
    print(f"Wrote {out}")
