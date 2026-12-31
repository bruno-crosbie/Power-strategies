// Network constraint page: summary, map replay, what-if, forecast record, farm table, method.
(function () {
  const { $, load } = Lab, { Plot } = LabPlot, c = Lab.c, B = ["B2", "B4", "B5", "B6", "B7", "B7a"];
  const WHERE = { B2: "across the north Highlands", B4: "Highland line, SSEN to ScottishPower", B5: "across central Scotland", B6: "Scotland to England", B7: "across north England, upper", B7a: "across north England, lower" };
  const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const f = (v, d = 0) => (v == null || !isFinite(v) ? "–" : (v < 0 ? "−" : "") + Math.abs(v).toLocaleString("en-GB", { minimumFractionDigits: d, maximumFractionDigits: d }));
  const m = (v, d = 0) => (v < 0 ? "−£" : "£") + f(Math.abs(v), d) + "m", pct = (v) => (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v).toFixed(0) + "%";
  const bn = (v) => (v < 0 ? "−£" : "£") + Math.abs(v / 1e9).toFixed(2) + "bn";
  const ms = (d) => Date.parse(d + (d.length === 7 ? "-01" : "") + "T00:00Z"), hh = (t) => String(Math.floor(t / 2)).padStart(2, "0") + (t % 2 ? ":30" : ":00");
  const day = (d) => new Date(d + "T12:00Z").toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
  const mon = (t) => { const d = new Date(t); return MON[d.getUTCMonth()] + " " + d.getUTCFullYear(); };
  const legend = (id, items) => ($(id).innerHTML = items.map(([n, col, ln]) => `<span><i class="${ln ? "ln" : ""}" style="background:${col}"></i>${n}</span>`).join(""));
  const table = (id, head, rows) => ($(id).innerHTML = `<thead><tr>${head.map((h) => `<th>${h}</th>`).join("")}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((v, i) => `<td${i ? "" : ' class="nm"'} data-h="${String(head[i]).replace(/<[^>]*>/g, "")}">${v}</td>`).join("")}</tr>`).join("")}</tbody>`);
  const left = (id) => $(id).querySelectorAll("td:nth-child(2), th:nth-child(2)").forEach((t) => (t.style.cssText = "text-align:left;font-family:var(--sans)"));
  const redraw = (g) => { Lab.onLock.push(g); g(); };
  const sum = (x) => x.reduce((a, b) => a + b, 0);

  // ---------------------------------------------------------------- summary
  Lab.hooks.overview = async () => {
    const [S, L] = await Promise.all([load("summary"), load("live")]), Y = S.years, y = Y[2026], v = S.values[2026], ys = Object.keys(Y);
    const to = day(S.last).replace(/^\w+,? /, "");
    Lab.kpis($("ov-kpis"), [
      { l: "Network cost, 2026", v: bn(y.thermal), d: `to ${to}. 2025: ${bn(Y[2025].thermal)}` },
      { l: "Wind switched off", v: (y.wind_mwh / 1e6).toFixed(1) + " TWh", d: `Scottish farms, 2026 to ${to}` },
      { l: "Paid to those farms", v: m(y.wind_pay / 1e6), d: "most of the cost is replacement power" },
      { l: "Next day forecast", v: f(L.tomorrow.mwh / 1e3, 1) + " GWh", d: `${day(L.tomorrow.d)}, about ${m(L.tomorrow.gbp / 1e6, 1)}` },
      { l: "Forecast error, 2026", v: "−" + ((1 - S.score.test.mwh.tree.mae / S.score.test.mwh.week.mae) * 100).toFixed(0) + "%", d: "against the average of the last 7 days" },
    ]);
    const cats = [["thermal", "Network (thermal)", "--s2"], ["voltage", "Voltage", "--s1"], ["inertia", "Inertia", "--s7"], ["loss", "Largest loss", "--s4"]], M = S.months, x = M.m.map(ms), W = 30.44 * 864e5, yy = (t) => (innerWidth < 700 ? "’" + String(new Date(t).getUTCFullYear()).slice(2) : "Jan " + new Date(t).getUTCFullYear());
    const P = new Plot("ov-cost", { xType: "time", yFmt: (v) => "£" + v.toFixed(0) + "m", barPad: W * 0.6, xFmt: yy });
    const Q = new Plot("ov-wind", { xType: "time", yFmt: (v) => f(v), barPad: W * 0.6, xFmt: yy }), C = new Plot("ov-curve", { yFmt: (v) => v.toFixed(1), xFmt: (v) => v.toFixed(0), tipHead: (v) => v.toFixed(1) + " GW declared" });
    redraw(() => {
      const at = (i, k) => sum(cats.slice(0, k + 1).map((q) => Math.max(0, M[q[0]][i] || 0)));
      const tip = (i) => `<div class="tt-h">${mon(x[i])}</div>` + cats.map((q) => `<div class="tt-r"><span class="sw" style="background:${c(q[2])}"></span>${q[1]}<b>${m(M[q[0]][i] || 0)}</b></div>`).join("");
      P.set(cats.map((q, k) => ({ type: "bar", x, y: x.map((_, i) => at(i, k)), color: c(q[2]), width: W, tip })).reverse());
      const wx = S.wind_months.m.map(ms);
      Q.set([{ type: "bar", x: wx, y: S.wind_months.gwh, color: c("--s2"), width: W, tip: (i) => `<div class="tt-h">${mon(wx[i])}</div>${f(S.wind_months.gwh[i])} GWh` }]);
      C.set([{ type: "area", x: S.curve.w.map((v) => v / 1e3), y: S.curve.off.map((v) => v / 1e3), color: c("--s2") }, { type: "line", x: S.curve.w.map((v) => v / 1e3), y: S.curve.off.map((v) => v / 1e3), color: c("--s2"), dots: 3, name: "switched off, GW" }]);
      const hi = Math.max(...S.heat.flat()), base = c("--s2");
      $("ov-heat").innerHTML = `<div class="heat"><b></b>${[...Array(24)].map((_, h) => `<em>${h % 6 ? "" : h}</em>`).join("")}${S.heat.map((r, i) => `<b>${MON[i]}</b>` + r.map((v, h) => `<i title="${MON[i]} ${h}:00, ${f(v)} MW" style="background:color-mix(in srgb, ${base} ${Math.round(8 + 92 * v / hi)}%, transparent)"></i>`).join("")).join("")}</div><p class="note">Hour of day in UK time. Darkest: ${f(hi)} MW.</p>`;
      legend("ov-cost-l", cats.map((q) => [q[1], c(q[2])]));
    });
    const col = (g) => ys.map((k) => g(Y[k]));
    table("ov-split", ["", ...ys.map((k) => (k === "2023" ? "2023 from Jun" : k === "2026" ? "2026 to " + to.replace(/ \d{4}$/, "") : k))], [
      ["Replacement power", ...col((q) => f((q.repl) / 1e6))], ["Paid to wind farms", ...col((q) => f(q.wind_pay / 1e6))], ["Other Scottish plant", ...col((q) => f(q.other_pay / 1e6))],
      ["<b>NESO network cost</b>", ...col((q) => `<b>${f(q.thermal / 1e6)}</b>`)], ["Switched off, TWh", ...col((q) => f(q.mwh / 1e6, 1))], ["of which wind, TWh", ...col((q) => f(q.wind_mwh / 1e6, 1))],
      ["Replacement, £/MWh", ...col((q) => f(q.pg))], ["Cost per MWh off, £", ...col((q) => f(q.thermal / q.mwh))]]);
    const a = Y[2025], ra = y.mwh / y.days / (a.mwh / a.days) - 1, rp = y.thermal / y.mwh / (a.thermal / a.mwh) - 1;
    $("ov-split-n").textContent = `From 2025 to 2026 the energy switched off per day rose ${(ra * 100).toFixed(0)}% and the cost of each MWh rose ${(rp * 100).toFixed(0)}%. Gas and other plant in Scotland pays NESO when switched off, because it saves fuel, so its line is negative.`;
    $("ov-worth-s").textContent = `Saving in 2026 if a boundary could carry 100 MW more at all times, with everything else unchanged. "Decides" is the share of half-hours in which that boundary sets the amount switched off.`;
    table("ov-worth", ["Boundary", "Where", "Average limit, MW", "Day-ahead flow above limit", "Decides", "100 MW more saves, GWh", "Saves, £m a year"], [...B.map((b) => [b, WHERE[b], f(v.limit[b]), f(v.above[b] * 100) + "%", f(v.binding[b] * 100) + "%", f(v.plus100[b].mwh / 1e3), f(v.plus100[b].gbp / 1e6, 1)]), ["All six", "whole route", "", "", "", f(v.plus100.all.mwh / 1e3), f(v.plus100.all.gbp / 1e6)]]);
    left("ov-worth");
    table("ov-top", ["Day", "Network cost, £m", "Wind switched off, GWh", "Replacement, £/MWh"], S.top.map((t) => [day(t.d), f(t.gbp / 1e6, 1), f(t.mwh / 1e3, 1), f(t.pg)]));
  };

  // ---------------------------------------------------------------- map replay
  Lab.hooks.map = async () => {
    const [G, R, S] = await Promise.all(["map", "replay", "summary"].map(load)), map = new NetMap("mp-map", G, S.farms);
    const P = new Plot("mp-day", { yFmt: (v) => v.toFixed(1), xFmt: (v) => hh(v), tipHead: hh, xTickVals: [0, 12, 24, 36], onClick: (n) => go(n.i) });
    let D = R[0], timer = 0; const T = $("mp-t");
    $("mp-days").innerHTML = R.map((r, i) => `<button class="btn small${i ? "" : " on"}" data-i="${i}">${r.name}: ${day(r.d).replace(/^\w+,? /, "")}</button>`).join("");
    const paint = () => {
      const t = +T.value; T.style.setProperty("--p", (t / 47) * 100 + "%"); $("mp-clock").textContent = hh(t); map.set(D, t);
      const dec = sum(Object.values(D.farms).map((v) => v[0][t]));
      Lab.kpis($("mp-kpis"), [{ l: "Wind declared", v: f(dec / 1e3, 1) + " GW", d: "farms on the map" }, { l: "Switched off", v: f(D.wind_off[t] / 1e3, 1) + " GW", d: dec > 0 ? f(D.wind_off[t] / dec * 100) + "% of it" : "" }, { l: "Gas switched on", v: f(D.gas_on[t] / 1e3, 1) + " GW", d: "across GB" }]);
      const top = Math.max(...B.map((b) => Math.max(...D.flow[b], ...D.lim[b])));
      $("mp-bars").innerHTML = `<div class="bd">${B.map((b) => { const q = D.flow[b][t], l = D.lim[b][t]; return `<b>${b}</b><div class="track" title="${WHERE[b]}"><i class="${q > l ? "x" : ""}" style="width:${Math.max(0, q / top * 100)}%"></i><u style="left:${l / top * 100}%"></u></div><span>${f(q)} / ${f(l)}</span>`; }).join("")}</div><p class="note">Bar: flow before any action. Upright line: limit.</p>`;
      const x = D.wind_off.map((_, i) => i), k = (v) => v.map((z) => z / 1e3);
      P.set([{ type: "area", x, y: k(D.wind_off), color: c("--s2") }, { type: "line", x, y: k(D.wind_off), color: c("--s2"), name: "wind switched off" }, { type: "line", x, y: k(D.gas_on), color: c("--s7"), name: "gas switched on" }, { type: "vline", x0: t, color: c("--text") }]);
      legend("mp-day-l", [["wind switched off", c("--s2"), 1], ["gas switched on", c("--s7"), 1]]);
    };
    const stop = () => { clearInterval(timer); timer = 0; $("mp-play").textContent = "▶ Play"; };
    const go = (t) => { T.value = t; paint(); };
    $("mp-play").onclick = () => { if (timer) return stop(); if (+T.value === 47) T.value = 0; $("mp-play").textContent = "❚❚ Pause"; timer = setInterval(() => { if (+T.value >= 47 || !$("tab-map").classList.contains("on")) return stop(); go(+T.value + 1); }, 260); };
    T.oninput = () => { stop(); paint(); };
    $("mp-days").onclick = (e) => { const b = e.target.closest("button"); if (!b) return; D = R[+b.dataset.i]; $("mp-days").querySelectorAll("button").forEach((q) => q.classList.toggle("on", q === b)); paint(); };
    redraw(paint);
  };

  // ---------------------------------------------------------------- what if
  Lab.hooks.whatif = async () => {
    const W = await load("whatif"); let yr = "2026", base = {};
    const P = new Plot("wi-month", { yFmt: (v) => v.toFixed(1), xFmt: (v) => MON[v - 1] || "", xTickVals: innerWidth < 700 ? [1, 4, 7, 10] : [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12], barPad: 0.6 });
    const gw = (v) => (v ? (v > 0 ? "+" : "−") + Math.abs(v).toFixed(1) + " GW" : "no change"), mw = (v) => (v ? "+" + f(v) + " MW" : "none"), sl = {};
    const run = () => {
      const y = W[yr], e1 = $("wi-e1").checked ? 2000 : 0, e2 = $("wi-e2").checked ? 2000 : 0, a = sl.b4.get(), b = sl.b6.get();
      const lim = [a + e2, a + e2, a + e2, b + e1 + e2, b + e1 + e2, b + e2];
      const z = (base[yr] ||= Net.run(y, {})), r = Net.run(y, { lim, wn: sl.wn.get(), ws: sl.ws.get(), dem: sl.dm.get(), bat: sl.bt.get(), gas: sl.gp.get() });
      const act = y.mwh / z.mwh, M = y.mwh * r.mwh / z.mwh, C = y.gbp * r.gbp / z.gbp;
      Lab.kpis($("wi-kpis"), [
        { l: "Switched off", v: f(M / 1e6, 1) + " TWh", d: `${pct((r.mwh / z.mwh - 1) * 100)}, actual ${f(y.mwh / 1e6, 1)} TWh` }, { l: "Network cost", v: bn(C), d: `${pct((r.gbp / z.gbp - 1) * 100)}, actual ${bn(y.gbp)}` },
        { l: "Change in cost", v: (C > y.gbp + 1 ? "+" : "") + m((C - y.gbp) / 1e6), d: `in ${y.days} days` }, { l: "Cost per MWh", v: "£" + f(C / M), d: `actual £${f(y.gbp / y.mwh)}` },
        ...(r.stored ? [{ l: "Taken by storage", v: f(r.stored * act / 1e6, 2) + " TWh", d: f(r.stored * 0.85 / sl.bt.get() / 8) + " full charges a year" }] : [])]);
      const x = MON.map((_, i) => i + 1), k = (q) => x.map((i) => q.month[i] * act / 1e6), A = k(z), N = k(r);
      const tip = (i) => `<div class="tt-h">${MON[i]} ${yr}</div>no change ${A[i].toFixed(2)} TWh<br>with changes ${N[i].toFixed(2)} TWh`;
      P.set([{ type: "bar", x, y: A, color: c("--muted"), alpha: 0.5, width: 1, frac: 0.42, offset: -0.21, tip }, { type: "bar", x, y: N, color: c("--s2"), width: 1, frac: 0.42, offset: 0.21, tip }]);
      legend("wi-month-l", [["no change", c("--muted")], ["with changes", c("--s2")]]);
      const tb = sum([...z.tight]), tn = sum([...r.tight]) || 1;
      $("wi-tight").innerHTML = `<div class="bd">${B.map((b, i) => `<b>${b}</b><div class="track"><i class="x" style="width:${r.tight[i] / tn * 100}%"></i><u style="left:${z.tight[i] / tb * 100}%"></u></div><span>${f(r.tight[i] / tn * 100)}% (${f(z.tight[i] / tb * 100)}%)</span>`).join("")}</div><p class="note">Bar and first figure: with changes. Upright line and bracket: no change.</p>`;
    };
    [["b4", mw], ["b6", mw], ["wn", gw], ["ws", gw], ["dm", mw], ["bt", mw], ["gp", (v) => (v ? pct(v) : "no change")]].forEach(([k, g]) => (sl[k] = Lab.slider("wi-" + k, g, run)));
    const set = (o) => { Object.keys(sl).forEach((k) => sl[k].set(o[k] || 0)); $("wi-e1").checked = !!o.e1; $("wi-e2").checked = !!o.e2; run(); };
    const PRE = [["Both cables", { e1: 1, e2: 1 }], ["5 GW more northern wind", { wn: 5 }], ["Cables and 5 GW more wind", { e1: 1, e2: 1, wn: 5 }], ["2 GW of data centres", { dm: 2000 }], ["2 GW of storage", { bt: 2000 }], ["Gas back to 2025 cost", { gp: -40 }]];
    $("wi-presets").innerHTML = PRE.map((p, i) => `<button class="btn small" data-i="${i}">${p[0]}</button>`).join("");
    $("wi-presets").onclick = (e) => { const b = e.target.closest("button"); if (b) set(PRE[+b.dataset.i][1]); };
    $("wi-reset").onclick = () => set({}); $("wi-e1").onchange = $("wi-e2").onchange = run; Lab.seg("wi-year", (v) => { yr = v; run(); });
    redraw(run);
  };

  // ---------------------------------------------------------------- forecast
  Lab.hooks.forecast = async () => {
    const [S, L] = await Promise.all([load("summary"), load("live")]), T = L.tomorrow, q = S.score.test, pk = T.off.indexOf(Math.max(...T.off)), O = S.outlook.test;
    $("fc-made").textContent = `Latest forecast made ${Lab.ukTime(Date.parse(L.made))}, for ${day(T.d)}. A job runs each evening after NESO publishes its day-ahead flows and limits.`;
    Lab.kpis($("fc-kpis"), [{ l: "Switched off", v: f(T.mwh / 1e3, 1) + " GWh", d: day(T.d) }, { l: "Cost", v: m(T.gbp / 1e6, 1), d: `at £${f(L.unit_cost)}/MWh, last 14 known days` }, { l: "Highest half-hour", v: f(T.off[pk] / 1e3, 1) + " GW", d: "at " + hh(T.sp[pk] - 1) }, { l: "Mean error, 2026", v: f(q.mwh.tree.mae / 1e3, 1) + " GWh", d: "a day, next-day forecast" }]);
    const P = new Plot("fc-day", { yFmt: (v) => v.toFixed(1), xFmt: hh, tipHead: hh, xTickVals: [0, 12, 24, 36] }), A = new Plot("fc-ahead", { xType: "time", yFmt: (v) => f(v), barPad: 864e5 * 0.6 });
    const V = new Plot("fc-ts", { xType: "time" }), E = new Plot("fc-lead", { yFmt: (v) => f(v), xFmt: (v) => v.toFixed(0), xTickVals: [1, 2, 3, 4, 5, 6], tipHead: (v) => v + " days ahead", yDomain: [0, 46] }), N = new Plot("fc-neso", { xType: "time", yFmt: (v) => "£" + v.toFixed(0) + "m", barPad: 864e5 * 18 });
    let view = "mwh", yr = "2026";
    const ts = () => {
      const D = S.daily, i = D.d.map((_, k) => k).filter((k) => D.d[k].startsWith(yr)), g = view === "mwh", x = i.map((k) => ms(D.d[k]));
      V.set([{ type: "area", x, y: i.map((k) => (g ? D.act[k] / 1e3 : D.cact[k])), color: c("--s2"), alpha: 0.3, name: "actual" }, { type: "line", x, y: i.map((k) => (g ? D.fc[k] / 1e3 : D.cfc[k])), color: c("--s1"), width: 1.5, name: "forecast" }], { yFmt: g ? (v) => f(v) : (v) => "£" + v.toFixed(0) + "m", tipHead: (t) => day(Lab.dateOf(t)) });
      legend("fc-ts-l", [["actual", c("--s2")], ["next-day forecast", c("--s1"), 1]]);
    };
    Lab.seg("fc-view", (v) => { view = v; ts(); }); Lab.seg("fc-yr", (v) => { yr = v; ts(); });
    redraw(() => {
      const x = T.sp.map((s) => s - 1);
      P.set([{ type: "area", x, y: T.off.map((v) => v / 1e3), color: c("--s1") }, { type: "line", x, y: T.off.map((v) => v / 1e3), color: c("--s1"), name: "switched off, forecast" }]);
      legend("fc-day-l", [["switched off, all Scottish plant", c("--s1"), 1]]);
      const rx = L.recent.map((r) => ms(r.d)), ax = L.ahead.map((r) => ms(r.d));
      A.set([{ type: "bar", x: rx, y: L.recent.map((r) => r.mwh / 1e3), color: c("--s2"), width: 864e5, tip: (i) => `<div class="tt-h">${day(L.recent[i].d)}</div>actual ${f(L.recent[i].mwh / 1e3, 1)} GWh` }, { type: "bar", x: ax, y: L.ahead.map((r) => r.mwh / 1e3), color: c("--s1"), width: 864e5, tip: (i) => `<div class="tt-h">${day(L.ahead[i].d)}</div>outlook ${f(L.ahead[i].mwh / 1e3, 1)} GWh` }], { xDomain: [rx[0], ax[ax.length - 1]] });
      legend("fc-ahead-l", [["actual", c("--s2")], ["outlook from wind forecasts alone", c("--s1")]]);
      ts();
      const l = [1, 2, 3, 4, 5, 6], g = (k) => l.map((i) => O[i][k].mae / 1e3);
      E.set([{ type: "line", x: l, y: g("outlook"), color: c("--s1"), dots: 3, name: "outlook" }, { type: "line", x: l, y: g("week"), color: c("--muted"), dots: 3, name: "last 7 days" }, { type: "line", x: l, y: g("last"), color: c("--s4"), dots: 3, name: "last day" }]);
      legend("fc-lead-l", [["outlook", c("--s1"), 1], ["average of last 7 known days", c("--muted"), 1], ["last known day", c("--s4"), 1]]);
      const K = S.neso_check, H = S.neso_next, kx = K.map((r) => ms(r.m)), hx = H.map((r) => ms(r[0])), d5 = 864e5 * 6;
      const tip = (i) => `<div class="tt-h">${mon(kx[i])}</div>outturn ${m(K[i].act)}<br>NESO, month before ${m(K[i].neso_last)}<br>NESO, first available ${m(K[i].neso_first)}`;
      N.set([{ type: "bar", x: kx, y: K.map((r) => r.act), color: c("--s2"), width: 864e5 * 13, offset: -d5, tip }, { type: "bar", x: kx, y: K.map((r) => r.neso_last), color: c("--s7"), width: 864e5 * 13, offset: d5, tip }, { type: "bar", x: hx, y: H.map((r) => r[1]), color: c("--s7"), alpha: 0.5, width: 864e5 * 13, tip: (i) => `<div class="tt-h">${mon(hx[i])}</div>NESO forecast ${m(H[i][1])}` }]);
      legend("fc-neso-l", [["outturn", c("--s2")], ["NESO forecast", c("--s7")]]);
    });
    const e = (k, u) => (q[u][k].mae / (u === "mwh" ? 1e3 : 1e6)), NM = { tree: "<b>Network model with correction (main)</b>", raw: "Flow minus limit, no fitting", phys: "Network model alone", lin: "Straight line on wind, solar, demand", week: "Average of last 7 known days", last: "Last known day" };
    table("fc-err", ["Forecast", "GWh a day", "£m a day", "Bias, energy"], Object.keys(NM).map((k) => [NM[k], f(e(k, "mwh"), 1), f(e(k, "gbp"), 2), pct(q.mwh[k].bias * 100)]));
    const w = S.who.test.merit, h = S.who.test.share;
    table("fc-marks", ["Test", "Result", "Pass mark", "Evidence"], [
      ["Energy, next day", "Passed", "Lower error than three simpler forecasts, t of 2 or more", `${f(e("tree", "mwh"), 1)} GWh a day against ${f(e("raw", "mwh"), 1)}, ${f(e("lin", "mwh"), 1)} and ${f(e("week", "mwh"), 1)}. Lowest t 5.2.`],
      ["Cost, next day", "Passed", "Error 30% below the 7-day average, total within 15%", `Error ${pct((q.gbp.tree.mae / q.gbp.week.mae - 1) * 100)}, total ${q.gbp.tree.bias > 0 ? "+" : "−"}${Math.abs(q.gbp.tree.bias * 100).toFixed(1)}%.`],
      ["Rebuilt cost", "Passed", "Explains 90% of daily variation", `${f(q.gbp.explained.r2 * 100)}% from known volumes and payments.`],
      ["Which unit", "Passed", "Fewer wrong MWh than sharing by output, 85% of unit totals explained", `${f(w.wrong_share * 100)}% wrong against ${f(h.wrong_share * 100)}%. ${f(w.r2_unit_total * 100)}% explained.`],
      ["Outlook, 1 to 4 days", "Passed", "Beats the 7-day average, t of 2 or more", `t of ${[1, 2, 3, 4].map((i) => O[i].outlook.t_vs_week.toFixed(1)).join(", ")}.`]].map((r) => [r[0], `<span class="pos">${r[1]}</span>`, r[2], r[3]]));
    $("fc-marks").querySelectorAll("td:nth-child(n+3)").forEach((t) => t.classList.add("why"));
    table("fc-led", ["Delivery day", "Made", "Forecast, GWh", "Actual, GWh", "Forecast, £m", "NESO cost, £m"], L.ledger.slice(-14).reverse().map((r) => [day(r.d), Lab.ukTime(Date.parse(r.made)), f(r.mwh / 1e3, 1), r.act_mwh == null ? "due in 2 days" : f(r.act_mwh / 1e3, 1), f(r.gbp / 1e6, 1), r.act_gbp == null ? "due in 10 days" : f(r.act_gbp / 1e6, 1)]));
  };

  // ---------------------------------------------------------------- farms
  Lab.hooks.farms = async () => {
    const S = await load("summary"), sc = S.farms.filter((q) => q.z <= 3), tot = sum(sc.map((q) => q.off[2026] || 0)), w = S.who.test;
    const s = [...sc].sort((a, b) => (b.off[2026] || 0) - (a.off[2026] || 0)), top = s.slice(0, 5);
    $("fa-lede").textContent = `${top.map((q) => q.n).join(", ")} account for ${f(sum(top.map((q) => q.off[2026])) / tot * 100)}% of the Scottish wind energy switched off in 2026.`;
    table("fa-zone", ["Area", "Farms", "Declared, TWh", "Switched off, TWh", "Share off", "Paid, £m"], [0, 1, 2, 3].map((z) => { const q = sc.filter((v) => v.z === z), o = sum(q.map((v) => v.off[2026] || 0)), d = sum(q.map((v) => v.declared)); return [S.zones[z], q.length, f(d / 1e6, 1), f(o / 1e6, 1), f(o / d * 100) + "%", f(sum(q.map((v) => v.paid)) / 1e6)]; }));
    const r = (k, n) => [n, f(w[k].wrong_share * 100) + "%", f(w[k].unit_half_hour_mae, 1), f(w[k].r2_unit_total * 100) + "%"];
    table("fa-who", ["Rule", "MWh given to the wrong unit", "Error per unit, MW", "Unit totals explained"], [r("merit", "Cheapest first"), r("share", "Shared by output")]);
    $("fa-who-n").textContent = `The total to switch off is taken as known, and only the choice of unit is tested. Units were paid ${m(w.payment_actual / 1e6)} in total in 2026. The cheapest choice within the six boundaries would have cost ${m(w.payment_merit / 1e6)}, a net receipt. The gap includes limits inside each zone that six boundaries do not show, so it is not a measure of waste.`;
    let key = 3, dir = -1; const H = ["Farm", "Area", "Declared 2026, GWh", "Off 2026, GWh", "Share off", "Off 2025", "Off 2024", "Paid 2026, £m", "£ per MWh off"];
    const val = (q) => { const o = q.off[2026] || 0; return [q.n, S.zones[q.z], q.declared ? q.declared / 1e3 : null, o / 1e3, q.declared ? o / q.declared * 100 : null, (q.off[2025] || 0) / 1e3, (q.off[2024] || 0) / 1e3, q.paid / 1e6, o > 500 ? q.paid / o : null]; };
    const paint = () => {
      const R = S.farms.map(val).filter((v) => v[3] > 0.05).sort((a, b) => (typeof a[key] === "string" ? a[key].localeCompare(b[key]) : (a[key] ?? -1e9) - (b[key] ?? -1e9)) * dir);
      table("fa-table", H, R.map((v) => [v[0], v[1], f(v[2]), f(v[3]), v[4] == null ? "–" : f(v[4]) + "%", f(v[5]), f(v[6]), f(v[7], 1), f(v[8])]));
      left("fa-table");
      $("fa-table").querySelectorAll("th").forEach((t, i) => { t.style.cursor = "pointer"; t.title = "Sort"; if (i === key) t.textContent += dir < 0 ? " ↓" : " ↑"; t.onclick = () => { dir = i === key ? -dir : i < 2 ? 1 : -1; key = i; paint(); }; });
    };
    paint();
  };

  // ---------------------------------------------------------------- method
  Lab.hooks.method = async () => {
    const S = await load("summary"), F = S.future, tw = (k) => f(sum(F[k]) / 1e6, 1);
    $("me-steps").innerHTML = [["1. Place every unit", "Each Scottish wind farm and power station is placed in one of seven zones between six boundaries, B2 in the Highlands to B7a in north England."],
      ["2. Find the excess", "NESO publishes the expected flow and limit at each boundary the day before. The flow includes output that will have to be switched off. Excess is flow minus limit, plus a fitted margin."],
      ["3. Allow for error", "Flows and limits change after publication. The expected amount switched off is averaged over a normal error, so a boundary just under its limit still has some risk."],
      ["4. Take the tightest", "Boundaries lie in a chain. Switching off power north of B2 also relieves every boundary south of it, so the largest need sets the total. Units are then taken cheapest first."],
      ["5. Correct the rest", "Boosted decision trees predict the remaining error from wind, demand, limits and recent errors. They are refitted each month on the last 12 months."],
      ["6. Price it", "Energy is multiplied by the average cost per MWh of the last 14 known days: payments to the units switched off plus the power bought to replace them."]].map(([a, b]) => `<div class="card prose"><h3>${a}</h3><p>${b}</p></div>`).join("");
    const li = (id, x) => ($(id).innerHTML = x.map((t) => `<li>${t}</li>`).join("")), r = S.values[2026].response;
    li("me-checks", ["The chain solution matches a full linear programme in 300 random cases, and extra capacity never raises the cost.",
      `Response to a change was measured on 2026 outturn: 1 MW more flow gave ${r.flow.toFixed(2)} MW more switched off, and 1 MW more limit gave ${Math.abs(r.limit).toFixed(2)} MW less. In 2025 the figures were 0.91 and 0.74, so savings from extra capacity are less certain than the 2026 figure suggests.`,
      "Scottish volumes switched off come to 8.37 TWh for June to December 2025. NESO's own network volume for the same months is 8.17 TWh.",
      `The rebuilt daily cost explains ${f(S.score.test.gbp.explained.r2 * 100)}% of the daily variation in NESO's published cost in 2026.`,
      `Limits planned by NESO for 2027, applied to the wind of 2025 and 2026, give ${tw("2027_2025")} and ${tw("2027_2026")} TWh switched off. For 2028 the figures are ${tw("2028_2025")} and ${tw("2028_2026")} TWh. No new farms are added in either case.`]);
    li("me-limits", ["The network model alone is no better than unfitted flow minus limit on average error. The gain comes from the tree correction.",
      "NESO keeps only the last version of its day-ahead file. The file was seen at 16:12 on the day before, but the time of older versions cannot be checked.",
      "Costs were over-forecast in December 2026: £442m against £274m to 22 December. The average of the last 14 known days still held the high November prices.",
      "B4 and B5 are close together and often full at the same time. The value of each one alone is uncertain, and the sum of the two is more reliable.",
      "Limits inside each zone, voltage limits and planned outages at single substations are not modelled.",
      `Metered output of farms not switched off was ${f((1 - S.declared[2025]) * 100, 1)}% below declared output in 2025 and ${f((1 - S.declared[2026]) * 100, 1)}% below in 2026. Volumes switched off are measured from declared output, so true lost energy may be a little lower. Small sites, wake losses and electrical losses can all cause this gap.`,
      "The outlook for the next six days uses wind forecasts and the latest limits only. It can differ from the next-day forecast, which uses NESO's published flows.",
      "No trade was found. In 2025 the amount switched off had no steady link with price changes after the auction."]);
  };
})();
