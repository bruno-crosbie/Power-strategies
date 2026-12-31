// Linked European model page: what-if tool, method, test results, station table.
(function () {
  const { $, load } = Lab, { Plot } = LabPlot, c = Lab.c;
  const NAME = { GB: "Great Britain", FR: "France", DE: "Germany", BE: "Belgium", NL: "Netherlands" }, Z = Object.keys(NAME);
  const sign = (v, dp = 1) => (Math.abs(v) < 0.5 * 10 ** -dp ? "" : v > 0 ? "+" : "−") + Math.abs(v).toFixed(dp), num = (v, dp = 1) => (v < 0 ? "−" : "") + Math.abs(v).toFixed(dp);
  const eur = (v, dp = 0) => (v < -0.5 * 10 ** -dp ? "−€" : "€") + Math.abs(v).toFixed(dp);
  const mean = (x) => x.reduce((a, b) => a + b, 0) / x.length, hf = (t) => String(t).padStart(2, "0") + ":00";
  const legend = (id, items) => ($(id).innerHTML = items.map(([n, col, line]) => `<span><i class="${line ? "ln" : ""}" style="background:${col}"></i>${n}</span>`).join(""));
  const table = (id, head, rows) => ($(id).innerHTML = `<thead><tr>${head.map((h) => `<th>${h}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody>`);
  const row = (a, cls = "") => `<tr class="${cls}">${a.map((x, i) => `<td class="${i ? "" : "nm"}">${x}</td>`).join("")}</tr>`;
  const redraw = (f) => { Lab.onLock.push(f); f(); };
  const SRC = [["Nuclear", "--muted"], ["Hydro, biomass, waste", "--s4"], ["Wind and solar", "--s3"], ["Lignite", "--s6"], ["Coal", "--s5"], ["Gas", "--s2"], ["Storage and reservoirs", "--s7"], ["Imports", "--s1"]];

  // ---------------------------------------------------------------- what if
  Lab.hooks.overview = async () => {
    const D = await load("days"), pos = { GB: [92, 120], NL: [292, 78], BE: [232, 200], DE: [410, 190], FR: [146, 330] };
    const linkName = D.links.map(([a, b]) => `${NAME[a] === "Great Britain" ? "GB" : NAME[a]}–${NAME[b]}`);
    let d = D.days[2], base, now, zone = "GB", timer = 0;
    $("wi-day").innerHTML = D.days.map((x, i) => `<option value="${i}"${i === 2 ? " selected" : ""}>${x.name}</option>`).join("");
    $("wi-cut").innerHTML = linkName.map((n, i) => `<label class="tog"><input type="checkbox" value="${i}"> ${n}</label>`).join("");
    const big = D.stations.map((s, i) => [s, i]).filter(([s]) => s[3] >= 400).sort((a, b) => b[0][3] - a[0][3]);
    $("wi-out").innerHTML = `<option value="">None</option>` + Z.filter((z) => z !== "GB").map((z) => { const o = big.filter(([s]) => s[0] === z); return o.length ? `<optgroup label="${NAME[z]}">${o.map(([s, i]) => `<option value="${i}">${s[1]}, ${Math.round(s[3])} MW</option>`).join("")}</optgroup>` : ""; }).join("");
    const cuts = () => [...$("wi-cut").querySelectorAll("input:checked")].map((x) => +x.value);
    const run = () => { now = EM.clear(D, EM.scenario(D, d, { nuclear: S.nuclear.get(), wind: S.wind.get(), cold: S.cold.get(), gas: S.gas.get(), carbon: S.carbon.get(), belgium: $("wi-be").value, cut: cuts(), out: $("wi-out").value ? [+$("wi-out").value] : [] })); paint(); };
    const same = "as on the day", S = {
      nuclear: Lab.slider("wi-nuclear", (v) => (v ? sign(v) + " GW" : same), () => run()), wind: Lab.slider("wi-wind", (v) => (v ? sign(v, 0) + "%" : same), () => run()),
      cold: Lab.slider("wi-cold", (v) => (v ? Math.abs(v).toFixed(1) + (v > 0 ? " °C colder" : " °C milder") : same), () => run()),
      gas: Lab.slider("wi-gas", (v) => `${v ? sign(v, 0) + "%, " : ""}€${(d.gas * 0.901 * (1 + v / 100)).toFixed(0)}/MWh`, () => run()), carbon: Lab.slider("wi-carbon", (v) => (v ? sign(v, 0) + " €/t" : same), () => run()) };
    const set = (o) => { for (const k in S) S[k].set(o[k] || 0); $("wi-be").value = o.be || ""; $("wi-out").value = ""; $("wi-cut").querySelectorAll("input").forEach((x) => (x.checked = (o.cut || []).includes(+x.value))); run(); };
    const PRE = [["French nuclear −10 GW", { nuclear: -10 }], ["Still and cold", { wind: -70, cold: 5 }], ["GB cut off", { cut: [0, 1, 2] }], ["Gas up 50%", { gas: 50 }], ["Belgian reactors closed", { be: "shut" }]];
    $("wi-presets").innerHTML = PRE.map((p, i) => `<button class="btn small" data-i="${i}">${p[0]}</button>`).join("");
    $("wi-presets").onclick = (e) => { const b = e.target.closest("button"); if (b) set(PRE[+b.dataset.i][1]); };
    $("wi-reset").onclick = () => set({}); $("wi-be").onchange = $("wi-out").onchange = $("wi-cut").onchange = run;
    const pick = () => { d = D.days[+$("wi-day").value]; base = EM.clear(D, EM.scenario(D, d)); S.gas.set(S.gas.get());
      const be = mean([].concat(d.v.BE_nuc)); $("wi-src").textContent = `Average hour of real demand, wind and plant availability. Hours are in UTC. Belgian nuclear on this day: ${be.toFixed(1)} GW.`; run(); };
    $("wi-day").onchange = pick;
    $("wi-map").onclick = $("wi-table").onclick = (e) => { const n = e.target.closest("[data-z]"); if (n) { zone = n.dataset.z; paint(); } };
    $("wi-hour").oninput = paint;
    const stop = () => { clearInterval(timer); timer = 0; $("wi-play").textContent = "▶ Play the day"; };
    $("wi-play").onclick = () => { if (timer) return stop(); $("wi-play").textContent = "❚❚ Pause"; timer = setInterval(() => { if (!$("tab-overview").classList.contains("on")) return stop(); $("wi-hour").value = (+$("wi-hour").value + 1) % 24; paint(); }, 700); };
    const xt = () => [...Array(24).keys()].filter((i) => i % (innerWidth < 700 ? 6 : 3) === 0), H = [...Array(24).keys()];
    const P = new Plot("wi-price", { xFmt: hf, tipHead: hf, yFmt: (v) => eur(v), onClick: (n) => { $("wi-hour").value = n.i; paint(); } });
    const C = new Plot("wi-curve", { yFmt: (v) => eur(v), xFmt: (v) => v.toFixed(0), tipHead: () => "At this price" }), M = new Plot("wi-mix", { xFmt: hf, yFmt: (v) => v.toFixed(0), tipHead: hf });

    function map(t) {
      const seg = (a, b, r = 40) => { const [x, y] = pos[a], [u, v] = pos[b], l = Math.hypot(u - x, v - y), k = r / l; return [x + (u - x) * k, y + (v - y) * k, u - (u - x) * k, v - (v - y) * k]; };
      const shut = cuts(), L = D.links.map(([a, b], j) => {
        let f = now.links[t][j], [x, y, u, v] = seg(a, b), mx = (x + u) / 2, my = (y + v) / 2;
        if (shut.includes(j)) return `<line class="shut" x1="${x}" y1="${y}" x2="${u}" y2="${v}"/><text class="f" x="${mx}" y="${my + 4}">closed</text>`;
        if (f > 0) [x, y, u, v] = [u, v, x, y];                      // positive = into the first country
        const w = 2 + 2.2 * Math.abs(f), an = Math.atan2(v - y, u - x), ar = (s) => `${u + s * Math.cos(an)},${v + s * Math.sin(an)}`, q = 5 + w / 2, side = (g) => `${u - 4 * Math.cos(an) + q * Math.cos(an + g)},${v - 4 * Math.sin(an) + q * Math.sin(an + g)}`;
        const op = Math.abs(f) < 0.05 ? 0.25 : 0.8;
        return `<g opacity="${op}"><line x1="${x}" y1="${y}" x2="${u - 5 * Math.cos(an)}" y2="${v - 5 * Math.sin(an)}" stroke-width="${w}"/><line class="dash" x1="${x}" y1="${y}" x2="${u - 5 * Math.cos(an)}" y2="${v - 5 * Math.sin(an)}"/><polygon points="${ar(5)} ${side(Math.PI / 2)} ${side(-Math.PI / 2)}" fill="${c("--s1")}"/></g><text class="f" x="${mx}" y="${my + 4}">${Math.abs(f).toFixed(1)}</text>`;
      }).join("");
      $("wi-map").innerHTML = `<svg viewBox="30 24 440 360" role="img" aria-label="Map of prices and flows">${L}${Z.map((z, i) => { const [x, y] = pos[z], p = now.p[t][i], ch = p - base.p[t][i]; return `<g class="node ${z === zone ? "on" : ""}" data-z="${z}"><circle cx="${x}" cy="${y}" r="37"/><text x="${x}" y="${y - 14}" font-size="12">${z === "GB" ? "GB" : z === "NL" ? "Neth." : NAME[z]}</text><text class="p" x="${x}" y="${y + 6}">${num(p, 0)}</text><text class="d ${ch > 0 ? "up" : "down"}" x="${x}" y="${y + 23}">${Math.abs(ch) < 0.5 ? "" : sign(ch, 0)}</text></g>`; }).join("")}</svg>`;
    }
    function paint() {
      if (!base || !now) return;
      const t = +$("wi-hour").value, i = Z.indexOf(zone), avg = (R, k) => mean(R.p.map((p) => p[k])), nm = NAME[zone];
      $("wi-hour").style.setProperty("--p", (t / 23) * 100 + "%"); $("wi-clock").textContent = hf(t) + " UTC";
      const ch = Z.map((_, k) => avg(now, k) - avg(base, k));
      Lab.kpis($("wi-kpis"), Z.map((z, k) => ({ l: NAME[z], v: eur(avg(now, k)), d: Math.abs(ch[k]) < 0.05 ? "no change" : sign(ch[k]) + " €/MWh on the day" })));
      map(t);
      table("wi-table", ["Country", "Before", "After", "Change", "Highest hour"], Z.map((z, k) => row([NAME[z], num(avg(base, k), 0), num(avg(now, k), 0), sign(ch[k]), num(Math.max(...now.p.map((p) => p[k])), 0)], z === zone ? "on" : "").replace("<tr", `<tr data-z="${z}" style="cursor:pointer"`)));
      const ma = EM.mix(D, base, i, t), mb = EM.mix(D, now, i, t), df = [...new Set([...Object.keys(ma), ...Object.keys(mb)])].map((k) => [k, (mb[k] || 0) - (ma[k] || 0)]).filter((x) => Math.abs(x[1]) >= 0.05).sort((a, b) => b[1] - a[1]), top = Math.max(0.5, ...df.map((x) => Math.abs(x[1])));
      $("wi-fill-h").textContent = df.length ? `Change in supply, ${nm}, ${hf(t)}, GW` : `No change in supply in ${nm} at ${hf(t)}. Move a control or select a preset.`;
      $("wi-fill").innerHTML = df.map(([k, v]) => `<span>${k}</span><span class="track"><i style="left:${v < 0 ? 50 + (50 * v) / top : 50}%;width:${(50 * Math.abs(v)) / top}%;background:${c(v < 0 ? "--s2" : "--s1")}"></i></span><b>${sign(v)}</b>`).join("");
      $("wi-price-t").textContent = `Price by hour, ${nm}, €/MWh`;
      P.set([{ type: "line", x: H, y: base.p.map((p) => p[i]), color: c("--muted"), dash: [5, 4], name: "Before" }, { type: "line", x: H, y: now.p.map((p) => p[i]), color: c("--s1"), width: 2.4, name: "After" }, { type: "vline", x0: t, color: c("--axis") }], { xTickVals: xt() });
      legend("wi-price-l", [["Before", c("--muted"), 1], ["After", c("--s1"), 1]]);
      const hi = Math.max(200, now.p[t][i] * 1.25, base.p[t][i] * 1.25), ps = Array.from({ length: 90 }, (_, k) => -40 + ((hi + 40) * k) / 89), cv = (R) => { const B = R.B[t], f = Object.values(B.fix[i]).reduce((a, b) => a + b, 0); return ps.map((p) => EM.supply(D, B, i, p, R.pb[i])[0] + f); };
      const a = cv(base), b = cv(now), g = (R) => { const B = R.B[t]; return EM.supply(D, B, i, R.p[t][i], R.pb[i])[0] + Object.values(B.fix[i]).reduce((x, y) => x + y, 0); };
      C.set([{ type: "line", x: a, y: ps, color: c("--muted"), dash: [5, 4] }, { type: "line", x: b, y: ps, color: c("--s1"), width: 2.4 }, { type: "points", x: [g(base), g(now)], y: [base.p[t][i], now.p[t][i]], r: 5, alpha: 1, color: (k) => c(k ? "--s1" : "--muted"), tip: (k) => `${k ? "After" : "Before"}: ${eur([base, now][k].p[t][i])}, own plant ${g([base, now][k]).toFixed(1)} GW` }], { crosshair: false });
      legend("wi-curve-l", [["Before", c("--muted"), 1], ["After", c("--s1"), 1], ["Dot: price and output reached", c("--text")]]);
      const X = H.map((h) => { const m = EM.mix(D, now, i, h), o = {}; for (const k in m) { const q = k.startsWith("Imports") ? "Imports" : k === "Oil" || k === "Demand giving way" ? "Gas" : k; o[q] = (o[q] || 0) + m[k]; } return o; });
      const up = H.map(() => 0), dn = H.map(() => 0), used = SRC.filter(([k]) => X.some((x) => Math.abs(x[k] || 0) > 0.05)), L = [];
      for (const [k, col] of used) for (const [s, acc] of [[1, up], [-1, dn]]) { const v = X.map((x) => Math.max(0, s * (x[k] || 0)) * s); if (!v.some((q) => q)) continue; const lo = acc.slice(); v.forEach((q, h) => (acc[h] += q)); L.push({ type: "area", x: H, y: acc.slice(), y2: lo, color: c(col), alpha: 0.85 }); }
      L.push({ type: "vline", x0: t, color: c("--text") });
      M.set(L, { xTickVals: xt() });
      legend("wi-mix-l", used.map(([k, col]) => [k + (k === "Gas" ? " and oil" : k === "Imports" ? " (below zero: exports)" : ""), c(col)]));
    }
    pick(); Lab.onLock.push(paint);
  };

  // ---------------------------------------------------------------- method
  Lab.hooks.method = async () => {
    const [D, R] = await Promise.all([load("days"), load("results")]), w = R.score.whatif;
    $("me-lede").textContent = `Five supply stacks are solved together for every hour, with ${D.links.length} links between them and ${D.out.length} to other countries. The ${Object.keys(D.q).length} parameters start from engineering values and are fitted to two earlier years of prices.`;
    $("me-steps").innerHTML = [["1. Demand left for power stations", "Wind, solar, nuclear, run-of-river hydro and heat-led gas plant are taken off demand in each country."],
      ["2. Supply stack", "613 stations and station groups on the continent, and GB gas units, are grouped by efficiency. Cost is fuel plus carbon divided by efficiency."],
      ["3. Minimum running", "Part of the lignite and coal fleet stays on at low prices. French reactors reduce output when the price is low. Some wind and solar is switched off below zero."],
      ["4. Storage", "Pumped storage, reservoirs and batteries buy in cheap hours and sell in dear hours. The daily balance includes the energy lost in storage."],
      ["5. Cables and borders", "Power flows to the higher price. Each link has a capacity. GB cables use the availability declared by their operators. A small price gap is allowed before a link is full."],
      ["6. Prices", "Five prices are found together so that supply, imports and demand balance in every country. Prices rise further when spare capacity is low."]].map(([h, p]) => `<div class="card stepcard"><h3>${h}</h3><p>${p}</p></div>`).join("");
    const cases = (v) => table("me-cases", ["Change", ...Z.map((z) => NAME[z])], R.cases.map((x) => row([x.name, ...x[v].map((y) => sign(y))])));
    Lab.seg("me-season", cases); cases("year");
    table("me-real", ["Country", "Real", "95% range", "Model"], Z.map((z) => row([NAME[z], sign(w[z].real, 2), `${num(w[z].low, 2)} to ${num(w[z].high, 2)}`, sign(w[z].model, 2)])));
  };

  // ---------------------------------------------------------------- test
  const PL = { ...NAME, GB: "GB", CORE: "Germany and Belgium", ES: "Spain", IT: "Italy", CH: "Switzerland", AT: "Austria", DK_1: "Denmark West", DK: "Denmark", PL: "Poland", CZ: "Czechia", NO: "Norway", NO_2: "Norway", SE: "Sweden", IE: "Ireland" };
  const AB = (k) => `${PL[k.slice(0, 2)]} and ${PL[k.slice(2)] || k.slice(2)}`;
  Lab.hooks.test = async () => {
    const R = await load("results"), S = R.score, A = S.average, F = S.flows, K = R.checks, T = [["linked", "Linked model"], ["regression", "Regression"], ["trees", "Boosted trees"], ["cut", "Cables fixed"], ["gas_plant", "Gas plant only"]];
    $("te-lede").textContent = `The average error over the five countries is €${A.linked.toFixed(1)}/MWh. A regression on the same inputs gives €${A.regression.toFixed(1)}. The same model with each cable held at its average flow gives €${A.cut.toFixed(1)}. Demand, wind and fuel prices are the real values, so this tests the description of the market. It is not a forecast.`;
    const n = (v, dp = 2) => v.toFixed(dp), pr = (k) => Z.map((z) => S.prices[z].linked[k]), M = S.marks, ok = (k) => (M[k] ? "Met" : "Not met");
    table("te-marks", ["Mark set before the test", "Result", "Detail"], [
      ["Prices are explained in every country", "1 prices", `R² between ${n(Math.min(...pr("r2")))} and ${n(Math.max(...pr("r2")))}.`],
      ["Average error is below the regression", "2 regression", `€${n(A.linked, 1)} against €${n(A.regression, 1)}. The regression is better in the Netherlands and level in Belgium.`],
      ["Flows go the right way", "3 flows", `Hourly correlation for France to GB is ${n(F["France to GB"].corr)}. The direction is right in ${Math.round(F["France to GB"].right * 100)}% of hours.`],
      ["Linking the markets reduces the error", "4 links", `€${n(A.linked, 1)} linked and €${n(A.cut, 1)} with cables fixed.`],
      ["A French nuclear outage moves prices by a realistic amount", "5 what-if", `Model €${n(S.whatif.FR.model, 1)}/MWh for each GW in France, real €${n(S.whatif.FR.real, 1)}. The sign agrees in four of five countries and differs in GB. The first run reported this mark as failed because the sign of the model response was reversed in the check. The check was corrected and the model was not changed.`]].map(([a, k, t]) => `<tr><td class="nm">${a}</td><td>${ok(k)}</td><td class="why">${t}</td></tr>`));
    table("te-err", ["Country", ...T.map((t) => t[1]), "R², linked", "Bias, linked"], [...Z.map((z) => row([NAME[z], ...T.map(([k]) => n(S.prices[z][k].mae, 1)), n(S.prices[z].linked.r2), num(S.prices[z].linked.bias)])), row(["Average", ...T.map(([k]) => n(A[k], 1)), "", ""])]);
    $("te-err-n").textContent = "The model is too low on average in every country, mainly in 2026 after gas prices rose. The parameters used for 2025 are fitted on 2023-24 and those for 2026 on 2024-25.";
    let z = "GB"; $("te-zone").innerHTML = Z.map((k) => `<button data-v="${k}" class="${k === "GB" ? "on" : ""}">${NAME[k]}</button>`).join("");
    const ms = R.monthly.month.map((m) => Date.parse(m + "-15")), H = [...Array(24).keys()], line = (x, y, col, name, dash) => ({ type: "line", x, y, color: c(col), name, dash, width: 2.2 });
    const mo = new Plot("te-month", { xType: "time", yFmt: (v) => eur(v) }), ho = new Plot("te-hour", { xFmt: hf, tipHead: hf, yFmt: (v) => eur(v), xTickVals: [0, 6, 12, 18, 23] });
    const fl = new Plot("te-flowc", { xType: "time", yFmt: (v) => num(v) }), de = new Plot("te-de", { xType: "time", yFmt: (v) => v.toFixed(0) });
    const price = () => { const m = R.monthly[z], h = R.hour[z];
      mo.set([line(ms, m.real, "--s2", "Real"), line(ms, m.model, "--s1", "Linked model"), line(ms, m.cut, "--muted", "Cables fixed", [4, 4])]); ho.set([line(H, h.real, "--s2", "Real"), line(H, h.model, "--s1", "Linked model")]);
      legend("te-month-l", [["Real", c("--s2"), 1], ["Linked model", c("--s1"), 1], ["Cables fixed", c("--muted"), 1]]); legend("te-hour-l", [["Real", c("--s2"), 1], ["Linked model", c("--s1"), 1]]);
      table("te-level", ["Real price, " + NAME[z], "Hours", "Real", "Model"], Object.entries(K.levels[z]).map(([k, v]) => row([k, v.hours.toLocaleString("en-GB"), num(v.real, 0), num(v.model, 0)]))); };
    Lab.seg("te-zone", (v) => { z = v; price(); }); redraw(price);
    const fk = Object.keys(R.flows).filter((k) => k !== "month"), fm = (R.flows.month || R.monthly.month).map((m) => Date.parse(m + "-15"));
    $("te-flow").innerHTML = fk.map((k) => `<option>${k}</option>`).join("");
    const flow = () => { const f = R.flows[$("te-flow").value]; fl.set([line(fm, f.real, "--s2", "Real"), line(fm, f.model, "--s1", "Model")]); legend("te-flow-l", [["Real", c("--s2"), 1], ["Model", c("--s1"), 1]]); };
    $("te-flow").onchange = flow; redraw(flow);
    table("te-flowt", ["Border", "Correlation", "Right direction", "Model, GW", "Real, GW"], Object.entries(F).map(([k, f]) => row([k.startsWith("daily") ? AB(k.slice(6)) + ", daily" : k, n(f.corr), f.right ? Math.round(f.right * 100) + "%" : "", num(f.model, 2), num(f.real, 2)])));
    const O = await load("official"), ks = Object.keys(O);
    table("te-off", ["Country and fuel", "Model 2025", "Real 2025", "Correlation", "Model 2026", "Real 2026", "Correlation"], ks.map((k) => row([k, ...["2025", "2026"].flatMap((y) => { const v = O[k].years[y]; return [n(v.model, 1), n(v.real, 1), n(v.corr)]; })])));
    $("te-fuel").innerHTML = ks.map((k, i) => `<button data-v="${k}" class="${i ? "" : "on"}">${k}</button>`).join("");
    let fu = ks[0]; const ger = () => { const x = O[fu], t = x.month.map((m) => Date.parse(m + "-15")); de.set([line(t, x.real, "--s2", "Real"), line(t, x.model, "--s1", "Model")]); legend("te-de-l", [["Real, GW", c("--s2"), 1], ["Model, GW", c("--s1"), 1]]); };
    Lab.seg("te-fuel", (v) => { fu = v; ger(); }); redraw(ger);
  };

  // ---------------------------------------------------------------- stations
  Lab.hooks.stations = async () => {
    const D = await load("days"), v = D.days[2].v, one = (x) => (typeof x === "number" ? x : mean(x));
    const cost = (s) => (s[6][0] === "g" ? one(v.Fg) : s[6][0] === "c" ? one(v.Fc) : s[6][0] === "l" ? one(v.Fl) : one(v.Fo)) / s[5];
    const fuels = [...new Set(D.stations.map((s) => s[2]))].sort(), zs = Z.filter((z) => D.stations.some((s) => s[0] === z));
    $("st-zone").innerHTML = `<option value="">All</option>` + zs.map((z) => `<option value="${z}">${NAME[z]}</option>`).join(""); $("st-fuel").innerHTML = `<option value="">All</option>` + fuels.map((f) => `<option>${f}</option>`).join("");
    const draw = () => table("st-table", ["Station", "Country", "Fuel", "MW", "Built", "Efficiency", "Running cost, €/MWh"], D.stations.filter((s) => (!$("st-zone").value || s[0] === $("st-zone").value) && (!$("st-fuel").value || s[2] === $("st-fuel").value)).sort((a, b) => cost(a) - cost(b)).map((s) => row([s[1], NAME[s[0]], s[2], Math.round(s[3]).toLocaleString("en-GB"), s[4] ? Math.round(s[4]) : "", Math.round(s[5] * 100) + "%", cost(s).toFixed(0)])));
    $("st-zone").onchange = $("st-fuel").onchange = draw; draw();
  };

  // ---------------------------------------------------------------- limits
  Lab.hooks.limits = () => {
    const ul = (id, a) => ($(id).innerHTML = a.map((t) => `<li>${t}</li>`).join(""));
    ul("li-lim", ["The model describes prices from known demand, weather and availability. It does not forecast them.", "Prices are too low on average, by €5 to €13/MWh over the test. Prices above €250 are understated and negative prices are not low enough.",
      "The real exchange between the continental countries is set by a grid calculation that changes every hour. Fixed border capacities are used instead.", "Prices in Spain, Italy, Switzerland, Austria, Czechia, Poland, Scandinavia and Ireland are taken as given. They respond to gas and wind in the controls, but not to an outage in the five countries.",
      "Flows from France to Italy and Switzerland and from GB to Ireland are poorly described, with daily correlations between 0.20 and 0.28.", "Belgian and Dutch reactor availability comes from published outage dates. For Belgium it is within 0.2 GW of the official output on average in 2025 and 0.1 GW in 2026, but about 0.45 GW off in the fit years 2023 and 2024. Two Dutch return dates are approximate and Dutch output has not been checked.", "Dutch solar output is estimated from Belgian and German output. EU carbon is a quarterly average.",
      "Each station is always partly available. Real outages of single coal and gas stations on the continent are not included.", "Prices for 2025 and 2026 were already used in other parts of this project. The test is new to this model only.", "The temperature control uses 2.2 GW of extra demand for each degree in France, 0.8 GB, 0.6 Germany and 0.12 each in Belgium and the Netherlands. These are winter values."]);
    ul("li-src", ["Station list: powerplantmatching (PyPSA), CC BY 4.0, with corrections listed in the repository.", "French demand, generation and flows: RTE éCO2mix through ODRÉ, Licence Ouverte.", "German generation and flows: Bundesnetzagentur, SMARD.de, CC BY 4.0.", "Belgian generation, used for checking only: Elia open data, dataset ods201.", "Day-ahead prices, demand, wind and solar: ENTSO-E Transparency Platform, through public copies. Only averages and statistics are shown here.",
      "GB demand, generation, cable availability: Elexon and NESO, through the GB market model.", "Temperature: Open-Meteo archive, CC BY 4.0.", "Belgian and Dutch reactor outages: World Nuclear Association, Engie, EPZ and ANVS.", `Code, rules and results: <a href="https://github.com/bruno-crosbie/Power-strategies/tree/main/europe-model">europe-model</a>.`]);
  };
})();
