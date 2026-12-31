// GB power station profiles page. Uses ../lab/js/plot.js (LabPlot) and common.js (Lab).
(function () {
  const { Plot, gbp, fmtNum } = LabPlot, $ = Lab.$, c = Lab.c;
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (m) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[m]));
  const pct = (v, d = 0) => (v == null ? "–" : (v * 100).toFixed(d) + "%"), n1 = (v, d = 1) => (v == null ? "–" : v.toLocaleString("en-GB", { minimumFractionDigits: d, maximumFractionDigits: d }));
  const mil = (v) => (v == null ? "–" : (v < 0 ? "−£" : "£") + (Math.abs(v) >= 1000 ? (Math.abs(v) / 1000).toFixed(2) + "bn" : Math.abs(v).toFixed(Math.abs(v) < 10 ? 1 : 0) + "m"));
  const day = (d) => new Date(d + "T12:00Z").toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
  const leg = (id, items) => ($(id).innerHTML = items.map(([n, k, ln]) => `<span><i class="${ln ? "ln" : ""}" style="background:${c(k)}"></i>${n}</span>`).join(""));
  const redraw = (f) => { f(); Lab.onLock.push(f); };
  const table = (el, head, rows) => ($(el).innerHTML = `<thead><tr>${head.map((h) => `<th>${h}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody>`);
  const wn = (y) => `${y}-${String(y + 1).slice(2)}`;
  const row = (name, ...v) => `<div class="tt-r">${name}<b>${v.join(" ")}</b></div>`;

  // ---------------------------------------------------------------- overview
  Lab.hooks.overview = async () => {
    const [S, G, N] = await Promise.all([Lab.load("stations"), Lab.load("gas"), Lab.load("notices")]);
    const R = S.rows, tot = R.reduce((a, r) => a + r.off_m, 0), B = G.by_band;
    const hab = G.habit.reduce((a, h) => a + h[2], 0) / G.habit.length;
    $("ov-lede").textContent = `Profiles of ${R.length} stations and batteries, built from half-hourly public records from February 2019 to December 2026. Offers barely move until the national margin falls under 5 GW. Under 2.5 GW, the typical idle gas unit asks ${G.within.idle.p50[0].toFixed(0)} times its usual mark-up.`;
    Lab.kpis($("ov-k"), [{ l: "Stations and batteries", v: R.length, d: `${R.reduce((a, r) => a + r.units, 0)} units` }, { l: "Paid to run more", v: mil(tot), d: "accepted offers, 7.9 years" }, { l: "Top five gas stations", v: pct(G.conc.top5), d: `of ${mil(G.conc.total * 1000)} paid to gas` },
      { l: "Habit persistence", v: hab.toFixed(2), d: "rank correlation, winter to winter" }, { l: "Outage messages", v: fmtNum(N.messages), d: "since June 2017" }, { l: "Late returns", v: pct(N.late), d: `of ${N.outages.toLocaleString("en-GB")} unplanned outages` }]);
    const band = new Plot("ov-band", { xTickVals: [0, 1, 2, 3, 4, 5], xDomain: [-0.5, 5.5], xFmt: (i) => G.bands[i] ?? "", yFmt: (v) => v.toFixed(1) + "×", crosshair: false, pad: { l: 48, r: 14, t: 12, b: 28 } });
    let q = "within"; const W = G.within;
    const val = (k) => (q === "within" ? W[k].p50 : B[k][q]);
    const drawBand = () => { band.set([["idle", "--s4", -0.2], ["running", "--s1", 0.2]].map(([k, col, o]) => ({ type: "bar", x: [0, 1, 2, 3, 4, 5], y: val(k), offset: o, frac: 0.38, color: c(col), tip: (i) => `<div class="tt-h">Margin ${G.bands[i]} GW · ${Math.round(G.band_hours[i]).toLocaleString("en-GB")} h</div>` + row("Idle", val("idle")[i].toFixed(2) + "×") + row("Running", val("running")[i].toFixed(2) + "×") + (q === "within" ? row("Units, idle / running", W.idle.n[i] + " / " + W.running.n[i]) : "") })));
      $("ov-band-n").textContent = q === "within" ? "Each unit against its own usual mark-up when over 15 GW is spare. This separates a change in behaviour from a change in which units are left idle." : "Multiple of estimated running cost, all units pooled. Old, expensive units make up more of the idle group when margins are thin, so this view overstates the change in behaviour."; };
    redraw(() => { drawBand(); leg("ov-band-l", [["Unit idle", "--s4"], ["Unit already running", "--s1"]]); $("ov-band-l").innerHTML += `<span>Horizontal axis: national margin, GW</span>`; });
    Lab.seg("ov-q", (v) => { q = v; drawBand(); });
    const Y = G.paid_year, pp = new Plot("ov-paid", { xTickVals: Y.map((r) => r[0]), xFmt: (v) => v, yFmt: (v) => "£" + v.toFixed(0), tipHead: (v) => v });
    redraw(() => { pp.set([{ type: "line", x: Y.map((r) => r[0]), y: Y.map((r) => r[3]), color: c("--s2"), name: "Price paid", dots: 3 }, { type: "line", x: Y.map((r) => r[0]), y: Y.map((r) => r[4]), color: c("--s1"), name: "Running cost", dots: 3 }], { yDomain: [0, Math.max(...Y.map((r) => r[3])) * 1.08] }); leg("ov-paid-l", [["Price paid", "--s2", 1], ["Running cost", "--s1", 1]]); });
    table("ov-year", ["Year", "Paid", "TWh", "Over cost", "Network reasons", "Tight days"], Y.map((r) => `<tr><td>${r[0]}</td><td>${mil(r[1])}</td><td>${n1(r[2])}</td><td>${gbp(r[3] - r[4])}</td><td>${pct(r[5])}</td><td>${pct(r[6])}</td></tr>`));
    const top = [...R].sort((a, b) => b.off_m - a.off_m).slice(0, 15), mx = top[0].off_m;
    table("ov-top", ["Station", "Fuel", "MW", "Paid to run more", "£/MWh", "Paid by station to run less", "Behaviour"], top.map((r) => `<tr class="click" tabindex="0" data-st="${r.id}"><td class="nm">${esc(r.name)}<small>${esc(r.owner)}</small></td><td class="nm">${S.kinds[r.kind]}</td><td>${Math.round(r.mw)}</td><td><span class="barcell" style="width:${(90 * r.off_m) / mx}px"></span>${mil(r.off_m)}</td><td>${gbp((r.off_m * 1000) / r.off_gwh)}</td><td>${mil(-r.bid_m)}</td><td class="txt">${esc(r.text)}</td></tr>`));
    const pet = R.find((r) => r.id === "peterhead"), sea = R.find((r) => r.id === "seabank"), Lc = N.companies, T = N.test.unseen;
    const byLate = [...Lc].sort((a, b) => a.late - b.late), big = byLate.filter((r) => r.outages >= 100), lo = big[0], hi = big[big.length - 1];
    const F = [
      ["Offers jump below 5 GW", `Between 5 and 15 GW of margin, a unit's mark-up changes by about ${Math.round((W.idle.p50[2] - 1) * 100)}% or less. At 2.5 to 5 GW the typical idle unit asks ${Math.round((W.idle.p50[1] - 1) * 100)}% more than usual, and under 2.5 GW ${W.idle.p50[0].toFixed(1)}×. The last group covers only ${Math.round(G.band_hours[0])} hours and ${W.idle.n[0]} units.`],
      ["Habits persist", `Stations keep their rank. The correlation of tight-evening mark-ups from one winter to the next averages ${hab.toFixed(2)} over ${G.habit.length} pairs of winters. Part of this reflects lasting differences in age and start cost.`],
      ["Income is concentrated", `Five of ${G.conc.stations} gas stations received ${pct(G.conc.top5)} of the money. Seabank received ${mil(sea.off_m)}, at ${gbp((sea.off_m * 1000) / sea.off_gwh)}/MWh.`],
      ["Peterhead is mostly turned down", `Accepted bids cut ${n1(-pet.bid_gwh / 1000)} TWh from its schedule against ${n1(pet.twh * pet.years)} TWh generated. It paid ${mil(-pet.bid_m)} back for fuel not burnt, about ${gbp((pet.bid_m * 1000) / pet.bid_gwh)}/MWh.`],
      ["Local need also pays", `From 2023 about ${pct(Y.filter((r) => r[0] >= 2023).reduce((a, r) => a + r[1] * r[5], 0) / Y.filter((r) => r[0] >= 2023).reduce((a, r) => a + r[1], 0))} of offer income came from trades flagged as taken for network reasons, against ${pct(Y[2][5])} in 2021. On 8 December 2026 Grain and Damhead Creek were paid over £1,200/MWh with a margin of more than 10 GW.`],
      ["Return dates differ by company", `${lo.company} units returned late after ${pct(lo.late)} of outages and ${hi.company} after ${pct(hi.late)}. A company factor on its own did not improve the forecast on unseen outages. A tree model cut the average error by ${pct(1 - T.trees.log_error / T["one factor"].log_error)} but was worse for the typical outage.`]];
    $("ov-find").innerHTML = F.map(([a, b]) => `<div class="card find"><b>${a}</b><p>${b}</p></div>`).join("");
  };

  // ---------------------------------------------------------------- stations
  let kind = "CCGT", find = "", sortK = "off_m", dir = -1, current = null;
  const COLS = [["name", "Station", (r) => `${esc(r.name)}<small>${esc(r.owner)}</small>`], ["mw", "MW", (r) => Math.round(r.mw)], ["lf", "Load factor", (r) => pct(r.lf)], ["starts", "Starts a year", (r) => n1(r.starts, 0)], ["avail", "Winter availability", (r) => pct(r.avail)],
    ["trip_rate", "Trips per 1,000 h", (r) => n1(r.trip_rate, 2)], ["mu_run", "Offer / cost, running", (r) => (r.mu_run ? n1(r.mu_run) + "×" : "–")], ["mu_tight", "On tight evenings", (r) => (r.mu_tight ? n1(r.mu_tight) + "×" : "–")], ["off_m", "Paid to run more", (r) => mil(r.off_m)], ["bid_m", "Net from bids", (r) => mil(r.bid_m)]];
  async function list() {
    const S = await Lab.load("stations"), f = find.toLowerCase();
    const rows = S.rows.filter((r) => (f ? (r.name + " " + r.owner).toLowerCase().includes(f) : kind === "ALL" || r.kind === kind)).sort((a, b) => { const x = a[sortK], y = b[sortK]; if (x == null) return 1; if (y == null) return -1; return (x > y ? 1 : x < y ? -1 : 0) * dir; });
    $("st-tab").innerHTML = `<thead><tr>${COLS.map(([k, n]) => `<th class="sort ${k === sortK ? "act" : ""}" data-k="${k}">${n}${k === sortK ? (dir < 0 ? " ↓" : " ↑") : ""}</th>`).join("")}</tr></thead><tbody>${rows.map((r) => `<tr class="click ${r.id === current ? "on" : ""}" tabindex="0" data-st="${r.id}">${COLS.map(([k, , g]) => `<td class="${k === "name" ? "nm" : ""}">${g(r)}</td>`).join("")}</tr>`).join("") || `<tr><td class="nm">No station matches.</td></tr>`}</tbody>`;
  }
  Lab.hooks.stations = async () => {
    const S = await Lab.load("stations");
    $("st-kind").innerHTML = [...Object.entries(S.kinds), ["ALL", "All"]].map(([k, n]) => `<button data-v="${k}" class="${k === kind ? "on" : ""}">${n}</button>`).join("");
    $("st-kind").onclick = (e) => { const b = e.target.closest("button"); if (!b) return; kind = b.dataset.v; find = $("st-q").value = ""; $("st-kind").querySelectorAll("button").forEach((x) => x.classList.toggle("on", x === b)); list(); };
    $("st-q").oninput = (e) => { find = e.target.value.trim(); list(); };
    $("st-tab").addEventListener("click", (e) => { const h = e.target.closest("th.sort"); if (!h) return; if (sortK === h.dataset.k) dir = -dir; else { sortK = h.dataset.k; dir = sortK === "name" ? 1 : -1; } list(); });
    await list();
    if (!current) open("seabank", false);
  };
  let plots = [], openNo = 0;
  async function open(id, scroll = true) {
    const no = ++openNo, S = await Lab.load("stations"), r = S.rows.find((x) => x.id === id); if (!r) return;
    current = id; if (scroll && r.kind !== kind && kind !== "ALL") { kind = r.kind; document.querySelectorAll("#st-kind button").forEach((b) => b.classList.toggle("on", b.dataset.v === kind)); }
    list();
    const D = await Lab.load("s/" + id); if (no !== openNo) return;
    const gas = D.cost.some((v) => v != null) && r.mu_run != null, ix = D.months.map((_, i) => i), mf = (i) => { const m = D.months[Math.round(i)]; return m ? new Date(m + "-15").toLocaleDateString("en-GB", { month: "short", year: "2-digit" }) : ""; };
    const box = $("st-detail"), B = r.kind === "BATTERY";
    box.innerHTML = `<div class="st-h"><h1>${esc(r.name)}</h1><span class="muted">${S.kinds[r.kind]} · ${Math.round(r.mw)} MW · ${r.units} unit${r.units > 1 ? "s" : ""} · ${esc(r.owner)} · records ${r.first} to ${r.last}</span></div><p class="lede">${esc(r.text)}</p><div class="kpis" id="d-k"></div>
      <div class="grid g-2" style="margin-top:14px"><div class="card"><h3>Offer price${gas ? ", running cost" : ""} and market price, £/MWh</h3><div class="chart"><canvas id="d-off"></canvas></div><div class="legend" id="d-off-l"></div></div>
      <div class="card"><h3>${B ? "Average power" : "Load factor"} and availability by month</h3><div class="chart"><canvas id="d-lf"></canvas></div><div class="legend" id="d-lf-l"></div></div>
      <div class="card"><h3>${B ? "Net output" : "Output"} by hour and month, % of capacity</h3><div class="heatgrid" id="d-h"></div></div>
      <div class="card"><h3>Evening-peak offer by national margin${gas ? ", multiple of running cost" : ", £/MWh"}</h3><div class="chart"><canvas id="d-b"></canvas></div><p class="hint">Bar: median. Dot: 95th percentile, where it fits on the scale.</p></div>
      <div class="card"><h3>Balancing income by month, £m</h3><div class="chart"><canvas id="d-g"></canvas></div><div class="legend" id="d-g-l"></div></div>
      <div class="card"><h3>Highest-paid days</h3><div class="scroll"><table class="t" id="d-d"></table></div></div>
      <div class="card"><h3>By year</h3><div class="scroll"><table class="t" id="d-y"></table></div></div>
      <div class="card"><h3>Latest unplanned full outages</h3><div class="scroll"><table class="t" id="d-o"></table></div></div></div>`;
    Lab.onLock.splice(0, Lab.onLock.length, ...Lab.onLock.filter((f) => !plots.includes(f))); plots = [];
    const keep = (f) => { f(); plots.push(f); Lab.onLock.push(f); };
    Lab.kpis($("d-k"), [B ? { l: "Discharged a day", v: n1(r.cycles, 2), d: "MWh per MW" } : { l: "Load factor", v: pct(r.lf), d: `${n1(r.twh)} TWh a year` }, { l: "Starts a year", v: n1(r.starts, 0), d: `${n1(r.run_h, 0)} h average run` }, { l: "Winter availability", v: pct(r.avail), d: "declared limit" }, { l: "Trips", v: r.trips, d: r.trip_rate == null ? "since 2019" : `${n1(r.trip_rate, 2)} per 1,000 h` },
      { l: "Paid to run more", v: mil(r.off_m), d: r.off_gwh > 1 ? `${gbp((r.off_m * 1000) / r.off_gwh)}/MWh` : "" }, { l: "Network reasons", v: pct(r.so), d: "of that income" }, { l: "Net from bids", v: mil(r.bid_m), d: `${n1(-r.bid_gwh / 1000, 2)} TWh turned down` }]);
    const po = new Plot("d-off", { xFmt: mf, tipHead: mf, yFmt: (v) => "£" + fmtNum(v) }), cap = Math.max(...D.mid.filter(Number.isFinite), ...D.cost.filter((v) => gas && v != null)) * 5;
    keep(() => { po.set([{ type: "line", x: ix, y: D.offer, color: c("--s4"), name: "Offer, median" }, { type: "line", x: ix, y: D.bid, color: c("--s3"), name: "Bid, median" }, ...(gas ? [{ type: "line", x: ix, y: D.cost, color: c("--s1"), name: "Running cost" }] : []), { type: "line", x: ix, y: D.mid, color: c("--muted"), name: "Market index" }], { yDomain: [Math.max(-cap / 4, Math.min(0, ...D.bid.filter((v) => v != null))), Math.min(cap, Math.max(...D.offer.filter((v) => v != null), ...D.mid.filter((v) => v != null)) * 1.05)] }); leg("d-off-l", [["Offer to run more", "--s4", 1], ["Bid to run less", "--s3", 1], ...(gas ? [["Running cost", "--s1", 1]] : []), ["Market index", "--muted", 1]]); });
    const pl = new Plot("d-lf", { xFmt: mf, tipHead: mf, yFmt: (v) => Math.round(v * 100) + "%", yDomain: [0, 1.05] });
    keep(() => { pl.set([{ type: "line", x: ix, y: D.avail, color: c("--muted"), name: "Available" }, { type: "area", x: ix, y: D.lf.map((v) => v ?? 0), color: c("--s4") }, { type: "line", x: ix, y: D.lf, color: c("--s4"), name: B ? "Average discharge" : "Load factor" }]); leg("d-lf-l", [[B ? "Average discharge" : "Load factor", "--s4", 1], ["Available", "--muted", 1]]); });
    const M = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    keep(() => ($("d-h").innerHTML = `<div></div>${[...Array(24).keys()].map((h) => `<div>${h % 3 ? "" : h}</div>`).join("")}` + D.heat.map((q, m) => `<div>${M[m]}</div>` + q.map((v, h) => `<div title="${M[m]} ${String(h).padStart(2, "0")}:00: ${v == null ? "no data" : v.toFixed(0) + "%"}" style="background:${v == null ? "transparent" : `color-mix(in srgb, ${c(v < 0 ? "--s1" : "--s4")} ${Math.min(100, Math.abs(v) * (B || r.kind === "PS" ? 2.5 : 1.1)).toFixed(0)}%, var(--panel-2))`}"></div>`).join("")).join("")));
    const G = await Lab.load("gas"), md = D.bands.p50, ymax = Math.max(...md.filter((v) => v != null), 0.1) * 1.6, sf = gas ? (v) => n1(v) + "×" : (v) => gbp(v);
    if (no !== openNo) return;
    const pb = new Plot("d-b", { xTickVals: [0, 1, 2, 3, 4, 5], xDomain: [-0.5, 5.5], xFmt: (i) => G.bands[i] ?? "", yFmt: gas ? (v) => v.toFixed(1) + "×" : (v) => "£" + fmtNum(v), crosshair: false });
    const tip = (i) => `<div class="tt-h">Margin ${G.bands[i]} GW</div>` + row("Median", sf(md[i])) + row("Middle half", sf(D.bands.p25[i]) + " to " + sf(D.bands.p75[i])) + row("95th percentile", sf(D.bands.p95[i])) + row("Half-hours", D.bands.n[i].toLocaleString("en-GB"));
    keep(() => pb.set([{ type: "bar", x: [0, 1, 2, 3, 4, 5], y: md, frac: 0.6, color: c("--s4"), tip }, { type: "points", x: [0, 1, 2, 3, 4, 5], y: D.bands.p95.map((v) => (v <= ymax ? v : null)), r: 4, color: c("--s2"), alpha: 1 }], { yDomain: [0, ymax] }));
    const pg = new Plot("d-g", { xFmt: mf, yFmt: (v) => (v < 0 ? "−£" : "£") + fmtNum(Math.abs(v)) + "m", crosshair: false });
    const gt = (i) => `<div class="tt-h">${mf(i)}</div>` + row("Offers", mil(D.off_gbp[i])) + row("Bids", mil(D.bid_gbp[i]));
    keep(() => { pg.set([{ type: "bar", x: ix, y: D.off_gbp, color: c("--s2"), tip: gt }, { type: "bar", x: ix, y: D.bid_gbp, color: c("--s3"), tip: gt }]); leg("d-g-l", [["Paid to run more", "--s2"], ["Bids: below zero, the station pays", "--s3"]]); });
    table("d-d", ["Day", "Paid", "MWh", "£/MWh", "Lowest margin", "Top system price"], D.days.map((q) => `<tr><td>${day(q[0])}</td><td>${mil(q[1])}</td><td>${Math.round(q[2]).toLocaleString("en-GB")}</td><td>${gbp(q[3])}</td><td>${n1(q[4])} GW</td><td>${gbp(q[5])}</td></tr>`));
    table("d-y", ["Year", "TWh", "Starts", "Trips", "Offers", "GWh up", "Bids", "GWh down"], D.years.map((q) => `<tr><td>${q[0]}</td><td>${n1(q[1], 2)}</td><td>${q[2]}</td><td>${q[3]}</td><td>${mil(q[4])}</td><td>${n1(q[5], 0)}</td><td>${mil(q[6])}</td><td>${n1(-q[7], 0)}</td></tr>`));
    table("d-o", ["First notice", "Unit", "Stated", "Actual", "Cause"], D.outages.length ? D.outages.map((q) => `<tr><td>${q[1]}</td><td>${esc(q[0])}</td><td>${n1(q[2], 0)} h</td><td>${n1(q[3], 0)} h</td><td class="nm">${esc(q[4])}</td></tr>`) : [`<tr><td class="nm">None of 100 MW or more in the sample.</td></tr>`]);
    if (scroll) box.scrollIntoView({ behavior: "smooth", block: "start" });
  }
  const go = (e) => { const t = e.target.closest("[data-st]"); if (!t) return; const inTab = t.closest("#tab-stations"); if (!inTab) { current = t.dataset.st; Lab.show("stations"); } open(t.dataset.st); };
  document.addEventListener("click", go);
  document.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target.matches("tr[data-st]")) go(e); });

  // ---------------------------------------------------------------- replay
  Lab.hooks.days = async () => {
    const [D, G] = await Promise.all([Lab.load("days"), Lab.load("gas")]), keys = Object.keys(D);
    let k = keys[0], sp = 33, timer = null; const cv = $("dy-c"), g = cv.getContext("2d");
    $("dy-pick").innerHTML = keys.map((q, i) => `<button data-v="${q}" class="${i ? "" : "on"}">${D[q].label}</button>`).join("");
    const p = new Plot("dy-p", { xTickVals: [0, 6, 12, 18, 24], xDomain: [0, 24], xFmt: (h) => String(h % 24).padStart(2, "0") + ":00", tipHead: (h) => clock(h * 2 + 1), yFmt: (v) => "£" + fmtNum(v) });
    const clock = (s) => `${String(Math.floor((s - 1) / 2)).padStart(2, "0")}:${s % 2 ? "00" : "30"}`;
    function bars() {
      const d = D[k], R = d.rows, w = cv.parentElement.clientWidth; if (!w) return; const rh = 19, h = R.length * rh + 8, dpr = devicePixelRatio || 1, lab = w < 560 ? 122 : 170, right = w < 560 ? 62 : 150, W = w - lab - right, mx = Math.max(...R.map((r) => Math.max(...r[3], ...r[1])));
      cv.width = w * dpr; cv.height = h * dpr; cv.style.width = w + "px"; cv.style.height = h + "px"; g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, w, h); g.textBaseline = "middle"; g.font = "12px Inter, system-ui, sans-serif";
      R.forEach((r, i) => {
        const y = 4 + i * rh, x = (v) => (v / mx) * W, o = r[1][sp - 1], s = r[2][sp - 1], m = r[3][sp - 1], paid = r[4][sp - 1], ask = r[5][sp - 1];
        g.fillStyle = c(paid ? "--text" : "--muted"); g.textAlign = "right"; g.fillText(r[0].replace("Cottam Development Centre", "Cottam Dev."), lab - 8, y + rh / 2);
        g.strokeStyle = c("--border-2"); g.strokeRect(lab + 0.5, y + 3.5, x(m), rh - 7); g.fillStyle = c("--s1"); g.fillRect(lab, y + 3, x(Math.min(o, paid ? s : o)), rh - 6);
        if (paid && o > s) { g.fillStyle = c("--s2"); g.fillRect(lab + x(s), y + 3, x(o - s), rh - 6); }
        g.fillStyle = c("--text"); g.fillRect(lab + x(s) - 1, y + 1, 2, rh - 2);
        g.textAlign = "right"; g.fillStyle = c(paid ? "--s2" : "--faint"); g.font = "11px " + c("--mono"); g.fillText(paid ? "£" + fmtNum(paid) + (w < 560 ? "" : " paid") : ask && m - s > 10 ? (w < 560 ? "" : "asks ") + "£" + fmtNum(ask) : "", w - 4, y + rh / 2); g.font = "12px Inter, system-ui, sans-serif";
      });
    }
    function paint() {
      const d = D[k], i = sp - 1; $("dy-clock").textContent = `${d.label}, ${clock(sp)}`; $("dy-sp").value = sp; $("dy-sp").style.setProperty("--p", ((sp - 1) / 47) * 100 + "%");
      Lab.kpis($("dy-k"), [{ l: "System price", v: gbp(d.sip[i]), d: "£/MWh" }, { l: "Market index", v: gbp(d.mid[i]), d: "£/MWh" }, { l: "Margin, 1 h before", v: n1(d.margin[i]) + " GW" }, { l: d.niv[i] > 0 ? "System short" : "System long", v: Math.abs(Math.round(d.niv[i])) + " MWh" }, { l: "Paid this half-hour", v: gbp(d.rows.reduce((a, r) => a + r[4][i], 0) / 1000) + "k" }, { l: "Paid so far", v: mil(d.rows.reduce((a, r) => a + r[4].slice(0, sp).reduce((x, y) => x + y, 0), 0) / 1e6), d: `of ${mil(d.total)}` }]);
      bars(); const x = d.sip.map((_, j) => j / 2), top = Math.max(...d.sip, ...d.mid.filter((v) => v != null)), ms = Math.max(...d.margin);
      p.set([{ type: "line", x, y: d.sip, color: c("--s2"), name: "System price", stepped: true }, { type: "line", x, y: d.mid, color: c("--s1"), name: "Market index" }, { type: "line", x, y: d.margin.map((v) => (v / ms) * top), color: c("--s3"), dash: [4, 3], name: "Margin", tipFmt: (v) => n1((v / top) * ms) + " GW" }, { type: "vline", x0: i / 2, color: c("--text") }]);
    }
    const pick = () => { const R = D[k].rows.map((r) => [r[0], r[4].reduce((a, b) => a + b, 0)]).filter((r) => r[1] > 1000).sort((a, b) => b[1] - a[1]).slice(0, 9); table("dy-t", ["Station", "Paid", "Share"], R.map((r) => `<tr><td class="nm">${esc(r[0])}</td><td>${mil(r[1] / 1e6)}</td><td>${pct(r[1] / 1e6 / D[k].total)}</td></tr>`)); paint(); };
    const stop = () => { clearInterval(timer); timer = null; $("dy-play").textContent = "▶ Play"; };
    $("dy-play").onclick = () => { if (timer) return stop(); if (sp >= 48) sp = 0; $("dy-play").textContent = "❚❚ Pause"; timer = setInterval(() => { if (sp >= 48 || !$("tab-days").classList.contains("on")) return stop(); sp++; paint(); }, 350); };
    $("dy-sp").oninput = (e) => { stop(); sp = +e.target.value; paint(); };
    Lab.seg("dy-pick", (v) => { stop(); k = v; pick(); });
    leg("dy-l", [["System price", "--s2", 1], ["Market index", "--s1", 1], ["Margin, own scale", "--s3", 1]]);
    pick(); Lab.onLock.push(paint); window.addEventListener("resize", () => bars());
    table("dy-w", ["Winter", "Tight days", "Days with a station waiting", "Unit-days waiting", "Of which paid to run", "Paid to them"], G.tight.filter((r) => r[0] > 2018).map((r) => `<tr><td>${wn(r[0])}</td><td>${r[1]}</td><td>${pct(r[5])}</td><td>${r[2]}</td><td>${r[3]}</td><td>${mil(r[4])}</td></tr>`));
  };

  // ---------------------------------------------------------------- offer stack
  Lab.hooks.stack = async () => {
    const G = await Lab.load("gas"), S = Object.entries(G.stack), el = $("sk-band");
    el.innerHTML = G.bands.map((b, i) => `<option value="${i}" ${i === 1 ? "selected" : ""}>${b} GW</option>`).join("");
    const p = new Plot("sk-c", { yFmt: (v) => "£" + fmtNum(v), xFmt: (v) => (v / 1000).toFixed(0) + " GW", crosshair: false });
    const u = {};
    const draw = () => {
      const b = +el.value, f = u.gas.get() + 0.184 * (u.co2.get() + 18), need = u.mw.get();
      const R = S.map(([n, s]) => ({ n, mw: s.mw, cost: f / s.eff + 2.5, mu: s.mu[b] })).filter((r) => r.mu).map((r) => ({ ...r, px: r.mu * r.cost })).sort((a, z) => a.px - z.px); let x = 0; R.forEach((r) => { r.x0 = x; x += r.mw; r.x1 = x; });
      const m = R.find((r) => r.x1 >= need) || R[R.length - 1], top = Math.min(Math.max(...R.map((r) => r.px)), m.px * 3, 6000) * 1.05;
      Lab.kpis($("sk-k"), [{ l: "Next station", v: esc(m.n), d: `${m.mu.toFixed(1)}× running cost` }, { l: "Its usual offer", v: gbp(m.px), d: "£/MWh" }, { l: "Its running cost", v: gbp(m.cost), d: "£/MWh" }]);
      p.set([{ type: "points", x: R.map((r) => (r.x0 + r.x1) / 2), y: R.map((r) => Math.min(r.px, top)), r: 0.1, color: "transparent", tip: (i) => `<div class="tt-h">${esc(R[i].n)}</div>` + row("Offer", gbp(R[i].px)) + row("Running cost", gbp(R[i].cost)) + row("Size", Math.round(R[i].mw) + " MW") },
        { type: "custom", draw: (g, P) => { const z = P.Y(0); for (const r of R) { const a = P.X(r.x0), w = P.X(r.x1) - a - 1; g.fillStyle = c(r === m ? "--s2" : "--s4"); g.globalAlpha = r === m ? 1 : 0.55; g.fillRect(a, P.Y(Math.min(r.px, top)), w, z - P.Y(Math.min(r.px, top))); g.globalAlpha = 1; g.fillStyle = c("--s1"); g.fillRect(a, P.Y(r.cost) - 1, w, 2); } } },
        { type: "vline", x0: need, color: c("--text"), label: "needed" }], { xDomain: [0, x], yDomain: [0, top] });
    };
    u.gas = Lab.slider("sk-gas", (v) => `£${v}/MWh`, draw); u.co2 = Lab.slider("sk-co2", (v) => `£${v}/t`, draw); u.mw = Lab.slider("sk-mw", (v) => `${(v / 1000).toFixed(1)} GW`, draw);
    el.onchange = draw; leg("sk-l", [["Usual offer", "--s4"], ["Next station", "--s2"], ["Running cost", "--s1", 1]]); redraw(draw);
  };

  // ---------------------------------------------------------------- batteries
  Lab.hooks.batteries = async () => {
    const S = await Lab.load("stations"), R = S.rows.filter((r) => r.kind === "BATTERY" && r.charges && r.years > 0.4), K = R.filter((r) => r.skipped != null).sort((a, b) => a.skipped - b.skipped), med = (a) => a.sort((x, y) => x - y)[a.length >> 1];
    const ms = med(K.map((r) => r.skipped)), gap = (r) => r.dis_price - r.ch_price;
    $("ba-lede").textContent = `${R.length} battery sites and aggregated units with at least five months of records. The typical site discharges ${med(R.map((r) => r.cycles)).toFixed(1)} MWh per MW a day and captures a price gap of £${med(R.map(gap)).toFixed(0)}/MWh. When a battery was cheaper than the final system price, it was passed over in ${pct(ms)} of half-hours at the typical site.`;
    const a = new Plot("ba-sc", { xLabel: "MWh discharged per MW per day", yFmt: (v) => (v < 0 ? "−£" : "£") + Math.abs(v).toFixed(0), xDomain: [0, Math.max(...R.map((r) => r.cycles)) * 1.05], crosshair: false, onClick: (q) => { current = R[q.i].id; Lab.show("stations"); open(R[q.i].id); } });
    redraw(() => a.set([{ type: "points", x: R.map((r) => r.cycles), y: R.map(gap), r: (i) => 2 + Math.sqrt(R[i].mw) * 0.4, color: c("--s3"), alpha: 0.65, tip: (i) => `<div class="tt-h">${esc(R[i].name)} · ${esc(R[i].owner)}</div>` + row("Discharged a day", n1(R[i].cycles, 2) + " MWh/MW") + row("Price gap", gbp(gap(R[i]))) + row("Power", Math.round(R[i].mw) + " MW") }]));
    const b = new Plot("ba-sk", { yFmt: (v) => Math.round(v * 100) + "%", xFmt: () => "", crosshair: false, yDomain: [0, 1], xDomain: [-1, K.length] });
    redraw(() => b.set([{ type: "bar", x: K.map((_, i) => i), y: K.map((r) => r.skipped), frac: 0.8, color: c("--s3"), tip: (i) => `<div class="tt-h">${esc(K[i].name)}</div>` + row("Passed over", pct(K[i].skipped)) + row("Owner", esc(K[i].owner)) }, { type: "hline", y0: ms, label: "median" }]));
    table("ba-t", ["Site", "MW", "MWh/MW a day", "Discharge price", "Charge price", "Offer minus bid", "Passed over", "Paid to run more"], [...R].sort((x, y) => y.mw - x.mw).map((r) => `<tr class="click" tabindex="0" data-st="${r.id}"><td class="nm">${esc(r.name)}<small>${esc(r.owner)}</small></td><td>${Math.round(r.mw)}</td><td>${n1(r.cycles, 2)}</td><td>${gbp(r.dis_price)}</td><td>${gbp(r.ch_price)}</td><td>${gbp(r.spread)}</td><td>${pct(r.skipped)}</td><td>${mil(r.off_m)}</td></tr>`));
  };

  // ---------------------------------------------------------------- notices
  Lab.hooks.notices = async () => {
    const N = await Lab.load("notices"), C = [...N.companies].sort((a, b) => a.late - b.late), T = N.test, U = T.unseen;
    $("no-lede").textContent = `${N.messages.toLocaleString("en-GB")} messages published since June 2017 were read and joined to the limits and metered output of each unit from 2019. ${pct(N.late)} of unplanned full outages lasted clearly longer than first stated and ${pct(N.early)} clearly shorter.`;
    Lab.kpis($("no-k"), [{ l: "Outages scored", v: N.outages.toLocaleString("en-GB"), d: "unplanned, full, 100 MW+" }, { l: "Returned late", v: pct(N.late), d: "against first notice" }, { l: "Returned early", v: pct(N.early) }, { l: "Notice after a trip", v: Math.round(N.trips.median) + " min", d: `median of ${N.trips.found.toLocaleString("en-GB")} trips matched` }, { l: "Over an hour", v: pct(N.trips.over60), d: "of matched trips" }]);
    table("no-c", ["Company", "Outages", "Late", "Early", "Stated, median", "Actual, median", "Late by, median", "Notice after a trip"], C.map((r) => `<tr><td class="nm">${esc(r.company)}</td><td>${r.outages}</td><td><span class="barcell" style="width:${70 * r.late}px"></span>${pct(r.late)}</td><td>${pct(r.early)}</td><td>${n1(r.stated, 0)} h</td><td>${n1(r.actual, 0)} h</td><td>${r.late_by == null ? "–" : n1(r.late_by, 0) + " h"}</td><td>${r.found >= 15 ? (r.delay < 0 ? "before start" : Math.round(r.delay) + " min") : "–"}</td></tr>`));
    const Q = C.filter((r) => r.late1 != null && r.late2 != null), p = new Plot("no-p", { xFmt: (v) => Math.round(v * 100) + "%", yFmt: (v) => Math.round(v * 100) + "%", xDomain: [0, 1], yDomain: [0, 1], xLabel: "late, 2019 to 2022", crosshair: false });
    redraw(() => p.set([{ type: "custom", draw: (g, P) => { g.strokeStyle = c("--axis"); g.setLineDash([4, 4]); g.beginPath(); g.moveTo(P.X(0), P.Y(0)); g.lineTo(P.X(1), P.Y(1)); g.stroke(); g.setLineDash([]); g.font = "11px Inter, system-ui"; g.fillStyle = c("--muted"); g.textAlign = "left"; const put = []; for (const r of Q) if (r.outages > 400 || r.late1 > 0.7) { const tw = g.measureText(r.company).width, left = P.X(r.late1) + 12 + tw > P.X(1), x = P.X(r.late1) + (left ? -9 - tw : 10); let y = P.Y(r.late2) + 4; while (put.some((q) => Math.abs(q[1] - y) < 13 && x < q[0] + q[2] && q[0] < x + tw)) y += 13; put.push([x, y, tw]); g.fillText(r.company, x, y); } } },
      { type: "points", x: Q.map((r) => r.late1), y: Q.map((r) => r.late2), r: (i) => 3 + Math.sqrt(Q[i].outages) * 0.15, color: c("--s4"), alpha: 0.85, tip: (i) => `<div class="tt-h">${esc(Q[i].company)}</div>` + row("2019 to 2022", pct(Q[i].late1)) + row("2023 onward", pct(Q[i].late2)) + row("Outages", Q[i].outages) }]));
    table("no-ca", ["Cause", "Outages", "Late", "Stated", "Actual"], N.causes.map((r) => `<tr><td class="nm">${r[0]}</td><td>${r[1]}</td><td>${pct(r[2])}</td><td>${n1(r[3], 0)} h</td><td>${n1(r[4], 0)} h</td></tr>`));
    const g = 1 - U.trees.log_error / U["one factor"].log_error;
    $("no-ts").textContent = `Methods were fitted on ${T.n[0].toLocaleString("en-GB")} outages before 2023, chosen on ${T.n[1].toLocaleString("en-GB")} in 2023 and scored on ${T.n[2].toLocaleString("en-GB")} from January 2024 to September 2026. The tree model lowers the average log error by ${pct(g)} (t = ${U.trees.t_vs_one_factor}), mainly by limiting large misses. Its median miss is longer than that of the stated date. The company factor alone does not help. The stated date is therefore a sound default.`;
    const nm = { stated: "Stated return", "one factor": "Stated × factor for its length", "company factor": "With company factor", trees: "Boosted trees" };
    table("no-t", ["Forecast", "Average log error", "Median miss", "Within 25%", "t against one factor"], Object.entries(U).map(([k, v]) => `<tr class="${k === "trees" ? "on" : ""}"><td class="nm">${nm[k]}</td><td>${v.log_error.toFixed(3)}</td><td>${n1(v.median_hours)} h</td><td>${pct(v.within_25pct)}</td><td>${v.t_vs_one_factor == null ? "–" : v.t_vs_one_factor.toFixed(2)}</td></tr>`));
    const S = await Lab.load("stations"), id = Object.fromEntries(S.rows.map((r) => [r.name, r.id]));
    table("no-s", ["Station", "Company", "Outages", "Late", "Actual / stated, median", "Actual, median"], N.stations.map((r) => `<tr class="click" tabindex="0" data-st="${id[r[0]] || ""}"><td class="nm">${esc(r[0])}</td><td class="nm">${esc(r[1])}</td><td>${r[2]}</td><td>${pct(r[3])}</td><td>${n1(r[4], 2)}</td><td>${n1(r[5], 0)} h</td></tr>`));
  };
  Lab.hooks.method = async () => { const G = await Lab.load("gas"), s = G.sens; $("me-sens").textContent = `With efficiency 3 points lower or higher, the median idle offer with 2.5 to 5 GW spare is ${s["-0.03"].idle_tight.toFixed(1)}× or ${s["0.03"].idle_tight.toFixed(1)}× running cost, against ${s["0"].idle_tight.toFixed(1)}× in the main case.`; };
})();
