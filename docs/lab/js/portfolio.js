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
    if (s3.surf) { s3.path = []; render3d(); }
    if (cb.pts) renderCube();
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

  // Sharpe is unchanged when every weight is multiplied by k, while P&L and drawdown scale with k. So in Sharpe mode
  // the search fixes the MIX, and the size is set separately: k = drawdown limit / drawdown of the mix.
  function sharpeSizing(w, r, names) {
    const mx = Math.max(...w); if (!(mx > 0) || !(r.dd < 0)) return "";
    const mix = w.map((v) => +(v / mx).toFixed(2)), k = st.dd / -r.dd * mx, sized = w.map((v) => +(v / mx * k).toFixed(2));
    return ` Best mix (largest = 1): ${names.map((n, i) => `${n} ${mix[i]}`).join(", ")}, Sharpe <b>${r.sharpe.toFixed(2)}</b>. ` +
      `Sharpe does not depend on size, so the size is set by the drawdown limit: ${k.toFixed(2)}× that mix gives a ${gbp(-st.dd)} drawdown and ${gbp(r.pnl / mx * k)} P&amp;L` +
      `${Math.max(...sized) > 3 ? `, which needs weights above the 3× range (${sized.join(" / ")})` : ` (${sized.join(" / ")})`}.`;
  }
  function optimise() {
    const fit = idxRange(st.fitA, st.fitB), t0 = performance.now();
    lastGrid = search(mat(fit), { step: st.step, caps: st.cap, dd: st.dd, obj: st.obj });
    const n = lastGrid.all.length, ms_ = performance.now() - t0;
    if (lastGrid.best) { M.forEach((m, k) => { st.w[m] = lastGrid.best.w[k]; sliders[m].set(st.w[m]); }); }
    $("pf-opt-s").innerHTML = lastGrid.best
      ? `${n.toLocaleString()} weight combinations evaluated in ${ms_.toFixed(0)} ms. Selected: <b>${lastGrid.best.w.join(" / ")}</b>.` + (st.obj === "sharpe" ? sharpeSizing(lastGrid.best.w, lastGrid.best, ["Imb", "REMIT E", "REMIT I", "WF spread", "WF limit"]) : "")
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


  // ================================================================ animated search on the P&L / drawdown chart
  let scanRaf = 0;
  function animateSearch() {
    cancelAnimationFrame(scanRaf); cancelAnimationFrame(climbRaf);
    const fit = idxRange(st.fitA, st.fitB);
    const res = search(mat(fit), { step: st.step, caps: st.cap, dd: st.dd, obj: st.obj });
    const A = res.all, N = A.length, frames = 200, batch = Math.ceil(N / frames);
    // improving sequence: every time a feasible combination beats the best so far
    const trail = []; let bs = -Infinity;
    const score = (r) => (st.obj === "sharpe" ? r.sharpe + 1e-9 * r.pnl : r.pnl - 1e-6 * r.w.reduce((a, b) => a + b, 0));
    for (let c = 0; c < N; c++) { const r = A[c]; if (r.dd < -st.dd) continue; const v = score(r); if (v > bs) { bs = v; trail.push(c); } }
    let xmax = 0, ymin = Infinity, ymax = -Infinity;
    for (const r of A) { xmax = Math.max(xmax, -r.dd); ymin = Math.min(ymin, r.pnl); ymax = Math.max(ymax, r.pnl); }
    let k = 0;
    const blue = Lab.c("--s1"), grey = Lab.c("--muted"), good = Lab.c("--pos"), warn = Lab.c("--warn");
    const step = () => {
      k = Math.min(N, k + batch);
      const tr = trail.filter((c) => c < k), cur = tr.length ? A[tr[tr.length - 1]] : null;
      plots.front.set([
        { type: "custom", draw: (g, P) => {
          for (let c = 0; c < k; c++) { const r = A[c]; g.fillStyle = -r.dd <= st.dd ? Lab.alpha(blue, 0.45) : Lab.alpha(grey, 0.3); g.fillRect(P.X(-r.dd) - 1, P.Y(r.pnl) - 1, 2.2, 2.2); }
          // the batch just evaluated, highlighted
          g.fillStyle = warn; for (let c = Math.max(0, k - batch); c < k; c++) { const r = A[c]; g.fillRect(P.X(-r.dd) - 1.5, P.Y(r.pnl) - 1.5, 3, 3); }
          if (tr.length > 1) { g.strokeStyle = good; g.lineWidth = 1.5; g.beginPath(); tr.forEach((c, j) => { const r = A[c]; const x = P.X(-r.dd), y = P.Y(r.pnl); j ? g.lineTo(x, y) : g.moveTo(x, y); }); g.stroke(); }
          tr.forEach((c) => { const r = A[c]; g.fillStyle = good; g.beginPath(); g.arc(P.X(-r.dd), P.Y(r.pnl), 2.5, 0, 7); g.fill(); });
          if (cur) { g.strokeStyle = good; g.lineWidth = 2.5; g.beginPath(); g.arc(P.X(-cur.dd), P.Y(cur.pnl), 8, 0, 7); g.stroke(); }
        } },
        { type: "vline", x0: st.dd, color: warn, label: "drawdown limit" },
        { type: "points", x: [0, xmax * 1.03], y: [Math.min(0, ymin), ymax * 1.05], r: 0, alpha: 0, color: blue },
      ], { xFmt: (v) => gbpShort(v), yFmt: gbpShort, xLabel: "max drawdown in fit window", yLabel: "P&L", crosshair: false });
      $("pf-scan-s").innerHTML = `Combination <b>${k.toLocaleString()}</b> of ${N.toLocaleString()} · improvements so far <b>${tr.length}</b>` +
        (cur ? ` · best so far <b>${cur.w.join(" / ")}</b>: ${gbp(cur.pnl)}, drawdown ${gbp(cur.dd)}, Sharpe ${cur.sharpe.toFixed(2)}` : "");
      if (k < N) scanRaf = requestAnimationFrame(step);
      else { lastGrid = res; if (res.best) M.forEach((m, j) => { st.w[m] = res.best.w[j]; sliders[m].set(st.w[m]); }); render(); renderWF(); render3d(); }
    };
    scanRaf = requestAnimationFrame(step);
  }

  // ================================================================ 3D surface: P&L over two weights
  const s3 = { yaw: -0.75, pitch: 0.8, a: 0, b: 3, spin: true, path: [], surf: null, metric: "sharpe" };
  let climbRaf = 0, spinRaf = 0;
  function surface() {
    const fit = idxRange(st.fitA, st.fitB), rows = mat(fit), lv = []; for (let v = 0; v <= 3 + 1e-9; v += 0.25) lv.push(+v.toFixed(2));
    const w0 = wVec(), Z = [], DD = [], SH = [];
    for (const u of lv) { const zr = [], dr = [], sr = []; for (const v of lv) { const w = w0.slice(); w[s3.a] = u; w[s3.b] = v; const x = series(rows, w), q = stats(x); zr.push(q.pnl); dr.push(q.dd); sr.push(q.sharpe); } Z.push(zr); DD.push(dr); SH.push(sr); }
    const Hh = s3.metric === "sharpe" ? SH : s3.metric === "dd" ? DD : Z;
    let zmin = Infinity, zmax = -Infinity; Hh.flat().forEach((z) => { zmin = Math.min(zmin, z); zmax = Math.max(zmax, z); });
    if (zmax - zmin < 1e-6) zmax = zmin + 1;
    s3.surf = { lv, Z, DD, SH, H: Hh, zmin, zmax };
  }
  function proj(x, y, z, W, H) {
    const S = s3.surf, px = x / 3 - 0.5, py = y / 3 - 0.5, pz = ((z - S.zmin) / (S.zmax - S.zmin) - 0.5) * 0.75;
    const ca = Math.cos(s3.yaw), sa = Math.sin(s3.yaw), cb = Math.cos(s3.pitch), sb = Math.sin(s3.pitch);
    const x1 = px * ca - py * sa, y1 = px * sa + py * ca;
    const sy = pz * cb + y1 * sb, depth = y1 * cb - pz * sb;
    const f = 1 / (1 + depth * 0.35), sc = Math.min(W, H * 1.3) * 0.5;
    return [W / 2 + x1 * sc * f, H * 0.47 - sy * sc * f, depth];
  }
  function draw3d() {
    const c = $("pf-3d"); if (!c || !s3.surf || c.offsetParent === null) return;
    const dpr = window.devicePixelRatio || 1, r = c.parentElement.getBoundingClientRect(), W = r.width, H = r.height;
    if (c.width !== Math.round(W * dpr)) { c.width = Math.round(W * dpr); c.height = Math.round(H * dpr); }
    const g = c.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H);
    const S = s3.surf, L = S.lv, n = L.length, quads = [];
    for (let i = 0; i < n - 1; i++) for (let j = 0; j < n - 1; j++) {
      const pts = [[i, j], [i + 1, j], [i + 1, j + 1], [i, j + 1]].map(([a, b]) => proj(L[a], L[b], S.H[a][b], W, H));
      const zc = (S.H[i][j] + S.H[i + 1][j] + S.H[i + 1][j + 1] + S.H[i][j + 1]) / 4;
      const ok = Math.min(S.DD[i][j], S.DD[i + 1][j], S.DD[i + 1][j + 1], S.DD[i][j + 1]) >= -st.dd;
      quads.push({ pts, d: pts.reduce((s, p) => s + p[2], 0) / 4, t: (zc - S.zmin) / (S.zmax - S.zmin), ok });
    }
    // floor grid and axes
    const axis = Lab.c("--axis"), muted = Lab.c("--muted");
    g.strokeStyle = Lab.c("--grid"); g.lineWidth = 1;
    for (const v of [0, 1, 2, 3]) { let a = proj(v, 0, S.zmin, W, H), b = proj(v, 3, S.zmin, W, H); g.beginPath(); g.moveTo(a[0], a[1]); g.lineTo(b[0], b[1]); g.stroke(); a = proj(0, v, S.zmin, W, H); b = proj(3, v, S.zmin, W, H); g.beginPath(); g.moveTo(a[0], a[1]); g.lineTo(b[0], b[1]); g.stroke(); }
    quads.sort((p, q) => q.d - p.d);
    const lo = Lab.c("--s1"), hi = Lab.c("--pos");
    const mix = (t) => { const h = (x) => [parseInt(x.slice(1, 3), 16), parseInt(x.slice(3, 5), 16), parseInt(x.slice(5, 7), 16)]; const A = h(lo), B = h(hi); return `rgb(${A.map((v, k) => Math.round(v + (B[k] - v) * t)).join(",")})`; };
    for (const q of quads) {
      g.beginPath(); q.pts.forEach((p, k) => (k ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1]))); g.closePath();
      g.fillStyle = mix(q.t); g.globalAlpha = q.ok ? 0.95 : 0.28; g.fill(); g.globalAlpha = 1;
      g.strokeStyle = Lab.alpha(Lab.c("--bg").length === 7 ? Lab.c("--bg") : "#000000", 0.35); g.lineWidth = 0.6; g.stroke();
    }
    // axis labels
    g.font = "11px " + Lab.c("--mono"); g.fillStyle = muted; g.textAlign = "center";
    for (const v of [0, 1, 2, 3]) { let p = proj(v, -0.25, S.zmin, W, H); g.fillText(v + "×", p[0], p[1] + 4); p = proj(-0.25, v, S.zmin, W, H); g.fillText(v + "×", p[0], p[1] + 4); }
    let p = proj(1.5, -0.55, S.zmin, W, H); g.fillStyle = Lab.c("--text"); g.fillText(D.models[s3.a].label, p[0], p[1] + 6);
    p = proj(-0.55, 1.5, S.zmin, W, H); g.fillText(D.models[s3.b].label, p[0], p[1] + 6);
    // current weights marker and climb path
    const w = wVec(), zAt = (u, v) => { const i = Math.round(u / 0.25), j = Math.round(v / 0.25); return S.H[i] ? S.H[i][j] : null; };
    if (s3.path.length) {
      g.strokeStyle = Lab.c("--warn"); g.lineWidth = 2.5; g.beginPath();
      s3.path.forEach(([u, v], k) => { const q = proj(u, v, zAt(u, v), W, H); k ? g.lineTo(q[0], q[1] - 2) : g.moveTo(q[0], q[1] - 2); }); g.stroke();
      s3.path.forEach(([u, v]) => { const q = proj(u, v, zAt(u, v), W, H); g.fillStyle = Lab.c("--warn"); g.beginPath(); g.arc(q[0], q[1] - 2, 3, 0, 7); g.fill(); });
    }
    const z = zAt(w[s3.a], w[s3.b]);
    if (z != null) { const q = proj(w[s3.a], w[s3.b], z, W, H), q0 = proj(w[s3.a], w[s3.b], S.zmin, W, H);
      g.strokeStyle = Lab.c("--text"); g.setLineDash([3, 3]); g.beginPath(); g.moveTo(q0[0], q0[1]); g.lineTo(q[0], q[1]); g.stroke(); g.setLineDash([]);
      g.fillStyle = Lab.c("--text"); g.beginPath(); g.arc(q[0], q[1] - 2, 5, 0, 7); g.fill(); }
    // z scale
    g.textAlign = "left"; g.fillStyle = muted; const f3 = (v) => (s3.metric === "sharpe" ? v.toFixed(2) : gbpShort(v));
    g.fillText(`height = fit-window ${{ sharpe: "Sharpe ratio", pnl: "P&L", dd: "max drawdown" }[s3.metric]}, ${f3(S.zmin)} to ${f3(S.zmax)}`, 8, 16);
    g.fillText("faded = drawdown beyond the limit · drag to rotate", 8, 31);
  }
  function render3d() { surface(); draw3d(); }
  function spin() { cancelAnimationFrame(spinRaf); const go = () => { if (s3.spin) { s3.yaw += 0.004; draw3d(); } spinRaf = requestAnimationFrame(go); }; spinRaf = requestAnimationFrame(go); }
  // hill climb on the 2-weight surface: from 0/0, move to the best feasible neighbour until none is better
  function climb() {
    cancelAnimationFrame(climbRaf); render3d();
    // objective: any point inside the drawdown limit beats any point outside it; outside, a smaller breach is better
    const S = s3.surf, n = S.lv.length, Ob = st.obj === "sharpe" ? S.SH : S.Z, obj = (i, j) => (-S.DD[i][j] <= st.dd ? Ob[i][j] : -1e12 + S.DD[i][j] + st.dd);
    let i = 0, j = 0; s3.path = [[0, 0]];
    let t0 = 0;
    const stepFn = (ts) => {
      if (ts - t0 > 380) {
        t0 = ts; let bi = i, bj = j, bz = obj(i, j);
        for (let di = -1; di <= 1; di++) for (let dj = -1; dj <= 1; dj++) { const a = i + di, b = j + dj; if (a < 0 || b < 0 || a >= n || b >= n) continue; if (obj(a, b) > bz) { bz = obj(a, b); bi = a; bj = b; } }
        const done = bi === i && bj === j; i = bi; j = bj;
        if (!done) s3.path.push([S.lv[i], S.lv[j]]);
        $("pf-3d-s").innerHTML = `Hill climb step ${s3.path.length - 1}: ${D.models[s3.a].label} ${S.lv[i]}×, ${D.models[s3.b].label} ${S.lv[j]}× · P&L ${gbp(S.Z[i][j])}, Sharpe ${S.SH[i][j].toFixed(2)}, drawdown ${gbp(S.DD[i][j])}` + (done ? `. <b>No better neighbour: optimum on this slice${S.DD[i][j] < -st.dd ? ", but it breaches the drawdown limit, so the other three weights are too large" : ""}.</b>` : "");
        draw3d();
        if (done) { st.w[M[s3.a]] = S.lv[i]; st.w[M[s3.b]] = S.lv[j]; sliders[M[s3.a]].set(S.lv[i]); sliders[M[s3.b]].set(S.lv[j]); render(); draw3d(); return; }
      }
      climbRaf = requestAnimationFrame(stepFn);
    };
    climbRaf = requestAnimationFrame(stepFn);
  }
  function init3d() {
    const c = $("pf-3d"); let drag = null;
    c.addEventListener("pointerdown", (e) => { drag = [e.clientX, e.clientY]; s3.spin = false; c.setPointerCapture(e.pointerId); });
    c.addEventListener("pointermove", (e) => { if (!drag) return; s3.yaw += (e.clientX - drag[0]) * 0.01; s3.pitch = Math.max(0.1, Math.min(1.45, s3.pitch + (e.clientY - drag[1]) * 0.01)); drag = [e.clientX, e.clientY]; draw3d(); });
    c.addEventListener("pointerup", () => (drag = null));
    const opts = D.models.map((m, k) => `<option value="${k}">${m.label}</option>`).join("");
    $("pf-3d-a").innerHTML = opts; $("pf-3d-b").innerHTML = opts; $("pf-3d-a").value = s3.a; $("pf-3d-b").value = s3.b;
    $("pf-3d-a").onchange = (e) => { s3.a = +e.target.value; s3.path = []; render3d(); };
    $("pf-3d-b").onchange = (e) => { s3.b = +e.target.value; s3.path = []; render3d(); };
    Lab.seg("pf-3d-m", (v) => { s3.metric = v; render3d(); });
    $("pf-3d-spin").onclick = () => { s3.spin = !s3.spin; };
    $("pf-3d-climb").onclick = climb;
    $("pf-scan").onclick = animateSearch;
    new ResizeObserver(() => draw3d()).observe(c.parentElement);
    render3d(); spin();
  }


  // ================================================================ 3D cube: one axis per strategy
  // Axis weight g scales a strategy's models together, keeping their current slider mix (largest model = g).
  const GROUPS = [{ name: "Imbalance", ids: ["imbalance"] }, { name: "REMIT", ids: ["remit_E", "remit_I"] }, { name: "Weather fade", ids: ["ridge_spread3", "ridge_limit3"] }];
  const cb = { yaw: -0.65, pitch: 0.42, spin: true, metric: "sharpe", show: "all", pts: null, k: Infinity, trail: [], raf: 0, spinRaf: 0 };
  function mixOf(ids) { const v = ids.map((m) => st.w[m]), mx = Math.max(...v); return mx > 0 ? v.map((x) => x / mx) : v.map(() => 1); }
  function cubeCompute() {
    const fit = idxRange(st.fitA, st.fitB), rows = mat(fit), K = M.length;
    // collapse each strategy to one daily series at weight 1 (current mix)
    const G = GROUPS.map((gr) => { const mix = mixOf(gr.ids), ks = gr.ids.map((m) => M.indexOf(m)); return rows.map((r) => ks.reduce((s, k, j) => s + r[k] * mix[j], 0)); });
    const lv = []; for (let v = 0; v <= 3 + 1e-9; v += 0.25) lv.push(+v.toFixed(2));
    const pts = [], n = fit.length;
    for (const a of lv) for (const b of lv) for (const c of lv) {
      if (!a && !b && !c) continue;
      let s = 0, s2 = 0, cum = 0, peak = 0, dd = 0;
      for (let d = 0; d < n; d++) { const v = a * G[0][d] + b * G[1][d] + c * G[2][d]; s += v; s2 += v * v; cum += v; if (cum > peak) peak = cum; if (cum - peak < dd) dd = cum - peak; }
      const m = s / n, sd = Math.sqrt(Math.max(0, (s2 / n - m * m) * n / Math.max(1, n - 1)));
      pts.push({ w: [a, b, c], pnl: s, dd, sharpe: sd > 0 ? (m / sd) * Math.sqrt(365) : 0 });
    }
    const score = (r) => (r.dd < -st.dd ? -Infinity : st.obj === "sharpe" ? r.sharpe + 1e-9 * r.pnl : r.pnl - 1e-6 * (r.w[0] + r.w[1] + r.w[2]));
    let best = null, bs = -Infinity; const trail = [];
    pts.forEach((r, i) => { const v = score(r); if (v > bs) { bs = v; best = r; trail.push(i); } });
    cb.pts = pts; cb.best = best; cb.trail = trail;
  }
  function cproj(x, y, z, W, H) {
    const px = x / 3 - 0.5, py = y / 3 - 0.5, pz = z / 3 - 0.5;
    const ca = Math.cos(cb.yaw), sa = Math.sin(cb.yaw), cp = Math.cos(cb.pitch), sp = Math.sin(cb.pitch);
    const x1 = px * ca - py * sa, y1 = px * sa + py * ca;
    const sy = pz * cp + y1 * sp, depth = y1 * cp - pz * sp;
    const f = 1 / (1 + depth * 0.35), sc = Math.min(W, H * 1.2) * 0.46;
    return [W / 2 + x1 * sc * f, H * 0.56 - sy * sc * f, depth, f];
  }
  const metricOf = (r) => (cb.metric === "sharpe" ? r.sharpe : cb.metric === "dd" ? r.dd : r.pnl);
  function drawCube() {
    const c = $("pf-cube"); if (!c || !cb.pts || c.offsetParent === null) return;
    const dpr = window.devicePixelRatio || 1, rc = c.parentElement.getBoundingClientRect(), W = rc.width, H = rc.height;
    if (c.width !== Math.round(W * dpr)) { c.width = Math.round(W * dpr); c.height = Math.round(H * dpr); }
    const g = c.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H);
    const muted = Lab.c("--muted"), text = Lab.c("--text");
    // cube edges
    g.strokeStyle = Lab.c("--axis"); g.lineWidth = 1;
    const E = [[0,0,0,3,0,0],[0,0,0,0,3,0],[0,0,0,0,0,3],[3,0,0,3,3,0],[3,0,0,3,0,3],[0,3,0,3,3,0],[0,3,0,0,3,3],[0,0,3,3,0,3],[0,0,3,0,3,3],[3,3,0,3,3,3],[3,0,3,3,3,3],[0,3,3,3,3,3]];
    g.globalAlpha = 0.5; for (const e of E) { const a = cproj(e[0], e[1], e[2], W, H), b = cproj(e[3], e[4], e[5], W, H); g.beginPath(); g.moveTo(a[0], a[1]); g.lineTo(b[0], b[1]); g.stroke(); } g.globalAlpha = 1;
    // colour scale over the visible, feasible range
    const k = Math.min(cb.k, cb.pts.length), vis = [];
    for (let i = 0; i < k; i++) { const r = cb.pts[i], ok = r.dd >= -st.dd; if (cb.show === "ok" && !ok) continue; vis.push(i); }
    let lo = Infinity, hi = -Infinity; for (const i of vis) { const v = metricOf(cb.pts[i]); lo = Math.min(lo, v); hi = Math.max(hi, v); }
    if (cb.show === "top") { const th = lo + (hi - lo) * 0.9; for (let j = vis.length - 1; j >= 0; j--) if (metricOf(cb.pts[vis[j]]) < th) vis.splice(j, 1); }
    if (!(hi > lo)) hi = lo + 1;
    const ramp = [Lab.c("--s1"), Lab.c("--s3"), Lab.c("--pos"), Lab.c("--warn")];
    const hx = (x) => [parseInt(x.slice(1, 3), 16), parseInt(x.slice(3, 5), 16), parseInt(x.slice(5, 7), 16)];
    const R = ramp.map(hx), col = (t) => { t = Math.max(0, Math.min(1, t)) * (R.length - 1); const i = Math.min(R.length - 2, Math.floor(t)), f = t - i; return `rgb(${R[i].map((v, j) => Math.round(v + (R[i + 1][j] - v) * f)).join(",")})`; };
    const P = vis.map((i) => { const r = cb.pts[i], q = cproj(r.w[0], r.w[1], r.w[2], W, H); return { r, q, ok: r.dd >= -st.dd }; }).sort((a, b) => b.q[2] - a.q[2]);
    for (const { r, q, ok } of P) {
      g.fillStyle = col((metricOf(r) - lo) / (hi - lo)); g.globalAlpha = ok ? 0.9 : 0.16;
      const rad = (ok ? 2.7 : 1.8) * q[3]; g.beginPath(); g.arc(q[0], q[1], rad, 0, 7); g.fill();
    }
    g.globalAlpha = 1;
    // search trail (best so far, in evaluation order)
    const tr = cb.trail.filter((i) => i < k);
    if (tr.length > 1) { g.strokeStyle = text; g.lineWidth = 1.4; g.setLineDash([4, 3]); g.beginPath(); tr.forEach((i, j) => { const r = cb.pts[i], q = cproj(r.w[0], r.w[1], r.w[2], W, H); j ? g.lineTo(q[0], q[1]) : g.moveTo(q[0], q[1]); }); g.stroke(); g.setLineDash([]); }
    const cur = tr.length ? cb.pts[tr[tr.length - 1]] : null;
    if (cur) { const q = cproj(cur.w[0], cur.w[1], cur.w[2], W, H); g.strokeStyle = text; g.lineWidth = 2.5; g.beginPath(); g.arc(q[0], q[1], 9, 0, 7); g.stroke();
      g.fillStyle = text; g.font = "600 12px " + Lab.c("--sans"); g.textAlign = "left"; g.fillText(`${k < cb.pts.length ? "best so far" : "optimum"} ${cur.w.join(" / ")}`, q[0] + 13, q[1] - 6); }
    // axis labels
    g.font = "11px " + Lab.c("--mono"); g.fillStyle = muted; g.textAlign = "center";
    for (const v of [0, 1, 2, 3]) { let q = cproj(v, -0.3, 0, W, H); g.fillText(v + "×", q[0], q[1] + 4); q = cproj(-0.3, v, 0, W, H); g.fillText(v + "×", q[0], q[1] + 4); q = cproj(-0.3, 3.3, v, W, H); g.fillText(v + "×", q[0], q[1]); }
    g.fillStyle = text; g.font = "600 12px " + Lab.c("--sans");
    let q = cproj(1.5, -0.75, 0, W, H); g.fillText(GROUPS[0].name, q[0], q[1] + 6);
    q = cproj(-0.75, 1.5, 0, W, H); g.fillText(GROUPS[1].name, q[0], q[1] + 6);
    q = cproj(0, 0, 3.35, W, H); g.fillText(GROUPS[2].name + " ↑", q[0], q[1]);
    // legend
    g.font = "11px " + Lab.c("--mono"); g.textAlign = "left"; g.fillStyle = muted;
    const f3 = (v) => (cb.metric === "sharpe" ? v.toFixed(2) : gbpShort(v));
    const name = { sharpe: "Sharpe ratio", pnl: "P&L", dd: "max drawdown" }[cb.metric];
    g.fillText(`colour = fit-window ${name}`, 8, 16);
    for (let i = 0; i < 120; i++) { g.fillStyle = col(i / 119); g.fillRect(8 + i, 24, 1.2, 8); }
    g.fillStyle = muted; g.fillText(f3(lo), 8, 46); g.textAlign = "right"; g.fillText(f3(hi), 128, 46);
    g.textAlign = "left"; g.fillText("faint = drawdown beyond the limit · drag to rotate", 8, 62);
    if (k < cb.pts.length) g.fillText(`evaluated ${k.toLocaleString()} of ${cb.pts.length.toLocaleString()}`, 8, 78);
  }
  function renderCube() { cubeCompute(); cubeText(); drawCube(); }
  function cubeText() {
    const b = cb.best, corner = b && b.w.some((v) => v >= 3), mix = GROUPS.map((gr) => gr.ids.length > 1 ? `${gr.name} ${mixOf(gr.ids).map((v) => +v.toFixed(2)).join(" : ")}` : null).filter(Boolean).join(", ");
    const sh = st.obj === "sharpe";
    $("pf-cube-s").innerHTML = b ? `<b>${sh ? "Max Sharpe" : "Max P&amp;L"}</b> optimum on the cube (${cb.pts.length.toLocaleString()} points): imbalance <b>${b.w[0]}×</b>, REMIT <b>${b.w[1]}×</b>, weather fade <b>${b.w[2]}×</b>. P&amp;L ${gbp(b.pnl)}, Sharpe ${b.sharpe.toFixed(2)}, drawdown ${gbp(b.dd)}. Mix within each strategy: ${mix}.` +
      (sh ? sharpeSizing(b.w, b, ["imbalance", "REMIT", "weather fade"]) : corner ? " P&amp;L rises in proportion to size and every strategy made money in the fit window, so the optimum sits on the 3× face: the weight range, not the drawdown limit, stops it. Switch to Max Sharpe, or lower the drawdown limit, for an optimum inside the cube." : "")
      : "No point on the cube stays inside the drawdown limit.";
  }
  function animateCube() {
    cancelAnimationFrame(cb.raf); cubeCompute(); cubeText(); cb.k = 0;
    const N = cb.pts.length, per = Math.ceil(N / 180);
    const go = () => { cb.k = Math.min(N, cb.k + per); drawCube(); if (cb.k < N) cb.raf = requestAnimationFrame(go); else cb.k = Infinity; };
    cb.raf = requestAnimationFrame(go);
  }
  function initCube() {
    const c = $("pf-cube"); let drag = null;
    c.addEventListener("pointerdown", (e) => { drag = [e.clientX, e.clientY]; cb.spin = false; c.setPointerCapture(e.pointerId); });
    c.addEventListener("pointermove", (e) => { if (!drag) return; cb.yaw += (e.clientX - drag[0]) * 0.01; cb.pitch = Math.max(-0.2, Math.min(1.45, cb.pitch + (e.clientY - drag[1]) * 0.01)); drag = [e.clientX, e.clientY]; drawCube(); });
    c.addEventListener("pointerup", () => (drag = null));
    Lab.seg("pf-cube-m", (v) => { cb.metric = v; drawCube(); });
    Lab.seg("pf-cube-show", (v) => { cb.show = v; drawCube(); });
    $("pf-cube-play").onclick = animateCube;
    $("pf-cube-spin").onclick = () => { cb.spin = !cb.spin; };
    $("pf-cube-use").onclick = () => { if (!cb.best) return; GROUPS.forEach((gr, j) => { const mix = mixOf(gr.ids); gr.ids.forEach((m, k) => { st.w[m] = +(cb.best.w[j] * mix[k]).toFixed(2); sliders[m].set(st.w[m]); }); }); render(); };
    new ResizeObserver(() => drawCube()).observe(c.parentElement);
    const spinF = () => { if (cb.spin) { cb.yaw += 0.004; drawCube(); } cb.spinRaf = requestAnimationFrame(spinF); };
    renderCube(); cb.spinRaf = requestAnimationFrame(spinF);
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
    Lab.slider("pf-dd", (v) => gbp(-(st.dd = v)), () => { renderFrontier(); draw3d(); if (cb.pts) renderCube(); });
    Lab.slider("pf-look", (v) => (st.look = v) + " months", () => renderWF());
    const setObj = (v) => {
      st.obj = v;
      ["pf-obj", "pf-cube-obj", "pf-3d-obj"].forEach((id) => $(id).querySelectorAll("button").forEach((x) => x.classList.toggle("on", x.dataset.v === v)));
      if (cb.pts) renderCube();
      if (s3.surf) { s3.path = []; draw3d(); }
    };
    ["pf-obj", "pf-cube-obj", "pf-3d-obj"].forEach((id) => Lab.seg(id, setObj));
    Lab.seg("pf-step", (v) => { st.step = +v; });
    $("pf-run").onclick = optimise;
    $("pf-reset").onclick = () => { M.forEach((m) => { st.w[m] = D.weights[m]; sliders[m].set(st.w[m]); }); render(); };
    $("pf-fitw").onclick = () => { M.forEach((m) => { st.w[m] = D.fit_weights[m]; sliders[m].set(st.w[m]); }); render(); };
    $("pf-equal").onclick = () => { M.forEach((m) => { st.w[m] = 1; sliders[m].set(1); }); render(); };
    $("pf-pub").innerHTML = M.map((m) => `${D.models[M.indexOf(m)].label}: <b>${D.weights[m]}×</b>`).join(" · ");
    render(); renderWF(); renderLive(); init3d(); initCube();
    Lab.onLock.push(() => { render(); renderWF(); renderLive(); });
    // shared with the pipeline animation (pf-flow.js)
    Lab.pf = { D, M, st, net, COL, walkForward };
  };
})();
