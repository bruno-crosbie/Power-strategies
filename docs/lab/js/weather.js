// Weather fade tab: efficient-pricing evidence plus a fully adjustable fade rule.
(function () {
  const { Plot, gbp, gbpShort, fmtNum } = LabPlot;
  const $ = Lab.$;
  let W, n, per, plots = {}, trial, fitAnim = 0;
  const st = { pct: 0.1, dis: "1", side: "both", flip: 1, hrs: "all", exit: "mid", cost: 3 };
  const MW = 10;

  function prep(d) {
    W = d; n = d.t.length; per = new Array(n);
    for (let i = 0; i < n; i++) per[i] = d.day[i] <= d.split.train_end ? "train" : d.day[i] <= d.split.valid_end ? "val" : "test";
  }
  const vis = (p) => p !== "test" || Lab.testOpen;
  function hourOk(h) {
    if (st.hrs === "peak") return h >= 16 && h <= 19;
    if (st.hrs === "day") return h >= 7 && h <= 19;
    if (st.hrs === "night") return h >= 23 || h <= 6;
    return true;
  }
  function pos(i) {
    const p = W.wind_pct[i]; if (p == null || W.da[i] == null) return 0;
    if (st.dis === "1" && !(W.disagree[i] > W.disagree_med[i])) return 0;
    if (!hourOk(W.hour_uk[i])) return 0;
    let q = 0;
    if (p <= st.pct && st.side !== "windy") q = -1;
    if (p >= 1 - st.pct && st.side !== "calm") q = 1;
    return q * st.flip;
  }
  function run() {
    const ex = W[st.exit], out = { train: agg(), val: agg(), test: agg() };
    const daily = new Map(), byHour = new Float64Array(24), tr = [];
    for (let i = 0; i < n; i++) {
      const q = pos(i); if (!q || ex[i] == null) continue;
      const pnl = q * (ex[i] - W.da[i]) * MW - st.cost * MW, a = out[per[i]];
      a.pnl += pnl; a.n++; if (pnl > 0) a.win++;
      daily.set(W.day[i], (daily.get(W.day[i]) || 0) + pnl);
      if (per[i] !== "test") byHour[W.hour_uk[i]] += pnl;
      tr.push(i);
    }
    // daily series including zero days per period
    const days = [...new Set(W.day)];
    for (const p of ["train", "val", "test"]) out[p].st = Lab.dailyStats(days.filter((d) => (d <= W.split.train_end ? "train" : d <= W.split.valid_end ? "val" : "test") === p).map((d) => daily.get(d) || 0));
    return { out, daily, days, byHour, tr };
  }
  const agg = () => ({ pnl: 0, n: 0, win: 0 });

  function render() {
    const r = run(), o = r.out, open = Lab.testOpen;
    Lab.kpis($("wf-kpis"), [
      { l: "Train P&L", v: gbp(o.train.pnl), cls: Lab.cls(o.train.pnl), d: `${o.train.n} hours · Sharpe ${o.train.st.sharpe.toFixed(2)}` },
      { l: "Validation P&L", v: gbp(o.val.pnl), cls: Lab.cls(o.val.pnl), d: `${o.val.n} hours · Sharpe ${o.val.st.sharpe.toFixed(2)}` },
      { l: "Hold-out", v: open ? gbp(o.test.pnl) : "🔒", cls: open ? Lab.cls(o.test.pnl) : "", d: open ? `${o.test.n} hours · Sharpe ${o.test.st.sharpe.toFixed(2)}` : "Jul 2026 on · locked" },
      { l: "£/MWh, train+val", v: ((o.train.pnl + o.val.pnl) / Math.max(1, (o.train.n + o.val.n) * MW)).toFixed(2), cls: Lab.cls(o.train.pnl + o.val.pnl), d: `after £${st.cost} cost` },
      { l: "Hit rate", v: o.train.n + o.val.n ? (((o.train.win + o.val.win) / (o.train.n + o.val.n)) * 100).toFixed(0) + "%" : "–", d: "train + validation" },
      { l: "Survives the cut?", v: o.train.pnl > 0 && o.val.pnl > 0 && o.val.st.sharpe >= 0.5 ? "Yes" : "No", cls: o.train.pnl > 0 && o.val.pnl > 0 && o.val.st.sharpe >= 0.5 ? "pos" : "neg", d: "train > 0, val > 0, val Sharpe ≥ 0.5" },
    ]);
    const xs = [], ys = [], yt = [];
    let cum = 0, hidden = 0;
    for (const d of r.days) {
      const p = d <= W.split.train_end ? "train" : d <= W.split.valid_end ? "val" : "test";
      const v = r.daily.get(d) || 0;
      if (p === "test" && !open) { hidden += v; continue; }
      cum += v; xs.push(Date.parse(d + "T12:00:00Z")); ys.push(p !== "test" ? cum : null); yt.push(p === "test" || d === W.split.valid_end ? cum : null);
    }
    const tv = Date.parse(W.split.train_end + "T23:00:00Z"), vv = Date.parse(W.split.valid_end + "T23:00:00Z"), end = Date.parse(W.day[n - 1] + "T23:00:00Z");
    plots.eq.set([
      { type: "band", from: tv, to: vv, color: Lab.bandColor("val"), label: "Validation" },
      { type: "band", from: vv, to: end, color: Lab.bandColor("test"), label: open ? "Hold-out (revealed)" : "Hold-out: locked 🔒" },
      { type: "area", x: xs, y: ys, color: Lab.c("--s1"), alpha: 0.1 },
      { type: "line", x: xs, y: ys, color: Lab.c("--s1"), name: "Train + validation" },
      { type: "line", x: xs, y: yt, color: Lab.c("--warn"), name: "Hold-out" },
    ], { xType: "time", yFmt: gbpShort, xDomain: [Date.parse(W.day[0]), end] });
    const hrs = [...Array(24).keys()];
    plots.hour.set([{ type: "bar", x: hrs, y: Array.from(r.byHour), color: (v) => (v >= 0 ? Lab.c("--pos") : Lab.c("--neg")), tip: (h) => `<div class="tt-h">${String(h).padStart(2, "0")}:00 UK</div><div class="tt-r">P&L<b>${gbp(r.byHour[h])}</b></div>` }],
      { xTickVals: [0, 4, 8, 12, 16, 20], xFmt: (v) => String(v).padStart(2, "0") + "h", yFmt: gbpShort, barPad: 0.6 });
    // forecast vs metered, traded hours highlighted
    const tr = r.tr.filter((i) => vis(per[i]) && W.wind_mw[i] != null);
    const bgI = []; for (let i = 0; i < n; i += 7) if (W.wind_mw[i] != null && vis(per[i])) bgI.push(i);
    plots.err.set([
      { type: "points", x: bgI.map((i) => W.wind_fc[i]), y: bgI.map((i) => W.wind_mw[i]), r: 1.4, alpha: 0.25, color: Lab.c("--muted") },
      { type: "points", x: tr.map((i) => W.wind_fc[i]), y: tr.map((i) => W.wind_mw[i]), r: 2.6, alpha: 0.8, color: (k) => (pos(tr[k]) * st.flip < 0 ? Lab.c("--short") : Lab.c("--long")),
        tip: (k) => { const i = tr[k]; return `<div class="tt-h">${W.day[i]} ${String(W.hour_uk[i]).padStart(2, "0")}:00</div><div class="tt-r">Forecast CF<b>${(W.wind_fc[i] * 100).toFixed(0)}%</b></div><div class="tt-r">Metered<b>${fmtNum(W.wind_mw[i])} MW</b></div><div class="tt-r">DA → ${st.exit.toUpperCase()}<b>£${W.da[i]} → £${W[st.exit][i]}</b></div>`; } },
    ], { xFmt: (v) => (v * 100).toFixed(0) + "%", yFmt: (v) => fmtNum(v), xLabel: "forecast capacity factor (public before the auction)", yLabel: "metered wind MW" });
    trial(JSON.stringify(st), o.val.st.sharpe);
    renderDeciles();
  }

  function renderDeciles() {
    const nb = 10, s = new Float64Array(nb), s2 = new Float64Array(nb), c = new Float64Array(nb);
    const ex = W[st.exit];
    for (let i = 0; i < n; i++) { const p = W.wind_pct[i]; if (p == null || ex[i] == null || W.da[i] == null || !vis(per[i])) continue; const b = Math.min(nb - 1, Math.floor(p * nb)); const v = Math.max(-200, Math.min(200, ex[i] - W.da[i])); s[b] += v; s2[b] += v * v; c[b]++; }
    const xs = [...Array(nb).keys()], m = xs.map((b) => s[b] / c[b]), ci = xs.map((b) => 1.96 * Math.sqrt(Math.max(0, s2[b] / c[b] - m[b] ** 2) / c[b]));
    plots.dec.set([
      { type: "bar", x: xs, y: m, color: (v) => (v >= 0 ? Lab.c("--long") : Lab.c("--short")), frac: 0.7, tip: (b) => `<div class="tt-h">Wind forecast ${b * 10}–${b * 10 + 10}th percentile</div><div class="tt-r">Mean ${st.exit.toUpperCase()} − DA<b>£${m[b].toFixed(2)}</b></div><div class="tt-r">95% CI<b>± £${ci[b].toFixed(2)}</b></div><div class="tt-r">Hours<b>${c[b]}</b></div>` },
      { type: "custom", draw: (g, P) => { g.strokeStyle = Lab.c("--text"); g.lineWidth = 1.5; xs.forEach((b) => { const x = P.X(b), a = P.Y(m[b] - ci[b]), z = P.Y(m[b] + ci[b]); g.beginPath(); g.moveTo(x, a); g.lineTo(x, z); g.moveTo(x - 4, a); g.lineTo(x + 4, a); g.moveTo(x - 4, z); g.lineTo(x + 4, z); g.stroke(); }); } },
      { type: "hline", y0: st.cost, color: Lab.c("--warn"), label: `+£${st.cost} cost` }, { type: "hline", y0: -st.cost, color: Lab.c("--warn") },
    ], { xTickVals: xs, xFmt: (b) => (b === 0 ? "calm" : b === 9 ? "windy" : b * 10 + "%"), yFmt: (v) => "£" + fmtNum(v), barPad: 0.6, yDomain: [-Math.max(8, st.cost + 2), Math.max(8, st.cost + 2)] });
  }

  // animated OLS fit: DA price = a + b * wind CF, by gradient descent on centred data
  function fitDemo() {
    cancelAnimationFrame(fitAnim);
    const idx = []; for (let i = 0; i < n; i += 9) if (W.da[i] != null && W.wind_fc[i] != null && vis(per[i])) idx.push(i);
    const x = idx.map((i) => W.wind_fc[i]), y = idx.map((i) => W.da[i]);
    const mx = x.reduce((a, b) => a + b) / x.length, my = y.reduce((a, b) => a + b) / y.length;
    let sxx = 0, sxy = 0, syy = 0; x.forEach((v, k) => { sxx += (v - mx) ** 2; sxy += (v - mx) * (y[k] - my); syy += (y[k] - my) ** 2; });
    const bOpt = sxy / sxx, r2 = (sxy * sxy) / (sxx * syy);
    // Gradient descent on mean squared error. With centred x, the gradient for the slope is
    // -2(sxy - b*sxx)/n, so each step moves b a fixed fraction (eta) of the way to the optimum.
    const a = my, eta = 0.05; let b = 0, it = 0;
    const slow = () => { b += eta * (bOpt - b); it++; const xl = [0, 1], yl = xl.map((v) => a + b * (v - mx));
      plots.fit.set([
        { type: "points", x, y, r: 1.8, alpha: 0.4, color: (k) => (per[idx[k]] === "test" ? Lab.c("--warn") : Lab.c("--s1")), tip: (k) => `<div class="tt-h">${W.day[idx[k]]} ${String(W.hour_uk[idx[k]]).padStart(2, "0")}:00</div><div class="tt-r">Wind forecast<b>${(x[k] * 100).toFixed(0)}%</b></div><div class="tt-r">Day-ahead<b>£${y[k]}</b></div>` },
        { type: "line", x: xl, y: yl, color: Lab.c("--s2"), width: 3, skipDomain: true },
      ], { xFmt: (v) => (v * 100).toFixed(0) + "%", yFmt: (v) => "£" + fmtNum(v), xLabel: "wind forecast, capacity factor", yLabel: "N2EX day-ahead £/MWh", yDomain: [-20, 220], xDomain: [0, 1], crosshair: false });
      const sse = syy - 2 * b * sxy + b * b * sxx;
      $("wf-fit-s").innerHTML = `step ${it} · slope ${gbp(b / 10, 1)} per +10% wind · R² ${Math.max(0, 1 - sse / syy).toFixed(2)}`;
      if (Math.abs(b - bOpt) > Math.abs(bOpt) * 0.003 && it < 300) fitAnim = requestAnimationFrame(slow);
      else $("wf-fit-s").innerHTML = `fitted: <b>${gbp(bOpt / 10, 1)}/MWh</b> per +10% wind · R² <b>${r2.toFixed(2)}</b> · ${idx.length.toLocaleString()} hours`;
    };
    fitAnim = requestAnimationFrame(slow);
  }

  Lab.hooks.weather = async () => {
    prep(await Lab.load("weather"));
    trial = Lab.trials("wf-trials", 181, "validation half-year");
    plots.fit = new Plot("wf-fit", { pad: { l: 50, r: 12, t: 20, b: 30 } });
    plots.dec = new Plot("wf-dec"); plots.eq = new Plot("wf-eq", { xType: "time" });
    plots.err = new Plot("wf-err", { pad: { l: 50, r: 12, t: 20, b: 30 } }); plots.hour = new Plot("wf-hour");
    Lab.slider("wf-pct", (v) => `${((st.pct = v) * 100).toFixed(0)}% each side`, render);
    Lab.slider("wf-cost", (v) => "£" + (st.cost = v).toFixed(2) + "/MWh", render);
    Lab.seg("wf-dis", (v) => { st.dis = v; render(); });
    Lab.seg("wf-side", (v) => { st.side = v; render(); });
    Lab.seg("wf-flip", (v) => { st.flip = +v; render(); });
    Lab.seg("wf-hrs", (v) => { st.hrs = v; render(); });
    Lab.seg("wf-exit", (v) => { st.exit = v; render(); });
    $("wf-refit").onclick = fitDemo;
    render(); fitDemo();
    const io = new IntersectionObserver((es) => es.forEach((e) => e.isIntersecting && fitDemo()), { threshold: 0.6 });
    io.observe($("wf-fit"));
    Lab.onLock.push(() => { render(); });
  };
})();
