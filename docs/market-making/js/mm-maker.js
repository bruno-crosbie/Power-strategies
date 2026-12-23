// Market maker tab: pipeline animation, quote sandbox, fair price split and value of an active quote.
(function () {
  const { Plot, gbp, gbpShort, fmtNum } = LabPlot, $ = Lab.$, M = Lab.mm;
  let D, S, H, F, P = {}, d, R, seq = [];
  const ST = [0.14, 0.34, 0.48, 0.62, 0.8];                // ends of: data, fair price, quote, trade, move; then settlement
  const SHORT = { "Recent price": "Recent price", "Same time earlier": "Same time earlier", "Imbalance price gap": "Imbalance gap", "System short or long": "System balance", "Wind forecast": "Wind", "Demand forecast": "Demand", "Outage notices": "Outages", "Time of day": "Time of day", "Two tree models": "Tree models" };
  const ix = (r) => (D.start[d] + r.s) * 12 + r.L - 1;

  function setDay(k) { d = k; R = M.replay(D, S.rules, S.maker, S.trader, d); seq = R.log.filter((r) => r.ev.length && r.s % 3 === 0).sort((a, b) => a.s - b.s || b.L - a.L).filter((r, i, a) => i === 0 || r.s !== a[i - 1].s || r.L <= a[i - 1].L - 3); if (F) F.go(Math.max(0, seq.findIndex((r) => r.s >= 33))); }

  function flow() {
    const nodes = {
      px: { c: [0.01, 0.17], r: [0, 1.25], title: "Published prices", color: "--s3", s: [0, ST[0]] },
      wd: { c: [0.01, 0.17], r: [1.25, 2.5], title: "Wind and demand", color: "--s1", s: [0, ST[0]] },
      nv: { c: [0.01, 0.17], r: [2.5, 3.75], title: "System balance", color: "--s4", s: [0, ST[0]] },
      ot: { c: [0.01, 0.17], r: [3.75, 5], title: "Outage notices", color: "--s2", s: [0, ST[0]] },
      fair: { c: [0.215, 0.45], r: [0, 5], title: "Fair price", color: "--s1", s: [ST[0], ST[1]] },
      quote: { c: [0.495, 0.71], r: [0, 2.6], title: "Quote", color: "--s1", s: [ST[1], ST[2]] },
      trade: { c: [0.495, 0.71], r: [2.6, 5], title: "Trade arrives", color: (k) => (seq[k].ev[0].who ? "--s2" : "--s7"), s: [ST[2], ST[3]] },
      move: { c: [0.755, 0.99], r: [0, 2.9], title: "Quote moves", color: "--s1", s: [ST[3], ST[4]] },
      book: { c: [0.755, 0.99], r: [2.9, 5], title: "Settlement at delivery", color: "--s3", s: [ST[4], 1] },
    };
    const sub = { px: () => "Elexon, last public value", wd: () => "latest forecast", nv: () => "− means surplus", ot: () => "unplanned, in force", fair: () => "last price + five-model average", quote: (k) => `${seq[k].h.toFixed(2)} either side, shifted by position`, trade: () => "sender not disclosed to the maker", move: () => "after all trades in this step", book: () => "real imbalance price" };
    for (const k in nodes) nodes[k].sub = sub[k];
    const E = (a, b, st, col, o = {}) => ({ a, b, s: st, col, burst: o.b, n: 4, trickle: o.t, kind: o.kind, ya: o.ya, yb: o.yb });
    F = Lab.flow({
      canvas: "mf-canvas", height: 480, cycle: 9, nodes,
      edges: [E("px", "fair", [0, ST[0]], "--s3", { t: 0.08, yb: 0.2 }), E("wd", "fair", [0, ST[0]], "--s1", { t: 0.08, yb: 0.4 }), E("nv", "fair", [0, ST[0]], "--s4", { t: 0.08, yb: 0.6 }), E("ot", "fair", [0, ST[0]], "--s2", { t: 0.05, yb: 0.8 }),
        E("fair", "quote", [ST[1], ST[2]], "--s1", { b: 2, ya: 0.25 }), E("quote", "trade", [ST[2], ST[3]], "--s1", { b: 3, kind: "down" }), E("trade", "move", [ST[3], ST[4]], "--s2", { b: 4, yb: 0.7 }), E("move", "book", [ST[4], 1], "--s3", { b: 5, kind: "down" })],
      stages: [["Published data", 0, ST[0]], ["Fair price", ST[0], ST[1]], ["Quote", ST[1], ST[2]], ["Trade", ST[2], ST[3]], ["Quote moves", ST[3], ST[4]], ["Settlement", ST[4], 1]],
      ctl: { play: "mf-play", next: "mf-next", prev: "mf-prev", speed: "mf-speed", clock: "mf-clock" }, count: () => seq.length,
      clock: (k) => { const r = seq[k]; return `${Lab.ukHM(D.ms(d, r.t))} for ${D.hm(d, r.s)} delivery`; },
      drawNode(key, b, g, k, t, H) {
        const r = seq[k], i = ix(r), I = D.inputs, y0 = b.y + b.h - 10;
        const big = (s, col) => H.text(g, s, b.x + 10, y0, { mono: true, w: 600, px: 13, col, base: "bottom", max: b.w - 16 });
        if (key === "px") big(M.px(I.mid_last[i]), "--s3");
        if (key === "wd") big(`${I.wind_fc[i].toFixed(1)} / ${I.demand_fc[i].toFixed(1)} GW`, "--s1");
        if (key === "nv") big(`${fmtNum(I.niv_last[i], 0).replace("-", "−")} MWh`, "--s4");
        if (key === "ot") big(`${I.outage[i].toFixed(1)} GW`, "--s2");
        if (key === "fair" && t >= ST[0]) {
          const items = D.groups.map((n) => ({ label: SHORT[n], v: D.contrib[n][i] })), sc = Math.max(8, ...items.map((q) => Math.abs(q.v)));
          H.hbars(g, { x: b.x, y: b.y, w: b.w, h: b.h - 46 }, items, sc, { top: 44, mid: 0.6, half: 0.17, grow: H.clamp((t - ST[0]) / 0.12, 0, 1), fmt: (v) => (v >= 0 ? "+" : "−") + Math.abs(v).toFixed(1) });
          if (t > ST[0] + 0.12) { H.text(g, "Fair price", b.x + 10, y0, { base: "bottom" }); H.text(g, M.px(r.fair), b.x + b.w - 10, y0, { mono: true, w: 700, px: 17, col: "--text", align: "right", base: "bottom" }); }
        }
        const bar = (bid, ask, y, lo, hi, col, a) => { const x = (v) => b.x + 14 + ((v - lo) / (hi - lo)) * (b.w - 28); H.rr(g, x(bid), y, x(ask) - x(bid), 12, 4); g.fillStyle = Lab.alpha(Lab.c(col), a); g.fill(); return x; };
        const lo = Math.min(r.bid, r.bid1, r.fair) - 2, hi = Math.max(r.ask, r.ask1, r.fair) + 2;
        if (key === "quote" && t >= ST[1]) {
          const x = bar(r.bid, r.ask, b.y + 62, lo, hi, "--s1", 0.55);
          g.strokeStyle = Lab.c("--text"); g.setLineDash([3, 3]); g.beginPath(); g.moveTo(x(r.fair), b.y + 52); g.lineTo(x(r.fair), b.y + 84); g.stroke(); g.setLineDash([]); H.text(g, "fair", x(r.fair), b.y + 46, { align: "center", px: 10.5 });
          H.row(g, b, b.y + b.h - 48, "Offer", M.px(r.ask)); H.row(g, b, b.y + b.h - 31, "Bid", M.px(r.bid)); H.row(g, b, b.y + b.h - 14, "Position", (r.inv0 > 0 ? "+" : r.inv0 < 0 ? "−" : "") + Math.abs(r.inv0) + " MW");
        }
        if (key === "trade" && t >= ST[2]) {
          const n = r.ev.length, rowH = Math.min(26, (b.h - 50) / n), shown = Math.ceil(H.clamp((t - ST[2]) / 0.12, 0.01, 1) * n);
          r.ev.slice(0, shown).forEach((e, q) => { const y = b.y + 50 + q * rowH, col = e.who ? "--s2" : "--s7"; M.tri(g, b.x + 18, y, e.side > 0, Lab.c(col), 5); H.text(g, `${e.who ? "Trader" : "Customer"} ${e.side > 0 ? "buys" : "sells"} 5 MW`, b.x + 32, y, { col: "--text", max: b.w - 100 }); H.text(g, M.px(e.px), b.x + b.w - 10, y, { mono: true, w: 600, align: "right", col }); });
        }
        if (key === "move" && t >= ST[3]) {
          const u = H.clamp((t - ST[3]) / 0.1, 0, 1), e = 1 - (1 - u) ** 3; bar(r.bid, r.ask, b.y + 60, lo, hi, "--muted", 0.35); H.text(g, "before", b.x + 14, b.y + 57, { px: 10, base: "bottom" });
          bar(r.bid + (r.bid1 - r.bid) * e, r.ask + (r.ask1 - r.ask) * e, b.y + 90, lo, hi, "--s1", 0.75); H.text(g, "after", b.x + 14, b.y + 87, { px: 10, base: "bottom" });
          const mv = (r.bid1 - r.bid); H.row(g, b, b.y + b.h - 66, "Offer", M.px(r.ask1)); H.row(g, b, b.y + b.h - 48, "Bid", M.px(r.bid1)); H.row(g, b, b.y + b.h - 30, "Change", (mv >= 0 ? "+" : "−") + "£" + Math.abs(mv).toFixed(2), mv >= 0 ? "--long" : "--short"); H.row(g, b, b.y + b.h - 12, "Position", (r.inv > 0 ? "+" : r.inv < 0 ? "−" : "") + Math.abs(r.inv) + " MW");
        }
        if (key === "book" && t >= ST[4]) {
          const sip = D.sip[D.start[d] + r.s], p = -r.ev.reduce((a, e) => a + e.side * 2.5 * (sip - e.px), 0);
          H.row(g, b, b.y + 48, "Imbalance price", M.px(sip), "--s3"); H.row(g, b, b.y + 66, "Trades in this step", `${r.ev.length} × 5 MW`);
          H.text(g, gbp(p), b.x + 10, y0, { mono: true, w: 700, px: 18, col: p >= 0 ? "--pos" : "--neg", base: "bottom" }); H.text(g, "maker's result", b.x + b.w - 10, y0 - 2, { align: "right", base: "bottom", px: 10.5 });
        }
      },
    });
  }

  // ---------------------------------------------------------------- sandbox
  function sandbox() {
    let inv, carry, prev = 0, h = 6, hist, c = {}, timer = 0;
    const mid = () => c.fair.get() + carry - c.skew.get() * inv;
    const push = (kind, px) => { hist.push({ kind, px, bid: mid() - h, ask: mid() + h, fair: c.fair.get() }); draw(); };
    const say = (t) => ($("sb-note").innerHTML = t);
    const reset = () => { clearInterval(timer); inv = 0; carry = 0; prev = 0; hist = []; push("start"); say("The position is zero, so the quote is centred on the fair price."); };
    function trade(side) {
      const px = mid() + side * h, before = mid(); inv -= side * 5; const mv = (side === prev ? c.more : c.react).get(), rep = side === prev; prev = side; carry += side * mv; push(side > 0 ? "buy" : "sell", px);
      say(`A ${side > 0 ? "purchase" : "sale"} at ${M.px(px)} ${mid() >= before ? "raised" : "lowered"} both prices by £${Math.abs(mid() - before).toFixed(2)}: £${mv.toFixed(2)} because ${rep ? "a repeat trade in the same direction is likely to come from the trader" : "the trade may carry information"} and £${(5 * c.skew.get()).toFixed(2)} because the position changed. The market maker now holds ${inv > 0 ? "+" : inv < 0 ? "−" : ""}${Math.abs(inv)} MW.`);
    }
    function wait() { const b = mid(); prev = 0; carry *= c.keep.get(); push("wait"); say(`A new half-hour starts. ${Math.round(c.keep.get() * 100)}% of the reaction is kept, so the quote moved by £${Math.abs(mid() - b).toFixed(2)}. The remaining shift from the fair price comes ${inv ? `mainly from the position of ${inv > 0 ? "+" : "−"}${Math.abs(inv)} MW` : "from the part that was kept"}.`); }
    function draw() {
      const x = hist.map((_, i) => i), n = Math.max(12, hist.length), m = mid();
      $("sb-ladder").innerHTML = `<div class="offer"><span>Offer, others buy here</span><b>${M.px(m + h)}</b></div><div class="bid"><span>Bid, others sell here</span><b>${M.px(m - h)}</b></div>`;
      P.sb.set([{ type: "custom", draw(g, T) {
        const w = Math.min(34, (T.X(1) - T.X(0)) * 0.7);
        hist.forEach((q, i) => { const X = T.X(i); Lab.flowHelpers.rr(g, X - w / 2, T.Y(q.ask), w, T.Y(q.bid) - T.Y(q.ask), 4); g.fillStyle = Lab.alpha(Lab.c("--s1"), i === hist.length - 1 ? 0.6 : 0.25); g.fill();
          if (q.px != null) M.tri(g, T.X(i - 0.5), T.Y(q.px), q.kind === "buy", Lab.c("--s2"), 7); });
      } }, { type: "line", x, y: hist.map((q) => q.fair), color: Lab.c("--text"), width: 1.5, dash: [5, 4] }],
      { xDomain: [-0.6, n - 0.4], yDomain: [Math.min(...hist.map((q) => q.bid)) - 4, Math.max(...hist.map((q) => q.ask)) + 4], xTickVals: x.length <= 18 ? x : x.filter((i) => i % 3 === 0), xFmt: (i) => ({ start: "start", buy: "buy", sell: "sell", wait: "+30 min" })[hist[i].kind], yFmt: (v) => "£" + fmtNum(v) });
    }
    P.sb = new Plot("sb-chart", { crosshair: false });
    const money = (v) => "£" + v.toFixed(2); hist = [{ kind: "start", bid: 94, ask: 106, fair: 100 }]; inv = 0; carry = 0;
    c.fair = Lab.slider("sb-fair", (v) => "£" + v, () => push("start")); c.react = Lab.slider("sb-react", money, () => {}); c.more = Lab.slider("sb-more", money, () => {}); c.keep = Lab.slider("sb-keep", (v) => Math.round(v * 100) + "%", () => {}); c.skew = Lab.slider("sb-skew", money, () => draw());
    $("sb-buy").onclick = () => { clearInterval(timer); trade(1); }; $("sb-sell").onclick = () => { clearInterval(timer); trade(-1); }; $("sb-wait").onclick = () => { clearInterval(timer); wait(); }; $("sb-reset").onclick = reset;
    $("sb-demo").onclick = () => { reset(); const a = [1, 1, 1, 1, 0, 0, -1, -1, 0]; let i = 0; timer = setInterval(() => { const s = a[i++]; s ? trade(s) : wait(); if (i >= a.length) clearInterval(timer); }, 900); };
    reset(); Lab.onLock.push(draw);
  }

  // ---------------------------------------------------------------- fair price split
  function fair() {
    const sel = M.fillDays("fp-day", D, M.DEFAULT); let sl, ld;
    P.fp = new Plot("fp-bars", { pad: { l: 74, r: 14, t: 16, b: 80 } }); P.fd = new Plot("fp-dayline");
    const draw = () => {
      const k = +sel.value, s = Math.min(sl.get(), D.len[k] - 1), L = 12 - ld.get(), i = (D.start[k] + s) * 12 + L - 1, I = D.inputs;
      $("fp-why").textContent = D.why[k]; $("fp-slot-v").textContent = D.hm(k, s); $("fp-lead-v").textContent = M.ahead(L);
      const base = I.mid_last[i]; let run = base + D.base[i]; const bars = [["Last price", 0, base], ["Constant", base, run]];
      for (const g of D.groups) { const v = D.contrib[g][i]; bars.push([SHORT[g], run, run + v]); run += v; } bars.push(["Fair price", 0, D.maker[i]]);
      const vals = bars.slice(1, -1).flatMap((b) => [b[1], b[2]]).concat(base, D.maker[i]), lo = Math.min(...vals), hi = Math.max(...vals), pad = Math.max(3, (hi - lo) * 0.25);
      P.fp.set([{ type: "custom", draw(g, T) { bars.forEach(([n, a, b], q) => { const w = (T.X(1) - T.X(0)) * 0.68, ends = q === 0 || q === bars.length - 1, y0 = T.Y(ends ? lo - pad : a), y1 = T.Y(b); g.fillStyle = Lab.c(ends ? (q ? "--s1" : "--faint") : b >= a ? "--long" : "--short"); g.fillRect(T.X(q) - w / 2, Math.min(y0, y1), w, Math.max(1.5, Math.abs(y1 - y0))); Lab.flowHelpers.text(g, ends ? "£" + b.toFixed(1) : (b >= a ? "+" : "−") + Math.abs(b - a).toFixed(1), T.X(q), Math.min(y0, y1) - 8, { mono: true, align: "center", px: 11, col: "--text" }); }); } }],
        { xDomain: [-0.6, bars.length - 0.4], yDomain: [lo - pad, hi + pad], xTickVals: bars.map((_, q) => q), xFmt: (q) => bars[q][0], xRotate: true, yFmt: (v) => "£" + fmtNum(v) });
      $("fp-sum").textContent = `fair price ${M.px(D.maker[i])}, imbalance price ${M.px(D.sip[D.start[k] + s])}`;
      $("fp-inputs").innerHTML = `<tr><th>Input</th><th>Value</th></tr>` + [["Within-day price", M.px(I.mid_last[i])], ["Imbalance price", M.px(I.sip_last[i])], ["System balance", fmtNum(I.niv_last[i], 0).replace("-", "−") + " MWh"], ["Wind forecast", I.wind_fc[i].toFixed(1) + " GW"], ["Demand forecast", I.demand_fc[i].toFixed(1) + " GW"], ["Unplanned outages", I.outage[i].toFixed(1) + " GW"]].map((r) => `<tr><td>${r[0]}</td><td>${r[1]}</td></tr>`).join("");
      const xs = [...Array(D.len[k]).keys()];
      P.fd.set([{ type: "line", x: xs, y: xs.map((q) => D.sip[D.start[k] + q]), color: Lab.c("--s3"), name: "Imbalance price" }, { type: "line", x: xs, y: xs.map((q) => D.maker[(D.start[k] + q) * 12 + L - 1]), color: Lab.c("--s1"), name: "Fair price" }, { type: "vline", x0: s, color: Lab.c("--warn") }], { xTickVals: xs.filter((q) => q % 8 === 0), xFmt: (q) => D.hm(k, q), yFmt: (v) => "£" + fmtNum(v), tipHead: (q) => D.hm(k, q) + " delivery" });
    };
    sl = Lab.slider("fp-slot", (v) => v, draw); ld = Lab.slider("fp-lead", (v) => v, draw); sel.onchange = draw; draw(); Lab.onLock.push(draw);
  }

  function value() {
    const f = S.quoting, k = ["fixed", "position", "reaction", "both"], lab = ["Fixed", "Position only", "Reaction only", "Both"];
    $("mk-act-sub").textContent = `Against this trader the market maker lost ${M.k(-f.both.entered[0])} in 2022–23. With quotes that never moved it would have lost ${M.k(-f.fixed.entered[0])}. The trader had the better forecast: with the two forecasts swapped and nothing else changed, the market maker would have made ${M.k(f.both.swapped[0])}. Quoting rules reduced the loss, but the forecast decided the winner.`;
    P.act = new Plot("mk-act"); P.lead = new Plot("mk-lead", { pad: { l: 50, r: 14, t: 12, b: 40 } });
    const draw = () => {
      const x = [0, 1, 2, 3], tip = (w, n) => (i) => `<div class="tt-h">${lab[i]}, ${n}</div>${gbp(f[k[i]][w][0])}`;
      P.act.set([{ type: "bar", x, y: k.map((n) => f[n].swapped[0]), offset: -0.2, frac: 0.38, color: Lab.c("--s1"), tip: tip("swapped", "forecasts swapped") }, { type: "bar", x, y: k.map((n) => f[n].entered[0]), offset: 0.2, frac: 0.38, color: Lab.c("--s2"), tip: tip("entered", "as entered") }], { xDomain: [-0.6, 3.6], xTickVals: x, xFmt: (i) => lab[i], yFmt: gbpShort });
      const L = [...Array(12).keys()].map((i) => -(12 - i) / 2);
      P.lead.set([{ type: "line", x: L, y: [...S.party_lead.customers].reverse(), color: Lab.c("--s7"), name: "Customers", dots: 3 }, { type: "line", x: L, y: [...S.party_lead.trader].reverse(), color: Lab.c("--s2"), name: "Trader", dots: 3 }], { yFmt: (v) => (v < 0 ? "−£" : "£") + Math.abs(v), padBottom: true, xFmt: (v) => -v + " h", xLabel: "before delivery", tipHead: (v) => -v + " h before delivery" });
    };
    draw(); Lab.onLock.push(draw);
  }

  Lab.hooks.maker = async () => {
    H = Lab.flowHelpers; sandbox();
    [D, S] = await Promise.all([M.days(), M.summary()]);
    M.fillDays("mf-day", D, M.DEFAULT).onchange = (e) => setDay(+e.target.value);
    setDay(D.days.indexOf(M.DEFAULT)); flow(); F.go(Math.max(0, seq.findIndex((r) => r.s >= 28 && r.ev.filter((e) => e.who).length > 1)));
    fair(); value();
  };
})();
