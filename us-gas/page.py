"""Builds docs/us-gas.html from the live forecast log."""
import json
from pathlib import Path

import pandas as pd

import model as m

OUT = Path(__file__).resolve().parents[1] / "docs" / "us-gas.html"
REPLAY = ("2020-01-01", "2026-12-18")      # after the 2016-2019 weeks used to choose the settings, before the live log
CHART_WEEKS = 26


def num(v, sign=True):
    return "" if pd.isna(v) else f"{v:+.0f}".replace("-", "\u2212") if sign else f"{v:.0f}"


def day(key):
    return pd.Timestamp(key).strftime("%-d %b %Y")


def build(storage, daily, ledger, now):
    _, errors = m.run_filter(storage, daily)
    weeks = errors[REPLAY[0]:REPLAY[1]].index
    change = storage.diff()
    old_model = errors[weeks].abs().mean()
    old_simple = sum(abs(change[k] - m.five_year_average(storage, k)) for k in weeks) / len(weeks)

    scored, missed = ledger[ledger.status == "scored"], ledger[ledger.status == "missed"]
    waiting = ledger[ledger.status == "open"]
    if len(waiting):
        n = waiting.iloc[-1]
        lo, hi = n.forecast - n.half_width, n.forecast + n.half_width
        current = (f'<div class="big">{num(n.forecast)} Bcf</div><p>Week ending {day(n.week_ending)}. 80% range {num(lo)} to {num(hi)} Bcf. '
                   f'Five-year average {num(n.five_year_average)} Bcf. Recorded {pd.Timestamp(n.made_at_utc).strftime("%-d %b %Y %H:%M")} UTC.</p>')
    else:
        current = "<p>No forecast is waiting for a report. The next one is recorded when the Friday-to-Thursday weather week is complete.</p>"
    if len(scored):
        inside = (scored.inside_range == "yes").sum()
        record = (f'<table><thead><tr><th>Weeks scored</th><th>Forecast mean error</th><th>Five-year average mean error</th><th>Inside 80% range</th><th>Missed weeks</th></tr></thead>'
                  f'<tbody><tr><td>{len(scored)}</td><td>{scored.error.abs().mean():.1f} Bcf</td><td>{scored.five_year_error.abs().mean():.1f} Bcf</td>'
                  f'<td>{inside} of {len(scored)}</td><td>{len(missed)}</td></tr></tbody></table>')
    else:
        record = "<p>No forecast has been scored yet.</p>"
    rows = "".join(
        f"<tr><td>{day(r.week_ending)}</td><td>{'' if pd.isna(r.made_at_utc) else pd.Timestamp(r.made_at_utc).strftime('%-d %b %H:%M')}</td><td>{num(r.forecast)}</td>"
        f"<td>{'' if pd.isna(r.half_width) else num(r.forecast - r.half_width) + ' to ' + num(r.forecast + r.half_width)}</td><td>{num(r.five_year_average)}</td>"
        f"<td>{num(r.actual) or 'waiting'}</td><td>{num(r.error)}</td><td>{num(r.five_year_error)}</td>"
        f"<td>{r.status if r.status != 'scored' else 'inside range' if r.inside_range == 'yes' else 'outside range'}</td></tr>"
        for r in ledger.iloc[::-1].itertuples())
    notes = "".join(f"<br>{day(r.week_ending)}: {r.note}" for r in ledger.itertuples() if not pd.isna(r.note))

    live = {r.week_ending: r for r in ledger.itertuples() if not pd.isna(r.forecast)}
    keys = sorted({k.strftime("%Y-%m-%d") for k in storage.index[-CHART_WEEKS:]} | {k for k in live if k > storage.index[-1].strftime("%Y-%m-%d")})
    first_live = ledger.week_ending.min()
    chart = {"labels": [pd.Timestamp(k).strftime("%-d %b") for k in keys],
             "actual": [None if pd.Timestamp(k) not in change.index else change[pd.Timestamp(k)] for k in keys],
             "replay": [round(change[pd.Timestamp(k)] - errors[pd.Timestamp(k)], 1) if k < first_live else None for k in keys],
             "live": [live[k].forecast if k in live else None for k in keys]}
    html = (TEMPLATE.replace("__UPDATED__", now.strftime("%a %d %b %Y %H:%M UTC")).replace("__CURRENT__", current)
            .replace("__RECORD__", record).replace("__ROWS__", rows).replace("__NOTES__", notes).replace("__OLD_MODEL__", f"{old_model:.1f}")
            .replace("__OLD_SIMPLE__", f"{old_simple:.1f}").replace("__OLD_N__", str(len(weeks))).replace("__CHART__", json.dumps(chart)))
    OUT.write_text(html, encoding="utf-8")


