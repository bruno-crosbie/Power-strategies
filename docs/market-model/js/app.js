// Market model page: what-if tool, method, test results, station table.
(function () {
  const { $, load } = Lab, { Plot, gbp } = LabPlot, c = Lab.c;
  const SRC = [["nuclear", "Nuclear and hydro", "--muted"], ["wind", "Wind", "--s3"], ["biomass", "Biomass", "--s4"], ["gas", "Gas", "--s2"], ["imports", "Imports", "--s1"], ["storage", "Storage", "--s7"]];
  const day = (d) => new Date(d + "T12:00Z").toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
  const sign = (v, dp = 1) => (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v).toFixed(dp);
  const pound = (v, dp = 0) => (v < -0.005 ? "−£" : "£") + Math.abs(v).toFixed(dp);
  const sp = (v) => (v > 0 ? "+£" : v < 0 ? "−£" : "£") + Math.abs(v).toFixed(0);
  const legend = (id, items) => ($(id).innerHTML = items.map(([n, col, line]) => `<span><i class="${line ? "ln" : ""}" style="background:${col}"></i>${n}</span>`).join(""));
  const mean = (x) => x.reduce((a, b) => a + b, 0) / x.length;
  const redraw = (f) => { Lab.onLock.push(f); f(); };
  const table = (id, head, rows) => ($(id).innerHTML = `<thead><tr>${head.map((h) => `<th>${h}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody>`);

  // ---------------------------------------------------------------- what if
  Lab.hooks.overview = async () => {
    const D = await load("days"), days = D.days, last = days[days.length - 1];
    const recent = days.filter((d) => d.d >= days[days.length - 45].d).reverse(), older = days.filter((d) => !recent.includes(d)).reverse();
    const opt = (d) => `<option value="${d.d}">${day(d.d)}</option>`;
    $("wi-day").innerHTML = `<optgroup label="Latest">${recent.map(opt).join("")}</optgroup><optgroup label="Earlier examples">${older.map(opt).join("")}</optgroup>`;
    let d = last, base, now, hour = 17, timer = 0;
    const chosen = () => +$("wi-hour").value;
    const run = () => {
      const s = { wind: W.get(), demand: Dm.get(), nuclear: N.get(), gas: G.get(), neighbours: B.get(), cables: $("wi-fr").checked ? ["INTFR", "INTIFA2", "INTELEC"] : [], out: $("wi-out").value ? [$("wi-out").value] : [] };
      now = MM.clear(D, MM.scenario(D, d, s)); now.day = MM.scenario(D, d, s); paint();
    };
    const gw = (v) => (v === 0 ? "as forecast" : sign(v) + " GW");
    const W = Lab.slider("wi-wind", gw, run), Dm = Lab.slider("wi-demand", gw, run), N = Lab.slider("wi-nuclear", gw, run);
    const G = Lab.slider("wi-gas", (v) => (v === 0 ? `£${d.gas.toFixed(0)}/MWh` : `${sign(v, 0)}%, £${(d.gas * (1 + v / 100)).toFixed(0)}/MWh`), run);
    const B = Lab.slider("wi-nb", (v) => (v === 0 ? "as forecast" : sp(v)), run);
    const set = (o) => { [["wind", W], ["demand", Dm], ["nuclear", N], ["gas", G], ["nb", B]].forEach(([k, s]) => s.set(o[k] || 0)); $("wi-fr").checked = !!o.fr; $("wi-out").value = o.out || ""; run(); };
    const PRE = [["3 GW less wind", { wind: -3 }], ["Cold evening", { demand: 5 }], ["France cables out", { fr: 1 }], ["Gas up 50%", { gas: 50 }], ["Still and cold", { wind: -8, demand: 5 }]];
    $("wi-presets").innerHTML = PRE.map((p, i) => `<button class="btn small" data-i="${i}">${p[0]}</button>`).join("");
    $("wi-presets").onclick = (e) => { const b = e.target.closest("button"); if (b) set(PRE[+b.dataset.i][1]); };
    $("wi-reset").onclick = () => set({});
    $("wi-fr").onchange = $("wi-out").onchange = run;
    const pick = (v) => {
      d = days.find((x) => x.d === v); base = MM.clear(D, d);
      const cur = $("wi-out").value;
      $("wi-out").innerHTML = `<option value="">None</option>` + Object.entries(d.av).filter(([, m]) => m >= 250).sort((a, b) => b[1] - a[1]).map(([k, m]) => `<option value="${k}">${D.station[k]}, ${m} MW</option>`).join("");
      if (d.av[cur]) $("wi-out").value = cur;
      $("wi-hour").max = d.hr.length - 1;
      const have = d.da.some((x) => x != null);
      $("wi-src").textContent = (d.op ? "Wind and demand: system operator's forecast." : "Wind and demand: weather engine, issued 09:00 the day before.") + (have ? "" : " The auction result was not out when this was saved.");
      G.set(G.get()); run();
    };
    $("wi-day").onchange = (e) => pick(e.target.value);

    const hf = (t) => String(d.hr[t] ?? "").padStart(2, "0") + ":00";
    const ticks = () => d.hr.map((_, i) => i).filter((i) => i % (innerWidth < 700 ? 6 : 3) === 0);
    const P = new Plot("wi-price", { xFmt: hf, tipHead: (t) => hf(t), yFmt: (v) => pound(v), onClick: (n) => { $("wi-hour").value = n.i; hour = n.i; paint(); } });
    const C = new Plot("wi-curve", { yFmt: (v) => pound(v), xFmt: (v) => v.toFixed(0), tipHead: () => "At this price", pad: { l: 50, r: 12, t: 12, b: 28 } });
    const M = new Plot("wi-mix", { xFmt: hf, yFmt: (v) => v.toFixed(0), tipHead: hf });

    function paint() {
      if (!base || !now) return;
      hour = Math.min(chosen(), d.hr.length - 1);
      $("wi-hour").style.setProperty("--p", (hour / (d.hr.length - 1)) * 100 + "%");
      const x = d.hr.map((_, i) => i), a = mean(base.price), b = mean(now.price), pk = now.price.indexOf(Math.max(...now.price)), bp = Math.max(...base.price);
      const have = d.da.some((v) => v != null);
      Lab.kpis($("wi-kpis"), [
        { l: "Day average", v: pound(b), d: Math.abs(b - a) < 0.05 ? "no change" : `${sp(b - a)} from ${pound(a)}` },
        { l: "Dearest hour", v: pound(now.price[pk]), d: `${hf(pk)}, was ${pound(bp)}` },
        { l: `Price at ${hf(hour)}`, v: pound(now.price[hour]), d: `${sp(now.price[hour] - base.price[hour])} from ${pound(base.price[hour])}` },
        { l: "Real auction average", v: have ? pound(mean(d.da.filter((v) => v != null))) : "–", d: have ? `model without changes ${pound(a)}` : "not published yet" }]);
      const L = [{ type: "vline", x0: hour, color: c("--axis") },
        { type: "line", x, y: base.price, color: c("--muted"), width: 2, dash: [5, 4], name: "Model, no changes", tipFmt: (v) => pound(v, 1) },
        { type: "line", x, y: now.price, color: c("--s2"), width: 2.5, name: "Model, with changes", tipFmt: (v) => pound(v, 1) }];
      if (have) L.push({ type: "line", x, y: d.da, color: c("--s1"), width: 2, name: "Real auction price", tipFmt: (v) => pound(v, 1) });
      P.set(L, { xTickVals: ticks() });
      legend("wi-price-l", [["Model with changes", c("--s2"), 1], ["Model without changes", c("--muted"), 1], ...(have ? [["Real auction price", c("--s1"), 1]] : [])]);
      $("wi-clock").textContent = hf(hour);

      // supply curve
      const lo = Math.min(-20, base.p[hour] - 40, now.p[hour] - 40), hi = Math.max(base.p[hour], now.p[hour]) + 60, ps = Array.from({ length: 120 }, (_, i) => lo + ((hi - lo) * i) / 119);
      const cur = (dd, r) => ps.map((p) => MM.supply(D, dd, r.q, hour, p, r.pbar, r.dev[hour]).total);
      const s0 = cur(d, base), s1 = cur(now.day, now), n0 = base.need[hour], n1 = now.need[hour];
      C.set([{ type: "line", x: s0, y: ps, color: c("--muted"), dash: [5, 4], width: 2 }, { type: "line", x: s1, y: ps, color: c("--s2"), width: 2.5 },
        { type: "vline", x0: n1, color: c("--s1"), dash: [], width: 2 }, ...(Math.abs(n1 - n0) > 0.01 ? [{ type: "vline", x0: n0, color: c("--muted") }] : []),
        { type: "points", x: [n0, n1], y: [base.p[hour], now.p[hour]], r: 5, alpha: 1, color: (i) => (i ? c("--s2") : c("--muted")), tip: (i) => `<div class="tt-h">${i ? "With changes" : "No changes"}</div><div class="tt-r">Demand<b>${[n0, n1][i].toFixed(1)} GW</b></div><div class="tt-r">Price<b>${pound([base, now][i].p[hour], 1)}</b></div>` }],
        { xDomain: [Math.min(n0, n1) - 9, Math.max(n0, n1) + 7], yDomain: [lo, hi] });
      legend("wi-curve-l", [["Supply with changes", c("--s2"), 1], ["Supply without", c("--muted"), 1], ["Demand", c("--s1"), 1]]);

      // what fills the change
      const A = base.parts[hour], Z = now.parts[hour], ch = SRC.map(([k, n, col]) => [n, Z[k] - A[k], col]).filter((r) => Math.abs(r[1]) >= 0.02);
      const un = Object.keys(d.av).map((k) => [D.station[k], MM.unit(D, now.day, now.q, hour, now.p[hour], now.dev[hour], k).gw - MM.unit(D, d, base.q, hour, base.p[hour], base.dev[hour], k).gw]).filter((r) => Math.abs(r[1]) >= 0.02).sort((p, q) => Math.abs(q[1]) - Math.abs(p[1])).slice(0, 6);
      const bars = (rows) => { const m = Math.max(0.1, ...rows.map((r) => Math.abs(r[1]))); return `<div class="fill">` + rows.map(([n, v, col]) => `<span>${n}</span><span class="track"><i style="background:var(${col || "--s2"});${v > 0 ? "left:50%" : "right:50%"};width:${(Math.abs(v) / m) * 48}%"></i></span><b>${sign(v, 2)}</b>`).join("") + `</div>`; };
      $("wi-fill").innerHTML = ch.length ? bars(ch) + (un.length ? `<div class="fill-h">Gas stations that change most</div>` + bars(un) : `<div class="fill-h">No gas station changes by more than 0.02 GW in this hour.</div>`) : `<p class="note">No change from the base day in this hour.</p>`;

      // mix
      const up = x.map(() => 0), dn = x.map(() => 0), pos = SRC.map(() => []), tot = [];
      SRC.forEach(([k], j) => x.forEach((i) => { const v = now.parts[i][k]; const s = v >= 0 ? up : dn; pos[j].push([s[i], s[i] + v]); s[i] += v; }));
      M.set([{ type: "vline", x0: hour, color: c("--axis") }, { type: "custom", x, y: up, y2: dn, draw(g, p) {
        const w = Math.max(3, p.X(1) - p.X(0) - 2);
        SRC.forEach(([, , col], j) => { g.fillStyle = c(col); x.forEach((i) => { const [u, v] = pos[j][i], y = p.Y(Math.max(u, v)), h = Math.abs(p.Y(u) - p.Y(v)); if (h > 0.4) g.fillRect(p.X(i) - w / 2, y + (h > 3 ? 1 : 0), w, h - (h > 3 ? 1 : 0)); }); });
      } }, { type: "bar", x, y: up, alpha: 0, color: "#000", tip: (i) => `<div class="tt-h">${hf(i)}</div>` + SRC.map(([k, n, col]) => `<div class="tt-r"><span class="sw" style="background:var(${col})"></span>${n}<b>${now.parts[i][k].toFixed(1)}</b></div>`).join("") }],
        { xTickVals: ticks(), xDomain: [-0.6, x.length - 0.4] });
      legend("wi-mix-l", SRC.map(([, n, col]) => [n, c(col)]));
    }
    $("wi-hour").oninput = paint;
    const stop = () => { clearInterval(timer); timer = 0; $("wi-play").textContent = "▶ Play the day"; };
    $("wi-play").onclick = () => {
      if (timer) return stop();
      $("wi-play").textContent = "❚❚ Pause";
      if (chosen() >= d.hr.length - 1) $("wi-hour").value = 0;
      timer = setInterval(() => { if (chosen() >= d.hr.length - 1) return stop(); $("wi-hour").value = chosen() + 1; paint(); }, 450);
    };
    Lab.onLock.push(paint);
    pick(last.d);
  };

  // ---------------------------------------------------------------- method
  Lab.hooks.method = async () => {
    const R = await load("results");
    const steps = [["Demand and wind", "Hourly forecasts come from the weather engine. Demand already excludes rooftop and field solar. Nuclear follows the declared availability of each reactor."],
      ["Gas stations by cost", "Fuel cost is gas plus carbon divided by efficiency. The efficiency of each unit is inferred from the days it chose to run. Outages are taken from daily declarations."],
      ["Cables", "Ten cables to six neighbours. Each flows towards the higher price, up to its available capacity, and turns gradually around equal prices."],
      ["Storage", "Pumped storage and batteries buy below a balance price and sell above it. The balance price is solved each day so that energy out equals energy in after losses."],
      ["Low and negative prices", "Part of the wind fleet stops once the price is below zero, because its subsidy stops. More stops near −£55/MWh."],
      ["The price", "The price is raised until supply equals demand. A premium is added when little spare capacity is left. The output is a price and a volume for every source."]];
    $("me-steps").innerHTML = steps.map(([t, p], i) => `<div class="card stepcard"><span class="step">${i + 1}</span><b>${t}</b><p>${p}</p></div>`).join("");
    const f = R.checks.fill["one hour"], nm = { gas: "Gas", imports: "Imports", storage: "Storage", biomass: "Biomass" };
    table("me-fill", ["Source", "Real, GW", "Stack, GW"], Object.entries(f).map(([k, v]) => `<tr><td class="nm">${nm[k]}</td><td>${v.real.toFixed(2)}</td><td>${v.stack.toFixed(2)}</td></tr>`));
    const S = R.checks.surprise, x = S.map((_, i) => i), P = new Plot("me-sur", { yFmt: (v) => pound(v), xTickVals: x, xFmt: (i) => (innerWidth < 700 ? ["≤−3", "−2.5", "−1.5", "0", "1.5", "2.5", "≥3"][i] : S[i]?.bin ?? ""), xDomain: [-0.6, x.length - 0.4] });
    redraw(() => P.set([["model", "Stack", "--s2", -0.19], ["real", "Market index", "--s1", 0.19]].map(([k, n, col, off]) => ({ type: "bar", x, y: S.map((s) => s[k]), color: c(col), offset: off, frac: 0.36, tip: (i) => `<div class="tt-h">${S[i].bin}, ${S[i].hours.toLocaleString("en-GB")} hours</div><div class="tt-r">Stack<b>${pound(S[i].model, 1)}</b></div><div class="tt-r">Market index<b>${pound(S[i].real, 1)}</b></div><div class="tt-r">Index, median<b>${pound(S[i].real_median, 1)}</b></div>` }))));
    redraw(() => legend("me-sur-l", [["Stack", c("--s2")], ["Market index minus auction price", c("--s1")]]));
    const a = S[0], b = S[S.length - 1];
    $("me-sur-n").textContent = `The direction is right in every group beyond 1 GW. The stack understates the size: ${pound(a.model, 0)} against ${pound(a.real, 0)} when demand minus wind was 3 GW or more below forecast, and ${pound(b.model, 0)} against ${pound(b.real, 0)} when it was 3 GW or more above. What-if changes are therefore likely to be on the low side for a surprise close to delivery.`;
  };

  // ---------------------------------------------------------------- test
  Lab.hooks.test = async () => {
    const R = await load("results"), T = R.test, E = T.explain, F = T.forecast, tr = T.trade, I = T.imbalance;
    $("te-lede").textContent = `Five pass marks were written down before the test. Four were met and one was not. The trading pass is narrow: at a cost of £2/MWh the result is no longer distinguishable from luck, and at £3/MWh it is a loss.`;
    const pc = (v) => (v * 100).toFixed(0) + "%";
    const rows = [["Explains prices", 1, `R² ${E.stack.r2.toFixed(2)}. Error £${E.stack.mae.toFixed(2)}/MWh, ${pc(E.below_plain)} below a plain gas plant cost. Pass mark: 0.70 and 25%.`],
      ["Forecasts prices", 1, `Error £${F.stackL.mae.toFixed(2)}/MWh, against £${F.naive.mae.toFixed(2)} for the last known price and £${F.linear.mae.toFixed(2)} for a linear regression on the same inputs.`],
      ["Adds to machine learning", 1, `Boosted trees improve from £${F.trees.mae.toFixed(2)} to £${F.trees_stack.mae.toFixed(2)} when given the stack, ${(T.adds.lower_error * 100).toFixed(1)}% lower, t ${T.adds.t.toFixed(1)}. Pass mark: 2% and t 2.`],
      ["Trades at a profit", 1, `£${tr.gbp.toLocaleString("en-GB")} on 1 MW over two years, t ${tr.t.toFixed(1)}. £${tr.without_best5.toLocaleString("en-GB")} without the best five days. Pass mark: t 2. Below the t 3.2 used elsewhere in this project.`],
      ["Helps the imbalance model", 0, `No. The gain comes from a single day. Without the best day the result falls from £${I.without_less_best_day.toLocaleString("en-GB")} to −£${Math.abs(I.with_less_best_day).toLocaleString("en-GB")}.`]];
    table("te-marks", ["Mark", "Result", "Evidence"], rows.map(([n, ok, w]) => `<tr><td class="nm">${n}</td><td class="${ok ? "pos" : "neg"}">${ok ? "✓ Met" : "✕ Not met"}</td><td class="why">${w}</td></tr>`));
    const P = new Plot("te-price", { yFmt: (v) => pound(v) }); let v = "d";
    const dt = R.daily.d.map((d) => +new Date(d));
    const pp = () => {
      const w = v === "d" ? null : R.weeks[+v];
      P.o.tipHead = (t) => (w ? Lab.ukTime(t) : new Date(t).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }));
      P.set([{ type: "line", x: w ? w.t : dt, y: w ? w.mid : R.daily.real, color: c("--s1"), width: 1.8, name: "Market index", tipFmt: (z) => pound(z, 1) },
        { type: "line", x: w ? w.t : dt, y: w ? w.price : R.daily.model, color: c("--s2"), width: 1.8, name: "Model", tipFmt: (z) => pound(z, 1) }], { xType: "time" });
      legend("te-price-l", [["Market index", c("--s1"), 1], ["Model", c("--s2"), 1]]);
    };
    Lab.seg("te-view", (z) => { v = z; pp(); }); redraw(pp);
    const nm = { trees_stack: "Boosted trees with the stack", stackL: "Stack with level correction", stack: "Stack alone", trees: "Boosted trees", linear_lags: "Linear with past prices", linear: "Linear", naive: "Last known price" };
    table("te-fc", ["Forecast", "2025", "2026", "Both", "Tight hours"], Object.entries(nm).map(([k, n]) => `<tr><td class="nm">${n}</td><td>${T.forecast_by_year[k][2025].toFixed(2)}</td><td>${T.forecast_by_year[k][2026].toFixed(2)}</td><td><b>${F[k].mae.toFixed(2)}</b></td><td>${T.tight[k].toFixed(1)}</td></tr>`));
    const H = new Plot("te-hour", { xFmt: (h) => String(h).padStart(2, "0"), tipHead: (h) => String(h).padStart(2, "0") + ":00", yFmt: (z) => pound(z), xTickVals: [0, 3, 6, 9, 12, 15, 18, 21], yDomain: [0, 36] });
    redraw(() => { const hr = [...Array(24).keys()], k = [["naive", "Last known price", "--muted"], ["trees", "Boosted trees", "--s1"], ["trees_stack", "Trees with the stack", "--s2"]]; H.set(k.map(([a, n, col]) => ({ type: "line", x: hr, y: R.hours[a], color: c(col), name: n, tipFmt: (z) => pound(z, 1) }))); legend("te-hour-l", k.map(([, n, col]) => [n, c(col), 1])); });
    $("te-trade-p").textContent = `When the auction price is more than £${tr.threshold}/MWh away from the forecast, 1 MW is bought or sold in the auction and closed at the market index of the same hour. ${tr.mwh.toLocaleString("en-GB")} MWh were traded. Selling into high auction prices earned £${tr.sell.toLocaleString("en-GB")} of the £${tr.gbp.toLocaleString("en-GB")}. Trading exactly at the index is not guaranteed.`;
    const Q = new Plot("te-trade", { yFmt: (z) => gbp(z), xType: "time", pad: { l: 64, r: 14, t: 12, b: 28 } });
    redraw(() => Q.set([{ type: "line", x: R.trade.d.map((d) => +new Date(d)), y: R.trade.cum, color: c("--s2"), name: "Result", tipFmt: (z) => gbp(z) }]));
    table("te-cost", ["Cost, £/MWh", "Result", "t value"], [[1, tr], [2, tr.cost_2], [3, tr.cost_3]].map(([k, z]) => `<tr><td class="nm">${k}</td><td class="${Lab.cls(z.gbp)}">${gbp(z.gbp)}</td><td>${z.t.toFixed(1)}</td></tr>`).concat(`<tr><td class="nm">1, trees without the stack</td><td class="pos">${gbp(tr.without_stack.gbp)}</td><td>${tr.without_stack.t.toFixed(1)}</td></tr>`));
  };

  // ---------------------------------------------------------------- stations
  Lab.hooks.stations = async () => {
    const R = await load("results"), D = await load("days"), last = D.days[D.days.length - 1], q = MM.params(D, last.q);
    const paint = () => {
      const F = g.get() + 3.31 + 0.183 * k.get(), rows = R.units.map((u) => ({ ...u, cost: (F / u.eff) * q.heat + q.adder })), m = Math.max(...rows.map((r) => r.cost));
      table("st-table", ["Unit", "MW", "Efficiency", "Days run", "Running cost, £/MWh"], rows.map((r) => `<tr><td class="nm">${r.n}${r.f === "OCGT" ? " (open cycle)" : ""}</td><td>${r.mw}</td><td>${(r.eff * 100).toFixed(0)}%</td><td>${(r.run * 100).toFixed(0)}%</td><td style="text-align:left">${r.always ? "runs at any price" : `<span class="barcell" style="width:${(r.cost / m) * 110}px"></span>${r.cost.toFixed(0)}`}</td></tr>`));
    };
    const g = Lab.slider("st-gas", (v) => `£${v}/MWh`, () => paint()), k = Lab.slider("st-co2", (v) => `£${v}/t`, () => paint());
    g.set(Math.round(last.gas)); k.set(Math.round(last.carbon)); paint();
  };

  // ---------------------------------------------------------------- limits
  Lab.hooks.limits = () => {
    $("li-limits").innerHTML = ["2025 and 2026 prices had already been used in other studies in this project. The test is new to this model but not to the project.",
      "The test was scored twice. The first run used the average carbon price of the month in progress, which was not yet known. The second uses the last complete month. No result changed sides.",
      "Extreme prices are understated. On the tightest evenings of December 2024 the auction reached about £500/MWh and the forecast gave about £225.",
      "Prices abroad are held fixed when a slider is moved. In a real event they would move as well, so imports respond too much: 0.33 GW per GW in the stack against 0.26 in reality.",
      "The gas price is a daily average published by ONS about a week late. The latest days use the last published value.",
      "Efficiencies are inferred from behaviour. They include start-up costs, contracts and maintenance choices, so they are effective values and not nameplate values.",
      "One price is used for the whole country. Network constraints, plant start-up times and minimum run times are not modelled.",
      "Euro prices are converted at a fixed £0.86."].map((t) => `<li>${t}</li>`).join("");
  };
})();
