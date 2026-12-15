// REMIT tab: animated pipeline, one outage message per cycle. Message -> rule checks against NESO's margin and
// demand forecasts -> signal and risk limits (50 MW cap, daily stop) -> buy at MID -> hold N hours while MID moves
// against the pre-news fair price -> exit and book. Uses the tab's own rule and scorer (Lab.remit), so the sliders
// below change what the animation trades.
(function () {
  const { Plot, gbp, gbpShort, fmtNum } = LabPlot;
  const $ = Lab.$;
  let X, F, seq = [], plots = {}, range = "val", only = "signal", cum = null;
  const pm = (v) => (v < 0 ? "−£" : "£") + Math.abs(v).toFixed(2);
  const ST = { chk: 0.16, sig: 0.38, entry: 0.48, hold: 0.56, exit: 0.86 };

  function buildSeq() {
    X.score();
    const ok = (e) => e.per === range && X.visible(e.per);
    seq = X.E.filter((e) => ok(e) && (only === "all" ? e.lost >= 500 : X.signal(e)) && X.edgeOf(e));
    $("rmf-note").textContent = range === "test" && !Lab.testOpen ? "The test period is locked. Open it in the header to animate it." : seq.length ? "" : "No events pass the rule in this period.";
    if (!seq.length) seq = X.E.filter((e) => e.per === "val" && X.signal(e) && X.edgeOf(e));
    cum = null;
  }
  const traded = (e) => e.trade && X.signal(e);
  function cumTo(j) {
    const key = JSON.stringify([X.st.mw, X.st.mg, X.st.nd, X.st.h, X.st.win, X.st.sz, X.st.sl, [...X.st.fuels].length, seq.length]);
    if (!cum || cum.key !== key) { const c = new Float64Array(seq.length + 1); seq.forEach((e, q) => (c[q + 1] = c[q] + (traded(e) ? e.trade.pnl : 0))); cum = { key, c }; }
    return cum.c[j];
  }
  const holdFrac = (t) => H.clamp((t - ST.hold) / (ST.exit - ST.hold), 0, 1);
  let H;

  function start() {
    X = Lab.remit; H = Lab.flowHelpers; buildSeq();
    const nodes = {
      s0: { c: [0.01, 0.17], r: [0, 1.6], title: "Elexon REMIT message", color: "--s2", s: [0, ST.chk] },
      s1: { c: [0.01, 0.17], r: [1.6, 2.7], title: "NESO margin forecast", color: "--s1", s: [0, ST.chk] },
      s2: { c: [0.01, 0.17], r: [2.7, 3.8], title: "NESO demand forecast", color: "--s7", s: [0, ST.chk] },
      s3: { c: [0.01, 0.17], r: [3.8, 5], title: "Elexon MID", color: "--s3", s: [0, ST.chk] },
      chk: { c: [0.215, 0.44], r: [0, 5], title: "Rule checks", color: "--s1", s: [ST.chk, ST.sig] },
      sig: { c: [0.485, 0.675], r: [0, 2.5], title: "Signal and risk limits", color: "--s2", s: [ST.sig, ST.entry] },
      ent: { c: [0.485, 0.675], r: [2.5, 5], title: "Entry", color: "--s2", s: [ST.entry, ST.hold] },
      hold: { c: [0.72, 0.99], r: [0, 3], title: "Hold", color: "--pos", s: [ST.hold, ST.exit] },
      book: { c: [0.72, 0.99], r: [3, 5], title: "Exit and book", color: "--pos", s: [ST.exit, 1] },
    };
    const sub = {
      s0: () => "unplanned outage, all revisions", s1: (k) => `minimum over the next ${X.H()} h`, s2: (k) => `maximum over the next ${X.H()} h`, s3: () => "pre-news fair price",
      chk: () => "variant E, settings from the sliders below", sig: () => `${X.MAX_OPEN} MW cap · £${(X.DAY_STOP / 1000).toFixed(0)}k daily stop`,
      ent: () => "buy at MID ~15 min after publication", hold: () => `${X.H()} h, MID − pre-news fair price per half-hour`, book: () => "variant E, 1×",
    };
    for (const k of Object.keys(nodes)) nodes[k].sub = sub[k];
    const edges = [
      { a: "s0", b: "chk", s: [0, ST.chk], col: "--s2", trickle: 0.1, yb: 0.2 },
      { a: "s1", b: "chk", s: [0, ST.chk], col: "--s1", trickle: 0.06, yb: 0.4 },
      { a: "s2", b: "chk", s: [0, ST.chk], col: "--s7", trickle: 0.06, yb: 0.55 },
      { a: "s3", b: "ent", s: [ST.entry, ST.hold], col: "--s3", burst: 3, n: 3 },
      { a: "chk", b: "sig", s: [ST.sig, ST.entry], col: "--s1", burst: 2, n: 5 },
      { a: "sig", b: "ent", s: [ST.entry, ST.hold], col: "--s2", kind: "down", burst: 3, n: 3, sp: 1.4, when: (k) => traded(seq[k]) },
      { a: "ent", b: "hold", s: [ST.hold, ST.exit], col: "--s2", burst: 4, n: 4, yb: 0.7, when: (k) => traded(seq[k]) },
      { a: "hold", b: "book", s: [ST.exit, 1], col: "--pos", kind: "down", burst: 5, n: 4, when: (k) => traded(seq[k]) },
    ];
    const stages = [["Message published", 0, ST.chk], ["Rule checks", ST.chk, ST.sig], ["Signal + limits", ST.sig, ST.entry], ["Entry", ST.entry, ST.hold], ["Hold", ST.hold, ST.exit], ["Exit + book", ST.exit, 1]];

    F = Lab.flow({
      canvas: "rmf-canvas", height: 500, nodes, edges, stages, cycle: 9,
      ctl: { play: "rmf-play", next: "rmf-next", prev: "rmf-prev", speed: "rmf-speed", clock: "rmf-clock" },
      count: () => seq.length,
      clock: (k, t) => { const e = seq[k], h = Math.floor(holdFrac(t) * X.H() * 60); return t < ST.hold ? `entry ${Lab.ukTime(e.t)}` : `+${Math.floor(h / 60)}h${String(h % 60).padStart(2, "0")} · ${Lab.ukTime(e.t + h * 60000)}`; },
      onItem: kpis, onFrame: charts,
      drawNode(key, b, g, k, t, H) {
        const e = seq[k], y0 = b.y + b.h - 10, m = e.mm[X.st.h], d = e.nd[X.st.h];
        const big = (s, col) => H.text(g, s, b.x + 10, y0, { mono: true, w: 600, px: 12.5, col, base: "bottom", max: b.w - 16 });
        if (key === "s0") {
          H.text(g, `${e.asset} · ${e.fuel.replace("Fossil ", "")}`, b.x + 10, b.y + 48, { col: "--text", max: b.w - 16 });
          H.text(g, e.who || "", b.x + 10, b.y + 63, { px: 10.5, max: b.w - 16 });
          big(`${e.lost} MW lost`, "--s2");
        }
        if (key === "s1") big(m == null ? "no forecast" : `${fmtNum(m)} MW`, "--s1");
        if (key === "s2") big(d == null ? "no forecast" : `${fmtNum(d)} MW`, "--s7");
        if (key === "s3") big(e.path[0] == null ? "–" : `first half-hour ${e.path[0] >= 0 ? "+" : "−"}£${Math.abs(e.path[0]).toFixed(1)}`, "--s3");
        if (key === "chk") {
          const cs = X.checks(e), shown = Math.floor(H.clamp((t - ST.chk) / (ST.sig - ST.chk), 0, 1) * (cs.length + 0.99));
          const rowH = (b.h - 50) / cs.length;
          cs.forEach(([l, v, dd], q) => {
            const y = b.y + 50 + q * rowH + rowH / 2, on = q < shown || t >= ST.sig;
            H.text(g, on ? (v ? "✓" : "✗") : "·", b.x + 14, y, { w: 700, px: 14, col: on ? (v ? "--pos" : "--neg") : "--faint" });
            H.text(g, l, b.x + 34, y - 7, { col: on ? "--text" : "--muted", max: b.w - 44 });
            H.text(g, dd, b.x + 34, y + 8, { mono: true, px: 10.5, col: "--faint", max: b.w - 44 });
          });
        }
        if (key === "sig" && t >= ST.sig) {
          const ok = X.signal(e), tr = e.trade;
          H.text(g, ok ? (tr ? "SIGNAL: BUY" : "SIGNAL, BLOCKED") : "NO SIGNAL", b.x + b.w / 2, b.y + b.h * 0.52, { align: "center", w: 700, px: 15, col: ok ? (tr ? "--long" : "--warn") : "--muted" });
          H.text(g, ok ? (tr ? `size ${tr.size} MW within the cap` : "cap or daily stop reached") : "at least one check failed", b.x + b.w / 2, b.y + b.h * 0.74, { align: "center", max: b.w - 16 });
        }
        if (key === "ent" && t >= ST.entry) {
          const tr = e.trade, yy = b.y + 50, dy = Math.min(19, (b.h - 54) / 3);
          H.row(g, b, yy, "Entry", Lab.ukHM(e.t));
          H.row(g, b, yy + dy, "Size", tr && X.signal(e) ? tr.size + " MW" : "–", "--long");
          H.row(g, b, yy + 2 * dy, "Hurdle (cost + slippage)", `£${(X.COST + X.st.sl).toFixed(1)}/MWh`);
        }
        if (key === "hold") {
          const n = X.held(e), f = holdFrac(t), sh = Math.floor(f * n), bx = b.x + 12, bw = b.w - 24, by = b.y + 44, bh = b.h - 66;
          const vals = e.path.slice(0, Math.max(n, 1)).map((v) => v ?? 0), mx = Math.max(10, ...vals.map(Math.abs));
          const zero = by + bh / 2, cw = bw / Math.max(n, 1), hurdle = X.COST + X.st.sl;
          g.strokeStyle = Lab.c("--border-2"); g.beginPath(); g.moveTo(bx, zero); g.lineTo(bx + bw, zero); g.stroke();
          g.strokeStyle = Lab.c("--warn"); g.setLineDash([4, 3]); g.beginPath(); g.moveTo(bx, zero - (hurdle / mx) * (bh / 2)); g.lineTo(bx + bw, zero - (hurdle / mx) * (bh / 2)); g.stroke(); g.setLineDash([]);
          for (let j = 0; j < Math.min(sh + (t >= ST.exit ? n : 0), n); j++) {
            const v = e.path[j]; if (v == null) continue; const h = (v / mx) * (bh / 2);
            g.fillStyle = Lab.c(v >= hurdle ? "--pos" : "--neg"); g.fillRect(bx + j * cw + cw * 0.15, Math.min(zero, zero - h), cw * 0.7, Math.abs(h) || 1);
          }
          let s = 0, c = 0; for (let j = 0; j < Math.min(sh, n); j++) if (e.path[j] != null) { s += e.path[j]; c++; }
          if (t >= ST.exit) { const ed = X.edgeOf(e); s = ed ? ed.m * ed.k : 0; c = ed ? ed.k : 0; }
          H.text(g, c ? `average move £${(s / c).toFixed(2)}/MWh over ${c} half-hours` : "", b.x + 10, b.y + b.h - 8, { px: 10.5, base: "bottom", col: "--faint" });
        }
        if (key === "book") {
          const tr = e.trade, done = t >= ST.exit, v = done && traded(e) ? tr.pnl : 0, tot = cumTo(k) + v;
          H.row(g, b, b.y + 50, "Trade P&L", done ? (traded(e) ? gbp(tr.pnl) : "no trade") : "…", v > 0 ? "--pos" : v < 0 ? "--neg" : "--muted");
          H.row(g, b, b.y + 70, "£/MWh after cost", done && traded(e) ? pm(tr.per) : "–");
          H.text(g, gbp(tot), b.x + 10, b.y + b.h - 10, { mono: true, w: 650, px: 16, col: tot >= 0 ? "--pos" : "--neg", base: "bottom" });
          H.text(g, `cumulative, ${k + 1} of ${seq.length}`, b.x + b.w - 10, b.y + b.h - 12, { align: "right", base: "bottom", px: 10.5 });
        }
      },
    });
  }

  function kpis(k) {
    const e = seq[k], tr = traded(e) ? e.trade : null;
    Lab.kpis($("rmf-kpis"), [
      { l: "Unit", v: e.asset, d: `${e.fuel} · ${e.lost} MW` },
      { l: "Entry", v: Lab.ukHM(e.t), d: e.day },
      { l: "Decision", v: tr ? `BUY ${tr.size} MW` : X.signal(e) ? "BLOCKED" : "PASS", cls: tr ? "pos" : "", d: `hold ${X.H()} h` },
      { l: "Trade P&L", v: tr ? gbp(tr.pnl) : "£0", cls: tr ? Lab.cls(tr.pnl) : "", d: tr ? `${pm(tr.per)}/MWh net` : "" },
      { l: "Cumulative", v: gbp(cumTo(k + 1)), cls: Lab.cls(cumTo(k + 1)), d: `${seq.length} events in range` },
    ]);
  }

  function charts(k, t) {
    const e = seq[k], n = X.held(e), xs = [...Array(24).keys()], hurdle = X.COST + X.st.sl, f = holdFrac(t);
    const shown = t >= ST.exit ? 24 : Math.floor(f * n);
    plots.path.set([
      { type: "band", from: -0.5, to: n - 0.5, color: Lab.alpha(Lab.c("--s2"), 0.08), label: "held" },
      { type: "bar", x: xs, y: e.path.map((v, j) => (j < shown ? v : null)), color: (v, j) => (j < n ? (v >= hurdle ? Lab.c("--pos") : Lab.c("--neg")) : Lab.alpha(Lab.c("--muted"), 0.4)) },
      { type: "hline", y0: hurdle, color: Lab.c("--warn"), label: "cost" },
    ], { xTickVals: [0, 4, 8, 12, 16, 20], xFmt: (j) => "+" + j / 2 + "h", yFmt: (v) => "£" + fmtNum(v), barPad: 0.6, xDomain: [0, 23] });
    $("rmf-path-t").textContent = `${e.asset} · ${Lab.ukTime(e.t)}`;
    const xsC = seq.map((x) => x.t), ys = seq.map((_, q) => cumTo(q + 1));
    plots.cum.set([
      { type: "line", x: xsC, y: ys, color: Lab.c("--s2"), width: 2, stepped: true, name: "Cumulative" },
      { type: "points", x: xsC, y: ys, r: (q) => (traded(seq[q]) ? 2.4 : 0), color: (q) => (traded(seq[q]) && seq[q].trade.pnl > 0 ? Lab.c("--pos") : Lab.c("--neg")), alpha: 0.8 },
      { type: "vline", x0: e.t, color: Lab.c("--warn"), width: 1.5, dash: [] },
    ], { xType: "time", yFmt: gbpShort });
  }

  Lab.hooks.remit = ((orig) => async () => {
    await orig();
    plots.path = new Plot("rmf-path");
    plots.cum = new Plot("rmf-cum", { xType: "time" });
    start();
    Lab.seg("rmf-range", (v) => { range = v; buildSeq(); F.go(0); });
    Lab.seg("rmf-only", (v) => { only = v; buildSeq(); F.go(0); });
    Lab.onLock.push(() => { buildSeq(); F.go(0); });
    kpis(0);
  })(Lab.hooks.remit);
})();
