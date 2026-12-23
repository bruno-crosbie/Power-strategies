// Trader tab: order decision animation, decisions for one slot, calibration of its disagreement with the quote.
(function () {
  const { Plot, gbp, fmtNum } = LabPlot, $ = Lab.$, M = Lab.mm;
  let D, S, F, P = {}, d, R, seq = [];
  const ST = [0.16, 0.32, 0.46, 0.64, 0.82];
  // the quote the trader meets is the one after a possible first customer
  function met(r) { let b = r.bid, a = r.ask; for (const e of r.ev) { if (e.who) break; if (r.ev.indexOf(e) > 0) break; if (!r.ev.some((q) => q.who) && r.ev.length > 1) break; b = e.bid; a = e.ask; break; } return { b, a }; }
  const own = (r) => r.ev.filter((e) => e.who);
  const side = (r) => (own(r)[0] || {}).side || 0;
  function calc(r, T) { const q = met(r), c = (q.b + q.a) / 2, blend = c + T.trust * (r.view - c), gain = Math.max(blend - q.a, q.b - blend); return { ...q, c, blend, gain }; }

  function setDay(k) { d = k; R = M.replay(D, S.rules, S.maker, S.trader, d); const by = R.log.filter((r) => r.s % 3 === 0).sort((a, b) => a.s - b.s || b.L - a.L); seq = by.filter((r, i) => own(r).length || i % 7 === 0); if (F) F.go(Math.max(0, seq.findIndex((r) => r.s >= 33))); }

  function flow() {
    const nodes = {
      px: { c: [0.01, 0.17], r: [0, 1.7], title: "Published prices", color: "--s3", s: [0, ST[0]] }, wd: { c: [0.01, 0.17], r: [1.7, 3.4], title: "Wind and demand", color: "--s1", s: [0, ST[0]] }, ot: { c: [0.01, 0.17], r: [3.4, 5], title: "Outages, system balance", color: "--s4", s: [0, ST[0]] },
      view: { c: [0.215, 0.41], r: [0, 2.4], title: "Own price view", color: "--s2", s: [ST[0], ST[1]] },
      quote: { c: [0.215, 0.41], r: [2.6, 5], title: "Live quote", color: "--s1", s: [ST[1], ST[2]] },
      test: { c: [0.455, 0.7], r: [0, 5], title: "Is the quote wrong by enough?", color: "--s2", s: [ST[2], ST[3]] },
      order: { c: [0.745, 0.99], r: [0, 2.6], title: "Order", color: (k) => (side(seq[k]) ? "--s2" : "--muted"), s: [ST[3], ST[4]] },
      book: { c: [0.745, 0.99], r: [2.6, 5], title: "Settlement at delivery", color: "--s3", s: [ST[4], 1] },
    };
    const sub = { px: () => "same data as the market maker", wd: () => "latest forecast", ot: () => "unplanned outages / last balance", view: () => "boosted decision trees", quote: () => "set by the market maker", test: () => `own view weighted ${Math.round(S.trader.trust * 100)}%`, order: () => "5 MW each, new quote after each", book: () => "real imbalance price" };
    for (const k in nodes) nodes[k].sub = sub[k];
    const E = (a, b, s, col, o = {}) => ({ a, b, s, col, burst: o.b, n: 4, trickle: o.t, kind: o.kind, ya: o.ya, yb: o.yb, when: o.when });
    F = Lab.flow({
      canvas: "tf-canvas", height: 460, cycle: 9, nodes,
      edges: [E("px", "view", [0, ST[0]], "--s3", { t: 0.08, yb: 0.3 }), E("wd", "view", [0, ST[0]], "--s1", { t: 0.08, yb: 0.55 }), E("ot", "view", [0, ST[0]], "--s4", { t: 0.06, yb: 0.8 }), E("view", "test", [ST[2], ST[3]], "--s2", { b: 3, yb: 0.3 }), E("quote", "test", [ST[2], ST[3]], "--s1", { b: 3, yb: 0.65 }), E("test", "order", [ST[3], ST[4]], "--s2", { b: 4, yb: 0.5, when: (k) => side(seq[k]) }), E("order", "book", [ST[4], 1], "--s3", { b: 5, kind: "down", when: (k) => side(seq[k]) })],
      stages: [["Published data", 0, ST[0]], ["Own view", ST[0], ST[1]], ["Quote", ST[1], ST[2]], ["Comparison", ST[2], ST[3]], ["Order", ST[3], ST[4]], ["Settlement", ST[4], 1]],
      ctl: { play: "tf-play", next: "tf-next", prev: "tf-prev", speed: "tf-speed", clock: "tf-clock" }, count: () => seq.length,
      clock: (k) => `${Lab.ukHM(D.ms(d, seq[k].t))} for ${D.hm(d, seq[k].s)} delivery`,
      drawNode(key, b, g, k, t, H) {
        const r = seq[k], i = (D.start[d] + r.s) * 12 + r.L - 1, I = D.inputs, y0 = b.y + b.h - 10, z = calc(r, S.trader), T = own(r);
        const big = (s, col, px = 13) => H.text(g, s, b.x + 10, y0, { mono: true, w: 600, px, col, base: "bottom", max: b.w - 16 });
        if (key === "px") big(M.px(I.mid_last[i]), "--s3"); if (key === "wd") big(`${I.wind_fc[i].toFixed(1)} / ${I.demand_fc[i].toFixed(1)} GW`, "--s1"); if (key === "ot") big(`${I.outage[i].toFixed(1)} GW / ${fmtNum(I.niv_last[i], 0).replace("-", "−")} MWh`, "--s4");
        if (key === "view" && t >= ST[0]) { H.text(g, M.px(r.view), b.x + b.w / 2, b.y + b.h * 0.55, { mono: true, w: 700, px: 22, col: "--s2", align: "center" }); H.text(g, `last price ${M.px(I.mid_last[i])}`, b.x + b.w / 2, b.y + b.h * 0.8, { align: "center" }); }
        if (key === "quote" && t >= ST[1]) { H.row(g, b, b.y + 58, "Offer", M.px(z.a)); H.row(g, b, b.y + 82, "Bid", M.px(z.b)); H.row(g, b, b.y + 106, "Own position", (r.pos0 > 0 ? "+" : r.pos0 < 0 ? "−" : "") + Math.abs(r.pos0) + " MW"); }
        if (key === "test" && t >= ST[2]) {
          const lo = Math.min(z.b, r.view) - 3, hi = Math.max(z.a, r.view) + 3, X = (v) => b.x + 18 + ((v - lo) / (hi - lo)) * (b.w - 36), y = b.y + 110, u = H.clamp((t - ST[2]) / 0.12, 0, 1);
          H.rr(g, X(z.b), y - 11, X(z.a) - X(z.b), 22, 5); g.fillStyle = Lab.alpha(Lab.c("--s1"), 0.45); g.fill(); H.text(g, "quote", X(z.c), y + 24, { align: "center", px: 10.5 });
          const pin = (v, col, lab, yy) => { g.strokeStyle = Lab.c(col); g.lineWidth = 2; g.beginPath(); g.moveTo(X(v), y - 22); g.lineTo(X(v), y + 14); g.stroke(); H.text(g, lab, Math.max(b.x + 40, Math.min(b.x + b.w - 40, X(v))), yy, { align: "center", col, w: 600, px: 10.5 }); };
          pin(r.view, "--s2", "own view", y - 46); pin(z.c + (z.blend - z.c) * u, "--s4", "blended view", y - 30);
          const yy = b.y + b.h - 88; H.row(g, b, yy, "Blended view", M.px(z.blend), "--s4"); H.row(g, b, yy + 20, "Gain after the gap", (z.gain >= 0 ? "£" : "−£") + Math.abs(z.gain).toFixed(2)); H.row(g, b, yy + 40, "Gain needed", "£" + S.trader.theta.toFixed(2));
          H.text(g, z.gain > S.trader.theta ? (T.length ? "Large enough: trade" : "Position limit reached: pass") : "Too small: pass", b.x + b.w / 2, y0, { align: "center", w: 700, px: 13, base: "bottom", col: T.length ? "--s2" : "--muted" });
        }
        if (key === "order" && t >= ST[3]) {
          if (!T.length) H.text(g, "PASS", b.x + b.w / 2, b.y + b.h * 0.55, { align: "center", w: 700, px: 20 });
          else T.slice(0, Math.ceil(H.clamp((t - ST[3]) / 0.12, 0.01, 1) * T.length)).forEach((e, q) => { const y = b.y + 54 + q * 24; M.tri(g, b.x + 18, y, e.side > 0, Lab.c("--s2"), 5); H.text(g, `${e.side > 0 ? "Buy" : "Sell"} 5 MW`, b.x + 32, y, { col: "--text" }); H.text(g, M.px(e.px), b.x + b.w - 10, y, { mono: true, w: 600, align: "right", col: "--s2" }); });
        }
        if (key === "book" && t >= ST[4]) { const sip = D.sip[D.start[d] + r.s], p = T.reduce((a, e) => a + e.side * 2.5 * (sip - e.px), 0); H.row(g, b, b.y + 50, "Imbalance price", M.px(sip), "--s3"); H.row(g, b, b.y + 70, "Own view was wrong by", "£" + Math.abs(sip - r.view).toFixed(2)); H.text(g, T.length ? gbp(p) : "no position taken", b.x + 10, y0, { mono: true, w: 700, px: T.length ? 18 : 13, col: !T.length ? "--muted" : p >= 0 ? "--pos" : "--neg", base: "bottom" }); if (T.length) H.text(g, "trader's result", b.x + b.w - 10, y0 - 2, { align: "right", base: "bottom", px: 10.5 }); }
      },
    });
  }

  function slotView() {
    const sel = M.fillDays("td-day", D, M.DEFAULT); let c = {}; P.td = new Plot("td-chart");
    const draw = () => {
      const k = +sel.value, T = { trust: c.trust.get(), theta: c.theta.get() }, r0 = M.replay(D, S.rules, S.maker, T, k), s = Math.min(c.slot.get(), D.len[k] - 1), L = r0.log.filter((r) => r.s === s), sip = D.sip[D.start[k] + s];
      $("td-why").textContent = D.why[k]; $("td-slot-v").textContent = D.hm(k, s); $("td-title").textContent = `Delivery ${D.hm(k, s)}, ${M.fmtDay(D.days[k])}`;
      const z = L.map((r) => ({ r, ...calc(r, T) })), all = z.flatMap((q) => [q.a, q.b, q.r.view]), w = Math.max(...all) - Math.min(...all), lo = Math.min(...all) - w * 0.12, hi = Math.max(...all) + w * 0.12, lo2 = Math.min(lo, Math.max(sip - w * 0.1, lo - w)), hi2 = Math.max(hi, Math.min(sip + w * 0.1, hi + w));
      P.td.set([{ type: "custom", draw(g, X) { z.forEach((q) => { const x = X.X(-q.r.L / 2), x1 = X.X(-q.r.L / 2 + 0.44); g.fillStyle = Lab.alpha(Lab.c("--s1"), 0.3); g.fillRect(x, X.Y(q.a), x1 - x, X.Y(q.b) - X.Y(q.a)); for (const [v, col] of [[q.r.view, "--s2"], [q.blend, "--s4"]]) { g.strokeStyle = Lab.c(col); g.lineWidth = 2.4; g.beginPath(); g.moveTo(x, X.Y(v)); g.lineTo(x1, X.Y(v)); g.stroke(); } own(q.r).forEach((e, j, a) => M.tri(g, x + ((x1 - x) * (j + 0.5)) / a.length, X.Y(e.px), e.side > 0, Lab.c("--s2"), 5.5)); });
        const y = X.Y(Math.max(lo2 + 1, Math.min(hi2 - 1, sip))); g.fillStyle = Lab.c("--s3"); g.fillRect(X.X(0.02), y - 2, X.X(0.55) - X.X(0.02), 4); g.font = "600 12px " + Lab.c("--mono"); g.textAlign = "right"; g.textBaseline = sip > hi2 ? "top" : "bottom"; g.fillText((sip > hi2 ? "↑ " : sip < lo2 ? "↓ " : "") + M.px(sip), X.X(0.55), y + (sip > hi2 ? 6 : -5)); } }],
        { xDomain: [-6.1, 0.6], yDomain: [lo2, hi2], xTickVals: [-6, -5, -4, -3, -2, -1, 0], xFmt: (v) => (v ? -v + " h" : "delivery"), yFmt: (v) => "£" + fmtNum(v), xGrid: true });
      const n = L.reduce((a, r) => a + own(r).length, 0), pos = r0.pos[s];
      Lab.kpis($("td-kpis"), [{ l: "Trades", v: n, d: `ends at ${pos > 0 ? "+" : pos < 0 ? "−" : ""}${Math.abs(pos)} MW` }, { l: "Result", v: r0.slots[s] ? gbp(r0.slots[s].trader) : "–", cls: r0.slots[s] ? Lab.cls(r0.slots[s].trader) : "", d: "this half-hour" }, { l: "Whole day", v: gbp(r0.trader), cls: Lab.cls(r0.trader), d: "same settings" }]);
    };
    c.slot = Lab.slider("td-slot", (v) => v, draw); c.trust = Lab.slider("td-trust", (v) => Math.round(v * 100) + "%", draw); c.theta = Lab.slider("td-theta", (v) => "£" + v.toFixed(2), draw); sel.onchange = draw; draw(); Lab.onLock.push(draw);
  }

  function calib() {
    const k = S.calibration.n.map((n, i) => i).filter((i) => S.calibration.n[i] >= 200), x = k.map((_, i) => i), C = S.calibration, e = S.error;
    $("tr-cal-sub").textContent = `Trades are grouped by how far the trader's own view was from the price paid. In 2022–23 larger disagreement did not bring larger gains: where the trader expected about £${Math.round(C.edge[k[k.length - 1]])}/MWh it lost £${Math.round(-C.won[k[k.length - 1]])}/MWh. Its forecast was slightly worse than the market maker's in those years. From 2024 its forecast was slightly better (right), and it made a profit in the warm-up replay.`;
    P.cal = new Plot("tr-cal", { pad: { l: 56, r: 14, t: 12, b: 40 } }); P.err = new Plot("tr-err");
    const draw = () => {
      const tip = (i) => `<div class="tt-h">${fmtNum(C.n[k[i]])} trades</div>expected £${C.edge[k[i]].toFixed(1)}<br>actual ${M.px(C.won[k[i]])}`;
      P.cal.set([{ type: "bar", x, y: k.map((i) => C.edge[i]), offset: -0.2, frac: 0.38, color: Lab.c("--faint"), tip }, { type: "bar", x, y: k.map((i) => C.won[i]), offset: 0.2, frac: 0.38, color: Lab.c("--s2"), tip }], { xDomain: [-0.6, x.length - 0.4], xTickVals: x, xFmt: (i) => "£" + Math.round(C.edge[k[i]]), xLabel: "expected gain, group mean", yFmt: (v) => (v < 0 ? "−£" : "£") + Math.abs(v) });
      const ys = Object.keys(e.maker), xs = ys.map((_, i) => i), t2 = (i) => `<div class="tt-h">${ys[i]}</div>maker £${e.maker[ys[i]].toFixed(2)}<br>trader £${e.trader[ys[i]].toFixed(2)}<br>public forecast £${e.public[ys[i]].toFixed(2)}`;
      P.err.set([{ type: "bar", x: xs, y: ys.map((y) => e.maker[y]), offset: -0.2, frac: 0.38, color: Lab.c("--s1"), tip: t2 }, { type: "bar", x: xs, y: ys.map((y) => e.trader[y]), offset: 0.2, frac: 0.38, color: Lab.c("--s2"), tip: t2 }], { xDomain: [-0.6, xs.length - 0.4], xTickVals: xs, xFmt: (i) => ys[i], yFmt: (v) => "£" + v });
    };
    draw(); Lab.onLock.push(draw);
  }

  Lab.hooks.trader = async () => {
    [D, S] = await Promise.all([M.days(), M.summary()]);
    M.fillDays("tf-day", D, M.DEFAULT).onchange = (e) => setDay(+e.target.value);
    setDay(D.days.indexOf(M.DEFAULT)); $("td-slot").value = M.lively(R); flow(); F.go(Math.max(0, seq.findIndex((r) => r.s >= 28 && own(r).length > 1))); slotView(); calib();
  };
})();
