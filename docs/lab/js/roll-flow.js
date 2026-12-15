// Rolling ML tab: animated pipeline, one trading day per cycle. Daily data store -> eight trailing training
// windows -> weekly ridge refits -> adaptive layer picks the window to trade on trailing Sharpe -> trade the day
// at MID, settle at SIP -> settled P&L updates every window's score. Uses the tab's engine (RollEngine) and its
// step 1 settings for everything except the window length.
(function () {
  const { Plot, gbp, gbpShort, fmtNum } = LabPlot;
  const $ = Lab.$;
  const E = window.RollEngine;
  let R, F, seq = [], plots = {}, range = "sel", C = null;
  const WINS = [30, 60, 90, 180, 365, 540, 730, 0];
  const wl = (w) => (w ? w + " d" : "all");
  const ST = { win: 0.18, fit: 0.32, ad: 0.44, trade: 0.56, fb: 0.86 };

  function compute() {
    const runs = WINS.map((w) => E.run(R.cfg({ window: w })));
    const P = runs.map((r) => r.pnl);
    const o = R.adOpts({ rule: "leader" });
    const A = E.adaptive(P, o);
    // trailing score per candidate per day (same definition as the adaptive layer), for the chart
    const L = o.lookback, D = E.D, score = P.map(() => new Float32Array(D).fill(NaN));
    P.forEach((p, j) => {
      const c1 = new Float64Array(D + 1), c2 = new Float64Array(D + 1);
      for (let d = 0; d < D; d++) { c1[d + 1] = c1[d] + p[d]; c2[d + 1] = c2[d] + p[d] * p[d]; }
      for (let d = E.first + 5; d < D; d++) { const e = d - 1, a = Math.max(E.first, e - L), n = e - a, s1 = c1[e] - c1[a], s2 = c2[e] - c2[a], m = s1 / n, v = Math.max(0, (s2 - n * m * m) / Math.max(1, n - 1)); score[j][d] = v > 0 ? (m / Math.sqrt(v)) * Math.sqrt(365) : 0; }
    });
    const cumA = new Float64Array(D + 1), cumF = P.map(() => new Float64Array(D + 1));
    for (let d = 0; d < D; d++) { cumA[d + 1] = cumA[d] + (d >= E.first ? A.pnl[d] : 0); P.forEach((p, j) => (cumF[j][d + 1] = cumF[j][d] + (d >= E.first ? p[d] : 0))); }
    C = { runs, P, A, o, score, cumA, cumF, key: JSON.stringify(R.cfg()) };
  }
  function buildSeq() {
    const open = Lab.testOpen;
    const a = range === "sel" ? E.first + 365 : E.selEnd, b = range === "sel" ? E.selEnd : E.D;
    seq = [];
    if (range === "hold" && !open) $("rof-note").textContent = "The hold-out is locked. Open it in the header to animate it.";
    else { $("rof-note").textContent = ""; for (let d = a; d < b; d++) seq.push(d); }
    if (!seq.length) for (let d = E.first + 60; d < E.selEnd; d++) seq.push(d);
  }
  const fitAt = (j, d) => { const f = C.runs[j].fits; let k = -1; for (let q = 0; q < f.length; q++) if (f[q].d <= d) k = q; else break; return k >= 0 ? f[k] : null; };
  const held = (d) => C.A.choice[d];
  const day = (d) => Lab.dateOf(E.dayMs(d));
  const fresh = () => { if (!C || C.key !== JSON.stringify(R.cfg())) compute(); };

  function start() {
    R = Lab.roll; compute(); buildSeq();
    const H = Lab.flowHelpers;
    const nodes = {
      s0: { c: [0.01, 0.16], r: [0, 1.7], title: "Elexon SIP, MID, NIV", color: "--s1", s: [0, ST.win] },
      s1: { c: [0.01, 0.16], r: [1.7, 3.3], title: "Wind + demand forecasts", color: "--s3", s: [0, ST.win] },
      s2: { c: [0.01, 0.16], r: [3.3, 5], title: "Daily statistics", color: "--s7", s: [0, ST.win] },
      win: { c: [0.205, 0.45], r: [0, 5], title: "Training windows", color: "--s1", s: [ST.win, ST.fit] },
      fit: { c: [0.495, 0.685], r: [0, 2.5], title: "Ridge refit", color: "--s1", s: [ST.fit, ST.ad] },
      ad: { c: [0.495, 0.685], r: [2.5, 5], title: "Adaptive layer", color: "--s2", s: [ST.ad, ST.trade] },
      trade: { c: [0.73, 0.99], r: [0, 2.6], title: "Trading day", color: "--pos", s: [ST.trade, ST.fb] },
      book: { c: [0.73, 0.99], r: [2.6, 5], title: "Cumulative P&L", color: "--pos", s: [ST.trade, 1] },
    };
    nodes.s0.sub = () => "half-hourly, to D−1"; nodes.s1.sub = () => "as public 90 min ahead"; nodes.s2.sub = () => "13 × 13 sums per day";
    nodes.win.sub = () => `bars: last 2 years · trailing Sharpe, ${C.o.lookback} d`;
    nodes.fit.sub = (k) => { const f = fitAt(held(seq[k]) < 0 ? 4 : held(seq[k]), seq[k]); return f ? `${wl(WINS[Math.max(0, held(seq[k]))])} window, refit ${day(f.d)}` : ""; };
    nodes.ad.sub = () => `leader rule, review every ${C.o.every} days`;
    nodes.trade.sub = (k) => day(seq[k]) + " · up to 50 MW per half-hour";
    nodes.book.sub = () => "adaptive layer against the 365-day window";
    const edges = [
      { a: "s0", b: "s2", s: [0, ST.win], col: "--s1", kind: "down", trickle: 0.06 },
      { a: "s1", b: "s2", s: [0, ST.win], col: "--s3", kind: "down", trickle: 0.06 },
      { a: "s2", b: "win", s: [ST.win, ST.fit], col: "--s7", burst: 1, n: 6 },
      { a: "win", b: "fit", s: [ST.fit, ST.ad], col: "--s1", burst: 2, n: 5, yb: 0.5 },
      { a: "win", b: "ad", s: [ST.ad, ST.trade], col: "--s2", burst: 3, n: 5, ya: 0.8 },
      { a: "fit", b: "trade", s: [ST.trade, ST.fb], col: "--s2", burst: 4, n: 4 },
      { a: "trade", b: "book", s: [ST.trade, 1], col: "--pos", kind: "down", burst: 4, n: 3 },
      { a: "trade", b: "win", s: [ST.fb, 1], col: "--s4", kind: "back", dash: true, burst: 5, n: 6, sp: 0.8, xb: 0.6 },
    ];
    const stages = [["Data to D−1", 0, ST.win], ["Training windows", ST.win, ST.fit], ["Refit", ST.fit, ST.ad], ["Adaptive choice", ST.ad, ST.trade], ["Trade day D", ST.trade, ST.fb], ["Score update", ST.fb, 1]];

    F = Lab.flow({
      canvas: "rof-canvas", height: 500, nodes, edges, stages, cycle: 7,
      ctl: { play: "rof-play", next: "rof-next", prev: "rof-prev", speed: "rof-speed", clock: "rof-clock" },
      count: () => seq.length,
      clock: (k, t) => (t < ST.trade ? "before " : "") + new Date(E.dayMs(seq[k])).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }),
      isFlash: (a, b) => held(seq[a]) !== held(seq[b]),
      onItem: (k) => { fresh(); kpis(k); },
      onFrame: charts,
      drawNode(key, b, g, k, t, H, fx) {
        const d = seq[k], J = E.J, h = held(d), y0 = b.y + b.h - 10;
        const big = (s, col) => H.text(g, s, b.x + 10, y0, { mono: true, w: 600, px: 12.5, col, base: "bottom", max: b.w - 16 });
        if (key === "s0") {
          H.text(g, `NIV ${fmtNum(J.daily.niv[d - 1] ?? 0)} MWh mean`, b.x + 10, y0 - 18, { mono: true, px: 11, col: "--muted", base: "bottom" });
          big(`MID £${(J.daily.mid[d - 1] ?? 0).toFixed(0)} · |gap| £${(J.daily.abs_spread[d - 1] ?? 0).toFixed(0)}`, "--s1");
        }
        if (key === "s1") {
          let w = 0, dm = 0, c = 0; for (let r = d * 48; r < d * 48 + 48; r++) if (E.ok[r]) { w += E.X[r * E.k + 7]; dm += E.X[r * E.k + 9]; c++; }
          big(c ? `wind ${(w / c).toFixed(1)} · demand ${(dm / c).toFixed(1)} GW` : "–", "--s3");
        }
        if (key === "s2") big(`${(d - 1).toLocaleString()} days stored`, "--s7");
        if (key === "win") {
          const top = b.y + 46, rowH = (b.h - 56) / WINS.length, x0 = b.x + 52, w = b.w - 52 - 54;
          WINS.forEach((wd, j) => {
            const y = top + j * rowH, on = j === h, a = wd ? Math.max(0, d - 1 - wd) : 0, sc = C.score[j][d];
            H.text(g, wl(wd), b.x + 10, y + rowH / 2, { mono: true, px: 10.5, col: on ? "--text" : "--muted", w: on ? 700 : 400 });
            g.fillStyle = Lab.c("--border"); g.fillRect(x0, y + rowH * 0.35, w, rowH * 0.3);
            const z0 = d - 770, fr = (x) => H.clamp((x - z0) / 780, 0, 1);   // last ~2 years on the bar
            H.span(g, x0, y + rowH * 0.25, w, rowH * 0.5, fr(a), fr(d - 1), on ? "--s2" : "--s1", on ? 0.9 : 0.45);
            g.fillStyle = Lab.c("--warn"); g.fillRect(x0 + fr(d) * w, y + rowH * 0.15, 2, rowH * 0.7);
            if (t >= ST.win) H.text(g, isFinite(sc) ? sc.toFixed(2) : "–", b.x + b.w - 10, y + rowH / 2, { mono: true, px: 10.5, align: "right", col: on ? "--text" : sc > 0 ? "--pos" : "--neg" });
          });
        }
        if (key === "fit") {
          const f = fitAt(h < 0 ? 4 : h, d);
          if (f) { const v = Array.from(f.bs); H.vbars(g, b, v, Math.max(0.02, ...v.map(Math.abs)) * 1.1, {}); }
          H.text(g, "standardised weights, 13 inputs", b.x + 10, b.y + b.h - 8, { px: 10.5, col: "--faint", base: "bottom" });
        }
        if (key === "ad" && t >= ST.ad - 0.02) {
          const sw = C.A.switches.find((s) => s.d === d), lead = WINS.map((_, j) => C.score[j][d]).reduce((bi, v, j, arr) => (v > arr[bi] ? j : bi), 0);
          H.row(g, b, b.y + 50, "Held window", h >= 0 ? wl(WINS[h]) : "–", "--s2");
          H.row(g, b, b.y + 70, "Best trailing score", wl(WINS[lead]));
          H.text(g, sw ? `switch ${sw.from >= 0 ? wl(WINS[sw.from]) + " → " : "to "}${wl(WINS[sw.to])}` : lead !== h ? `challenger below the ${C.o.margin} σ margin` : "leader held", b.x + b.w / 2, b.y + b.h - 14, { align: "center", w: 600, col: sw ? "--warn" : "--muted", max: b.w - 12 });
          if (fx.flash > 0) { g.strokeStyle = Lab.c("--warn"); g.lineWidth = 2; H.rr(g, b.x + 2, b.y + 2, b.w - 4, b.h - 4, 8); g.stroke(); }
        }
        if (key === "trade" && t >= ST.trade) {
          const j = Math.max(0, h), v = C.A.pnl[d], run = C.runs[j], f = H.clamp((t - ST.trade) / (ST.fb - ST.trade), 0, 1);
          // half-hour realised gaps through the day, revealed as delivery passes
          const bx = b.x + 12, bw = b.w - 24, by = b.y + 42, bh = b.h - 78, zero = by + bh / 2, n = Math.floor(f * 48);
          g.strokeStyle = Lab.c("--border-2"); g.beginPath(); g.moveTo(bx, zero); g.lineTo(bx + bw, zero); g.stroke();
          let mx = 10; for (let q = 0; q < 48; q++) { const s = E.s[d * 48 + q]; if (isFinite(s)) mx = Math.max(mx, Math.abs(s)); }
          for (let q = 0; q < n; q++) { const s = E.s[d * 48 + q]; if (!isFinite(s)) continue; const hh = H.clamp(s / mx, -1, 1) * (bh / 2); g.fillStyle = Lab.c(s > 0 ? "--long" : "--short"); g.globalAlpha = 0.7; g.fillRect(bx + (q / 48) * bw, Math.min(zero, zero - hh), bw / 48 - 1, Math.abs(hh) || 1); g.globalAlpha = 1; }
          H.row(g, b, b.y + b.h - 30, `Trades ${run.ntr[d]} · hit ${run.ntr[d] ? Math.round((100 * run.nhit[d]) / run.ntr[d]) + "%" : "–"}`, f >= 1 ? gbp(v) : "…", v > 0 ? "--pos" : v < 0 ? "--neg" : "--muted");
          H.text(g, "bars: realised SIP − MID per half-hour", b.x + 10, b.y + b.h - 10, { px: 10.5, col: "--faint", base: "bottom" });
        }
        if (key === "book") {
          const a0 = seq[0], add = t >= ST.fb ? 1 : 0, ad = C.cumA[d + add] - C.cumA[a0], fx365 = C.cumF[4][d + add] - C.cumF[4][a0];
          H.row(g, b, b.y + 54, "Adaptive layer", gbp(ad), ad >= 0 ? "--pos" : "--neg");
          H.row(g, b, b.y + 76, "Fixed 365-day window", gbp(fx365), fx365 >= 0 ? "--pos" : "--neg");
          H.text(g, `since ${day(a0)}`, b.x + 10, b.y + b.h - 10, { px: 10.5, base: "bottom" });
        }
      },
    });
  }

  function kpis(k) {
    const d = seq[k], h = held(d), a0 = seq[0];
    Lab.kpis($("rof-kpis"), [
      { l: "Day", v: day(d), d: d < E.selEnd ? "selection period" : "hold-out" },
      { l: "Window traded", v: h >= 0 ? wl(WINS[h]) : "–", d: "chosen by the adaptive layer" },
      { l: "Day P&L", v: gbp(C.A.pnl[d]), cls: Lab.cls(C.A.pnl[d]), d: "50 MW max, after cost" },
      { l: "Adaptive, cumulative", v: gbp(C.cumA[d + 1] - C.cumA[a0]), cls: Lab.cls(C.cumA[d + 1] - C.cumA[a0]), d: `since ${day(a0)}` },
      { l: "Switches so far", v: String(C.A.switches.filter((s) => s.d >= a0 && s.d <= d).length), d: `${C.o.lookback}-day score, margin ${C.o.margin} σ` },
    ]);
  }

  function charts(k) {
    const d = seq[k], a0 = seq[0], b0 = seq[seq.length - 1], xs = [];
    const step = Math.max(1, Math.floor((b0 - a0) / 500));
    for (let q = a0; q <= b0; q += step) xs.push(q);
    const X = xs.map((q) => E.dayMs(q)), cols = ["--s1", "--s2", "--s3", "--s4", "--pos", "--s7", "--warn", "--muted"];
    const h = held(d);
    plots.score.set([
      ...WINS.map((w, j) => ({ type: "line", x: X, y: xs.map((q) => (q <= d ? C.score[j][q] : null)), color: Lab.c(cols[j]), width: j === h ? 3 : 1.2, alpha: j === h ? 1 : 0.55, name: wl(w) })),
      { type: "vline", x0: E.dayMs(d), color: Lab.c("--warn"), width: 1.5, dash: [] },
    ], { xType: "time", yFmt: (v) => v.toFixed(1), xDomain: [X[0], X[X.length - 1]] });
    plots.cum.set([
      ...WINS.map((w, j) => ({ type: "line", x: X, y: xs.map((q) => C.cumF[j][q + 1] - C.cumF[j][a0]), color: Lab.c(cols[j]), width: 1, alpha: 0.4, name: wl(w) })),
      { type: "line", x: X, y: xs.map((q) => C.cumA[q + 1] - C.cumA[a0]), color: Lab.c("--text"), width: 2.4, name: "Adaptive layer" },
      { type: "vline", x0: E.dayMs(d), color: Lab.c("--warn"), width: 1.5, dash: [] },
    ], { xType: "time", yFmt: gbpShort, xDomain: [X[0], X[X.length - 1]] });
    $("rof-legend").innerHTML = WINS.map((w, j) => `<span><i class="ln" style="background:var(${cols[j]})"></i>${wl(w)}</span>`).join("") + `<span><i class="ln" style="background:var(--text)"></i>Adaptive layer</span>`;
  }

  Lab.hooks.rolling = ((orig) => async () => {
    await orig();
    plots.score = new Plot("rof-score", { xType: "time" });
    plots.cum = new Plot("rof-cum", { xType: "time" });
    start();
    Lab.seg("rof-range", (v) => { range = v; buildSeq(); F.go(0); });
    Lab.onLock.push(() => { buildSeq(); F.go(0); });
    kpis(0);
  })(Lab.hooks.rolling);
})();
