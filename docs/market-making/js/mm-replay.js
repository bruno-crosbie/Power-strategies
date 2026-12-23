// Overview: replay of one real session. One slot is followed from its first quote to settlement; every trade is one step.
(function () {
  const { Plot, gbp } = LabPlot, $ = Lab.$, M = Lab.mm;
  let D, S, d, R, slot = 36, step = 0, clock = 0, playing = true, speed = 1, last = 0, frames = [], P = {}, shownKey = "";
  const HOLD = 5;                                          // frames the settlement stays on screen

  function load(day) {
    d = day; R = M.replay(D, S.rules, S.maker, S.trader, d);
    R.by = {}; for (const r of R.log) (R.by[r.s] ||= []).push(r);
    R.at = {}; for (const r of R.log) (R.at[r.t] ||= {})[r.s] = r;
    R.cum = R.slots.reduce((a, x) => { const p = a[a.length - 1]; a.push({ maker: p.maker + x.maker, trader: p.trader + x.trader, customers: p.customers + x.customers }); return a; }, [{ maker: 0, trader: 0, customers: 0 }]);
    follow(M.lively(R));
  }
  function follow(s) {
    const m = D.len[d]; slot = ((s % m) + m) % m; step = 0; clock = 0; frames = [];
    for (const r of R.by[slot] || []) { frames.push({ r, n: 0 }); r.ev.forEach((_, q) => frames.push({ r, n: q + 1 })); }
    for (let q = 0; q < HOLD; q++) frames.push({ r: frames.length ? frames[frames.length - 1].r : null, n: 99, done: true });
    shownKey = ""; paint();
  }
  // all quote changes of the slot up to the current frame, as x (hours before delivery), bid, offer
  function path() {
    const f = frames[step], X = [], b = [], a = [], tr = [], fx = [], fy = [], vy = [];
    for (const r of R.by[slot]) {
      if (r.t > f.r.t) break;
      const n = r === f.r && !f.done ? f.n : r.ev.length, x0 = -r.L / 2, w = 0.5 / (r.ev.length + 1);
      X.push(x0); b.push(r.bid); a.push(r.ask); fx.push(x0, x0 + 0.5); fy.push(r.fair, r.fair); vy.push(r.view, r.view);
      for (let q = 0; q < n; q++) { const e = r.ev[q], x = x0 + w * (q + 1); X.push(x); b.push(e.bid); a.push(e.ask); tr.push({ x, y: e.px, side: e.side, who: e.who }); }
      if (r !== f.r || f.done || n === r.ev.length) { X.push(x0 + 0.5); b.push(b[b.length - 1]); a.push(a[a.length - 1]); }
    }
    return { X, b, a, tr, fx, fy, vy };
  }
  function paint() {
    const f = frames[step]; if (!f || !f.r) return;
    const key = d + "/" + slot + "/" + step + document.documentElement.dataset.theme; if (key === shownKey) return; shownKey = key;
    const p = path(), sip = D.sip[D.start[d] + slot], all = R.by[slot].flatMap((r) => [r.bid, r.ask, r.view, r.fair, ...r.ev.flatMap((e) => [e.bid, e.ask])]);
    let lo = Math.min(...all), hi = Math.max(...all); if (f.done) { const w = hi - lo; lo = Math.min(lo, Math.max(sip, lo - 1.2 * w)); hi = Math.max(hi, Math.min(sip, hi + 1.2 * w)); } const pad = (hi - lo) * 0.1; lo -= pad; hi += pad;
    const step2 = (g, T, y, col, w, dash) => { g.strokeStyle = col; g.lineWidth = w; g.setLineDash(dash || []); g.beginPath(); p.X.forEach((x, i) => { if (i) g.lineTo(T.X(x), T.Y(y[i - 1])); i ? g.lineTo(T.X(x), T.Y(y[i])) : g.moveTo(T.X(x), T.Y(y[i])); }); g.stroke(); g.setLineDash([]); };
    P.slot.set([
      { type: "custom", draw(g, T) {
        g.fillStyle = Lab.alpha(Lab.c("--s1"), 0.16);
        for (let i = 1; i < p.X.length; i++) g.fillRect(T.X(p.X[i - 1]), T.Y(p.a[i - 1]), T.X(p.X[i]) - T.X(p.X[i - 1]) + 0.5, T.Y(p.b[i - 1]) - T.Y(p.a[i - 1]));
        step2(g, T, p.a, Lab.c("--s1"), 2); step2(g, T, p.b, Lab.c("--s1"), 2);
      } },
      { type: "line", x: p.fx, y: p.fy, color: Lab.c("--text"), width: 1.5, dash: [5, 4] },
      { type: "line", x: p.fx, y: p.vy, color: Lab.c("--s2"), width: 1.8 },
      { type: "custom", draw(g, T) {
        p.tr.forEach((e, i) => M.tri(g, T.X(e.x), T.Y(e.y), e.side > 0, Lab.c(e.who ? "--s2" : "--s7"), i === p.tr.length - 1 && !f.done ? 8 : 5.5));
        if (f.done) { const y = T.Y(Math.max(lo + pad, Math.min(hi - pad, sip))); g.fillStyle = Lab.c("--s3"); g.fillRect(T.X(-0.02), y - 2, T.X(0.55) - T.X(-0.02), 4); g.font = "600 12px " + Lab.c("--mono"); g.textAlign = "right"; g.textBaseline = "bottom"; g.fillText((sip > hi - pad ? "↑ " : sip < lo + pad ? "↓ " : "") + M.px(sip), T.X(0.55), y - 5); }
      } },
    ], { xDomain: [-6, 0.6], yDomain: [lo, hi], xTickVals: [-6, -5, -4, -3, -2, -1, 0], xFmt: (v) => (v ? -v + " h" : "delivery"), yFmt: (v) => "£" + LabPlot.fmtNum(v), xGrid: true });

    // book of open slots at this moment
    const t = f.r.t, open = []; for (let s = Math.max(0, t + 1); s <= Math.min(D.len[d] - 1, t + 12); s++) { const r = (R.at[t] || {})[s]; if (r) { const past = s < slot, now = s === slot, e = now ? (f.n && f.n < 99 ? r.ev[f.n - 1] : f.done ? { bid: r.bid1, ask: r.ask1 } : r) : past ? { bid: r.bid1, ask: r.ask1 } : r; const inv = now ? r.inv0 - (f.done ? r.ev : r.ev.slice(0, f.n)).reduce((a, q) => a + q.side * 5, 0) : past ? r.inv : r.inv0; open.push({ s, bid: e.bid, ask: e.ask, inv }); } }
    const bl = Math.min(...open.map((o) => o.bid)), bh = Math.max(...open.map((o) => o.ask)), bp = Math.max(2, (bh - bl) * 0.08);
    P.book.o.after = (g, T) => {
      const rowH = (T.H - 34) / 12, L = 52, R0 = T.W - 92, xx = (v) => L + ((v - bl + bp) / (bh - bl + 2 * bp)) * (R0 - L);
      g.clearRect(0, 0, T.W, T.H);
      open.forEach((o, i) => {
        const y = 8 + i * rowH, on = o.s === slot;
        if (on) { g.fillStyle = Lab.alpha(Lab.c("--s1"), 0.12); g.fillRect(0, y, T.W, rowH - 2); }
        Lab.flowHelpers.text(g, D.hm(d, o.s), 4, y + rowH / 2 - 1, { mono: true, px: 11.5, col: on ? "--text" : "--muted", w: on ? 600 : 400 });
        Lab.flowHelpers.rr(g, xx(o.bid), y + rowH * 0.24, Math.max(4, xx(o.ask) - xx(o.bid)), rowH * 0.46, 3); g.fillStyle = Lab.alpha(Lab.c("--s1"), on ? 0.95 : 0.5); g.fill();
        const w = Math.min(34, Math.abs(o.inv) * 0.9), c = T.W - 46; g.fillStyle = Lab.c(o.inv >= 0 ? "--pos" : "--neg"); g.fillRect(o.inv >= 0 ? c : c - w, y + rowH * 0.26, w, rowH * 0.42);
        g.strokeStyle = Lab.c("--border-2"); g.lineWidth = 1; g.beginPath(); g.moveTo(c + 0.5, y + 2); g.lineTo(c + 0.5, y + rowH - 4); g.stroke();
        if (o.inv) Lab.flowHelpers.text(g, Math.abs(o.inv) + "", o.inv > 0 ? c - 4 : c + 4, y + rowH / 2 - 1, { mono: true, px: 10.5, align: o.inv > 0 ? "right" : "left" });
      });
      Lab.flowHelpers.text(g, "£" + bl.toFixed(0), xx(bl), T.H - 12, { mono: true, px: 11, align: "left" }); Lab.flowHelpers.text(g, "£" + bh.toFixed(0), xx(bh), T.H - 12, { mono: true, px: 11, align: "right" }); Lab.flowHelpers.text(g, "MW", T.W - 46, T.H - 12, { px: 11, align: "center" });
    };
    P.book.set([]);

    // text
    $("rp-title").textContent = `Delivery ${D.hm(d, slot)}, ${M.fmtDay(D.days[d])}`;
    $("rp-clock").textContent = f.done ? `settled at ${M.px(sip)}` : `${Lab.ukHM(D.ms(d, f.r.t))} · ${M.ahead(f.r.L)}`;
    const ev = []; for (const r of R.by[slot]) { if (r.t > f.r.t) break; ev.push({ r, q: -1 }); r.ev.slice(0, r === f.r && !f.done ? f.n : 99).forEach((e, q) => ev.push({ r, q, e })); }
    const card = (o) => { if (!o.e) return `<div style="--c:var(--s1)"><b>New quote, ${M.ahead(o.r.L)}</b><span>${o.r.bid.toFixed(2)} / ${o.r.ask.toFixed(2)}</span></div>`; const z = o.e; return `<div style="--c:var(${z.who ? "--s2" : "--s7"})"><b>${z.who ? "Trader" : "Customer"} ${z.side > 0 ? "buys" : "sells"} 5 MW at ${M.px(z.px)}</b><span>quote → ${z.bid.toFixed(2)} / ${z.ask.toFixed(2)}</span></div>`; };
    const res = R.slots[slot]; let cards = ev.slice(f.done ? -3 : -4).map(card);
    if (f.done && res) cards.push(`<div style="--c:var(--s3)"><b>Settled at ${M.px(sip)}</b><span>maker ${gbp(res.maker)} · trader ${gbp(res.trader)}</span></div>`);
    $("rp-feed").innerHTML = cards.join("");
    const c = R.cum[Math.min(R.cum.length - 1, f.done ? slot + 1 : slot)], inv = f.done ? R.inv[slot] : f.r.inv0 - f.r.ev.slice(0, f.n).reduce((a, q) => a + q.side * 5, 0);
    Lab.kpis($("rp-kpis"), [
      { l: "Market maker", v: gbp(c.maker), cls: Lab.cls(c.maker), d: "day so far, settled" }, { l: "Trader", v: gbp(c.trader), cls: Lab.cls(c.trader), d: "day so far, settled" },
      { l: "Customers", v: gbp(c.customers), cls: Lab.cls(c.customers), d: "day so far, settled" },
      { l: "Maker position", v: (inv > 0 ? "+" : inv < 0 ? "−" : "") + Math.abs(inv) + " MW", d: "in the half-hour shown" },
      { l: "This half-hour", v: f.done && res ? gbp(res.maker) : "open", cls: f.done && res ? Lab.cls(res.maker) : "", d: "market maker's result" },
      { l: "Full day", v: gbp(R.maker), cls: Lab.cls(R.maker), d: `trader ${gbp(R.trader)}` }]);
  }
  function tick(ts) {
    requestAnimationFrame(tick); const dt = Math.min(0.1, (ts - last) / 1000 || 0); last = ts;
    if (!R || $("rp-slot").offsetParent === null) return;
    if (playing) { clock += dt * speed; const f = frames[step], need = f && f.n === 0 ? 0.8 : 0.65; if (clock > need) { clock = 0; if (step < frames.length - 1) step++; else return follow(slot + 5); } }
    paint();
  }
  Lab.hooks.overview = async () => {
    M.strip("ov-maker", ["Published data", "Fair price", "Bid and offer", "Trade arrives", "Quote moves", "Settlement"], "--s1");
    M.strip("ov-trader", ["Published data", "Own price view", "Compare with quote", "Buy, sell or pass", "Look again", "Settlement"], "--s2");
    [D, S] = await Promise.all([M.days(), M.summary()]);
    P.slot = new Plot("rp-slot", { crosshair: false }); P.book = new Plot("rp-book", { pad: { l: 0, r: 0, t: 0, b: 0 } });
    M.fillDays("rp-day", D, M.DEFAULT).onchange = (e) => load(+e.target.value);
    const pause = (v) => { playing = v; $("rp-play").textContent = v ? "❚❚ Pause" : "▶ Play"; };
    $("rp-play").onclick = () => pause(!playing);
    $("rp-next").onclick = () => { pause(false); step < frames.length - 1 ? (step++, paint()) : follow(slot + 5); };
    $("rp-prev").onclick = () => { pause(false); step > 0 ? (step--, paint()) : follow(slot - 5); };
    Lab.seg("rp-speed", (v) => (speed = +v));
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) pause(false);
    load(D.days.indexOf(M.DEFAULT)); Lab.onLock.push(() => { shownKey = ""; paint(); });
    requestAnimationFrame(tick); Lab.mm.results();
  };
})();
