// Imbalance tab: in-browser logistic regression (gradient-descent animation + Newton walk-forward),
// trade pricing walkthrough and a fully recomputed backtest.
(function () {
  const { Plot, gbp, gbpShort, fmtNum } = LabPlot;
  const $ = Lab.$;
  const SHORT = {
    niv_last: "NIV last", niv_prev: "NIV prev", niv_mean_2h: "NIV 2h", niv_mean_24h: "NIV 24h", ngc_imbal: "NESO imbal",
    spread_last: "Gap last", spread_mean_2h: "Gap 2h", spread_mean_24h: "Gap 24h", wind_err_mean_2h: "Wind err", demand_err_mean_2h: "Demand err",
    wind_rev: "Wind rev", shape_median_28d: "HH shape", tod: "Time of day", sp_sin: "ToD sin", sp_cos: "ToD cos", b: "Bias",
  };
  let D, N, T, dayKey, dayList, idx = {}, monthStarts = [];
  const st = { feats: [], C: 1, lr: 0.2, edge: 0.2, mw: 50, ramp: 0.15, cost: 1, dir: "both", wf: "wf" };
  let cols = {};          // name -> Float64Array (raw, null -> 0)
  let y, valid;           // y: 1 if spread > 0; valid: spread not null
  let gd = null, playing = false, wfCache = null, picked = null;
  const plots = {};

  // ------------------------------------------------------------------ data prep
  function prep(d) {
    D = d; N = d.n;
    T = new Float64Array(N);
    for (let i = 0; i < N; i++) T[i] = (d.t0 + 30 * i) * 60000;
    const fmt = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/London" });
    dayKey = new Int32Array(N); dayList = [];
    let last = "", k = -1;
    for (let i = 0; i < N; i++) {
      if (i % 2 === 0 || i === 0) { const s = fmt.format(T[i]); if (s !== last) { last = s; k++; dayList.push(s); } }
      dayKey[i] = k;
    }
    const at = (iso) => { const ms = Date.parse(iso + "T00:00:00Z"); return Math.max(0, Math.min(N, Math.round((ms / 60000 - d.t0) / 30))); };
    idx = { trainEnd: at(d.split.train_end), validEnd: at(d.split.valid_end), testEnd: at(d.split.test_end) };
    for (let m = Date.UTC(2024, 0, 1); ; m = Date.UTC(new Date(m).getUTCFullYear(), new Date(m).getUTCMonth() + 1, 1)) {
      const i = Math.round((m / 60000 - d.t0) / 30); if (i >= N) break; monthStarts.push(Math.max(0, i));
    }
    y = new Uint8Array(N); valid = new Uint8Array(N);
    for (let i = 0; i < N; i++) { const s = d.spread[i]; valid[i] = s != null ? 1 : 0; y[i] = s > 0 ? 1 : 0; }
    for (const [k2, arr] of Object.entries(d.features)) { const a = new Float64Array(N); for (let i = 0; i < N; i++) a[i] = arr[i] == null ? 0 : arr[i]; cols[k2] = a; }
    const ss = new Float64Array(N), sc = new Float64Array(N);
    for (let i = 0; i < N; i++) { const ang = 2 * Math.PI * d.sp[i] / 48; ss[i] = Math.sin(ang); sc[i] = Math.cos(ang); }
    cols.sp_sin = ss; cols.sp_cos = sc;
    st.feats = d.default.slice().concat(["tod"]);
  }
  const featCols = () => st.feats.flatMap((f) => (f === "tod" ? ["sp_sin", "sp_cos"] : [f]));
  const periodOf = (i) => (i < idx.trainEnd ? "train" : i < idx.validEnd ? "val" : i < idx.testEnd ? "test" : "live");

  // ------------------------------------------------------------------ model fitting
  // rows: training rows = valid spread, non-zero, in [a, b)
  function rowsIn(a, b) { const r = []; for (let i = a; i < b; i++) if (valid[i] && D.spread[i] !== 0) r.push(i); return r; }
  function scaler(names, rows) {
    const mu = [], sd = [];
    for (const n of names) {
      const c = cols[n]; let s = 0, s2 = 0;
      for (const i of rows) { s += c[i]; s2 += c[i] * c[i]; }
      const m = s / rows.length; mu.push(m); sd.push(Math.sqrt(Math.max(1e-12, s2 / rows.length - m * m)));
    }
    return { mu, sd };
  }
  function design(names, rows, sc) {
    const k = names.length, X = new Float64Array(rows.length * k), Y = new Float64Array(rows.length);
    rows.forEach((i, r) => { for (let j = 0; j < k; j++) X[r * k + j] = (cols[names[j]][i] - sc.mu[j]) / sc.sd[j]; Y[r] = y[i]; });
    return { X, Y, n: rows.length, k };
  }
  // Newton's method for L2 logistic regression, sklearn objective: 0.5||w||^2 + C * sum(logloss); intercept unpenalised.
  function newton(M, C, init) {
    const { X, Y, n, k } = M, K = k + 1;
    let w = init ? Float64Array.from(init) : new Float64Array(K);  // w[0..k-1], w[k] = bias
    for (let it = 0; it < 25; it++) {
      const g = new Float64Array(K), H = new Float64Array(K * K);
      for (let r = 0; r < n; r++) {
        let z = w[k]; const o = r * k;
        for (let j = 0; j < k; j++) z += w[j] * X[o + j];
        const p = 1 / (1 + Math.exp(-z)), e = p - Y[r], s = p * (1 - p);
        for (let j = 0; j < k; j++) {
          const xj = X[o + j]; g[j] += e * xj; const sx = s * xj;
          for (let l = 0; l <= j; l++) H[j * K + l] += sx * X[o + l];
          H[k * K + j] += sx;
        }
        g[k] += e; H[k * K + k] += s;
      }
      for (let j = 0; j < K; j++) for (let l = 0; l < j; l++) H[l * K + j] = H[j * K + l];
      for (let j = 0; j < k; j++) { g[j] = C * g[j] + w[j]; for (let l = 0; l < K; l++) H[j * K + l] *= C; H[j * K + j] += 1; }
      g[k] *= C; for (let l = 0; l < k; l++) H[k * K + l] *= C; H[k * K + k] *= C;
      const step = solve(H, g, K);
      let mx = 0; for (let j = 0; j < K; j++) { w[j] -= step[j]; mx = Math.max(mx, Math.abs(step[j])); }
      if (mx < 1e-7) break;
    }
    return w;
  }
  function solve(A, b, n) { // Gaussian elimination with partial pivoting
    const M = Float64Array.from(A), x = Float64Array.from(b);
    for (let c = 0; c < n; c++) {
      let p = c; for (let r = c + 1; r < n; r++) if (Math.abs(M[r * n + c]) > Math.abs(M[p * n + c])) p = r;
      if (p !== c) { for (let j = 0; j < n; j++) { const t = M[c * n + j]; M[c * n + j] = M[p * n + j]; M[p * n + j] = t; } const t = x[c]; x[c] = x[p]; x[p] = t; }
      const d = M[c * n + c] || 1e-12;
      for (let r = c + 1; r < n; r++) { const f = M[r * n + c] / d; if (!f) continue; for (let j = c; j < n; j++) M[r * n + j] -= f * M[c * n + j]; x[r] -= f * x[c]; }
    }
    for (let c = n - 1; c >= 0; c--) { let s = x[c]; for (let j = c + 1; j < n; j++) s -= M[c * n + j] * x[j]; x[c] = s / (M[c * n + c] || 1e-12); }
    return x;
  }
  function fitModel(endIdx, init) {
    const names = featCols(), rows = rowsIn(0, endIdx), sc = scaler(names, rows);
    const w = newton(design(names, rows, sc), st.C, init);
    return { names, sc, w, end: endIdx, n: rows.length };
  }
  function prob(m, i) {
    const k = m.names.length; let z = m.w[k];
    for (let j = 0; j < k; j++) z += m.w[j] * (cols[m.names[j]][i] - m.sc.mu[j]) / m.sc.sd[j];
    return 1 / (1 + Math.exp(-z));
  }

  // walk-forward probabilities from the validation start; cached until features or C change
  function walkForward() {
    const key = featCols().join() + "|" + st.C + "|" + st.wf;
    if (wfCache && wfCache.key === key) return wfCache;
    const p = new Float64Array(N).fill(NaN), models = {};
    let prev = null;
    const once = st.wf === "once" ? fitModel(idx.trainEnd) : null;
    for (const m0 of monthStarts) {
      if (m0 < idx.trainEnd) continue;
      const mi = monthStarts.indexOf(m0), m1 = monthStarts[mi + 1] || N;
      const m = once || fitModel(m0, prev && prev.w.length === featCols().length + 1 ? prev.w : null);
      prev = m; models[m0] = m;
      for (let i = m0; i < m1; i++) p[i] = prob(m, i);
    }
    wfCache = { key, p, models };
    return wfCache;
  }
  function modelFor(i) {
    const wf = walkForward();
    let m0 = 0; for (const s of monthStarts) if (s <= i) m0 = s;
    if (wf.models[m0]) return wf.models[m0];
    const k = "early" + m0 + featCols().join() + st.C;
    return (wf.models[k] ||= fitModel(Math.max(m0, monthStarts[3])));
  }

  // ------------------------------------------------------------------ trading rule
  function position(p) {
    const d = p - 0.5, a = Math.abs(d);
    if (!(a > st.edge)) return 0;
    if (st.dir === "long" && d < 0) return 0;
    if (st.dir === "short" && d > 0) return 0;
    const conf = Math.min(1, Math.max(0, (a - st.edge) / st.ramp));
    return Math.sign(d) * st.mw * Math.max(conf, 0.3);
  }
  function backtest() {
    const { p } = walkForward();
    const per = { val: newAgg(), test: newAgg(), live: newAgg() };
    const nDays = dayList.length, gross = new Float64Array(nDays), mwh = new Float64Array(nDays);
    const pos = new Float64Array(N);
    const byHour = { val: new Float64Array(24), test: new Float64Array(24) };
    const buckets = [5, 10, 20, 50, Infinity], bl = { long: new Float64Array(5), short: new Float64Array(5) };
    for (let i = idx.trainEnd; i < N; i++) {
      if (!valid[i] || isNaN(p[i])) continue;
      const q = position(p[i]); pos[i] = q;
      if (!q) continue;
      const s = D.spread[i], g = q * 0.5 * s, v = Math.abs(q) * 0.5, net = g - v * st.cost;
      const a = per[periodOf(i)]; if (!a) continue;
      a.pnl += net; a.gross += g; a.mwh += v; a.trades++; if (s !== 0) { a.dec++; if (Math.sign(q) === Math.sign(s)) a.hit++; }
      gross[dayKey[i]] += g; mwh[dayKey[i]] += v;
      const per_ = periodOf(i);
      if (byHour[per_]) byHour[per_][Math.floor(D.sp[i] / 2)] += net;
      if (per_ === "val" || (per_ === "test" && Lab.testOpen)) { let b = 0; while (Math.abs(s) >= buckets[b]) b++; bl[q > 0 ? "long" : "short"][b] += net; }
    }
    const d0 = dayKey[idx.trainEnd], dv = dayKey[idx.validEnd], dt = dayKey[Math.min(N - 1, idx.testEnd)];
    const daily = new Float64Array(nDays); for (let k = 0; k < nDays; k++) daily[k] = gross[k] - mwh[k] * st.cost;
    per.val.st = Lab.dailyStats(daily.slice(d0, dv)); per.test.st = Lab.dailyStats(daily.slice(dv, dt)); per.live.st = Lab.dailyStats(daily.slice(dt, dayKey[N - 1] + 1));
    return { per, daily, gross, mwh, d0, dv, dt, pos, byHour, bl, p };
  }
  const newAgg = () => ({ pnl: 0, gross: 0, mwh: 0, trades: 0, hit: 0, dec: 0 });

  // ------------------------------------------------------------------ STEP 1: gradient descent animation
  function gdInit() {
    const names = featCols(), rows = rowsIn(0, idx.trainEnd), vrows = rowsIn(idx.trainEnd, idx.validEnd);
    const sc = scaler(names, rows);
    gd = { names, sc, M: design(names, rows, sc), V: design(names, vrows, sc), w: new Float64Array(names.length + 1), epoch: 0, hist: { tr: [], va: [], ep: [] } };
    // a fixed sample of training points for the scatter
    let seed = 7; const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
    gd.sample = []; for (let s = 0; s < 1400; s++) gd.sample.push(rows[Math.floor(rnd() * rows.length)]);
    gd.solved = newton(gd.M, st.C);
    gdEval(); drawGD();
  }
  function lossOf(M, w) {
    const { X, Y, n, k } = M; let L = 0, acc = 0;
    for (let r = 0; r < n; r++) { let z = w[k]; for (let j = 0; j < k; j++) z += w[j] * X[r * k + j]; const p = 1 / (1 + Math.exp(-z)); L -= Y[r] ? Math.log(p + 1e-12) : Math.log(1 - p + 1e-12); acc += (p > 0.5) === !!Y[r]; }
    return { loss: L / n, acc: acc / n };
  }
  function gdStep() {
    const { X, Y, n, k } = gd.M, w = gd.w, g = new Float64Array(k + 1);
    for (let r = 0; r < n; r++) { let z = w[k]; const o = r * k; for (let j = 0; j < k; j++) z += w[j] * X[o + j]; const e = 1 / (1 + Math.exp(-z)) - Y[r]; for (let j = 0; j < k; j++) g[j] += e * X[o + j]; g[k] += e; }
    for (let j = 0; j <= k; j++) { g[j] /= n; if (j < k) g[j] += w[j] / (st.C * n); w[j] -= st.lr * g[j]; }
    gd.epoch++;
  }
  function gdEval() {
    const a = lossOf(gd.M, gd.w), b = lossOf(gd.V, gd.w);
    gd.hist.tr.push(a.loss); gd.hist.va.push(b.loss); gd.hist.ep.push(gd.epoch); gd.last = { tr: a, va: b };
  }
  function play() {
    if (!playing) return;
    const steps = gd.epoch < 30 ? 1 : gd.epoch < 120 ? 2 : 4;
    for (let s = 0; s < steps; s++) gdStep();
    gdEval(); drawGD();
    const h = gd.hist.tr, conv = h.length > 5 && Math.abs(h[h.length - 1] - h[h.length - 6]) < 2e-6;
    if (gd.epoch >= 1500 || conv || !isFinite(h[h.length - 1])) { setPlaying(false); return; }
    requestAnimationFrame(play);
  }
  function setPlaying(on) { playing = on; $("imb-play").textContent = on ? "❚❚ Pause" : gd && gd.epoch ? "▶ Continue" : "▶ Train"; if (on) requestAnimationFrame(play); }

  function pct(arr, q) { const s = Float64Array.from(arr).sort(); return s[Math.floor(q * (s.length - 1))]; }
  function drawGD() {
    const names = gd.names, k = names.length, w = gd.w;
    const ax = $("imb-ax").value, ay = $("imb-ay").value;
    const ja = names.indexOf(ax), jb = names.indexOf(ay);
    const xs = gd.sample.map((i) => cols[ax][i]), ys = gd.sample.map((i) => cols[ay][i]);
    const xd = [pct(xs, 0.02), pct(xs, 0.98)], yd = [pct(ys, 0.02), pct(ys, 0.98)];
    const long = Lab.c("--long"), short = Lab.c("--short"), bg = Lab.c("--panel");
    const lc = hexRgb(long), sc_ = hexRgb(short), bc = hexRgb(bg);
    const z = (j, v) => (j < 0 ? 0 : w[j] * (v - gd.sc.mu[j]) / gd.sc.sd[j]);
    const meanZ = w[k]; // other features at their mean -> z = 0
    const heat = (xv, yv) => {
      const p = 1 / (1 + Math.exp(-(meanZ + z(ja, xv) + z(jb, yv))));
      const t = Math.min(1, Math.abs(p - 0.5) * 2.4), c = p > 0.5 ? lc : sc_;
      const m = (a, b) => Math.round(b + (a - b) * t * 0.55);
      return `rgb(${m(c[0], bc[0])},${m(c[1], bc[1])},${m(c[2], bc[2])})`;
    };
    const line = (target) => ({ type: "custom", draw: (g, P) => {
      // w_a*(x-mu_a)/sd_a + w_b*(y-mu_b)/sd_b + b = logit(target)
      const L = Math.log(target / (1 - target)) - meanZ;
      const wa = ja < 0 ? 0 : w[ja] / gd.sc.sd[ja], wb = jb < 0 ? 0 : w[jb] / gd.sc.sd[jb];
      const ca = ja < 0 ? 0 : gd.sc.mu[ja], cb = jb < 0 ? 0 : gd.sc.mu[jb];
      if (Math.abs(wb) < 1e-9 && Math.abs(wa) < 1e-9) return;
      g.strokeStyle = target === 0.5 ? Lab.c("--text") : Lab.c("--axis"); g.lineWidth = target === 0.5 ? 2 : 1.2; g.setLineDash(target === 0.5 ? [] : [5, 4]);
      g.beginPath();
      if (Math.abs(wb) > Math.abs(wa)) { for (const xv of [P.x0, P.x1]) { const yv = cb + (L - wa * (xv - ca)) / wb; xv === P.x0 ? g.moveTo(P.X(xv), P.Y(yv)) : g.lineTo(P.X(xv), P.Y(yv)); } }
      else { for (const yv of [P.y0, P.y1]) { const xv = ca + (L - wb * (yv - cb)) / wa; yv === P.y0 ? g.moveTo(P.X(xv), P.Y(yv)) : g.lineTo(P.X(xv), P.Y(yv)); } }
      g.stroke(); g.setLineDash([]);
    } });
    plots.surface.set([
      { type: "heat", fn: heat, cell: 7 },
      { type: "points", x: xs, y: ys, r: 2.4, alpha: 0.8, color: (i) => (y[gd.sample[i]] ? long : short), skipDomain: true,
        tip: (i) => { const r = gd.sample[i]; return `<div class="tt-h">${Lab.ukTime(T[r])}</div><div class="tt-r">${SHORT[ax]}<b>${fmtNum(cols[ax][r])}</b></div><div class="tt-r">${SHORT[ay]}<b>${fmtNum(cols[ay][r])}</b></div><div class="tt-r">SIP − MID<b>${D.spread[r]}</b></div>`; } },
      line(0.5), line(0.5 + st.edge), line(0.5 - st.edge),
    ], { xDomain: xd, yDomain: yd, xLabel: D.labels[ax] || ax, yLabel: D.labels[ay] || ay });
    const ep = gd.hist.ep;
    plots.loss.set([
      { type: "line", x: ep, y: gd.hist.tr, color: Lab.c("--s1"), name: "Train" },
      { type: "line", x: ep, y: gd.hist.va, color: Lab.c("--s2"), name: "Validation" },
      { type: "hline", y0: Math.log(2), label: "coin flip (ln 2)" },
    ], { yFmt: (v) => v.toFixed(3), xFmt: (v) => fmtNum(v), tipHead: (x) => "epoch " + x, xDomain: [0, Math.max(60, gd.epoch)], yDomain: [Math.min(...gd.hist.tr, ...gd.hist.va) - 0.01, Math.log(2) + 0.015] });
    const names2 = names.concat(["b"]), wv = Array.from(w), solved = Array.from(gd.solved);
    const xi = names2.map((_, i) => i);
    plots.weights.set([
      { type: "bar", x: xi, y: solved, color: Lab.c("--border-2"), frac: 1, tip: (i) => `<div class="tt-h">${D.labels[names2[i]] || SHORT[names2[i]]}</div><div class="tt-r">Now<b>${wv[i].toFixed(3)}</b></div><div class="tt-r">Optimum<b>${solved[i].toFixed(3)}</b></div>` },
      { type: "bar", x: xi, y: wv, color: (v) => (v >= 0 ? Lab.c("--long") : Lab.c("--short")), frac: 0.55 },
    ], { xTickVals: xi, xFmt: (i) => SHORT[names2[i]] || names2[i], yFmt: (v) => v.toFixed(1), barPad: 0.6, xRotate: true, pad: { l: 40, r: 8, t: 10, b: 56 } });
    $("imb-epoch").textContent = `epoch ${gd.epoch} · ${gd.M.n.toLocaleString()} half-hours`;
    const L = gd.last;
    $("imb-loss-v").innerHTML = `train ${L.tr.loss.toFixed(4)} · val ${L.va.loss.toFixed(4)} · val accuracy <b>${(L.va.acc * 100).toFixed(1)}%</b>`;
  }
  function hexRgb(h) { h = h.trim(); if (h.startsWith("rgb")) return h.match(/\d+/g).map(Number); h = h.replace("#", ""); const n = parseInt(h, 16); return [n >> 16, (n >> 8) & 255, n & 255]; }

  // ------------------------------------------------------------------ STEP 3: backtest view
  let lastBT = null, trial;
  function renderBT() {
    const bt = (lastBT = backtest());
    const { per } = bt, open = Lab.testOpen;
    const lock = "🔒";
    const be = (a) => (a.mwh ? a.gross / a.mwh : 0);
    Lab.kpis($("imb-kpis"), [
      { l: "Validation P&L", v: gbp(per.val.pnl), cls: Lab.cls(per.val.pnl), d: `Jul–Dec 2025 · ${per.val.trades} trades` },
      { l: "Test P&L", v: open ? gbp(per.test.pnl) : lock, cls: open ? Lab.cls(per.test.pnl) : "", d: open ? `Jan–Nov 2026 · ${per.test.trades} trades` : "locked; press the lock to show" },
      { l: "Live paper", v: gbp(per.live.pnl), cls: Lab.cls(per.live.pnl), d: `Dec 2026 · ${per.live.trades} trades` },
      { l: "Sharpe", v: per.val.st.sharpe.toFixed(2) + (open ? " / " + per.test.st.sharpe.toFixed(2) : ""), cls: Lab.cls(per.val.st.sharpe), d: open ? "val / test, annualised" : "validation, annualised" },
      { l: "Hit rate", v: per.val.dec ? (per.val.hit / per.val.dec * 100).toFixed(0) + "%" : "–", d: open && per.test.dec ? `test ${(per.test.hit / per.test.dec * 100).toFixed(0)}%` : "right direction" },
      { l: "Edge before cost", v: "£" + be(per.val).toFixed(2), d: "per MWh = break-even cost" },
      { l: "Max drawdown", v: gbp(per.val.st.dd), cls: "neg", d: open ? `test ${gbp(per.test.st.dd)}` : "validation" },
    ]);
    // equity
    const xs = [], ys = [], yt = [], ylive = [];
    let cum = 0;
    for (let k = bt.d0; k <= dayKey[N - 1]; k++) {
      cum += bt.daily[k];
      const t = Date.parse(dayList[k] + "T12:00:00Z");
      xs.push(t);
      ys.push(k < bt.dv ? cum : null);
      yt.push(k >= bt.dv - 1 && k < bt.dt && open ? cum : null);
      ylive.push(k >= bt.dt - 1 && (open || k >= bt.dt) ? (open ? cum : cum - sumRange(bt.daily, bt.dv, bt.dt)) : null);
    }
    const tv = T[idx.validEnd], tt = T[Math.min(N - 1, idx.testEnd)];
    plots.eq.set([
      { type: "band", from: xs[0], to: tv, color: Lab.bandColor("val"), label: "Validation" },
      { type: "band", from: tv, to: tt, color: Lab.bandColor("test"), label: open ? "Test (revealed)" : "Test: locked 🔒" },
      { type: "band", from: tt, to: xs[xs.length - 1] + 864e5, color: Lab.bandColor("live"), label: "Live" },
      { type: "area", x: xs, y: ys, color: Lab.c("--s1"), alpha: 0.12 },
      { type: "line", x: xs, y: ys, color: Lab.c("--s1"), name: "Validation" },
      { type: "line", x: xs, y: yt, color: Lab.c("--warn"), name: "Test" },
      { type: "line", x: xs, y: ylive, color: Lab.c("--pos"), name: "Live", dots: 0 },
    ], { xType: "time", yFmt: gbpShort });
    $("imb-eq-s").textContent = `${(st.mw)} MW limit · £${st.cost}/MWh cost · ${st.wf === "wf" ? "refit monthly" : "fit once on Jan 24 – Jun 25"}`;

    // calibration (validation)
    const nb = 10, cnt = new Float64Array(nb), hit = new Float64Array(nb), ps = new Float64Array(nb);
    for (let i = idx.trainEnd; i < idx.validEnd; i++) { if (!valid[i] || D.spread[i] === 0 || isNaN(bt.p[i])) continue; const b = Math.min(nb - 1, Math.floor(bt.p[i] * nb)); cnt[b]++; hit[b] += y[i]; ps[b] += bt.p[i]; }
    const cx = [], cy = [], cn = [];
    for (let b = 0; b < nb; b++) if (cnt[b] >= 20) { cx.push(ps[b] / cnt[b]); cy.push(hit[b] / cnt[b]); cn.push(cnt[b]); }
    plots.calib.set([
      { type: "custom", draw: (g, P) => { g.fillStyle = Lab.alpha(Lab.c("--warn"), 0.08); const a = P.X(0.5 - st.edge), b = P.X(0.5 + st.edge); g.fillRect(a, P.o.pad.t, b - a, P.H - P.o.pad.t - P.o.pad.b); } },
      { type: "line", x: [0, 1], y: [0, 1], color: Lab.c("--axis"), width: 1, dash: [4, 4] },
      { type: "line", x: cx, y: cy, color: Lab.c("--s1"), width: 2 },
      { type: "points", x: cx, y: cy, r: (i) => 3 + Math.sqrt(cn[i]) / 6, alpha: 0.9, color: Lab.c("--s1"), tip: (i) => `<div class="tt-h">Model said ${(cx[i] * 100).toFixed(0)}%</div><div class="tt-r">Actually short<b>${(cy[i] * 100).toFixed(0)}%</b></div><div class="tt-r">Half-hours<b>${cn[i]}</b></div>` },
    ], { xDomain: [0, 1], yDomain: [0, 1], yFmt: (v) => (v * 100).toFixed(0) + "%", xFmt: (v) => (v * 100).toFixed(0) + "%", xLabel: "predicted P(short)", yLabel: "observed" });

    // by hour
    const hrs = [...Array(24).keys()];
    const hv = hrs.map((h) => bt.byHour.val[h] + (open ? bt.byHour.test[h] : 0));
    plots.hour.set([{ type: "bar", x: hrs, y: hv, color: (v) => (v >= 0 ? Lab.c("--pos") : Lab.c("--neg")), tip: (h) => `<div class="tt-h">${String(h).padStart(2, "0")}:00–${String(h).padStart(2, "0")}:59 UK</div><div class="tt-r">Net P&L<b>${gbp(hv[h])}</b></div>` }],
      { xTickVals: [0, 4, 8, 12, 16, 20], xFmt: (v) => String(v).padStart(2, "0") + "h", yFmt: gbpShort, barPad: 0.6 });
    const best = hrs.reduce((a, b) => (hv[b] > hv[a] ? b : a), 0);
    $("imb-hour-note").textContent = `${open ? "Validation + test" : "Validation"}. Best hour: ${String(best).padStart(2, "0")}:00 UK (${gbp(hv[best])}).`;

    // cost curve
    const cs = [...Array(33).keys()].map((i) => i * 0.25);
    const vc = cs.map((c) => per.val.gross - per.val.mwh * c), tc = cs.map((c) => per.test.gross - per.test.mwh * c);
    plots.cost.set([
      { type: "line", x: cs, y: vc, color: Lab.c("--s1"), name: "Validation" },
      ...(open ? [{ type: "line", x: cs, y: tc, color: Lab.c("--warn"), name: "Test" }] : []),
      { type: "vline", x0: st.cost, label: "selected cost" },
    ], { yFmt: gbpShort, xFmt: (v) => "£" + v, tipHead: (x) => `cost £${x}/MWh` });
    $("imb-be").innerHTML = `Break-even cost: <b>£${be(per.val).toFixed(2)}/MWh</b> on validation${open ? `, <b>£${be(per.test).toFixed(2)}</b> on test` : ""}. Intraday slippage near gate closure is typically £2–5.`;

    // long/short by gap size
    const labs = ["< £5", "£5–10", "£10–20", "£20–50", "> £50"], bx = [0, 1, 2, 3, 4];
    plots.split.set([
      { type: "bar", x: bx, y: Array.from(bt.bl.long), color: Lab.c("--long"), frac: 0.45, offset: -0.22, width: 1, tip: (i) => `<div class="tt-h">Gap ${labs[i]}</div><div class="tt-r"><span class="sw" style="background:${Lab.c("--long")}"></span>Longs<b>${gbp(bt.bl.long[i])}</b></div><div class="tt-r"><span class="sw" style="background:${Lab.c("--short")}"></span>Shorts<b>${gbp(bt.bl.short[i])}</b></div>` },
      { type: "bar", x: bx, y: Array.from(bt.bl.short), color: Lab.c("--short"), frac: 0.45, offset: 0.22, width: 1 },
    ], { xTickVals: bx, xFmt: (i) => labs[i], yFmt: gbpShort, barPad: 0.6 });
    $("imb-split-s").innerHTML = `<span style="color:var(--long)">■</span> long <span style="color:var(--short)">■</span> short · ${open ? "val + test" : "validation"}`;

    renderHeat(bt);
    trial(JSON.stringify([featCols(), st.C, st.edge, st.mw, st.ramp, st.cost, st.dir, st.wf]), per.val.st.sharpe);
  }
  const sumRange = (a, i, j) => { let s = 0; for (let k = i; k < j; k++) s += a[k]; return s; };

  function renderHeat(bt) {
    const E = [...Array(21).keys()].map((i) => i * 0.02), Cs = [...Array(13).keys()].map((i) => i * 0.5);
    const d0 = bt.d0, nd = bt.dv - d0, keep = { ...st };
    const grid = [];
    for (const e of E) {
      st.edge = e;
      const g = new Float64Array(nd), m = new Float64Array(nd);
      for (let i = idx.trainEnd; i < idx.validEnd; i++) { if (!valid[i] || isNaN(bt.p[i])) continue; const q = position(bt.p[i]); if (!q) continue; const k = dayKey[i] - d0; g[k] += q * 0.5 * D.spread[i]; m[k] += Math.abs(q) * 0.5; }
      for (const c of Cs) { const dd = new Float64Array(nd); for (let k = 0; k < nd; k++) dd[k] = g[k] - m[k] * c; grid.push({ e, c, s: Lab.dailyStats(dd).sharpe }); }
    }
    Object.assign(st, keep);
    const pos = hexRgb(Lab.c("--pos")), neg = hexRgb(Lab.c("--neg")), bg = hexRgb(Lab.c("--panel"));
    const col = (s) => { const t = Math.min(1, Math.abs(s) / 3), c = s >= 0 ? pos : neg; const m = (a, b) => Math.round(b + (a - b) * (0.15 + 0.85 * t)); return `rgb(${m(c[0], bg[0])},${m(c[1], bg[1])},${m(c[2], bg[2])})`; };
    plots.heat.set([
      { type: "custom", draw: (g, P) => { for (const q of grid) { const x0 = P.X(q.e - 0.01), x1 = P.X(q.e + 0.01), y0 = P.Y(q.c + 0.25), y1 = P.Y(q.c - 0.25); g.fillStyle = col(q.s); g.fillRect(x0, y0, x1 - x0 + 0.5, y1 - y0 + 0.5); } } },
      { type: "points", x: grid.map((q) => q.e), y: grid.map((q) => q.c), r: 0.1, alpha: 0, color: "transparent", tip: (i) => `<div class="tt-h">threshold ${grid[i].e.toFixed(2)} · cost £${grid[i].c}</div><div class="tt-r">Validation Sharpe<b>${grid[i].s.toFixed(2)}</b></div>` },
      { type: "custom", draw: (g, P) => { g.strokeStyle = Lab.c("--text"); g.lineWidth = 2; g.beginPath(); g.arc(P.X(st.edge), P.Y(st.cost), 7, 0, 7); g.stroke(); g.fillStyle = Lab.c("--text"); g.beginPath(); g.arc(P.X(st.edge), P.Y(st.cost), 2.5, 0, 7); g.fill(); } },
    ], { xDomain: [-0.01, 0.41], yDomain: [-0.25, 6.25], xFmt: (v) => v.toFixed(2), yFmt: (v) => "£" + v, xLabel: "confidence threshold", yLabel: "cost £/MWh" });
  }

  // ------------------------------------------------------------------ STEP 2: price a trade
  function pickIndex(i) {
    picked = i;
    const d = new Date(T[i]);
    $("imb-date").value = Lab.ukDay(T[i]);
    sp.set(D.sp[i]); $("imb-sp-v").textContent = Lab.ukHM(T[i]);
    renderPrice();
  }
  function fromInputs() {
    const day = $("imb-date").value; if (!day) return;
    const k = dayList.indexOf(day); if (k < 0) return;
    let i = 0; while (i < N && dayKey[i] < k) i += 48; i = Math.max(0, i - 48);
    while (i < N && dayKey[i] < k) i++;
    while (i < N && dayKey[i] === k && D.sp[i] !== sp.get()) i++;
    if (i < N && dayKey[i] === k) { picked = i; $("imb-sp-v").textContent = Lab.ukHM(T[i]); renderPrice(); }
  }
  let animTimers = [];
  function renderPrice() {
    const i = picked; if (i == null) return;
    animTimers.forEach(clearTimeout); animTimers = [];
    const m = modelFor(i), k = m.names.length;
    const z = m.names.map((n, j) => (cols[n][i] - m.sc.mu[j]) / m.sc.sd[j]);
    const contrib = z.map((v, j) => v * m.w[j]);
    // merge time-of-day pair into one bar
    const labels = [], vals = [], raw = [];
    m.names.forEach((n, j) => {
      if (n === "sp_cos") { vals[vals.length - 1] += contrib[j]; return; }
      labels.push(n === "sp_sin" ? "tod" : n); vals.push(contrib[j]); raw.push(n === "sp_sin" ? Lab.ukHM(T[i]) : D.features[n][i]);
    });
    labels.push("b"); vals.push(m.w[k]); raw.push("");
    const logit = vals.reduce((a, b) => a + b, 0), p = 1 / (1 + Math.exp(-logit));
    const xi = labels.map((_, j) => j);
    // waterfall: running total
    let run = 0; const lo = [], hi = [];
    vals.forEach((v) => { lo.push(run); run += v; hi.push(run); });
    plots.contrib.set([
      { type: "custom", draw: (g, P) => {
        xi.forEach((j) => { const v = vals[j], x = P.X(j), w = Math.max(6, (P.X(1) - P.X(0)) * 0.62); const a = P.Y(lo[j]), b = P.Y(hi[j]); g.fillStyle = v >= 0 ? Lab.c("--long") : Lab.c("--short"); g.fillRect(x - w / 2, Math.min(a, b), w, Math.max(1.5, Math.abs(b - a)));
          if (j < xi.length - 1) { g.strokeStyle = Lab.c("--axis"); g.setLineDash([2, 2]); g.beginPath(); g.moveTo(x + w / 2, b); g.lineTo(P.X(j + 1) - w / 2, b); g.stroke(); g.setLineDash([]); } });
        g.fillStyle = Lab.c("--text"); g.font = "600 11px " + Lab.c("--mono"); g.textAlign = "right"; g.fillText(`log-odds ${logit >= 0 ? "+" : ""}${logit.toFixed(2)}`, P.W - P.o.pad.r - 2, P.o.pad.t + 10);
      } },
      { type: "bar", x: xi, y: hi, color: "transparent", alpha: 0, tip: (j) => `<div class="tt-h">${labels[j] === "b" ? "Bias (base rate)" : labels[j] === "tod" ? "Time of day" : D.labels[labels[j]]}</div>${labels[j] !== "b" ? `<div class="tt-r">Value<b>${raw[j] == null ? "n/a → 0" : typeof raw[j] === "number" ? fmtNum(raw[j]) : raw[j]}</b></div>` : ""}<div class="tt-r">Push on log-odds<b>${vals[j] >= 0 ? "+" : ""}${vals[j].toFixed(3)}</b></div>` },
      { type: "hline", y0: 0, dash: [] },
    ], { xTickVals: xi, xFmt: (j) => SHORT[labels[j]] || labels[j], yFmt: (v) => v.toFixed(1), barPad: 0.6, yDomain: [Math.min(0, ...lo, ...hi) - 0.15, Math.max(0, ...lo, ...hi) + 0.25], xRotate: true, pad: { l: 36, r: 8, t: 12, b: 58 } });

    // gauge
    $("imb-zone").style.left = (0.5 - st.edge) * 100 + "%"; $("imb-zone").style.width = st.edge * 200 + "%";
    const needle = $("imb-needle"); needle.style.transition = "none"; needle.style.left = "50%";
    requestAnimationFrame(() => requestAnimationFrame(() => { needle.style.transition = ""; needle.style.left = `calc(${p * 100}% - 1.5px)`; }));
    $("imb-gauge").querySelectorAll(".lab").forEach((e) => e.remove());
    for (const [v, t] of [[0, "0% · long system"], [0.5, "50%"], [1, "100% · short"]]) { const s = document.createElement("span"); s.className = "lab"; s.style.left = v * 100 + "%"; if (v === 0) s.style.transform = "none"; if (v === 1) s.style.transform = "translateX(-100%)"; s.textContent = t; $("imb-gauge").appendChild(s); }

    const q = position(p), s = D.spread[i], sip = D.sip[i], mid = D.mid[i];
    const pnl = s == null ? null : q * 0.5 * s - Math.abs(q) * 0.5 * st.cost;
    const dec = T[i] - 90 * 60000, known = T[i] - 150 * 60000;
    $("imb-tl").innerHTML = `<div class="seg-t k">Known: outturn to ${Lab.ukHM(known)}</div><div class="seg-t d">Decide ${Lab.ukHM(dec)}</div><div class="seg-t">Gate closure ${Lab.ukHM(T[i] - 3600000)}</div><div class="seg-t x">Deliver ${Lab.ukHM(T[i])}–${Lab.ukHM(T[i] + 1800000)} · ${Lab.ukTime(T[i]).split(",")[0]} ${Lab.ukDay(T[i])}</div>`;
    const side = q > 0 ? "BUY" : q < 0 ? "SELL" : "NO TRADE";
    const cells = [
      { l: "Model", v: (p * 100).toFixed(1) + "%", d: `P(SIP &gt; MID) · trained on ${m.n.toLocaleString()} HH to ${Lab.ukDay(T[m.end - 1])}` },
      { l: "Decision", v: `<span style="color:${q > 0 ? "var(--long)" : q < 0 ? "var(--short)" : "var(--muted)"}">${side}${q ? " " + Math.abs(q).toFixed(0) + " MW" : ""}</span>`, d: Math.abs(p - 0.5) > st.edge ? `|p − 0.5| = ${Math.abs(p - 0.5).toFixed(3)} &gt; ${st.edge}` : `|p − 0.5| = ${Math.abs(p - 0.5).toFixed(3)} ≤ ${st.edge}, so stand aside` },
      { l: "Prices", v: mid == null ? "–" : `£${mid.toFixed(2)} → £${sip == null ? "–" : sip.toFixed(2)}`, d: "enter at MID → settled at SIP" },
      { l: "P&L", v: pnl == null ? "–" : q ? `<span class="${Lab.cls(pnl)}">${gbp(pnl, 0)}</span>` : "£0", d: q && s != null ? `${q > 0 ? "+" : "−"}${Math.abs(q).toFixed(0)} MW × 0.5 h × ${gbp(s, 2)} − £${(Math.abs(q) * 0.5 * st.cost).toFixed(0)} cost` : s != null ? `gap was £${s.toFixed(2)}: ${s > 0 ? "system short" : s < 0 ? "system long" : "no gap"}` : "not settled yet" },
    ];
    $("imb-ticket").innerHTML = cells.map((c) => `<div><div class="l">${c.l}</div><div class="v">${c.v}</div><div class="d">${c.d}</div></div>`).join("");
    [...$("imb-ticket").children].forEach((el, j) => animTimers.push(setTimeout(() => el.classList.add("lit"), 250 + j * 380)));
    const per = periodOf(i);
    const top = labels.map((l, j) => [l, vals[j]]).filter((x) => x[0] !== "b").sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]))[0];
    $("imb-why").innerHTML = `Biggest driver: <b>${top[0] === "tod" ? "time of day" : D.labels[top[0]]}</b> (${top[1] >= 0 ? "towards long" : "towards short"}). ${per === "test" && !Lab.testOpen ? "<span class='tag lock'>test period</span> This is a single test-period trade. The totals remain locked." : ""}`;
  }
  function pickExtreme(kind) {
    const bt = lastBT || backtest();
    let best = -1, bv = kind === "worst" ? Infinity : -Infinity;
    const hi = Lab.testOpen ? N : idx.validEnd;
    if (kind === "rand") { const c = []; for (let i = idx.trainEnd; i < hi; i++) if (bt.pos[i]) c.push(i); best = c[Math.floor(Math.random() * c.length)]; }
    else for (let i = idx.trainEnd; i < hi; i++) { if (!bt.pos[i] || !valid[i]) continue; const v = bt.pos[i] * D.spread[i]; if (kind === "worst" ? v < bv : v > bv) { bv = v; best = i; } }
    if (best >= 0) pickIndex(best);
  }

  // ------------------------------------------------------------------ init
  let sp;
  Lab.hooks.imbalance = async () => {
    const d = await Lab.load("imbalance"); prep(d);
    trial = Lab.trials("imb-trials", 184, "validation half-year");
    plots.surface = new Plot("imb-surface", { pad: { l: 58, r: 12, t: 22, b: 30 } });
    plots.loss = new Plot("imb-loss", { pad: { l: 48, r: 10, t: 10, b: 24 } });
    plots.weights = new Plot("imb-weights");
    plots.contrib = new Plot("imb-contrib");
    plots.eq = new Plot("imb-eq", { xType: "time" });
    plots.calib = new Plot("imb-calib", { pad: { l: 44, r: 12, t: 16, b: 30 } });
    plots.hour = new Plot("imb-hour");
    plots.cost = new Plot("imb-costcurve");
    plots.heat = new Plot("imb-heat", { pad: { l: 44, r: 12, t: 16, b: 30 }, crosshair: false });
    plots.split = new Plot("imb-split");

    // feature chips
    const all = Object.keys(D.features).concat(["tod"]);
    const chips = $("imb-feats");
    chips.innerHTML = all.map((f) => `<button class="chip ${st.feats.includes(f) ? "on" : ""}" data-f="${f}" title="${f === "tod" ? "Time of day (sin/cos)" : D.labels[f]}">${SHORT[f]}</button>`).join("");
    chips.addEventListener("click", (e) => {
      const b = e.target.closest(".chip"); if (!b) return;
      const f = b.dataset.f, on = st.feats.includes(f);
      if (on && st.feats.length <= 1) return;
      st.feats = on ? st.feats.filter((x) => x !== f) : st.feats.concat([f]);
      b.classList.toggle("on", !on);
      fillAxes(); refitAll();
    });
    function fillAxes() {
      const opts = st.feats.filter((f) => f !== "tod");
      const cur = [$("imb-ax").value, $("imb-ay").value];
      const set = (el, pref, alt) => { el.innerHTML = opts.map((f) => `<option value="${f}">${D.labels[f]}</option>`).join(""); el.value = opts.includes(pref) ? pref : opts.includes(alt) ? alt : opts[0]; };
      set($("imb-ax"), cur[0] || "niv_last", "niv_last"); set($("imb-ay"), cur[1] || "ngc_imbal", opts[1] || opts[0]);
      if ($("imb-ax").value === $("imb-ay").value && opts.length > 1) $("imb-ay").value = opts.find((f) => f !== $("imb-ax").value);
    }
    fillAxes();
    $("imb-ax").addEventListener("change", drawGD); $("imb-ay").addEventListener("change", drawGD);

    Lab.slider("imb-lr", (v) => (st.lr = Math.pow(10, v)).toFixed(st.lr < 0.1 ? 3 : 2), () => {});
    Lab.slider("imb-l2", (v) => { st.C = +(1 / Math.pow(10, v)).toPrecision(3); return `${Math.pow(10, v).toPrecision(2)} (C = ${st.C})`; }, () => refitAll());
    $("imb-play").onclick = () => setPlaying(!playing);
    $("imb-stepbtn").onclick = () => { setPlaying(false); for (let s = 0; s < 5; s++) gdStep(); gdEval(); drawGD(); };
    $("imb-reset").onclick = () => { setPlaying(false); gdInit(); $("imb-play").textContent = "▶ Train"; };
    $("imb-snap").onclick = () => { setPlaying(false); gd.w = Float64Array.from(gd.solved); gd.epoch++; gdEval(); drawGD(); };

    Lab.slider("imb-edge", (v) => (st.edge = v).toFixed(2), () => { renderBT(); drawGD(); renderPrice(); });
    Lab.slider("imb-mw", (v) => (st.mw = v) + " MW", () => { renderBT(); renderPrice(); });
    Lab.slider("imb-ramp", (v) => (st.ramp = v).toFixed(2), () => { renderBT(); renderPrice(); });
    Lab.slider("imb-cost", (v) => "£" + (st.cost = v).toFixed(2) + "/MWh", () => { renderBT(); renderPrice(); });
    Lab.seg("imb-dir", (v) => { st.dir = v; renderBT(); renderPrice(); });
    Lab.seg("imb-wf", (v) => { st.wf = v; wfCache = null; renderBT(); renderPrice(); });

    sp = Lab.slider("imb-sp", (v) => { const h = Math.floor(v / 2), m = v % 2 ? "30" : "00"; return `${String(h).padStart(2, "0")}:${m}`; }, fromInputs);
    $("imb-date").min = dayList[0]; $("imb-date").max = dayList[dayList.length - 1];
    $("imb-date").addEventListener("change", fromInputs);
    $("imb-rand").onclick = () => pickExtreme("rand"); $("imb-best").onclick = () => pickExtreme("best"); $("imb-worst").onclick = () => pickExtreme("worst");

    function refitAll() { setPlaying(false); wfCache = null; gdInit(); renderBT(); renderPrice(); }
    gdInit(); renderBT();
    pickExtreme("rand");
    Lab.onLock.push(() => { if (lastBT) { renderBT(); drawGD(); renderPrice(); } });
    // internals shared with the pipeline animation (imb-flow.js)
    Lab.imb = { D, T, cols, st, idx, dayKey, dayList, SHORT, valid, featCols, walkForward, modelFor, prob, position, periodOf };
  };
})();