TEMPLATE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>US gas storage forecast log</title><script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"></script>
<style>:root{--bg:#f6f7f9;--card:#fff;--text:#16191d;--muted:#5f6670;--border:#e3e6ea;--accent:#2563eb;--s2:#d9541e}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#0f1216;--card:#171b21;--text:#e8eaed;--muted:#9aa3ad;--border:#2a313a;--accent:#60a5fa;--s2:#fb923c}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:1100px;margin:0 auto;padding:22px 16px 50px}h1{font-size:24px;margin:0}h2{font-size:17px;margin:0 0 8px}p{margin:8px 0}
.card{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:16px 18px;margin:14px 0}
.big{font-size:30px;font-weight:600;font-variant-numeric:tabular-nums}.muted{color:var(--muted);font-size:13px}
table{width:100%;border-collapse:collapse;font-size:14px;font-variant-numeric:tabular-nums;display:block;overflow-x:auto}
th,td{text-align:left;padding:7px 10px;border-bottom:1px solid var(--border);vertical-align:top;white-space:nowrap}th{color:var(--muted);font-weight:500}
a{color:var(--accent)}.chart{position:relative;height:300px}</style></head><body><script src="site/nav.js"></script><main>
<h1>US gas storage forecast log</h1>
<div class="muted">Updated __UPDATED__ · <a href="us/">US power and gas</a> · <a href="https://github.com/bruno-crosbie/Power-strategies/tree/main/us-gas">code and log</a></div>
<div class="card"><h2>Current forecast</h2>__CURRENT__<p class="muted">Weekly change in Lower 48 working gas, as reported by the US Energy Information Administration (EIA). A negative value is a withdrawal from storage. Bcf is billion cubic feet.</p></div>
<div class="card"><h2>Live record</h2>__RECORD__
<p class="muted">For comparison, the same model replayed over __OLD_N__ weeks from January 2020 to December 2026 had a mean error of __OLD_MODEL__ Bcf, against __OLD_SIMPLE__ Bcf for the five-year average. The replay used observed weather, so the live error is expected to be slightly larger.</p></div>
<div class="card"><h2>Forecast and reported change, last 26 weeks</h2><div class="chart"><canvas id="c" role="img" aria-label="Reported weekly storage change with replayed and live forecasts"></canvas></div>
<p class="muted">Replayed forecasts were calculated after the event. Only live forecasts were recorded before the report.</p></div>
<div class="card"><h2>Forecasts</h2><table><thead><tr><th>Week ending</th><th>Recorded (UTC)</th><th>Forecast</th><th>80% range</th><th>Five-year average</th><th>Reported</th><th>Error</th><th>Five-year error</th><th>Result</th></tr></thead><tbody>__ROWS__</tbody></table>
<p class="muted">All values in Bcf. Error is the reported change minus the forecast.__NOTES__</p></div>
<div class="card"><h2>Method</h2>
<p>The weekly change is modelled from the time of year and from heating and cooling degree days at 15 cities, weighted by population. The base level and the weather sensitivities are updated after each report with a Kalman filter. The settings were chosen on 2016 to 2019 and are fixed.</p>
<p>Weather is taken from NOAA station records where published. The most recent two to three weeks use the NOAA GFS forecast for the same day, corrected to the stations with coefficients fitted once on December 2024 to December 2026.</p>
<p>Each forecast is recorded once, when the Friday-to-Thursday weather week is complete, and is not changed afterwards. The cut-off is noon Eastern on the following Wednesday, before the earliest holiday release. A week without a forecast by then is logged as missed. The 80% range is set from the last 60 errors in the same season. The outcome is the net change first published by EIA, so later revisions and reclassifications do not alter the score.</p>
<p class="muted">The log measures forecast accuracy only. No trading result is claimed. Source: EIA Weekly Natural Gas Storage Report; NOAA GHCN-Daily and GFS. Not financial advice.</p></div>
</main><script>
const H = __CHART__, css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const text = css('--muted'), grid = css('--border');
new Chart(document.getElementById('c'), {data: {labels: H.labels, datasets: [
  {type: 'line', label: 'Live forecast', data: H.live, borderColor: css('--s2'), backgroundColor: css('--s2'), pointRadius: 6, pointStyle: 'rectRot', showLine: false},
  {type: 'line', label: 'Replayed forecast', data: H.replay, borderColor: css('--s2'), backgroundColor: css('--card'), pointRadius: 3, borderWidth: 1.5},
  {type: 'bar', label: 'Reported change', data: H.actual, backgroundColor: css('--accent'), borderRadius: 3, maxBarThickness: 20}]},
  options: {responsive: true, maintainAspectRatio: false, animation: false, interaction: {mode: 'index', intersect: false},
    plugins: {legend: {labels: {color: text, usePointStyle: true, boxWidth: 10}}},
    scales: {x: {ticks: {color: text, maxRotation: 0, autoSkipPadding: 12}, grid: {display: false}},
             y: {ticks: {color: text}, grid: {color: grid}, title: {display: true, text: 'Bcf per week', color: text}}}}});
</script></body></html>
"""
