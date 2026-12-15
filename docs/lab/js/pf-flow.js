// Portfolio tab: animated pipeline, one day per cycle. Each model's ledger settles -> weights x standard size ->
// combined book -> drawdown check against the limit -> monthly weight review (walk-forward on the previous months,
// or the fixed slider weights). Uses the tab's own data, weights, cost and search (Lab.pf).
(function () {
  const { Plot, gbp, gbpShort } = LabPlot;
  const $ = Lab.$;
  let P, F, seq = [], plots = {}, mode = "wf", WF = null, path = null;
  const ST = { w: 0.22, book: 0.4, risk: 0.56, rev: 0.76 };
  const LABEL = { imbalance: "Imbalance", remit_E: "REMIT E", remit_I: "REMIT I", ridge_spread3: "Weather spread", ridge_limit3: "Weather limit" };

  function buildSeq() {
    const D = P.D, a = "2025-07-01", b = Lab.testOpen ? D.days[D.days.length - 1] : P.st.fitB;
    seq = []; for (let i = 0; i < D.days.length; i++) if (D.days[i] >= a && D.days[i] <= b) seq.push(i);
    $("pff-note").textContent = Lab.testOpen ? "" : "Check window (after the fit window) locked.";
    WF = null; path = null;
  }
  function weightsFor(i) {
    if (mode === "fixed") return P.M.map((m) => P.st.w[m]);
    if (!WF) { WF = {}; for (const r of P.walkForward(P.D.days[seq[0]], P.D.days[seq[seq.length - 1]])) WF[r.mo] = r.w; }
    return WF[P.D.days[i].slice(0, 7)] || P.M.map(() => 0);
  }
  function series() {
    if (path && path.key === mode + JSON.stringify(P.st.w) + P.st.cost + P.st.look + P.st.dd) return path;
    WF = null;
    const book = [], cum = [], dd = [];
    let c = 0, peak = 0;
    seq.forEach((i) => { const w = weightsFor(i); const v = P.M.reduce((s, m, k) => s + w[k] * P.net(m, i), 0); c += v; peak = Math.max(peak, c); book.push(v); cum.push(c); dd.push(c - peak); });
    path = { key: mode + JSON.stringify(P.st.w) + P.st.cost + P.st.look + P.st.dd, book, cum, dd };
    return path;
  }

  function start() {
    P = Lab.pf; buildSeq();
    const nodes = {}, edges = [];
    P.M.forEach((m, q) => {
      nodes["m" + q] = { c: [0.01, 0.17], r: [q, q + 1], title: LABEL[m] || m, color: P.COL[m], s: [0, ST.w] };
      nodes["m" + q].sub = () => P.D.models[q].base;
      edges.push({ a: "m" + q, b: "w", s: [0, ST.w], col: P.COL[m], trickle: 0.06, yb: (q + 0.5) / 5 });
    });
    Object.assign(nodes, {
      w: { c: [0.215, 0.45], r: [0, 5], title: "Weights × standard size", color: "--s1", s: [ST.w, ST.book] },
      book: { c: [0.495, 0.685], r: [0, 2.5], title: "Combined book", color: "--pos", s: [ST.book, ST.risk] },
      risk: { c: [0.495, 0.685], r: [2.5, 5], title: "Drawdown limit", color: "--warn", s: [ST.risk, ST.rev] },
      rev: { c: [0.73, 0.99], r: [0, 2.8], title: "Monthly weight review", color: "--s2", s: [ST.rev, 1] },
      eq: { c: [0.73, 0.99], r: [2.8, 5], title: "Equity", color: "--pos", s: [ST.book, 1] },
    });
    nodes.w.sub = () => (mode === "wf" ? `walk-forward: best on previous ${P.st.look} months` : "fixed: the sliders in step 2");
    nodes.book.sub = () => "sum of weighted daily P&L";
    nodes.risk.sub = () => `limit ${gbp(-P.st.dd)} from the peak`;
    nodes.rev.sub = () => (mode === "wf" ? "weights re-chosen on the 1st of each month" : "weights held fixed");
    nodes.eq.sub = () => "cumulative, from Jul 2025";
    edges.push(
      { a: "w", b: "book", s: [ST.book, ST.risk], col: "--s1", burst: 1, n: 6 },
      { a: "book", b: "risk", s: [ST.risk, ST.rev], col: "--pos", kind: "down", burst: 2, n: 3, sp: 1.4 },
      { a: "book", b: "eq", s: [ST.book, 1], col: "--pos", burst: 2, n: 3, yb: 0.4 },
      { a: "risk", b: "rev", s: [ST.rev, 1], col: "--s2", burst: 4, n: 4, ya: 0.5, yb: 0.6 },
      { a: "rev", b: "w", s: [ST.rev, 1], col: "--s4", kind: "back", dash: true, burst: 4, n: 5, sp: 0.8, xb: 0.6, when: (k) => monthEnd(k) },
    );
    const stages = [["Ledgers settle", 0, ST.w], ["Weights × size", ST.w, ST.book], ["Book", ST.book, ST.risk], ["Risk check", ST.risk, ST.rev], ["Weight review", ST.rev, 1]];
    const monthEnd = (k) => seq[k + 1] != null && P.D.days[seq[k + 1]].slice(0, 7) !== P.D.days[seq[k]].slice(0, 7);

    F = Lab.flow({
      canvas: "pff-canvas", height: 480, nodes, edges, stages, cycle: 5,
      ctl: { play: "pff-play", next: "pff-next", prev: "pff-prev", speed: "pff-speed", clock: "pff-clock" },
      count: () => seq.length,
      clock: (k) => new Date(P.D.days[seq[k]] + "T00:00:00Z").toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }),
      isFlash: (a, b) => P.D.days[seq[a]].slice(0, 7) !== P.D.days[seq[b]].slice(0, 7),
      onItem: kpis, onFrame: charts,
      drawNode(key, b, g, k, t, H, fx) {
        const i = seq[k], w = weightsFor(i), S = series();
        if (key[0] === "m") {
          const q = +key.slice(1), m = P.M[q], v = P.D.pnl[m][i] == null ? null : P.net(m, i);
          H.text(g, v == null ? "no data" : gbp(v), b.x + 10, b.y + b.h - 10, { mono: true, w: 600, px: 12.5, col: v == null ? "--faint" : v >= 0 ? "--pos" : "--neg", base: "bottom" });
        }
        if (key === "w") {
          const grow = H.clamp((t - ST.w) / (ST.book - ST.w) * 1.3, 0, 1);
          const items = P.M.map((m, q) => ({ label: `${LABEL[m]} × ${w[q]}`, v: w[q] * P.net(m, i), col: P.COL[m] }));
          const mx = Math.max(500, ...items.map((x) => Math.abs(x.v)));
          H.hbars(g, b, items, mx, { grow, mid: 0.55, half: 0.22, fmt: (v) => (grow > 0.5 ? gbpShort(v) : "") });
        }
        if (key === "book" && t >= ST.book) {
          const v = S.book[k];
          H.text(g, gbp(v), b.x + b.w / 2, b.y + b.h * 0.55, { align: "center", mono: true, w: 650, px: 20, col: v >= 0 ? "--pos" : "--neg" });
          H.text(g, "day P&L, after each model's cost", b.x + b.w / 2, b.y + b.h * 0.78, { align: "center", px: 10.5 });
        }
        if (key === "risk" && t >= ST.risk) {
          const dd = S.dd[k], lim = P.st.dd, f = H.clamp(-dd / lim, 0, 1.4), bx = b.x + 12, bw = b.w - 24, by = b.y + b.h * 0.5;
          g.fillStyle = Lab.c("--border"); g.fillRect(bx, by, bw, 12);
          g.fillStyle = Lab.c(f >= 1 ? "--neg" : f > 0.6 ? "--warn" : "--pos"); g.fillRect(bx, by, Math.min(1, f / 1.4) * bw, 12);
          g.fillStyle = Lab.c("--text"); g.fillRect(bx + (1 / 1.4) * bw, by - 4, 2, 20);
          H.text(g, `drawdown ${gbp(dd)}`, bx, by + 30, { mono: true, w: 600, col: f >= 1 ? "--neg" : "--text" });
          H.text(g, f >= 1 ? "limit breached" : `${Math.round(f * 100)}% of limit`, bx + bw, by + 30, { align: "right", col: f >= 1 ? "--neg" : "--muted" });
        }
        if (key === "rev") {
          const mo = P.D.days[i].slice(0, 7);
          H.vbars(g, b, w, 3.2, { top: 46, bottom: 34, col: (q) => P.COL[P.M[q]] });
          H.text(g, `weights for ${mo}: ` + w.map((x) => x + "×").join(" · "), b.x + 10, b.y + b.h - 10, { px: 10.5, base: "bottom", max: b.w - 16, col: fx.flash > 0 ? "--warn" : "--muted" });
        }
        if (key === "eq") {
          const c = S.cum, n = k + 1, bx = b.x + 12, bw = b.w - 24, by = b.y + 42, bh = b.h - 66;
          let lo = 0, hi = 1; for (const v of c) { lo = Math.min(lo, v); hi = Math.max(hi, v); }
          g.beginPath(); for (let q = 0; q < n; q++) { const X = bx + (q / (c.length - 1)) * bw, Y = by + bh - ((c[q] - lo) / (hi - lo)) * bh; q ? g.lineTo(X, Y) : g.moveTo(X, Y); }
          g.strokeStyle = Lab.c("--pos"); g.lineWidth = 1.8; g.stroke();
          H.text(g, gbp(c[k]), b.x + 10, b.y + b.h - 10, { mono: true, w: 650, px: 13, col: c[k] >= 0 ? "--pos" : "--neg", base: "bottom" });
        }
      },
    });
  }

  function kpis(k) {
    const S = series(), i = seq[k];
    Lab.kpis($("pff-kpis"), [
      { l: "Day", v: P.D.days[i], d: P.D.days[i] <= P.st.fitB ? "fit window" : "check window" },
      { l: "Book, day", v: gbp(S.book[k]), cls: Lab.cls(S.book[k]) },
      { l: "Book, cumulative", v: gbp(S.cum[k]), cls: Lab.cls(S.cum[k]), d: "from 1 Jul 2025" },
      { l: "Drawdown", v: gbp(S.dd[k]), cls: S.dd[k] < -P.st.dd ? "neg" : "", d: `limit ${gbp(-P.st.dd)}` },
      { l: "Weights", v: mode === "wf" ? "walk-forward" : "fixed", d: weightsFor(i).join(" · ") },
    ]);
  }
  function charts(k) {
    const S = series(), xs = seq.map((i) => Date.parse(P.D.days[i] + "T12:00:00Z")), cur = xs[k];
    plots.eq.set([
      { type: "area", x: xs, y: S.cum.map((v, q) => (q <= k ? v : null)), color: Lab.c("--pos"), alpha: 0.08 },
      { type: "line", x: xs, y: S.cum.map((v, q) => (q <= k ? v : null)), color: Lab.c("--text"), width: 2, name: "Book" },
      { type: "line", x: xs, y: S.dd.map((v, q) => (q <= k ? v : null)), color: Lab.c("--neg"), width: 1.4, name: "Drawdown" },
      { type: "hline", y0: -P.st.dd, color: Lab.c("--warn"), label: "drawdown limit" },
      { type: "vline", x0: cur, color: Lab.c("--warn"), width: 1.5, dash: [] },
    ], { xType: "time", yFmt: gbpShort, xDomain: [xs[0], xs[xs.length - 1]] });
  }

  Lab.hooks.portfolio = ((orig) => async () => {
    await orig();
    plots.eq = new Plot("pff-eq", { xType: "time" });
    start();
    Lab.seg("pff-mode", (v) => { mode = v; WF = null; path = null; F.go(F.cur); });
    Lab.onLock.push(() => { buildSeq(); F.go(0); });
    kpis(0);
  })(Lab.hooks.portfolio);
})();
