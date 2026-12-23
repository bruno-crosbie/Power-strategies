// Results on the overview, the slider backtest, the competition record and the method tables.
(function () {
  const { Plot, gbp, gbpShort } = LabPlot, $ = Lab.$, M = Lab.mm;
  const WHO = [["maker", "--s1", "Market maker"], ["trader", "--s2", "Trader"], ["customers", "--s7", "Customers"]];
  const t = (s) => Date.parse(s + "T00:00Z"), sure = (v) => (v == null ? "too few days" : v > 0.99 ? "over 99%" : Math.round(v * 100) + "%");
  const lines = (days, o, who = WHO) => who.map(([k, c, n]) => ({ type: "line", x: days.map(t), y: M.cum(o[k]), color: Lab.c(c), name: n, tipFmt: (v) => gbp(v) }));

  M.results = async () => {
    const S = await M.summary(), b = S.score.backtest, w = S.score.warmup;
    const u = S.daily.warmup, gap = u.day.map((_, i) => u.maker[i] - u.trader[i]), i0 = gap.indexOf(Math.max(...gap)), top = { day: M.fmtDay(u.day[i0]), gap: gap[i0] }, y26 = gap.reduce((a, v, i) => a + (u.day[i] >= "2026" ? v : 0), 0);
    $("ov-res-sub").textContent = `In 2022–23 the trader ${M.did(b.trader)} and the market maker ${M.did(b.maker)}. In 2024–26, played once with sealed code, the market maker ${M.did(w.maker)} and the trader ${M.did(w.trader)}. That lead of ${M.k(w.lead)} is not firm: one day, ${top.day}, gave the market maker ${M.k(top.gap)} more than the trader, and in 2026 the trader was ${y26 < 0 ? "ahead by " + M.k(-y26) : "behind by " + M.k(y26)}. Amounts are simulated and depend on the assumed number of customers.`;
    const A = new Plot("ov-bt", { xType: "time", yFmt: gbpShort }), B = new Plot("ov-wu", { xType: "time", yFmt: gbpShort });
    const draw = () => { A.set(lines(S.daily.backtest.day, S.daily.backtest)); B.set(lines(S.daily.warmup.day, S.daily.warmup)); }; draw(); Lab.onLock.push(draw);
  };

  Lab.hooks.backtest = async () => {
    $("bt-s").textContent = "loading two years of quotes…";
    const [D, S] = await Promise.all([M.backtest(), M.summary()]), P = { cum: new Plot("bt-cum", { xType: "time", yFmt: gbpShort }), src: new Plot("bt-src"), mon: new Plot("bt-month", { xType: "time", yFmt: gbpShort }) };
    const def = { cap: S.rules.cap, base: S.maker.base, react: S.maker.react, more: S.maker.more, keep: S.maker.keep, skew: S.maker.skew, trust: S.trader.trust, theta: S.trader.theta, lambda: S.rules.lambda }, c = {}; let swap = 0;
    const run = () => {
      const v = Object.fromEntries(Object.keys(def).map((k) => [k, c[k].get()])), data = swap ? { ...D, maker: D.trader, trader: D.maker } : D, r = MM.run(data, { ...S.rules, cap: v.cap, lambda: v.lambda }, { ...S.maker, base: v.base, react: v.react, more: v.more, keep: v.keep, skew: v.skew, width: S.maker.width }, { ...S.trader, trust: v.trust, theta: v.theta }, 1);
      const s = Object.fromEntries(WHO.map(([k]) => [k, MM.sum(r[k])])), st = Lab.dailyStats(Array.from(r.maker)), nd = D.days.length, spread = MM.sum(r.spread), lead = s.maker - s.trader;
      Lab.kpis($("bt-kpis"), [{ l: "Winner", v: lead > 0 ? "Maker" : "Trader", d: `by ${M.k(Math.abs(lead))}` }, { l: "Market maker", v: M.k(s.maker), cls: Lab.cls(s.maker), d: `largest fall ${M.k(-st.dd)}` }, { l: "Trader", v: M.k(s.trader), cls: Lab.cls(s.trader), d: `${(r.nTrader / nd).toFixed(0)} trades a day` }, { l: "Customers", v: M.k(s.customers), cls: Lab.cls(s.customers), d: `${(r.nCustomer / nd).toFixed(0)} trades a day` }, { l: "Average distance", v: "£" + r.width.toFixed(2), d: "mid-price to quote" }, { l: "Largest position", v: r.maxInv + " MW", d: "market maker, one slot" }]);
      P.cum.set(lines(D.days, r)); $("bt-s").textContent = `one customer draw, ${(r.quotes / 1e3).toFixed(0)}k quotes`;
      const bars = [["Gap earned", spread], ["Price moved against", s.maker - spread], ["Result", s.maker]];
      P.src.set([{ type: "bar", x: [0, 1, 2], y: bars.map((q) => q[1]), frac: 0.6, color: (x, i) => (i === 2 ? Lab.c("--s1") : x >= 0 ? Lab.c("--pos") : Lab.c("--neg")), tip: (i) => `<div class="tt-h">${bars[i][0]}</div>${gbp(bars[i][1])}` }], { xDomain: [-0.6, 2.6], xTickVals: [0, 1, 2], xFmt: (i) => bars[i][0].replace("Price moved against", s.maker >= spread ? "Price moves" : "Price moves"), yFmt: gbpShort });
      const mon = {}; D.days.forEach((d, i) => (mon[d.slice(0, 7)] = (mon[d.slice(0, 7)] || 0) + r.maker[i] - r.trader[i])); const mk = Object.keys(mon);
      P.mon.set([{ type: "bar", x: mk.map((q) => t(q + "-15")), y: mk.map((q) => mon[q]), width: 26 * 864e5, color: (x) => Lab.c(x >= 0 ? "--s1" : "--s2"), tip: (i) => `<div class="tt-h">${mk[i]}</div>${gbp(mon[mk[i]])}` }], { barPad: 16 * 864e5 });
      $("bt-note").innerHTML = `The gap would have earned ${M.k(spread)} if every fair price had been exact. Trades at quotes that later proved wrong ${s.maker < spread ? "cost" : "added"} ${M.k(Math.abs(s.maker - spread))}. Settings chosen here fit 2022–23 and are not evidence for other years.`;
    };
    const m2 = (v) => "£" + v.toFixed(2), pc = (v) => Math.round(v * 100) + "%", fm = { cap: m2, base: m2, react: m2, more: m2, keep: pc, skew: m2, trust: pc, theta: m2, lambda: pc };
    for (const k of Object.keys(def)) c[k] = Lab.slider("bt-" + k, fm[k], run);
    Lab.seg("bt-swap", (v) => { swap = +v; run(); });
    $("bt-reset").onclick = () => { for (const k in def) c[k].set(def[k]); if (swap) $("bt-swap").querySelector("[data-v='0']").click(); else run(); };
    run(); Lab.onLock.push(run);
  };

  Lab.hooks.competition = async () => {
    const S = await M.summary(), L = await fetch("data/live.json").then((r) => (r.ok ? r.json() : null)).catch(() => null);
    const st = [["Backtest", "2022–23", "Both sides build and tune here.", "complete"], ["Sealed entries", "one per side", "A fingerprint of the code first, the code once both are in.", "complete"], ["Warm-up replay", "2024–26", "Practice score. Not independent.", "complete"], ["Live season", "from 1 Jan 2027", "New days, played each evening. Decides the winner.", L?.season ? "running" : "not started"]];
    $("cp-stages").innerHTML = st.map((s, i) => `<div><b>${i + 1} · ${s[0]}, ${s[1]}</b><span>${s[2]}</span><div style="margin-top:8px"><span class="tag ${s[3] === "complete" || s[3] === "running" ? "kept" : "lock"}">${s[3]}</span></div></div>`).join("");
    const g = S.biggest.warmup, w = S.score.warmup, rest = w.maker - w.trader - g.gap;
    $("cp-sub").textContent = `The trader won the backtest. The warm-up is close: without its most one-sided day, ${M.fmtDay(g.day)}, the ${rest > 0 ? "market maker" : "trader"} would lead by ${M.k(Math.abs(rest))}. The full total decides, so no day is removed from the score.`;
    const c = (v) => `<td class="${Lab.cls(v)}">${gbp(v)}</td>`, row = (n, s) => `<tr><td class="txt">${n}</td><td>${s.days}</td>${c(s.maker)}${c(s.trader)}${c(s.customers)}<td class="txt" style="text-align:right">${s.leader}</td><td>${gbp(s.lead)}</td><td>${sure(s.lead_sure)}</td>${c(s.maker_drawdown)}${c(s.trader_drawdown)}</tr>`;
    $("cp-score").innerHTML = `<tr><th>Period</th><th>Days</th><th>Market maker</th><th>Trader</th><th>Customers</th><th>Leader</th><th>Lead</th><th>Lead is more than luck</th><th>Maker's largest fall</th><th>Trader's largest fall</th></tr>` + row("Backtest 2022–23", S.score.backtest) + row("Warm-up 2024–26", S.score.warmup) + (L?.score ? row("Live record", L.score) : "");
    $("cp-live-sub").textContent = L?.daily?.day.length ? `Finished days are played every evening with code fixed beforehand. ${L.season ? "Season days count towards the title." : "Days before 1 January are practice and do not count towards the title."} Last updated ${L.updated}.` : "No live day has been played yet. Finished days will be added every evening.";
    const P = new Plot("cp-live", { xType: "time", yFmt: gbpShort });
    if (!L?.daily?.day.length) $("cp-live-grid").hidden = true;
    if (L?.daily?.day.length) { const d = L.daily, draw = () => P.set(lines(d.day, d, WHO.slice(0, 2)).map((q) => ({ ...q, dots: d.day.length < 40 ? 3 : 0 }))); draw(); Lab.onLock.push(draw); $("cp-days").innerHTML = `<tr><th>Day</th><th>Market maker</th><th>Trader</th><th>Customers</th></tr>` + d.day.map((x, i) => `<tr><td>${M.fmtDay(x)}</td>${c(d.maker[i])}${c(d.trader[i])}${c(d.customers[i])}</tr>`).reverse().slice(0, 12).join(""); }
  };

  Lab.hooks.method = async () => {
    const S = await M.summary(), R = S.rules, f = S.fairness.filter((r) => r.name.startsWith("cap ")), n = f.map((r) => +r.name.slice(4)), k = (v) => `<td class="${Lab.cls(v)}">${Math.round(v / 1e3).toLocaleString("en-GB").replace("-", "−")}</td>`, act = S.fairness.find((r) => r.name === "active");
    $("me-rules").innerHTML = `<tr><th>Rule</th><th class="txt">Value</th></tr>` + [["Quoting", "every 30 min, from 6 h to 30 min ahead"], ["Trade size", `${R.clip_mw} MW`], ["Distance from mid-price to quote", `£${R.hmin} to £${R.cap}/MWh`], ["Trader's limit", `${R.limit} MW per half-hour of delivery`], ["Trader's orders per quote", "up to 4, new quote after each"], ["Customers", `about ${act.customer_mw_per_slot.toFixed(0)} MW traded per half-hour of delivery`], ["Settlement", "imbalance price, both sides"], ["Score", `total profit, mean of ${R.customer_seeds} customer draws`], ["Rules locked", M.fmtDay(R.locked)]].map((r) => `<tr><td class="txt">${r[0]}</td><td class="txt">${r[1]}</td></tr>`).join("");
    $("me-table").innerHTML = `<tr><th>Limit</th><th colspan="2">Maker has better forecast</th><th colspan="2">Trader has better forecast</th><th>Tilt</th></tr><tr><th></th><th>Maker</th><th>Trader</th><th>Maker</th><th>Trader</th><th></th></tr>` + f.map((r, i) => `<tr><td>£${n[i]}${n[i] === R.cap ? " (used)" : ""}</td>${k(r.better_maker.maker)}${k(r.better_maker.trader)}${k(r.better_trader.maker)}${k(r.better_trader.trader)}${k(r.tilt)}</tr>`).join("");
    const P = new Plot("me-tilt"), draw = () => P.set([{ type: "bar", x: n.map((_, i) => i), y: f.map((r) => r.tilt), frac: 0.6, color: (v, i) => Lab.c(n[i] === R.cap ? "--pos" : v > 0 ? "--s1" : "--s2"), tip: (i) => `<div class="tt-h">£${n[i]} limit</div>tilt ${gbp(f[i].tilt)}` }], { xDomain: [-0.6, n.length - 0.4], xTickVals: n.map((_, i) => i), xFmt: (i) => "£" + n[i], yFmt: gbpShort }); draw(); Lab.onLock.push(draw);
  };
})();
