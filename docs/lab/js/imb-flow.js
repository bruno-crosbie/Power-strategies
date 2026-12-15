// Imbalance tab: animated pipeline, one settlement period per cycle. Inputs public 90 minutes before the
// period -> features -> walk-forward logistic regression -> P(SIP > MID) -> position at MID -> settlement at SIP
// -> combined book. Uses the tab's own model code (Lab.imb), so the sliders and feature chips change it.
(function () {
  const { Plot, gbp, gbpShort, fmtNum } = LabPlot;
  const $ = Lab.$;
  let I, F, seq = [], plots = {}, range = "val", only = "traded", cum = null;
  const WEIGHT = 3;   // live portfolio weight
  const ST = { feat: 0.2, model: 0.32, dec: 0.44, deliv: 0.56, fb: 0.86 };
  const sgn = (v) => (v >= 0 ? "+" : "−");

  const pnlOf = (i, q) => { const s = I.D.spread[i]; return q ? q * 0.5 * s - Math.abs(q) * 0.5 * I.st.cost : 0; };
  function probAt(i) { const p = I.walkForward().p[i]; return isNaN(p) ? I.prob(I.modelFor(i), i) : p; }
  function buildSeq() {
    const { p } = I.walkForward();
    const lo = range === "val" ? I.idx.trainEnd : range === "test" ? I.idx.validEnd : I.idx.testEnd;
    const hi = range === "val" ? I.idx.validEnd : range === "test" ? I.idx.testEnd : I.D.n;
    seq = [];
    if (range === "test" && !Lab.testOpen) { $("imf-note").textContent = "The test period is locked. Open it in the header to animate it."; }
    else {
      $("imf-note").textContent = "";
      for (let i = lo; i < hi; i++) if (I.valid[i] && !isNaN(p[i]) && (only === "all" || I.position(p[i]))) seq.push(i);
    }
    if (!seq.length) for (let i = I.idx.trainEnd; i < I.idx.validEnd; i++) if (I.valid[i]) seq.push(i);
    cum = null;
  }
  const ukT = (ms) => new Date(ms).toLocaleString("en-GB", { timeZone: "Europe/London", weekday: "short", day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
  const hm = (ms) => Lab.ukHM(ms);

  function contribs(i) {
    const m = I.modelFor(i), k = m.names.length, out = [];
    let tod = 0;
    for (let j = 0; j < k; j++) {
      const v = m.w[j] * (I.cols[m.names[j]][i] - m.sc.mu[j]) / m.sc.sd[j];
      if (m.names[j] === "sp_sin" || m.names[j] === "sp_cos") tod += v; else out.push({ label: I.SHORT[m.names[j]] || m.names[j], v });
    }
    if (m.names.includes("sp_sin")) out.push({ label: "Time of day", v: tod });
    out.push({ label: "Bias", v: m.w[k] });
    return { out, m };
  }

  function cumTo(j) {
    if (!cum || cum.key !== I.st.cost + "|" + I.st.edge + "|" + I.st.mw + "|" + I.st.ramp + "|" + I.st.dir + "|" + seq.length) {
      const c = new Float64Array(seq.length + 1);
      seq.forEach((i, q) => (c[q + 1] = c[q] + pnlOf(i, I.position(probAt(i)))));
      cum = { key: I.st.cost + "|" + I.st.edge + "|" + I.st.mw + "|" + I.st.ramp + "|" + I.st.dir + "|" + seq.length, c };
    }
    return cum.c[j];
  }

  function start() {
    I = Lab.imb; buildSeq();
    const node = (c, r, title, color, s) => ({ c, r, title, color, s });
    const SRC = [["Elexon system prices", "--s1", "NIV of last settled period"], ["Elexon market index", "--s2", "SIP − MID, last settled"], ["NESO indicated imbalance", "--s7", "for the delivery period"], ["Wind + demand forecasts", "--s3", "error and revision, 2 h"], ["Half-hour shape, 28 days", "--s4", "median SIP − MID, same slot"]];
    const nodes = {};
    SRC.forEach(([t, c, sb], q) => { nodes["s" + q] = node([0.01, 0.16], [q, q + 1], t, c, [0, ST.feat]); nodes["s" + q].sub = () => sb; });
    Object.assign(nodes, {
      gate: node([0.205, 0.265], [0, 5], "Cut-off", "--warn", [ST.feat - 0.02, ST.feat + 0.03]),
      feat: node([0.31, 0.53], [0, 5], "Feature build", "--s1", [ST.feat, ST.model]),
      model: node([0.575, 0.765], [0, 2.5], "Logistic regression", "--s1", [ST.model, ST.dec]),
      dec: node([0.575, 0.765], [2.5, 5], "Decision", "--s2", [ST.dec, ST.deliv]),
      settle: node([0.81, 0.99], [0, 2.6], "Settlement", "--pos", [ST.deliv, ST.fb]),
      book: node([0.81, 0.99], [2.6, 5], "Book", "--pos", [ST.deliv, 1]),
    });
    nodes.gate.sub = () => "gate −90 min";
    nodes.feat.sub = () => "contribution to log-odds of SIP > MID";
    nodes.model.sub = (k) => { const m = I.modelFor(seq[k]); return `refit ${Lab.dateOf(I.T[Math.max(0, m.end - 1)]).slice(0, 7)} on ${m.n.toLocaleString()} half-hours`; };
    nodes.dec.sub = () => `trade if |p − 0.5| > ${I.st.edge.toFixed(2)}`;
    nodes.settle.sub = (k, t) => (t >= ST.deliv ? "position closed at SIP" : "awaiting delivery");
    nodes.book.sub = () => `weight ${WEIGHT}× in the combined book`;
    const edges = [
      ...SRC.map((x, q) => ({ a: "s" + q, b: "gate", s: [0, ST.feat], col: x[1], trickle: 0.07 })),
      { a: "gate", b: "feat", s: [ST.feat, ST.model], col: "--s1", burst: 1, n: 6 },
      { a: "feat", b: "model", s: [ST.model, ST.dec], col: "--s1", burst: 2, n: 5 },
      { a: "model", b: "dec", s: [ST.dec, ST.deliv], col: "--s2", kind: "down", burst: 3, n: 3, sp: 1.4 },
      { a: "dec", b: "settle", s: [ST.deliv, ST.fb], col: "--s2", yb: 0.6, burst: 4, n: 4 },
      { a: "settle", b: "book", s: [ST.deliv, 1], col: "--pos", kind: "down", burst: 4, n: 3, sp: 1.2 },
      { a: "settle", b: "feat", s: [ST.fb, 1], col: "--s4", kind: "back", dash: true, burst: 5, n: 5, sp: 0.8 },
    ];
    const stages = [["Inputs to T−90 min", 0, ST.feat], ["Features", ST.feat, ST.model], ["Model", ST.model, ST.dec], ["Decision", ST.dec, ST.deliv], ["Delivery + settlement", ST.deliv, ST.fb], ["Feedback", ST.fb, 1]];

    F = Lab.flow({
      canvas: "imf-canvas", height: 500, nodes, edges, stages, cycle: 6,
      ctl: { play: "imf-play", next: "imf-next", prev: "imf-prev", speed: "imf-speed", clock: "imf-clock" },
      count: () => seq.length,
      clock: (k, t) => { const i = seq[k], d = I.T[i]; return t < ST.deliv ? `decision ${ukT(d - 90 * 60000)}` : `delivery ${ukT(d)}`; },
      isFlash: (a, b) => I.modelFor(seq[a]) !== I.modelFor(seq[b]),
      onItem: kpis,
      onFrame: charts,
      drawNode(key, b, g, k, t, H, fx) {
        const i = seq[k], D = I.D, c = I.cols, y0 = b.y + b.h - 10;
        const big = (s, col) => H.text(g, s, b.x + 10, y0, { mono: true, w: 600, px: 12.5, col, base: "bottom", max: b.w - 16 });
        if (key === "s0") big(`NIV ${fmtNum(c.niv_last[i])} MW`, "--s1");
        if (key === "s1") big(`SIP−MID ${sgn(c.spread_last[i])}£${Math.abs(c.spread_last[i]).toFixed(1)}`, "--s2");
        if (key === "s2") big(`${fmtNum(c.ngc_imbal[i])} MW`, "--s7");
        if (key === "s3") big(`wind err ${fmtNum(c.wind_err_mean_2h[i])} MW`, "--s3");
        if (key === "s4") big(`${sgn(c.shape_median_28d[i])}£${Math.abs(c.shape_median_28d[i]).toFixed(1)} typical`, "--s4");
        if (key === "gate") {
          const closed = t >= ST.feat, gy = b.y + b.h * 0.45, gh = b.h * 0.4;
          for (let q = 0; q < 5; q++) {
            const yy = gy + (q / 4) * gh; g.strokeStyle = Lab.c(closed ? "--warn" : "--pos"); g.lineWidth = 3; g.beginPath();
            if (closed) { g.moveTo(b.x + 8, yy); g.lineTo(b.x + b.w - 8, yy); } else { g.moveTo(b.x + 8, yy); g.lineTo(b.x + 14, yy); g.moveTo(b.x + b.w - 14, yy); g.lineTo(b.x + b.w - 8, yy); }
            g.stroke();
          }
          H.text(g, hm(I.T[i] - 90 * 60000), b.x + b.w / 2, b.y + b.h * 0.3, { align: "center", mono: true, w: 600, px: 12, col: "--text" });
          H.text(g, closed ? "closed" : "open", b.x + b.w / 2, b.y + b.h - 8, { align: "center", w: 600, col: closed ? "--warn" : "--pos", base: "bottom" });
        }
        if (key === "feat") {
          const grow = H.clamp(((t - ST.feat) / (ST.model - ST.feat)) * 1.2, 0, 1);
          H.hbars(g, b, contribs(i).out, 1.2, { grow, mid: 0.6, half: 0.22, fmt: (v) => (grow > 0.5 ? (v >= 0 ? "+" : "−") + Math.abs(v).toFixed(2) : "") });
        }
        if (key === "model") {
          const m = I.modelFor(i), w = Array.from(m.w).slice(0, m.names.length);
          H.vbars(g, b, w, Math.max(0.05, ...w.map(Math.abs)) * 1.1, {});
          H.text(g, "weight per 1σ of each input · C = " + I.st.C, b.x + 10, b.y + b.h - 8, { px: 10.5, col: "--faint", base: "bottom" });
          if (fx.flash > 0) H.text(g, "refit", b.x + b.w - 10, b.y + b.h - 8, { w: 600, col: "--warn", align: "right", base: "bottom" });
        }
        if (key === "dec" && t >= ST.model + 0.04) {
          const p = probAt(i), q = I.position(p), R = Math.min(b.w * 0.22, b.h * 0.32);
          H.gauge(g, b.x + b.w * 0.28, b.y + b.h * 0.78, R, p, I.st.edge);
          H.text(g, "P(SIP > MID)", b.x + b.w * 0.28, b.y + b.h - 6, { align: "center", px: 10.5, base: "bottom" });
          H.text(g, (p * 100).toFixed(0) + "%", b.x + b.w * 0.75, b.y + b.h * 0.5, { align: "center", mono: true, w: 650, px: 20, col: "--text" });
          H.text(g, q ? `${q > 0 ? "buy" : "sell"} ${Math.abs(q).toFixed(0)} MW at MID` : "no trade", b.x + b.w * 0.75, b.y + b.h * 0.75, { align: "center", w: 600, col: q > 0 ? "--long" : q < 0 ? "--short" : "--muted" });
        }
        if (key === "settle" && t >= ST.deliv) {
          const q = I.position(probAt(i)), v = pnlOf(i, q), yy = b.y + 48, dy = Math.min(19, (b.h - 54) / 3.2);
          H.row(g, b, yy, "Market index (MID)", "£" + D.mid[i].toFixed(2));
          H.row(g, b, yy + dy, "System price (SIP)", "£" + D.sip[i].toFixed(2), D.spread[i] > 0 ? "--long" : "--short");
          H.row(g, b, yy + 2 * dy, "NIV outturn", fmtNum(D.niv[i]) + " MW");
          H.row(g, b, yy + 3 * dy, "P&L, 1×", gbp(v), v > 0 ? "--pos" : v < 0 ? "--neg" : "--muted");
        }
        if (key === "book") {
          const v = WEIGHT * (cumTo(k) + (t >= ST.deliv ? pnlOf(i, I.position(probAt(i))) : 0));
          H.text(g, gbp(v), b.x + 10, b.y + 54, { mono: true, w: 650, px: 17, col: v >= 0 ? "--pos" : "--neg" });
          H.text(g, `${k + 1} of ${seq.length} periods in the range`, b.x + 10, b.y + 78, { max: b.w - 16 });
          H.text(g, "daily P&L feeds the weight search", b.x + 10, b.y + 93, { max: b.w - 16 });
        }
      },
    });
  }

  function kpis(k) {
    const i = seq[k], p = probAt(i), q = I.position(p), v = pnlOf(i, q);
    Lab.kpis($("imf-kpis"), [
      { l: "Settlement period", v: Lab.ukHM(I.T[i]), d: Lab.ukDay(I.T[i]) },
      { l: "P(SIP > MID)", v: (p * 100).toFixed(0) + "%", d: q ? (q > 0 ? "buy " : "sell ") + Math.abs(q).toFixed(0) + " MW" : "no trade" },
      { l: "Outcome", v: (I.D.spread[i] > 0 ? "+" : "−") + "£" + Math.abs(I.D.spread[i]).toFixed(1), cls: Lab.cls(I.D.spread[i] * (q || 1)), d: "SIP − MID, £/MWh" },
      { l: "P&L, 1×", v: gbp(v), cls: Lab.cls(v), d: `after £${I.st.cost}/MWh` },
      { l: "Cumulative, 1×", v: gbp(cumTo(k + 1)), cls: Lab.cls(cumTo(k + 1)), d: `${seq.length.toLocaleString()} periods in range` },
    ]);
  }

  function charts(k, t) {
    const i = seq[k], day = I.dayKey[i];
    let a = i; while (a > 0 && I.dayKey[a - 1] === day) a--;
    let e = i; while (e + 1 < I.D.n && I.dayKey[e + 1] === day) e++;
    const xs = [], sip = [], mid = [], pp = [];
    for (let j = a; j <= e; j++) {
      const shown = j < i || (j === i && t >= ST.deliv);
      xs.push(j - a); sip.push(shown ? I.D.sip[j] : null); mid.push(shown ? I.D.mid[j] : null);
      const p = probAt(j); pp.push(j <= i ? p - 0.5 : null);
    }
    const ticks = xs.filter((q) => q % 12 === 0), xFmt = (q) => Lab.ukHM(I.T[a + q]);
    plots.day.set([
      { type: "line", x: xs, y: mid, color: Lab.c("--s2"), width: 2, name: "MID" },
      { type: "line", x: xs, y: sip, color: Lab.c("--s1"), width: 2, stepped: true, name: "SIP" },
      { type: "custom", draw: (g, P) => {
        for (let j = a; j <= Math.min(i, e); j++) { const q = I.position(probAt(j)); if (!q || I.D.mid[j] == null) continue; const x = P.X(j - a), y = P.Y(I.D.mid[j]); g.fillStyle = Lab.c(q > 0 ? "--long" : "--short"); g.beginPath(); if (q > 0) { g.moveTo(x, y + 2); g.lineTo(x - 5, y + 10); g.lineTo(x + 5, y + 10); } else { g.moveTo(x, y - 2); g.lineTo(x - 5, y - 10); g.lineTo(x + 5, y - 10); } g.fill(); }
      } },
      { type: "vline", x0: i - a, color: Lab.c("--warn"), width: 1.5, dash: [] },
    ], { xTickVals: ticks, xFmt, xDomain: [0, e - a], yFmt: (v) => "£" + fmtNum(v) });
    $("imf-day-t").textContent = Lab.ukDay(I.T[i]) + " · " + { val: "validation", test: "test", live: "live" }[I.periodOf(i)];
    plots.prob.set([
      { type: "bar", x: xs, y: pp, color: (v, q) => { const qq = I.position(v + 0.5); return qq > 0 ? Lab.c("--long") : qq < 0 ? Lab.c("--short") : Lab.alpha(Lab.c("--muted"), 0.5); } },
      { type: "hline", y0: I.st.edge, color: Lab.c("--warn") }, { type: "hline", y0: -I.st.edge, color: Lab.c("--warn") },
    ], { xTickVals: ticks, xFmt, xDomain: [-0.5, e - a + 0.5], yDomain: [-0.5, 0.5], yFmt: (v) => (v + 0.5).toFixed(2) });
    const xsC = [], ys = [], step = Math.max(1, Math.floor(seq.length / 600));
    for (let q = 0; q < seq.length; q += step) { xsC.push(I.T[seq[q]]); ys.push(cumTo(q + 1)); }
    plots.cum.set([
      { type: "line", x: xsC, y: ys, color: Lab.c("--s1"), width: 2, name: "Cumulative, 1×" },
      { type: "vline", x0: I.T[i], color: Lab.c("--warn"), width: 1.5, dash: [] },
    ], { xType: "time", yFmt: gbpShort });
  }

  Lab.hooks.imbalance = ((orig) => async () => {
    await orig();
    plots.day = new Plot("imf-day", { xType: "time", pad: { l: 52, r: 12, t: 12, b: 26 } });
    plots.prob = new Plot("imf-prob", { xType: "time", pad: { l: 52, r: 12, t: 8, b: 26 } });
    plots.cum = new Plot("imf-cum", { xType: "time" });
    start();
    Lab.seg("imf-range", (v) => { range = v; buildSeq(); F.go(0); });
    Lab.seg("imf-only", (v) => { only = v; buildSeq(); F.go(0); });
    Lab.onLock.push(() => { buildSeq(); F.go(0); });
    kpis(0);
  })(Lab.hooks.imbalance);
})();
