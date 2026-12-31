// Winter page: live 14 days, winter simulation with changes, warnings, test, past days, method.
(function () {
  const { $, load } = Lab, { Plot, gbp } = LabPlot, c = Lab.c;
  const gw = (v, dp = 1) => (v == null ? "–" : (v < -0.0499 * 1000 ? "−" : "") + Math.abs(v / 1000).toFixed(dp));
  const pc = (v) => (v == null ? "–" : v < 0.01 ? "<1%" : v > 0.99 ? ">99%" : Math.round(v * 100) + "%");
  const day = (d, o) => new Date(d + "T12:00Z").toLocaleDateString("en-GB", { timeZone: "UTC", ...(o || { weekday: "short", day: "numeric", month: "short", year: "numeric" }) });
  const dm = (d) => day(d, { day: "numeric", month: "short" });
  const ms = (d) => Date.parse(d + "T12:00Z");
  const winter = (w) => `${w}/${String((+w + 1) % 100).padStart(2, "0")}`;
  const mean = (x) => x.reduce((a, b) => a + b, 0) / x.length;
  const quant = (x, q) => { const s = [...x].sort((a, b) => a - b), k = (s.length - 1) * q, i = Math.floor(k); return s[i] + (k - i) * ((s[i + 1] ?? s[i]) - s[i]); };
  const legend = (id, items) => ($(id).innerHTML = items.map(([n, col, line]) => `<span><i class="${line ? "ln" : ""}" style="background:${col}"></i>${n}</span>`).join(""));
  const redraw = (f) => { Lab.onLock.push(f); f(); };
  const table = (id, head, rows) => ($(id).innerHTML = `<thead><tr>${head.map((h) => `<th>${h}</th>`).join("")}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((v, i) => `<td${i ? "" : ' class="nm"'}>${v}</td>`).join("")}</tr>`).join("")}</tbody>`);
  const limits = () => [{ type: "hline", y0: 5, color: c("--s4"), label: "tight, 5 GW" }, { type: "hline", y0: 2.5, color: c("--neg"), label: "very tight, 2.5 GW" }];
  const row = (h, l) => `<div class="tt-h">${h}</div>` + l.map(([n, v, col]) => `<div class="tt-r">${col ? `<span class="sw" style="background:${col}"></span>` : ""}${n}<b>${v}</b></div>`).join("");
  const narrow = () => innerWidth < 700;

  // ---------------------------------------------------------------- next 14 days
  Lab.hooks.overview = async () => {
    let D;
    try { const r = await fetch("data/latest.json", { cache: "no-cache" }); if (!r.ok) throw 0; D = await r.json(); } catch (e) { $("ov-when").textContent = "The live forecast could not be loaded."; return; }
    const age = (Date.now() - Date.parse(D.published.replace("Z", ":00Z"))) / 864e5, L = D.days, top = L.reduce((a, b) => (b.tight > a.tight ? b : a));
    const pub = Lab.ukTime(Date.parse(D.published.replace("Z", ":00Z")));
    if (age > 1.6) { $("ov-old").hidden = false; $("ov-old").textContent = `This forecast is ${Math.round(age)} days old. The daily job runs from October to March only.`; }
    $("ov-when").textContent = `Published ${pub}. A new forecast is due each day soon after noon. Select a day for the detail below.`;
    Lab.kpis($("ov-kpis"), [
      { l: "Highest chance of a tight day", v: pc(top.tight), d: day(top.date, { weekday: "long", day: "numeric", month: "long" }) },
      { l: "Tight days expected", v: L.reduce((a, b) => a + b.tight, 0).toFixed(1), d: `over the next ${L.length} days` },
      { l: "Middle forecast on that day", v: gw(top.q50) + " GW", d: `80% range ${gw(top.q10)} to ${gw(top.q90)} GW` },
      { l: "Highest chance of a shortage", v: pc(Math.max(...L.map((x) => x.short))), d: `${pc(Math.max(...L.map((x) => x.short_cables)))} if cables bring 6.6 GW` },
    ]);
    $("ov-days").innerHTML = L.map((x, i) => `<button data-i="${i}" aria-label="${day(x.date)}, ${pc(x.tight)}"><span class="d">${day(x.date, { weekday: "short" })}<br>${dm(x.date)}</span><span class="p">${pc(x.tight)}</span><span class="m"><i style="width:${x.tight * 100}%"></i></span></button>`).join("");
    let cur = top;
    const hf = (h) => String(Math.round(h)).padStart(2, "0") + ":00";
    const H = new Plot("ov-hour", { xFmt: hf, tipHead: hf, yFmt: (v) => v.toFixed(0), xTickVals: [6, 9, 12, 15, 18, 21], padBottom: true, pad: { l: 40, r: 22, t: 12, b: 28 } });
    const P = new Plot("ov-line", { xType: "time", yFmt: (v) => v.toFixed(0), tipHead: (t) => day(new Date(t).toISOString().slice(0, 10)), pad: { l: 40, r: 14, t: 12, b: 28 } });
    const paint = () => {
      document.querySelectorAll("#ov-days button").forEach((b) => b.classList.toggle("on", L[+b.dataset.i] === cur));
      const k = (a) => a.map((v) => v / 1000), h = cur.hours, x = D.hours, m = c("--s1"), nm = day(cur.date, { weekday: "short", day: "numeric", month: "short" });
      $("ov-ht").textContent = `Spare supply by hour, ${nm}, GW`; $("ov-pt").textContent = `Tightest hour, ${nm}, ${hf(cur.hour)}`;
      H.set([{ type: "area", x, y: k(h.q90), y2: k(h.q10), color: m, alpha: 0.2 }, { type: "line", x, y: k(h.q50), color: m, name: "Middle", tipFmt: (v) => v.toFixed(1), tip: (i) => `<div class="tt-r">80% range<b>${gw(h.q10[i])} to ${gw(h.q90[i])}</b></div><div class="tt-r">Chance under 5 GW<b>${pc(h.tight[i])}</b></div>` }, ...limits()]);
      legend("ov-hour-l", [["Middle forecast", m, 1], ["80% range", Lab.alpha(m, 0.3)]]);
      const p = cur.parts, S = [["Stations", p.stations, "--s2"], ["Wind", p.wind, "--s3"], ["Hydro", p.hydro, "--s4"], ["Batteries, half power", p.battery, "--s7"], ["Cables", p.imports, "--s1"], ["Demand", -p.demand, "--muted"], ["Station own use", -600, "--muted"], ["Locked in the north", -p.locked, "--neg"]];
      const max = p.stations + p.wind + p.hydro + p.battery + Math.max(0, p.imports), W = 100 / max; let run = 0;
      $("ov-parts").innerHTML = S.map(([n, v, col]) => { const a = Math.min(run, run + v); run += v; return `<span>${n}</span><span class="track"><i style="left:${Math.max(0, a * W)}%;width:${Math.abs(v) * W}%;background:${c(col)}"></i></span><b>${gw(v)}</b>`; }).join("") + `<span class="sum">Spare on average</span><span class="track"><i style="left:0;width:${Math.max(0, run * W)}%;background:${c("--text")}"></i></span><b>${gw(run)}</b>`;
      $("ov-pn").textContent = `Averages over the simulated versions of this hour. The day's middle forecast is ${gw(cur.q50)} GW, lower because each version is counted at its own tightest hour and past errors are corrected.` + (cur.operator != null ? ` NESO's published surplus for the day is ${gw(cur.operator)} GW, measured on a different basis.` : "");
      const X = L.map((d) => ms(d.date)), pa = D.past.filter((d) => d.low != null);
      P.set([{ type: "area", x: X, y: k(L.map((d) => d.q90)), y2: k(L.map((d) => d.q10)), color: m, alpha: 0.2 },
        { type: "line", x: [...pa.map((d) => ms(d.date)), ...X], y: [...pa.map((d) => d.low / 1000), ...X.map(() => null)], color: c("--s3"), name: "Seen", dots: 2.5, tipFmt: (v) => v.toFixed(1) },
        { type: "line", x: [...pa.map((d) => ms(d.date)), ...X], y: [...pa.map(() => null), ...k(L.map((d) => d.q50))], color: m, name: "Middle forecast", dots: 2.5, tipFmt: (v) => v.toFixed(1), tip: (i) => { const q = L[i - pa.length]; return q ? `<div class="tt-r">80% range<b>${gw(q.q10)} to ${gw(q.q90)}</b></div><div class="tt-r">Chance of a tight day<b>${pc(q.tight)}</b></div>` : ""; } }, ...limits()], { padBottom: true, xTicks: narrow() ? 4 : 8 });
      legend("ov-line-l", [["Seen", c("--s3"), 1], ["Middle forecast", m, 1], ["80% range", Lab.alpha(m, 0.3)]]);
    };
    $("ov-days").onclick = (e) => { const b = e.target.closest("button"); if (b) { cur = L[+b.dataset.i]; paint(); } };
    redraw(paint);
    table("ov-table", ["Day", "Tight", "Very tight", "Shortage, cables follow the market", "Shortage, cables bring 6.6 GW", "Middle, GW", "80% range, GW", "NESO surplus, GW"], L.map((x) => [day(x.date), pc(x.tight), pc(x.very), pc(x.short), pc(x.short_cables), gw(x.q50), `${gw(x.q10)} to ${gw(x.q90)}`, gw(x.operator)]));
    const r = D.record;
    $("ov-rec").textContent = r.scored ? `Since ${day(r.first)}, ${r.issues} daily forecasts have been published and ${r.scored} day forecasts can be scored. Mean miss ${gw(r.miss, 2)} GW, Brier score ${r.brier}, and ${pc(r.inside)} of results fell in the 80% range.` : `The first forecast was published on ${day(r.first)}. No forecast can be scored yet. Every value is saved with its publication time, and results are added as days pass.`;
    if (r.last) table("ov-rect", ["Day", "Days ahead", "Chance tight", "Forecast, GW", "80% range, GW", "Seen, GW"], r.last.slice().reverse().map((x) => [day(x.date), x.lead, pc(x.tight), gw(x.q50), `${gw(x.q10)} to ${gw(x.q90)}`, gw(x.y)]));
  };

  // ---------------------------------------------------------------- this winter
  Lab.hooks.winter = async () => {
    const [R, B] = await Promise.all([load("results"), fetch("data/whatif.bin").then((r) => r.arrayBuffer())]);
    const N = R.winter.now, W = new Int16Array(B), nW = N.weather_winters, nD = N.days.length, nH = W.length / (nW * nD * 5), S = N.short, bat0 = N.battery_mw;
    $("wi-lede").textContent = `The simulation gives ${Math.round(N.tight_days.mean)} tight days, with an 80% range of ${Math.round(N.tight_days.low)} to ${Math.round(N.tight_days.high)}, and ${Math.round(N.very_days.mean)} very tight days. ${R.seen[2026].tight} tight days had been seen by 24 December. Running short is a much rarer event.`;
    Lab.kpis($("wi-kpis"), [
      { l: "Tight days, October to March", v: Math.round(N.tight_days.mean), d: `80% range ${Math.round(N.tight_days.low)} to ${Math.round(N.tight_days.high)}` },
      { l: "Shortage, cables follow the market", v: S.exports_stopped[0].toFixed(1) + " h", d: "a winter, with exports stopped" },
      { l: "Shortage, cables bring 6.6 GW", v: S.cables_6600[0].toFixed(2) + " h", d: "a winter. NESO says under 0.1" },
      { l: "Loss before the standard is broken", v: gw(N.mw_to_standard) + " GW", d: "3 hours a year, cables follow the market" },
    ]);
    const run = (o) => {
      const tight = new Float32Array(nW), very = new Float32Array(nW), byDay = new Float32Array(nD), loss = o.stn * 1000 - 0.5 * o.bat * 1000, x = o.wind / 100, dem = 1 + o.dem / 100, net = o.net / 100;
      const cab = o.cab === "m" ? (v) => v : o.cab === "x" ? (v) => Math.max(0, v) : o.cab === "0" ? () => 0 : ((g) => (v) => Math.max(g, v))(+o.cab);
      let k = 0;
      for (let w = 0; w < nW; w++) for (let d = 0; d < nD; d++) for (let h = 0; h < nH; h++, k += 5) {
        const wind = W[k + 1] * 10, lock = W[k + 4] * 10 * net;
        // more wind is worth nothing where the network is already full; less wind first frees the network
        const dw = x > 0 ? (lock < 1 ? x * wind : 0) : x * wind + Math.min(lock, -x * wind);
        const m = W[k] * 10 + wind + dw + cab(W[k + 2] * 10) - W[k + 3] * 10 * dem - lock - loss;
        if (m < 5000) { tight[w] += 1 / nH; byDay[d] += 1 / (nH * nW); if (m < 2500) very[w] += 1 / nH; }
      }
      const s = byDay.map((_, i) => { let a = 0, n = 0; for (let j = Math.max(0, i - 3); j <= Math.min(nD - 1, i + 3); j++) { a += byDay[j]; n++; } return (a / n) * 100; });
      return { tight: [...tight], very: [...very], day: [...s] };
    };
    const base = run({ stn: 0, dem: 0, wind: 0, bat: bat0 / 1000, net: 100, cab: "m" });
    let now = base;
    const T = new Plot("wf-day", { xType: "time", yFmt: (v) => v.toFixed(0), tipHead: (t) => dm(new Date(t).toISOString().slice(0, 10)), pad: { l: 40, r: 14, t: 12, b: 28 } });
    const F = new Plot("wf-win", { yFmt: (v) => v.toFixed(0), xFmt: (v) => winter(v), xTickVals: narrow() ? [1950, 1975, 2000, 2025] : [1950, 1960, 1970, 1980, 1990, 2000, 2010, 2020], barPad: 1, pad: { l: 40, r: 14, t: 12, b: 28 } });
    const same = () => now.key === "base";
    const paint = () => {
      const t = N.days.map(ms), g = c("--muted"), m = c("--s1"), yr = base.tight.map((_, i) => 1950 + i);
      Lab.kpis($("wf-kpis"), [
        { l: "Tight days", v: mean(now.tight).toFixed(0), d: `${mean(base.tight).toFixed(0)} without changes` }, { l: "Range over weather winters", v: `${quant(now.tight, 0.1).toFixed(0)} to ${quant(now.tight, 0.9).toFixed(0)}`, d: "80% of winters" },
        { l: "Very tight days", v: mean(now.very).toFixed(0), d: `${mean(base.very).toFixed(0)} without changes` }, { l: "Worst weather winter", v: winter(1950 + now.tight.indexOf(Math.max(...now.tight))), d: `${Math.max(...now.tight).toFixed(0)} tight days` }]);
      T.set([{ type: "line", x: t, y: base.day, color: g, name: "Without changes", dash: [5, 4], tipFmt: (v) => v.toFixed(0) + "%" }, { type: "line", x: t, y: now.day, color: m, name: "With changes", tipFmt: (v) => v.toFixed(0) + "%" }], { yDomain: [0, Math.max(60, ...now.day) * 1.05] });
      legend("wf-day-l", [["With changes", m, 1], ["Without changes", g, 1]]);
      F.set([{ type: "bar", x: yr, y: now.tight, color: m, width: 1, tip: (i) => row(`Weather of ${winter(yr[i])}`, [["Tight days", now.tight[i].toFixed(0), m], ["Very tight days", now.very[i].toFixed(0)], ["Tight, without changes", base.tight[i].toFixed(0), g]]) },
        { type: "points", x: yr, y: base.tight, color: g, r: 2.2, alpha: 1 }]);
      legend("wf-win-l", [["With changes", m], ["Without changes", g]]);
    };
    const go = () => { now = run({ stn: s1.get(), dem: s2.get(), wind: s3.get(), bat: s4.get() === 4 ? bat0 / 1000 : s4.get(), net: s5.get(), cab: $("wf-cab").value }); paint(); };
    const sg = (v, u, z) => (v === 0 ? z : (v > 0 ? "+" : "−") + Math.abs(v) + u);
    const s1 = Lab.slider("wf-stn", (v) => (v === 0 ? "none" : v > 0 ? v + " GW" : `${-v} GW added`), go), s2 = Lab.slider("wf-dem", (v) => sg(v, "%", "as simulated"), go), s3 = Lab.slider("wf-wind", (v) => sg(v, "%", "as simulated"), go);
    const s4 = Lab.slider("wf-bat", (v) => (v === 4 ? "3.9 GW, as built" : v + " GW"), go), s5 = Lab.slider("wf-net", (v) => (v === 100 ? "as simulated" : v === 0 ? "none" : v + "%"), go);
    $("wf-cab").onchange = go;
    const set = (o) => { s1.set(o.stn || 0); s2.set(o.dem || 0); s3.set(o.wind || 0); s4.set(o.bat ?? 4); s5.set(o.net ?? 100); $("wf-cab").value = o.cab || "m"; go(); };
    const PRE = [["2 GW of stations lost", { stn: 2 }], ["No network limit", { net: 0 }], ["Batteries doubled", { bat: 8 }], ["Exports stopped", { cab: "x" }], ["Demand up 3%", { dem: 3 }], ["Low wind year", { wind: -20 }]];
    $("wf-presets").innerHTML = PRE.map((p, i) => `<button class="btn small" data-i="${i}">${p[0]}</button>`).join("");
    $("wf-presets").onclick = (e) => { const b = e.target.closest("button"); if (b) set(PRE[+b.dataset.i][1]); };
    $("wf-reset").onclick = () => set({});
    redraw(paint);

    const f = N.firm;
    $("wi-neso").textContent = `NESO's outlook gives a margin of 5.9 GW, or 9.5% of peak, and counts on 6.6 GW from the cables. In very tight half-hours the cables brought a mean of 4.5 GW in 2023/24, 3.0 GW in 2024/25, 0.5 GW in 2025/26 and 1.3 GW so far in 2026/27. If cables follow that pattern the same fleet has a margin of about ${gw(f.margin)} GW. With NESO's 6.6 GW it is about ${gw(f.margin + 6600 - f.imports)} GW. Which is right depends on whether prices or operators turn the cables round in a real shortage, and no such event exists to check.`;
    const K = new Plot("wi-curve", { yFmt: (v) => v.toFixed(1), xFmt: (v) => v.toFixed(0), tipHead: (v) => `${v} GW guaranteed`, pad: { l: 40, r: 14, t: 12, b: 28 } });
    redraw(() => K.set([{ type: "line", x: S.curve.map((q) => q[0] / 1000), y: S.curve.map((q) => q[1]), color: c("--s1"), name: "Hours a winter", dots: 3, tipFmt: (v) => v.toFixed(2) }, { type: "hline", y0: 3, color: c("--neg"), label: "" }, { type: "vline", x0: 6.6, color: c("--s2"), label: "NESO" }, { type: "custom", draw: (g, p) => { g.fillStyle = c("--muted"); g.textAlign = "left"; g.textBaseline = "top"; g.fillText("standard, 3 hours a year", p.X(0) + 6, p.Y(3) + 5); } }], { yDomain: [0, 3.5] }));
    table("wi-firm", ["Part", "Model", "NESO"], [["Stations", gw(f.stations), "–"], ["Hydro", gw(f.hydro), "–"], [`Wind, from ${gw(f.wind_capacity)} GW built`, gw(f.wind), "5.5"], ["Cables", gw(f.imports), "6.6"], ["Batteries", gw(f.battery), "–"], ["Peak demand", "−" + gw(f.peak), "–"], ["<b>Margin</b>", `<b>${gw(f.margin)}</b>`, "<b>5.9</b>"]]);
    table("wi-cases", ["Change", "Tight days", "Very tight days", "Hours of shortage"], N.cases.map((q) => [q.name === "base" ? "No change" : q.name, q.tight.toFixed(0), q.very.toFixed(0), q.short.toFixed(1)]));
    const A = R.winter.replay;
    table("wi-replay", ["Winter", "Days", "Tight, seen", "First version, 80% range", "Corrected, 80% range", "Very tight, seen", "Corrected, 80% range"], Object.keys(A.tight).map((w) => { const r = (q) => `${Math.round(q.low)} to ${Math.round(q.high)}`; return [winter(w) + (w === "2026" ? " to 24 Dec" : ""), A.tight[w].days, A.tight[w].actual, R.first_version[w] ? R.first_version[w].join(" to ") : "–", r(A.tight[w]), A.very[w].actual, r(A.very[w])]; }));
  };

  // ---------------------------------------------------------------- warnings
  Lab.hooks.notices = async () => {
    const R = await load("results"), h2 = (h) => String(h).padStart(2, "0") + ":00";
    table("no-table", ["Day", "Hours", "Shortfall, GW", "NESO margin, GW", "NESO chance of loss", "Behind network, GW", "Imports, GW", "Spare after, GW", "Model chance"],
      R.notices.map((x) => [day(x.day), `${h2(x.start)} to ${h2(x.end)}`, gw(x.shortfall), gw(x.operator), x.lolp > 0.001 ? (x.lolp * 100).toFixed(1) + "%" : "0%", gw(x.excluded), gw(x.imports), gw(x.spare), pc(x.tight)]));
    const w = Object.keys(R.gap), o = { xFmt: (v) => (narrow() ? winter(w[v] ?? "").slice(2) : winter(w[v] ?? "")), xTickVals: w.map((_, i) => i), yFmt: (v) => v.toFixed(0), barPad: 0.6, pad: { l: 40, r: 14, t: 12, b: 28 } };
    const G = new Plot("no-gap", { ...o }), C = new Plot("no-cab", { ...o });
    redraw(() => {
      const x = w.map((_, i) => i);
      G.set([{ type: "bar", x, y: w.map((k) => R.gap[k] / 1000), color: c("--s2"), frac: 0.6, tip: (i) => row(winter(w[i]), [["Median difference", gw(R.gap[w[i]]) + " GW", c("--s2")]]) }]);
      C.set([{ type: "bar", x, y: w.map((k) => R.cables[k].mean / 1000), color: c("--s1"), frac: 0.6, tip: (i) => row(winter(w[i]), [["Mean net imports", gw(R.cables[w[i]].mean) + " GW", c("--s1")], ["Share of time exporting", pc(R.cables[w[i]].export)], ["Tight hours", R.cables[w[i]].hours]]) }]);
    });
    $("no-cabn").textContent = `GB was exporting in ${pc(R.cables[2025].export)} of tight half-hours in 2025/26 and ${pc(R.cables[2026].export)} so far in 2026/27. It never was in 2021/22.`;
  };

  // ---------------------------------------------------------------- test
  Lab.hooks.test = async () => {
    const R = await load("results"), s = R.score, T = s.tight, V = s.very, n = s.notice, h = s.half, A = R.winter.replay, tr = R.trade, f3 = (v) => v.toFixed(3), leads = [...Array(14)].map((_, i) => i + 1);
    const inR = Object.entries(R.first_version).filter(([w, q]) => A.tight[w].actual >= q[0] && A.tight[w].actual <= q[1]).length;
    const M = [
      ["1. Chance of a tight day", 1, `Brier score ${f3(T.brier.model)}. The month's usual rate scores ${f3(T.brier.month)} (t ${T.t.month.toFixed(1)}) and NESO's surplus ${f3(T.brier.operator)} (t ${T.t.operator.toFixed(1)}).`],
      ["2. Chance of a very tight day", 0, `Brier score ${f3(V.brier.model)} against ${f3(V.brier.month)} for the month's usual rate and ${f3(V.brier.operator)} for NESO's surplus. The chances were too high.`],
      ["3. Size of the lowest spare supply", 1, `Mean miss ${gw(s.mae[1].model, 2)} GW one day ahead against ${gw(s.mae[1].operator, 2)} from NESO's figures, ${gw(s.mae[3].model, 2)} against ${gw(s.mae[3].operator, 2)} three days ahead and ${gw(s.mae[7].model, 2)} against ${gw(s.mae[7].operator, 2)} seven days ahead.`],
      ["4. Reliability", 1, `The 80% range held ${(s.cover80.all * 100).toFixed(1)}% of days. When the stated chance was 50% or more, the mean was ${pc(h.mean)} and ${pc(h.seen)} happened.`],
      ["5. Days with a margin notice", 1, `Ranking score (ROC area) ${n.auc_model.toFixed(2)} against ${n.auc_operator.toFixed(2)} for NESO's margin. There were only ${n.days} such days, and 24 November 2026 was missed with a chance of 5%.`],
      ["6. Winter simulation against past winters", 0, `The number of tight days was in range in ${inR} winters of 5. Four were needed.`],
      ["7. Winter margin close to NESO's", 0, `${gw(R.winter.now.firm.margin)} GW against 5.9 GW. The limit was 1.5 GW. The cables explain most of the gap.`],
      ["8. A trade on the forecast", 0, `Buying the evening on the ${tr.very_20.days} days with a very tight chance of 20% or more, forecast two days ahead, lost £${Math.abs(tr.very_20.mean).toFixed(1)}/MWh on average (t ${tr.very_20.t.toFixed(1).replace("-", "−")}).`],
    ];
    $("te-marks").innerHTML = `<thead><tr><th>Mark</th><th>Result</th><th>Detail</th></tr></thead><tbody>${M.map((m) => `<tr><td class="nm">${m[0]}</td><td><span class="tag ${m[1] ? "kept" : "cut"}">${m[1] ? "Met" : "Not met"}</span></td><td class="why">${m[2]}</td></tr>`).join("")}</tbody>`;
    const o = { xTickVals: narrow() ? [1, 4, 7, 10, 14] : leads, xFmt: (v) => v, tipHead: (v) => `${v} day${v > 1 ? "s" : ""} ahead`, pad: { l: 46, r: 14, t: 12, b: 28 } };
    const B = new Plot("te-brier", { ...o, yFmt: (v) => v.toFixed(2) }), E = new Plot("te-mae", { ...o, yFmt: (v) => v.toFixed(0) });
    const Q = new Plot("te-rel", { yFmt: (v) => v.toFixed(0), xFmt: (v) => v.toFixed(0), xDomain: [0, 100], yDomain: [0, 105], xTickVals: [0, 20, 40, 60, 80, 100], pad: { l: 40, r: 14, t: 12, b: 28 } });
    const lv = tr.levels, lb = lv.map((q) => (q.lo === 0 ? "under 2%" : q.hi > 1 ? "over 60%" : `${q.lo * 100} to ${Math.round(q.hi * 100)}%`));
    const P = new Plot("te-price", { xFmt: (v) => lb[v] ?? "", xTickVals: [0, 1, 2, 3, 4], yFmt: (v) => gbp(v), barPad: 0.6, pad: { l: 46, r: 14, t: 12, b: 28 } });
    redraw(() => {
      const L3 = [["Model", "model", "--s1"], ["NESO's surplus", "operator", "--s2"], ["NESO's surplus, corrected for recent error", "operator_recent", "--s4"]];
      B.set([...L3, ["Usual rate for the month", "month", "--muted"]].map(([nm, k, col]) => ({ type: "line", x: leads, y: leads.map((l) => T.brier && T.by_lead[l][k]), color: c(col), name: nm, dots: 2.5, tipFmt: f3 })), { yDomain: [0, 0.185] });
      E.set(L3.map(([nm, k, col]) => ({ type: "line", x: leads, y: leads.map((l) => s.mae[l][k] / 1000), color: c(col), name: nm, dots: 2.5, tipFmt: (v) => v.toFixed(2) + " GW" })), { yDomain: [0, 5] });
      legend("te-brier-l", [...L3, ["Usual rate for the month", "", "--muted"]].map((q) => [q[0], c(q[2]), 1])); legend("te-mae-l", L3.map((q) => [q[0], c(q[2]), 1]));
      const r = s.reliability;
      Q.set([{ type: "line", x: [0, 100], y: [0, 100], color: c("--axis"), dash: [4, 4], width: 1 }, { type: "points", x: r.map((q) => q.mean * 100), y: r.map((q) => q.seen * 100), color: c("--s1"), r: 5, alpha: 1, tip: (i) => row(`${r[i].n.toLocaleString("en-GB")} forecasts`, [["Stated", (r[i].mean * 100).toFixed(0) + "%"], ["Happened", (r[i].seen * 100).toFixed(0) + "%"]]) },
        { type: "custom", draw: (g, p) => { g.fillStyle = c("--muted"); g.font = "11px " + c("--mono"); g.textBaseline = "middle"; r.forEach((q) => { const right = q.mean > 0.85; g.textAlign = right ? "right" : "left"; g.fillText(q.n.toLocaleString("en-GB"), p.X(q.mean * 100) + (right ? -9 : 9), p.Y(q.seen * 100) + 5); }); } }]);
      const tip = (i) => row(`Chance of a tight day ${lb[i]}`, [["Auction the day before", gbp(lv[i].auction), c("--s1")], ["System price", gbp(lv[i].system), c("--s2")], ["Days", lv[i].days]]);
      P.set([{ type: "bar", x: lv.map((_, i) => i), y: lv.map((q) => q.auction), color: c("--s1"), width: 0.42, offset: -0.2, tip }, { type: "bar", x: lv.map((_, i) => i), y: lv.map((q) => q.system), color: c("--s2"), width: 0.42, offset: 0.2, tip }]);
      legend("te-price-l", [["Day-ahead auction", c("--s1")], ["System price", c("--s2")]]);
    });
    $("te-trade").textContent = "The auction already charges for the risk. Its evening price averaged £96/MWh when the forecast chance was under 2% and £199/MWh when it was over 60%, and the system price ended slightly lower in every group but the safest. Buying in the auction and settling at the system price from 16:00 to 20:00 therefore made nothing. The forecast is useful for planning and risk limits, not as a trade by itself.";
    table("te-tt", ["Rule", "Days", "Mean, £/MWh", "t", "Days with a gain"], [["Chance of a very tight day 20% or more", tr.very_20], ["Chance of a tight day 50% or more", tr.tight_50], ["Every day", tr.every_day]].map(([a, q]) => [a, q.days, q.mean.toFixed(1).replace("-", "−"), q.t.toFixed(1).replace("-", "−"), pc(q.win)]));
  };

  // ---------------------------------------------------------------- past days
  Lab.hooks.past = async () => {
    const P = await load("past"), by = Object.fromEntries(P.map((x) => [x.d, x])), wOf = (d) => +d.slice(0, 4) - (+d.slice(5, 7) < 7 ? 1 : 0), k = (a) => a.map((v) => (v == null ? null : v / 1000));
    $("pa-day").innerHTML = [2026, 2025, 2024, 2023].map((w) => `<optgroup label="${winter(w)}">${P.filter((x) => wOf(x.d) === w).reverse().map((x) => `<option value="${x.d}">${day(x.d)}, ${gw(x.y)} GW</option>`).join("")}</optgroup>`).join("");
    const PRE = [["8 January 2025", "2025-01-08"], ["6 October 2026", "2026-10-06"], ["Missed: 24 November 2026", "2026-11-24"], ["7 December 2026", "2026-12-07"]].filter((x) => by[x[1]]);
    $("pa-pre").innerHTML = PRE.map((p) => `<button class="btn small" data-d="${p[1]}">${p[0]}</button>`).join("");
    const O = new Plot("pa-one", { xFmt: (v) => (v === 0 ? "" : -v), xTickVals: narrow() ? [-14, -10, -7, -4, -1] : [...Array(14)].map((_, i) => i - 14), tipHead: (v) => `${-v} day${v < -1 ? "s" : ""} ahead`, yFmt: (v) => v.toFixed(0), padBottom: true, pad: { l: 40, r: 14, t: 12, b: 28 } });
    const A = new Plot("pa-all", { xType: "time", yFmt: (v) => v.toFixed(0), tipHead: (t) => day(new Date(t).toISOString().slice(0, 10)), padBottom: true, pad: { l: 40, r: 14, t: 12, b: 28 }, onClick: () => {} });
    let cur = by["2025-01-08"];
    const one = () => {
      $("pa-day").value = cur.d;
      const ix = [...Array(14)].map((_, i) => 13 - i).filter((i) => cur.q50[i] != null), x = ix.map((i) => -(i + 1)), g = (a) => k(ix.map((i) => a[i])), m = c("--s1");
      O.set([{ type: "area", x, y: g(cur.q90), y2: g(cur.q10), color: m, alpha: 0.2 }, { type: "line", x, y: g(cur.q50), color: m, name: "Middle forecast", dots: 3, tipFmt: (v) => v.toFixed(1), tip: (j) => `<div class="tt-r">80% range<b>${gw(cur.q10[ix[j]])} to ${gw(cur.q90[ix[j]])}</b></div><div class="tt-r">Chance of a tight day<b>${pc(cur.p[ix[j]])}</b></div><div class="tt-r">From NESO's surplus<b>${pc(cur.b[ix[j]])}</b></div>` },
        { type: "line", x: [-14, -1], y: [cur.y / 1000, cur.y / 1000], color: c("--s3"), width: 2 }, ...limits()], { xDomain: [-14.3, -0.7] });
      legend("pa-one-l", [["Middle forecast", m, 1], ["80% range", Lab.alpha(m, 0.3)], ["Seen", c("--s3"), 1]]);
      $("pa-n").textContent = `Horizontal axis: days ahead. Lowest spare supply seen: ${gw(cur.y)} GW. NESO's derated margin fell to ${gw(cur.drm)} GW that day. The chance of a tight day was ${pc(cur.p[0])} at noon the day before and ${pc(cur.p[6])} a week before.`;
    };
    const all = () => {
      const w = +$("pa-w").querySelector(".on").dataset.v, l = lead.get() - 1, q = P.filter((x) => wOf(x.d) === w), x = q.map((d) => ms(d.d)), h = q.filter((d) => d.q10[l] != null), m = c("--s1");
      A.set([{ type: "area", x: h.map((d) => ms(d.d)), y: k(h.map((d) => d.q90[l])), y2: k(h.map((d) => d.q10[l])), color: m, alpha: 0.2 }, { type: "line", x, y: k(q.map((d) => d.q50[l])), color: m, name: "Middle forecast", width: 1.5, tipFmt: (v) => v.toFixed(1), tip: (i) => `<div class="tt-r">Chance of a tight day<b>${pc(q[i].p[l])}</b></div>` }, { type: "line", x, y: k(q.map((d) => d.y)), color: c("--s3"), name: "Seen", width: 1.8, tipFmt: (v) => v.toFixed(1) }, ...limits()]);
      A.o.onClick = (n) => { cur = q[n.i]; one(); $("pa-day").scrollIntoView({ block: "center" }); };
      legend("pa-all-l", [["Seen", c("--s3"), 1], ["Middle forecast", m, 1], ["80% range", Lab.alpha(m, 0.3)]]);
    };
    const lead = Lab.slider("pa-lead", (v) => v, () => all());
    Lab.seg("pa-w", all);
    $("pa-day").onchange = (e) => { cur = by[e.target.value]; one(); };
    $("pa-pre").onclick = (e) => { const b = e.target.closest("button"); if (b) { cur = by[b.dataset.d]; one(); } };
    redraw(one); redraw(all);
  };

  // ---------------------------------------------------------------- method
  Lab.hooks.method = () => {
    const S = [
      ["Stations", "Each unit's declared limit for the day, reduced by how often such declarations have failed at that distance. Breakdowns are drawn unit by unit from its own history."],
      ["Wind", "ECMWF's 51 weather versions around the British wind farms give wind output for the metered fleet. NESO's wind forecast is blended in for the first two days."],
      ["Demand", "Temperature, wind, sunshine, hour and calendar, fitted for each hour of the day. Half of the weight goes to NESO's own forecast."],
      ["Cables", "Net imports depend on GB demand less wind, the season and recent flows. Closed cables are removed. Exports are allowed."],
      ["Network", "Generation in Scotland and northern England above the declared limit of the power lines is not counted. It is estimated from similar windy days and the latest limits."],
      ["Batteries", "Half of installed power counts, close to the highest share held for three hours in 2026. Shortage hours use full power for 1.7 hours."],
      ["Adding up", "204 versions of each day are formed with past errors drawn together, so that bad days for wind and cables coincide as they did."],
      ["Correction", "The centre and width are adjusted by days ahead, using errors from earlier winters only."],
      ["Whole winter", "76 weather winters since 1950 pass through this winter's fleet, each with six breakdown histories. Station and cable replies to tight days are fitted on 2023 to 2025."],
    ];
    $("me-steps").innerHTML = S.map((s, i) => `<div class="card stepcard"><b><span class="step">${i + 1}</span>${s[0]}</b><p>${s[1]}</p></div>`).join("");
    $("me-limits").innerHTML = [
      "Spare supply is an estimate, not a published figure. Declared limits include units that are available but cold, so it is higher than what can be reached at short notice.",
      "The network part is published only since January 2023. Before that only wind that was turned down is removed.",
      "No shortage has happened in the period. The chance of one is a calculation, not a tested forecast.",
      "Chances of a very tight day were too high in the test and scored no better than the usual rate.",
      "The winter simulation was corrected after its first comparison with past winters. The corrected version has not been tested on unseen data.",
      "24 November 2026 was missed: the network cut-off was far larger than on similar days before.",
      "The gas supply of power stations is assumed to be sufficient. A gas shortage in MW can be entered by date and is taken off station output.",
      "No warning, notice or trading decision should rest on this page alone.",
    ].map((x) => `<li>${x}</li>`).join("");
  };
})();
