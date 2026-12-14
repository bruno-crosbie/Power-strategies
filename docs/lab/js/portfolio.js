// Portfolio tab: the five live models run together. Position-size weights, date ranges, an exhaustive weight
// search under a drawdown limit, a fixed-weight check on later data, a monthly walk-forward, and the live book.
(function () {
  const { Plot, gbp, gbpShort, fmtNum } = LabPlot;
  const $ = Lab.$;
  const COL = { imbalance: "--s1", remit_E: "--s2", remit_I: "--s4", ridge_spread3: "--s3", ridge_limit3: "--s7" };
  let D, M, ND, plots = {}, sliders = {}, capSl = {}, trial, lastGrid = null;
  const st = { cost: 0, fitA: null, fitB: null, obj: "pnl", dd: 25000, step: 0.5, look: 12, w: {}, cap: {} };

  // ---------------------------------------------------------------- data helpers
  const col = (m) => Lab.c(COL[m]);
  const ms = (d) => Date.parse(d + "T12:00:00Z");
  function net(m, i) { const p = D.pnl[m][i]; return p == null ? 0 : p - st.cost * (D.mwh[m][i] || 0); }
  function idxRange(a, b) { const out = []; for (let i = 0; i < ND; i++) if (D.days[i] >= a && D.days[i] <= b) out.push(i); return out; }
  const lastDay = () => D.days[ND - 1];
  function checkRange() {
    const d = new Date(Date.parse(st.fitB + "T00:00:00Z") + 864e5).toISOString().slice(0, 10);
    return [d, lastDay()];
  }
  // matrix rows = days in idx, cols = models (net of extra cost)
  const mat = (idx) => idx.map((i) => M.map((m) => net(m, i)));
  function series(rows, w) { return rows.map((r) => r.reduce((s, v, k) => s + v * w[k], 0)); }
  function stats(x) {
    const n = x.length; if (!n) return { pnl: 0, sharpe: 0, dd: 0, worst: 0, n: 0 };
    let s = 0, s2 = 0, cum = 0, peak = 0, dd = 0, worst = 0;
    for (const v of x) { s += v; s2 += v * v; cum += v; peak = Math.max(peak, cum); dd = Math.min(dd, cum - peak); worst = Math.min(worst, v); }
    const m = s / n, sd = Math.sqrt(Math.max(0, (s2 / n - m * m) * n / Math.max(1, n - 1)));
    return { pnl: s, sharpe: sd > 0 ? (m / sd) * Math.sqrt(365) : 0, dd, worst, n };
  }
  const has = (m, idx) => idx.some((i) => D.pnl[m][i] != null);

  // ---------------------------------------------------------------- exhaustive weight search
  function grid(step, caps) {
    const lv = M.map((m) => { const a = []; for (let v = 0; v <= caps[m] + 1e-9; v += step) a.push(+v.toFixed(2)); return a; });
    const out = []; const cur = new Array(M.length);
    (function rec(k) { if (k === M.length) { if (cur.some((v) => v > 0)) out.push(cur.slice()); return; } for (const v of lv[k]) { cur[k] = v; rec(k + 1); } })(0);
    return out;
  }
  // returns {best, all:[{w,pnl,dd,sharpe}]}
  function search(rows, opts) {
    const W = grid(opts.step, opts.caps), n = rows.length, K = M.length, all = new Array(W.length);
    let best = null, bestScore = -Infinity;
    for (let c = 0; c < W.length; c++) {
      const w = W[c]; let cum = 0, peak = 0, dd = 0, s = 0, s2 = 0;
      for (let d = 0; d < n; d++) { const r = rows[d]; let v = 0; for (let k = 0; k < K; k++) v += r[k] * w[k]; s += v; s2 += v * v; cum += v; if (cum > peak) peak = cum; if (cum - peak < dd) dd = cum - peak; }
      const m = s / n, sd = Math.sqrt(Math.max(0, (s2 / n - m * m) * n / Math.max(1, n - 1)));
      const sh = sd > 0 ? (m / sd) * Math.sqrt(365) : 0;
      all[c] = { w, pnl: s, dd, sharpe: sh };
      if (dd < -opts.dd) continue;
      const size = w.reduce((a, b) => a + b, 0);
      const score = opts.obj === "sharpe" ? sh + 1e-9 * s : s - 1e-6 * size;   // ties: higher P&L / smaller book
      if (score > bestScore) { bestScore = score; best = all[c]; }
    }
    return { best, all };
  }
  function walkForward(a, b) {
    const idx = idxRange(a, b), months = [...new Set(idx.map((i) => D.days[i].slice(0, 7)))], out = [];
    for (const mo of months) {
      const from = new Date(Date.UTC(+mo.slice(0, 4), +mo.slice(5, 7) - 1 - st.look, 1)).toISOString().slice(0, 10);
      const hist = []; for (let i = 0; i < ND; i++) if (D.days[i] >= from && D.days[i] < mo + "-01") hist.push(i);
      const r = hist.length > 20 ? search(mat(hist), { step: st.step, caps: st.cap, dd: st.dd, obj: st.obj }).best : null;
      const w = r ? r.w : M.map(() => 0);
      const cur = idx.filter((i) => D.days[i].startsWith(mo));
      const x = series(mat(cur), w);
      out.push({ mo, w, pnl: x.reduce((s, v) => s + v, 0), x, days: cur.map((i) => D.days[i]) });
    }
    return out;
  }

  // ---------------------------------------------------------------- rendering
  const wVec = () => M.map((m) => st.w[m]);
  function render() {
    const fit = idxRange(st.fitA, st.fitB), [ca, cb] = checkRange(), chk = idxRange(ca, cb), open = Lab.testOpen;
    const w = wVec(), xf = series(mat(fit), w), xc = series(mat(chk), w), sf = stats(xf), sc = stats(xc);
    let mwh = 0; for (const i of fit) M.forEach((m, k) => (mwh += w[k] * (D.mwh[m][i] || 0)));
    Lab.kpis($("pf-kpis"), [
      { l: "Fit window P&L", v: gbp(sf.pnl), cls: Lab.cls(sf.pnl), d: `${fmtNum(sf.n)} days · ${st.fitA.slice(0, 7)} to ${st.fitB.slice(0, 7)}` },
      { l: "Sharpe (daily, ann.)", v: sf.sharpe.toFixed(2), cls: Lab.cls(sf.sharpe), d: "fit window" },
      { l: "Max drawdown", v: gbp(sf.dd), cls: sf.dd < -st.dd ? "neg" : "", d: `limit ${gbp(-st.dd)}` },
      { l: "Worst day", v: gbp(sf.worst), cls: Lab.cls(sf.worst), d: "fit window" },
      { l: "£/MWh", v: mwh ? (sf.pnl / mwh).toFixed(2) : "–", cls: Lab.cls(sf.pnl), d: `${fmtNum(mwh)} MWh weighted` },
      { l: "Check window", v: open ? gbp(sc.pnl) : "🔒", cls: open ? Lab.cls(sc.pnl) : "", d: open ? `Sharpe ${sc.sharpe.toFixed(2)} · DD ${gbpShort(sc.dd)}` : `${ca.slice(0, 7)} on · locked` },
    ]);
    // equity: total + each model's weighted contribution
    const all = idxRange(D.days[0], open ? cb : st.fitB);
    const xs = all.map((i) => ms(D.days[i])), layers = [];
    const fa = ms(st.fitA) - 432e5, fb = ms(st.fitB) + 432e5;
    layers.push({ type: "band", from: fa, to: fb, color: Lab.bandColor("val"), label: "Fit window" });
    if (open && chk.length) layers.push({ type: "band", from: fb, to: ms(cb) + 432e5, color: Lab.bandColor("test"), label: "Check window" });
    M.forEach((m, k) => {
      if (!w[k]) return;
      let c = 0; const ys = all.map((i) => (D.pnl[m][i] == null ? null : (c += w[k] * net(m, i))));
      layers.push({ type: "line", x: xs, y: ys, color: col(m), width: 1.4, alpha: 0.8, name: D.models[k].label });
    });
    let c = 0; const tot = all.map((i) => (c += M.reduce((s, m, k) => s + w[k] * net(m, i), 0)));
    layers.push({ type: "line", x: xs, y: tot, color: Lab.c("--text"), width: 2.4, name: "Portfolio" });
    plots.eq.set(layers, { xType: "time", yFmt: gbpShort });
    // contribution bars, fit window
    const contrib = M.map((m, k) => fit.reduce((s, i) => s + w[k] * net(m, i), 0));
    plots.contrib.set([{ type: "bar", x: M.map((_, k) => k), y: contrib, color: (v, k) => col(M[k]), frac: 0.6,
      tip: (k) => `<div class="tt-h">${D.models[k].label}</div><div class="tt-r">Weight<b>${w[k]}×</b></div><div class="tt-r">Contribution<b>${gbp(contrib[k])}</b></div>` }],
      { xTickVals: M.map((_, k) => k), xFmt: (k) => ["Imb", "REMIT E", "REMIT I", "WF spread", "WF limit"][k], yFmt: gbpShort, barPad: 0.6 });
    trial(JSON.stringify([w, st.cost, st.fitA, st.fitB]), sf.sharpe);
    renderTable(fit);
    renderFrontier();
  }

  function renderTable(fit) {
    const rows = mat(fit), K = M.length, mean = new Array(K).fill(0), n = rows.length;
    rows.forEach((r) => r.forEach((v, k) => (mean[k] += v / n)));
    const cov = M.map(() => new Array(K).fill(0));
    rows.forEach((r) => { for (let a = 0; a < K; a++) for (let b = 0; b < K; b++) cov[a][b] += (r[a] - mean[a]) * (r[b] - mean[b]); });
    const corr = (a, b) => cov[a][a] > 0 && cov[b][b] > 0 ? cov[a][b] / Math.sqrt(cov[a][a] * cov[b][b]) : null;
    const head = `<tr><th>Model</th><th>Standard size</th><th>P&amp;L at 1×</th><th>Sharpe</th><th>Max DD</th>${M.map((_, k) => `<th>ρ ${k + 1}</th>`).join("")}</tr>`;
    const body = M.map((m, a) => {
      const s = stats(fit.map((i) => net(m, i))), ok = has(m, fit);
      const cells = M.map((_, b) => { const r = corr(a, b); const bg = r == null ? "" : `background:${Lab.alpha(r >= 0 ? Lab.c("--s1") : Lab.c("--neg"), Math.min(0.55, Math.abs(r)) * (a === b ? 0.3 : 1))}`; return `<td style="${bg}">${r == null ? "–" : r.toFixed(2)}</td>`; }).join("");
      return `<tr><td class="txt"><span class="sw" style="background:${col(m)};display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:6px"></span>${a + 1}. ${D.models[a].label}${ok ? "" : " <span class='muted'>(no data in window)</span>"}</td><td class="txt">${D.models[a].base}</td><td class="${Lab.cls(s.pnl)}">${gbp(s.pnl)}</td><td>${s.sharpe.toFixed(2)}</td><td>${gbp(s.dd)}</td>${cells}</tr>`;
    }).join("");
    $("pf-table").innerHTML = head + body;
  }

  function renderFrontier() {
    if (!lastGrid) { plots.front.set([], {}); return; }
    const A = lastGrid.all, b = lastGrid.best;
    const pick = A.length > 6000 ? A.filter((_, k) => k % Math.ceil(A.length / 6000) === 0) : A;
    plots.front.set([
      { type: "points", x: pick.map((r) => -r.dd), y: pick.map((r) => r.pnl), r: 1.6, alpha: 0.35, color: (k) => (-pick[k].dd <= st.dd ? Lab.c("--s1") : Lab.c("--muted")) },
      { type: "vline", x0: st.dd, color: Lab.c("--warn"), label: "drawdown limit" },
      ...(b ? [{ type: "points", x: [-b.dd], y: [b.pnl], r: 6, color: Lab.c("--pos"), tip: () => `<div class="tt-h">Selected</div><div class="tt-r">Weights<b>${b.w.join(" / ")}</b></div><div class="tt-r">P&L<b>${gbp(b.pnl)}</b></div><div class="tt-r">Max DD<b>${gbp(b.dd)}</b></div><div class="tt-r">Sharpe<b>${b.sharpe.toFixed(2)}</b></div>` }] : []),
    ], { xFmt: (v) => gbpShort(v), yFmt: gbpShort, xLabel: "max drawdown in fit window", yLabel: "P&L" });
  }

  function optimise() {
    const fit = idxRange(st.fitA, st.fitB), t0 = performance.now();
    lastGrid = search(mat(fit), { step: st.step, caps: st.cap, dd: st.dd, obj: st.obj });
    const n = lastGrid.all.length, ms_ = performance.now() - t0;
    if (lastGrid.best) { M.forEach((m, k) => { st.w[m] = lastGrid.best.w[k]; sliders[m].set(st.w[m]); }); }
    $("pf-opt-s").innerHTML = lastGrid.best
      ? `${fmtNum(n)} weight combinations evaluated in ${ms_.toFixed(0)} ms. Selected: <b>${lastGrid.best.w.join(" / ")}</b>.`
      : `${fmtNum(n)} combinations evaluated. None stays within the drawdown limit.`;
    render(); renderWF();
  }

  function renderWF() {
    const open = Lab.testOpen, a = D.days.find((d) => M.every((m) => D.pnl[m][D.days.indexOf(d)] != null)) || D.days[0];
    const wf = walkForward(a, open ? lastDay() : st.fitB);
    const xs = [], ys = []; let c = 0;
    wf.forEach((r) => r.x.forEach((v, k) => { c += v; xs.push(ms(r.days[k])); ys.push(c); }));
    const fixed = idxRange(a, open ? lastDay() : st.fitB), xw = series(mat(fixed), wVec()); let c2 = 0;
    plots.wf.set([
      { type: "line", x: fixed.map((i) => ms(D.days[i])), y: xw.map((v) => (c2 += v)), color: Lab.c("--muted"), width: 1.6, dash: [4, 3], name: "Current weights, fixed" },
      { type: "line", x: xs, y: ys, color: Lab.c("--pos"), width: 2.4, name: "Walk-forward" },
    ], { xType: "time", yFmt: gbpShort });
    const s = stats(wf.flatMap((r) => r.x));
    $("pf-wf-s").innerHTML = `Walk-forward from ${a.slice(0, 7)}: <b class="${Lab.cls(s.pnl)}">${gbp(s.pnl)}</b>, Sharpe ${s.sharpe.toFixed(2)}, max drawdown ${gbp(s.dd)}.${open ? "" : " Months after the fit window are hidden while the check window is locked."}`;
    $("pf-wf-table").innerHTML = `<tr><th>Month</th>${M.map((_, k) => `<th>${["Imb", "REMIT E", "REMIT I", "WF spread", "WF limit"][k]}</th>`).join("")}<th>P&amp;L</th></tr>` +
      wf.map((r) => `<tr><td>${r.mo}</td>${r.w.map((v) => `<td class="${v ? "" : "muted"}">${v}×</td>`).join("")}<td class="${Lab.cls(r.pnl)}">${gbp(r.pnl)}</td></tr>`).join("");
  }

  function renderLive() {
    const L = D.live, w = D.weights;
    if (!L.days.length) { $("pf-live-s").innerHTML = `Live book starts on ${L.start}. No settled day yet (data exported ${D.generated_utc} UTC).`; $("pf-live").parentElement.style.display = "none"; return; }
    $("pf-live").parentElement.style.display = "";
    let c = 0; const xs = L.days.map(ms), ys = L.days.map((_, i) => (c += M.reduce((s, m) => s + w[m] * (L.pnl[m][i] || 0), 0)));
    plots.live.set([{ type: "bar", x: xs, y: L.days.map((_, i) => M.reduce((s, m) => s + w[m] * (L.pnl[m][i] || 0), 0)), color: (v) => (v >= 0 ? Lab.c("--pos") : Lab.c("--neg")), frac: 0.6 },
      { type: "line", x: xs, y: ys, color: Lab.c("--text"), width: 2, name: "Cumulative" }], { xType: "time", yFmt: gbpShort });
    $("pf-live-s").innerHTML = `${L.days.length} settled days since ${L.start}: <b class="${Lab.cls(c)}">${gbp(c)}</b> at the published weights (data exported ${D.generated_utc} UTC).`;
  }

  // ---------------------------------------------------------------- init
  Lab.hooks.portfolio = async () => {
    D = await Lab.load("portfolio"); M = D.models.map((m) => m.id); ND = D.days.length;
    st.fitA = D.settings.fit[0]; st.fitB = D.settings.fit[1]; st.dd = D.settings.dd_limit_gbp;
    M.forEach((m) => { st.w[m] = D.weights[m]; st.cap[m] = D.settings.cap; });
    trial = Lab.trials("pf-trials", 365, "fit window");
    plots.eq = new Plot("pf-eq", { xType: "time" }); plots.contrib = new Plot("pf-contrib");
    plots.front = new Plot("pf-front", { pad: { l: 56, r: 14, t: 12, b: 30 } }); plots.wf = new Plot("pf-wf", { xType: "time" });
    plots.live = new Plot("pf-live", { xType: "time" });
    // weight sliders and caps
    $("pf-weights").innerHTML = D.models.map((m) => `<div class="ctl"><label><span style="color:${col(m.id)}">■</span> ${m.label} <b id="pf-w-${m.id}-v"></b></label><input type="range" id="pf-w-${m.id}" min="0" max="3" step="0.25" value="${st.w[m.id]}"></div>`).join("");
    $("pf-caps").innerHTML = D.models.map((m) => `<div class="ctl"><label>${m.label} <b id="pf-c-${m.id}-v"></b></label><input type="range" id="pf-c-${m.id}" min="0" max="3" step="0.5" value="${st.cap[m.id]}"></div>`).join("");
    M.forEach((m) => {
      sliders[m] = Lab.slider(`pf-w-${m}`, (v) => (st.w[m] = v) + "×", render);
      capSl[m] = Lab.slider(`pf-c-${m}`, (v) => "0 to " + (st.cap[m] = v) + "×", () => {});
    });
    // month selectors for the fit window
    const months = [...new Set(D.days.map((d) => d.slice(0, 7)))];
    const endOf = (mo) => new Date(Date.UTC(+mo.slice(0, 4), +mo.slice(5, 7), 0)).toISOString().slice(0, 10);
    $("pf-fa").innerHTML = months.map((mo) => `<option value="${mo}" ${mo === st.fitA.slice(0, 7) ? "selected" : ""}>${mo}</option>`).join("");
    $("pf-fb").innerHTML = months.map((mo) => `<option value="${mo}" ${mo === st.fitB.slice(0, 7) ? "selected" : ""}>${mo}</option>`).join("");
    $("pf-fa").onchange = (e) => { st.fitA = e.target.value + "-01"; if (st.fitA > st.fitB) st.fitB = endOf(e.target.value); render(); renderWF(); };
    $("pf-fb").onchange = (e) => { st.fitB = endOf(e.target.value); render(); renderWF(); };
    Lab.slider("pf-cost", (v) => "£" + (st.cost = v).toFixed(2) + "/MWh", () => { render(); });
    Lab.slider("pf-dd", (v) => gbp(-(st.dd = v)), () => { renderFrontier(); });
    Lab.slider("pf-look", (v) => (st.look = v) + " months", () => renderWF());
    Lab.seg("pf-obj", (v) => { st.obj = v; });
    Lab.seg("pf-step", (v) => { st.step = +v; });
    $("pf-run").onclick = optimise;
    $("pf-reset").onclick = () => { M.forEach((m) => { st.w[m] = D.weights[m]; sliders[m].set(st.w[m]); }); render(); };
    $("pf-fitw").onclick = () => { M.forEach((m) => { st.w[m] = D.fit_weights[m]; sliders[m].set(st.w[m]); }); render(); };
    $("pf-equal").onclick = () => { M.forEach((m) => { st.w[m] = 1; sliders[m].set(1); }); render(); };
    $("pf-pub").innerHTML = M.map((m) => `${D.models[M.indexOf(m)].label}: <b>${D.weights[m]}×</b>`).join(" · ");
    render(); renderWF(); renderLive();
    Lab.onLock.push(() => { render(); renderWF(); renderLive(); });
  };
})();
