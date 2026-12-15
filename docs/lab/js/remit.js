// REMIT tab: re-runs variant E's rule and the shared scorer (50 MW cap, £10k daily stop) in the browser.
(function () {
  const { Plot, gbp, gbpShort, fmtNum } = LabPlot;
  const $ = Lab.$;
  let R, E = [], plots = {}, trial, sel = null, last = null;
  const st = { mw: 500, mg: 5000, nd: 22000, h: 4, win: "pw", sz: 25, sl: 0, fuels: null };
  const COST = 2, MAX_OPEN = 50, DAY_STOP = 10000;
  const PER = [["train", "Train 2021–23"], ["val", "Rank 2024"], ["test", "Test 2025–Nov 26"], ["live", "Live Dec 26"]];
  const MG_OFF = 12000, ND_OFF = 10000;

  function prep(d) {
    R = d;
    const bounds = Object.fromEntries(Object.entries(d.periods).map(([k, [a, b]]) => [k, [Date.parse(a + "T00:00:00Z"), Date.parse(b + "T00:00:00Z")]]));
    const fmt = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/London" });
    E = d.events.map((r, i) => {
      const t = r[0] * 60000;
      // publish time is about 15-45 min before entry; period assignment uses entry minus 15 min
      const tp = t - 15 * 60000;
      let per = "live"; for (const [k, [a, b]] of Object.entries(bounds)) if (tp >= a && tp < b) per = k;
      return { i, t, hh: r[0] / 30, asset: r[1], fuel: d.fuels[r[2]], lost: r[3], lag: r[4], sp: r[5], dow: r[6], n: r[7], path: r[8], mm: r[9], nd: r[10], who: r[11], per, day: fmt.format(t) };
    });
    st.fuels = new Set(d.fuels);
  }
  const visible = (p) => p !== "test" || Lab.testOpen;
  const H = () => R.horizons[st.h];

  function held(e) { return Math.min(2 * H(), e.n); }
  function windowOk(e) {
    if (st.win === "any") return true;
    const n = held(e); let peak = false, wk = false;
    for (let j = 0; j < n; j++) { const s = e.sp + j, sp = s % 48, dw = (e.dow + Math.floor(s / 48)) % 7; if (sp >= 32 && sp <= 38) peak = true; if (dw < 5 && sp >= 14 && sp <= 39) wk = true; }
    return st.win === "peak" ? peak : peak || wk;
  }
  function checks(e) {
    const m = e.mm[st.h], d = e.nd[st.h];
    return [
      ["Lost ≥ " + st.mw + " MW", e.lost >= st.mw, e.lost + " MW"],
      ["Margin < " + (st.mg >= MG_OFF ? "any" : fmtNum(st.mg) + " MW"), st.mg >= MG_OFF || (m != null && m < st.mg), m == null ? "no forecast" : fmtNum(m) + " MW"],
      ["Net demand > " + (st.nd <= ND_OFF ? "any" : fmtNum(st.nd) + " MW"), st.nd <= ND_OFF || (d != null && d > st.nd), d == null ? "no forecast" : fmtNum(d) + " MW"],
      [st.win === "any" ? "Any time" : st.win === "peak" ? "Holds a peak half-hour" : "Holds peak or weekday daytime", windowOk(e), ""],
      ["Fuel included", st.fuels.has(e.fuel), e.fuel],
    ];
  }
  const signal = (e) => checks(e).every((c) => c[1]);
  function edgeOf(e) { const n = held(e); let s = 0, k = 0; for (let j = 0; j < n; j++) if (e.path[j] != null) { s += e.path[j]; k++; } return k ? { m: s / k, k } : null; }

  function score() {
    const open = new Map(), dayPnl = new Map(), trades = [];
    for (const e of E) {
      e.trade = null;
      if (!signal(e)) continue;
      const ed = edgeOf(e); if (!ed) continue;
      if ((dayPnl.get(e.day) || 0) <= -DAY_STOP) continue;
      const n = held(e); let mx = 0;
      for (let j = 0; j < n; j++) mx = Math.max(mx, open.get(e.hh + j) || 0);
      const size = Math.min(st.sz, Math.max(0, MAX_OPEN - mx)); if (size <= 0) continue;
      for (let j = 0; j < n; j++) open.set(e.hh + j, (open.get(e.hh + j) || 0) + size);
      const per = ed.m - COST - st.sl, mwh = size * 0.5 * ed.k, pnl = per * mwh;
      dayPnl.set(e.day, (dayPnl.get(e.day) || 0) + pnl);
      e.trade = { size, per, mwh, pnl, edge: ed.m };
      trades.push(e);
    }
    // per-period stats with daily series incl. zero days
    const out = {};
    for (const [p] of PER) {
      const tr = trades.filter((e) => e.per === p);
      const [a, b] = (R.periods[p] || []).map((x) => Date.parse(x + "T00:00:00Z"));
      const end = Math.min(b, Date.now()), days = [];
      const byDay = new Map(); for (const e of tr) byDay.set(e.day, (byDay.get(e.day) || 0) + e.trade.pnl);
      for (let t = a; t < end; t += 864e5) days.push(byDay.get(new Date(t).toISOString().slice(0, 10)) || 0);
      const pnl = tr.reduce((s, e) => s + e.trade.pnl, 0), mwh = tr.reduce((s, e) => s + e.trade.mwh, 0);
      out[p] = { best: tr.reduce((m, e) => Math.max(m, e.trade.pnl), 0), n: tr.length, pnl, mwh, gpm: mwh ? pnl / mwh : 0, hit: tr.length ? tr.filter((e) => e.trade.pnl > 0).length / tr.length : 0, ...Lab.dailyStats(days), days: days.length };
    }
    return { trades, out };
  }

  function render() {
    const { trades, out } = (last = score());
    const open = Lab.testOpen;
    Lab.kpis($("rm-kpis"), [
      { l: "Rank 2024 P&L", v: gbp(out.val.pnl), cls: Lab.cls(out.val.pnl), d: `${out.val.n} trades · Sharpe ${out.val.sharpe.toFixed(2)}` },
      { l: "Train 2021–23", v: gbp(out.train.pnl), cls: Lab.cls(out.train.pnl), d: `${out.train.n} trades · Sharpe ${out.train.sharpe.toFixed(2)}` },
      { l: "Test 2025–26", v: open ? gbp(out.test.pnl) : "🔒", cls: open ? Lab.cls(out.test.pnl) : "", d: open ? `${out.test.n} trades · Sharpe ${out.test.sharpe.toFixed(2)}` : "locked; press the lock to show" },
      { l: "Live (Dec 26)", v: gbp(out.live.pnl), cls: Lab.cls(out.live.pnl), d: `${out.live.n} trades` },
      { l: "£/MWh, 2024", v: (out.val.gpm >= 0 ? "+" : "") + out.val.gpm.toFixed(2), cls: Lab.cls(out.val.gpm), d: `after £${COST + st.sl} cost` },
      { l: "2024 without best trade", v: gbp(out.val.pnl - out.val.best), cls: Lab.cls(out.val.pnl - out.val.best), d: `one trade made ${gbp(out.val.best)}` },
      { l: "Hit rate, 2024", v: (out.val.hit * 100).toFixed(0) + "%", d: "trades that made money" },
    ]);
    // table
    $("rm-table").innerHTML = `<tr><th>Period</th><th>Trades</th><th>P&amp;L</th><th>£/MWh</th><th>Hit</th><th>Sharpe</th><th>Max DD</th></tr>` +
      PER.map(([p, lab]) => { const o = out[p], v = visible(p); return `<tr class="${v ? "" : "locked"}"><td>${lab}</td><td>${v ? o.n : "🔒"}</td><td class="${v ? Lab.cls(o.pnl) : ""}">${v ? gbp(o.pnl) : "🔒"}</td><td>${v ? o.gpm.toFixed(2) : "–"}</td><td>${v ? (o.hit * 100).toFixed(0) + "%" : "–"}</td><td>${v ? o.sharpe.toFixed(2) : "–"}</td><td>${v ? gbp(o.dd) : "–"}</td></tr>`; }).join("");

    // equity: one point per trade
    const xs = [], ys = [], cols = [];
    let cum = 0, testCum = 0;
    for (const e of trades) {
      if (e.per === "test" && !open) { testCum += e.trade.pnl; continue; }
      cum += e.trade.pnl; xs.push(e.t); ys.push(cum); cols.push(e.per);
    }
    const seg = (p) => ys.map((v, i) => (cols[i] === p || cols[i + 1] === p ? v : null));
    const B = (p) => R.periods[p].map((x) => Date.parse(x + "T00:00:00Z"));
    plots.eq.set([
      { type: "band", from: B("val")[0], to: B("val")[1], color: Lab.bandColor("val"), label: "Rank 2024" },
      { type: "band", from: B("test")[0], to: B("test")[1], color: Lab.bandColor("test"), label: open ? "Test (revealed)" : "Test: locked 🔒" },
      { type: "band", from: B("live")[0], to: Date.now() + 5 * 864e5, color: Lab.bandColor("live"), label: "Live" },
      { type: "line", x: xs, y: ys, color: Lab.c("--s1"), name: "Cumulative", stepped: true, tip: (i) => { const e = trades.find((t) => t.t === xs[i]); return e ? `<div class="tt-r">${e.asset} · ${e.lost} MW<b class="${Lab.cls(e.trade.pnl)}">${gbp(e.trade.pnl)}</b></div>` : ""; } },
      { type: "points", x: xs, y: ys, r: 2.5, alpha: 0.9, color: (i) => (cols[i] === "val" ? Lab.c("--s1") : cols[i] === "test" ? Lab.c("--warn") : cols[i] === "live" ? Lab.c("--pos") : Lab.c("--muted")), skipDomain: true },
    ], { xType: "time", yFmt: gbpShort, xDomain: [Date.UTC(2021, 0, 1), Date.now() + 5 * 864e5] });
    renderStudy(trades);
    renderScatter();
    trial(JSON.stringify(st, (k, v) => (v instanceof Set ? [...v] : v)), out.val.sharpe);
    if (sel) renderEvent(sel);
  }

  function renderStudy(trades) {
    const picked = new Set(trades.filter((e) => visible(e.per)).map((e) => e.i));
    const A = { s: new Float64Array(24), s2: new Float64Array(24), n: new Float64Array(24) }, O = { s: new Float64Array(24), n: new Float64Array(24) };
    for (const e of E) {
      if (!visible(e.per)) continue;
      const P = picked.has(e.i) ? A : O;
      for (let j = 0; j < 24; j++) { const v = e.path[j]; if (v == null) continue; const c = Math.max(-300, Math.min(300, v)); P.s[j] += c; P.n[j]++; if (P.s2) P.s2[j] += c * c; }
    }
    const xs = [...Array(24).keys()].map((j) => j * 0.5);
    const m = xs.map((_, j) => (A.n[j] >= 3 ? A.s[j] / A.n[j] : null));
    const se = xs.map((_, j) => (A.n[j] >= 3 ? Math.sqrt(Math.max(0, A.s2[j] / A.n[j] - m[j] ** 2) / A.n[j]) : null));
    const om = xs.map((_, j) => (O.n[j] ? O.s[j] / O.n[j] : null));
    const hz = H();
    plots.es.set([
      { type: "band", from: -0.25, to: hz - 0.25, color: Lab.alpha(Lab.c("--s2"), 0.07), label: `held ${hz} h` },
      { type: "area", x: xs, y: m.map((v, j) => (v == null ? null : v + 1.96 * se[j])), y2: m.map((v, j) => (v == null ? null : v - 1.96 * se[j])), color: Lab.c("--s2"), alpha: 0.16 },
      { type: "line", x: xs, y: om, color: Lab.c("--faint"), name: "Other outages", width: 1.5 },
      { type: "line", x: xs, y: m, color: Lab.c("--s2"), name: "Selected", dots: 2.5, tip: (j) => `<div class="tt-r">Events<b>${A.n[j]}</b></div>` },
      { type: "hline", y0: COST + st.sl, color: Lab.c("--warn"), label: `cost £${COST + st.sl}` },
    ], { xFmt: (v) => "+" + v + "h", yFmt: (v) => "£" + fmtNum(v), tipHead: (x) => `${x} h after entry` });
    $("rm-es-s").textContent = `${picked.size} selected · ${Lab.testOpen ? "2021–Dec 26" : "2021–24 + live"}`;
  }

  function renderScatter() {
    const pts = E.filter((e) => visible(e.per));
    const xs = pts.map((e) => e.lost), ys = pts.map((e) => { const d = edgeOf(e); return d ? Math.max(-150, Math.min(150, d.m - COST - st.sl)) : null; });
    const col = (i) => { const t = pts[i].trade; return t ? (t.pnl > 0 ? Lab.c("--pos") : Lab.c("--neg")) : Lab.alpha(Lab.c("--muted"), 0.35); };
    const hl = sel ? pts.indexOf(sel) : -1;
    plots.sc.set([
      { type: "points", x: xs, y: ys, r: (i) => (pts[i].trade ? 3.4 : 1.6), alpha: 0.85, color: col, highlight: hl >= 0 ? hl : null,
        tip: (i) => { const e = pts[i]; return `<div class="tt-h">${Lab.ukTime(e.t)}</div><div class="tt-r">${e.asset} · ${e.fuel}<b>${e.lost} MW</b></div><div class="tt-r">Move − cost<b>£${ys[i]?.toFixed(1)}/MWh</b></div>${e.trade ? `<div class="tt-r">Traded ${e.trade.size} MW<b class="${Lab.cls(e.trade.pnl)}">${gbp(e.trade.pnl)}</b></div>` : ""}`; } },
      { type: "hline", y0: 0, dash: [] },
      { type: "vline", x0: st.mw, label: `min ${st.mw} MW`, color: Lab.c("--s2") },
    ], { xLabel: "MW lost", yLabel: "£/MWh after cost", yDomain: [-60, 60], xDomain: [150, 1900], yFmt: (v) => "£" + v, onClick: (n) => { sel = pts[n.i]; $("rm-pick").value = sel.i; renderEvent(sel); renderScatter(); } });
  }

  function renderEvent(e) {
    sel = e;
    $("rm-ev-title").textContent = `${e.asset} · ${e.fuel} · ${e.lost} MW lost`;
    $("rm-ev-sub").textContent = `entry ${Lab.ukTime(e.t)} · ${e.who || ""}${e.per === "test" && !Lab.testOpen ? " · test period" : ""}`;
    const cs = checks(e), ok = cs.every((c) => c[1]);
    $("rm-checks").innerHTML = `<h3 style="margin-top:6px">Rule check</h3>` + cs.map(([l, v, d]) => `<div style="display:flex;gap:8px;align-items:baseline;margin:3px 0"><span class="${v ? "pos" : "neg"}">${v ? "✓" : "✗"}</span><span>${l}</span><span class="faint mono" style="margin-left:auto;font-size:11.5px">${d}</span></div>`).join("") +
      `<div class="callout ${ok ? "good" : "warn"}" style="margin-top:10px">${ok ? (e.trade ? `Signal triggered: buy ${e.trade.size} MW for ${H()} h.` : "Signal triggered, but blocked by the 50 MW cap or the daily loss limit.") : "No trade: at least one condition is not met."}</div>`;
    const xs = [...Array(24).keys()], n = held(e);
    plots.ev.set([
      { type: "band", from: -0.5, to: n - 0.5, color: Lab.alpha(Lab.c("--s2"), 0.08), label: ok ? "held" : "would hold" },
      { type: "bar", x: xs, y: e.path, color: (v, j) => (j < n ? (v >= COST + st.sl ? Lab.c("--pos") : Lab.c("--neg")) : Lab.alpha(Lab.c("--muted"), 0.4)), tip: (j) => `<div class="tt-h">+${(j * 0.5).toFixed(1)} h · ${Lab.ukHM(e.t + j * 1800000)}</div><div class="tt-r">MID − fair price<b>${e.path[j] == null ? "outage over" : "£" + e.path[j]}</b></div>` },
      { type: "hline", y0: COST + st.sl, color: Lab.c("--warn"), label: "cost" },
    ], { xTickVals: [0, 4, 8, 12, 16, 20], xFmt: (j) => "+" + j / 2 + "h", yFmt: (v) => "£" + fmtNum(v), barPad: 0.6 });
    const ed = edgeOf(e), t = e.trade;
    const cells = [
      { l: "Fair price hurdle", v: `£${COST + st.sl}`, d: "move must exceed cost + slippage" },
      { l: `Avg move, ${H()} h`, v: ed ? `<span class="${Lab.cls(ed.m - COST - st.sl)}">£${ed.m.toFixed(2)}</span>` : "–", d: "MID − pre-news fair price" },
      { l: "Decision", v: t ? `BUY ${t.size} MW` : ok ? "BLOCKED" : "PASS", d: t ? `${t.mwh.toFixed(0)} MWh` : "" },
      { l: "P&L", v: t ? `<span class="${Lab.cls(t.pnl)}">${gbp(t.pnl)}</span>` : "£0", d: t ? `£${t.per.toFixed(2)}/MWh net` : ed ? `would have been £${(ed.m - COST - st.sl).toFixed(2)}/MWh` : "" },
    ];
    $("rm-ticket").innerHTML = cells.map((c) => `<div class="lit"><div class="l">${c.l}</div><div class="v">${c.v}</div><div class="d">${c.d}</div></div>`).join("");
  }

  function fillPicker() {
    const big = E.filter((e) => visible(e.per) && e.lost >= 600).sort((a, b) => b.t - a.t).slice(0, 400);
    $("rm-pick").innerHTML = big.map((e) => `<option value="${e.i}">${Lab.ukDay(e.t)} · ${e.asset} · ${e.lost} MW${e.trade ? " · traded" : ""}</option>`).join("");
    if (sel && visible(sel.per)) $("rm-pick").value = sel.i;
  }

  Lab.hooks.remit = async () => {
    prep(await Lab.load("remit"));
    trial = Lab.trials("rm-trials", 366, "2024 ranking year");
    plots.es = new Plot("rm-es"); plots.sc = new Plot("rm-scatter", { pad: { l: 50, r: 12, t: 20, b: 30 } });
    plots.eq = new Plot("rm-eq", { xType: "time" }); plots.ev = new Plot("rm-ev");
    Lab.slider("rm-mw", (v) => (st.mw = v) + " MW", render);
    Lab.slider("rm-mg", (v) => ((st.mg = v) >= MG_OFF ? "no filter" : fmtNum(v) + " MW"), render);
    Lab.slider("rm-nd", (v) => ((st.nd = v) <= ND_OFF ? "no filter" : fmtNum(v) + " MW"), render);
    Lab.slider("rm-h", (v) => R.horizons[(st.h = v)] + " h", render);
    Lab.slider("rm-sz", (v) => (st.sz = v) + " MW", render);
    Lab.slider("rm-sl", (v) => "£" + (st.sl = v).toFixed(1) + "/MWh", render);
    Lab.seg("rm-win", (v) => { st.win = v; render(); });
    const main = ["Fossil Gas", "Biomass", "Nuclear", "Fossil Hard coal", "Hydro Pumped Storage", "Wind Offshore", "Other"];
    const fuels = R.fuels.slice().sort((a, b) => (main.indexOf(a) + 1 || 99) - (main.indexOf(b) + 1 || 99));
    $("rm-fuels").innerHTML = fuels.map((f) => `<button class="chip on" data-f="${f}">${f.replace("Fossil ", "").replace("Hydro Pumped Storage", "Pumped hydro")}</button>`).join("");
    $("rm-fuels").addEventListener("click", (e) => { const b = e.target.closest(".chip"); if (!b) return; const f = b.dataset.f; st.fuels.has(f) ? st.fuels.delete(f) : st.fuels.add(f); b.classList.toggle("on"); render(); });
    $("rm-pick").addEventListener("change", () => { renderEvent(E[+$("rm-pick").value]); renderScatter(); });
    $("rm-rand").onclick = () => { const c = E.filter((e) => visible(e.per) && e.lost >= 500 && edgeOf(e)); sel = c[Math.floor(Math.random() * c.length)]; fillPicker(); $("rm-pick").value = sel.i; renderEvent(sel); renderScatter(); };
    render(); fillPicker();
    const firstTrade = last.trades.filter((e) => e.per === "val").sort((a, b) => b.trade.pnl - a.trade.pnl)[0];
    if (firstTrade) { sel = firstTrade; $("rm-pick").value = sel.i; renderEvent(sel); renderScatter(); }
    Lab.onLock.push(() => { render(); fillPicker(); });
    // internals shared with the pipeline animation (remit-flow.js)
    Lab.remit = { R, E, st, checks, signal, held, edgeOf, H, COST, MAX_OPEN, DAY_STOP, visible, score, get last() { return last; } };
  };
})();
