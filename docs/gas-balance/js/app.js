// UK gas balance page.
(function () {
  const { $, load } = Lab, { Plot } = LabPlot, c = Lab.c;
  const COL = { norway: "--s1", fields: "--muted", lng: "--s3", storage: "--s7", cont: "--s4", ldz: "--s2", power: "--s1", industry: "--muted", ireland: "--s3", export: "--s4", inject: "--s7" };
  const NM = { norway: "Norway (Langeled)", fields: "Other UK and Norwegian fields", lng: "LNG", storage: "Storage", cont: "Belgium and Netherlands", ldz: "Homes and businesses", power: "Power stations", industry: "Large industry", ireland: "Ireland", export: "To Belgium and Netherlands", inject: "Into storage" };
  const f0 = (v) => (v < -0.5 ? "−" : "") + Math.round(Math.abs(v)).toLocaleString("en-GB"), sg = (v, d = 0) => (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v).toFixed(d);
  const day = (d, o) => new Date(d + "T12:00Z").toLocaleDateString("en-GB", { timeZone: "UTC", day: "numeric", month: "short", year: "numeric", ...o });
  const ms = (d) => Date.parse(d + "T00:00Z");
  const legend = (id, items) => ($(id).innerHTML = items.map(([n, col, line]) => `<span><i class="${line ? "ln" : ""}" style="background:${c(col)}"></i>${n}</span>`).join(""));
  const table = (id, head, rows) => ($(id).innerHTML = `<thead><tr>${head.map((h) => `<th>${h}</th>`).join("")}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((x, i) => (i ? `<td>${x}</td>` : `<td class="nm">${x}</td>`)).join("")}</tr>`).join("")}</tbody>`);
  const redraw = (f) => { Lab.onLock.push(f); f(); };
  const dates = (a, n) => { const t = ms(a); return Array.from({ length: n }, (_, i) => t + i * 864e5); };

  // ------------------------------------------------------------------ what if
  Lab.hooks.overview = async () => {
    const [W, M] = await Promise.all([load("whatif"), load("map")]), K = W.k;
    let d, base, now;
    const last = W.days.filter((x) => x.g === 0).reverse(), old = W.days.filter((x) => x.g === 1);
    const opt = (x) => `<option value="${x.d}">${x.n ? x.n + ", " : ""}${day(x.d, x.n ? {} : { weekday: "short" })}</option>`;
    $("wi-day").innerHTML = `<optgroup label="Latest">${last.map(opt).join("")}</optgroup><optgroup label="Days worth seeing">${old.map(opt).join("")}</optgroup>`;
    const read = () => ({ temp: T.get(), wind: Wd.get(), nor: N.get(), ukcs: U.get(), tank: Tk.get(), store: S.get(), cont: $("wi-cont").checked });
    const run = () => { if (!d) return; base = GasBalance.solve(K, d); now = GasBalance.solve(K, d, read()); paint(); };
    const T = Lab.slider("wi-temp", (v) => (d ? `${(d.temp + v).toFixed(1)} °C${v ? ` (${sg(v, 1)})` : ""}` : ""), run);
    const Wd = Lab.slider("wi-wind", (v) => (d ? `${Math.max(0, d.wind + v).toFixed(1)} GW${v ? ` (${sg(v, 1)})` : ""}` : ""), run);
    const N = Lab.slider("wi-nor", (v) => (v ? `${v}%` : "as metered"), run), U = Lab.slider("wi-ukcs", (v) => (v ? `${sg(v)}%` : "as metered"), run);
    const Tk = Lab.slider("wi-tank", (v) => (d ? f0((d.tank * v) / 100) + " mcm" : ""), run), S = Lab.slider("wi-store", (v) => (d ? f0((d.stock * v) / 100) + " mcm" : ""), run);
    const set = (o) => { T.set(o.temp || 0); Wd.set(o.wind || 0); N.set(o.nor || 0); U.set(o.ukcs || 0); Tk.set(o.tank ?? 100); S.set(o.store ?? 100); $("wi-cont").checked = !!o.cont; run(); };
    const PRE = [["6 °C colder", { temp: -6 }], ["Wind drops 10 GW", { wind: -10 }], ["Langeled fails", { nor: -100 }], ["Storage nearly empty", { store: 15 }], ["All at once", { temp: -6, wind: -10, nor: -100, store: 15, cont: 1 }]];
    $("wi-presets").innerHTML = PRE.map((p, i) => `<button class="btn small" data-i="${i}">${p[0]}</button>`).join("");
    $("wi-presets").onclick = (e) => { const b = e.target.closest("button"); if (b) set(PRE[+b.dataset.i][1]); };
    $("wi-reset").onclick = () => set({}); $("wi-cont").onchange = run;
    const pick = (v) => { d = W.days.find((x) => x.d === v); $("wi-src").textContent = d.why || "Metered flows published by National Gas."; T.set(T.get()); Wd.set(Wd.get()); Tk.set(Tk.get()); S.set(S.get()); run(); };
    $("wi-day").onchange = (e) => pick(e.target.value);
    const SUP = ["fields", "norway", "lng", "storage", "cont"], DEM = ["ldz", "power", "industry", "ireland", "export", "inject"];
    const val = (r, k) => (k === "export" ? Math.max(0, -r.cont) : k === "inject" ? Math.max(0, -r.storage) : Math.max(0, r[k]));
    const P = new Plot("wi-stack", { crosshair: false, xDomain: [-0.5, 3.6], xTickVals: innerWidth < 500 ? [0, 1, 2.1, 3.1] : [0, 1, 2.1, 3.1], xFmt: (v) => ({ 0: "Supply", 1: "Changed", 2.1: "Demand", 3.1: "Changed" })[v], pad: { l: 42, r: 8, t: 12, b: 28 } });
    const [Mw, Mh] = [M.w, M.h];
    const ROUTE = { norway: ["norway_sea", "easington", 20], fields: ["north", "st_fergus", 0], fields2: ["sea", "bacton", 0], lng1: ["atlantic", "milford", 0], lng2: ["thames", "grain", 0], cont: ["zeebrugge", "bacton", 0], ireland: ["moffat", "ireland", 0], storage: ["cheshire", "mid", 0], storage2: ["aldbrough", "mid", 0] };
    Object.assign(M.at, { north: [350, 95], sea: [450, 400], atlantic: [95, 560], thames: [425, 590], mid: [305, 470] });
    const curve = (a, b, k) => { const [x, y] = M.at[a], [u, v] = M.at[b]; return `M${x} ${y}Q${(x + u) / 2 + (k || 0)} ${(y + v) / 2 - 18} ${u} ${v}`; };
    const line = (a, b, v, col, rev) => v < 0.5 ? "" : `<path class="flow" d="${rev ? curve(b, a) : curve(a, b)}" stroke="${c(col)}" stroke-width="${2 + v / 7}"/><path class="dash" d="${rev ? curve(b, a) : curve(a, b)}" stroke="${c(col)}" stroke-width="${Math.min(6, 2 + v / 25)}"/>`;
    const lab = (x, y, n, v, a = "start") => `<text x="${x}" y="${y}" text-anchor="${a}">${n}</text><text class="v" x="${x}" y="${y + 16}" text-anchor="${a}">${v}</text>`;
    function map(r) {
      const st = r.storage, fs = r.fields * d.split.st_fergus, fo = r.fields - fs, mh = r.lng * d.split.milford, gr = r.lng - mh;
      $("wi-map").innerHTML = `<svg viewBox="0 0 ${Mw} ${Mh}" role="img" aria-label="Map of gas flows">${Object.entries(M.land).map(([n, p]) => `<path class="land ${n === "United Kingdom" ? "gb" : ""}" d="${p}"/>`).join("")}` +
        line("norway_sea", "easington", r.norway, COL.norway) + line("north", "st_fergus", fs, COL.fields) + line("sea", "bacton", fo, COL.fields) + line("atlantic", "milford", mh, COL.lng) + line("thames", "grain", gr, COL.lng) +
        line("zeebrugge", "bacton", Math.abs(r.cont), COL.cont, r.cont < 0) + line("moffat", "ireland", r.ireland, COL.ireland) + line("cheshire", "mid", Math.abs(st) * 0.6, COL.storage, st < 0) + line("aldbrough", "mid", Math.abs(st) * 0.4, COL.storage, st < 0) +
        lab(535, 110, "Norway", f0(r.norway), "end") + lab(362, 78, "St Fergus", f0(fs)) + lab(535, 386, "Southern North Sea", f0(fo), "end") + lab(20, 575, "Milford Haven LNG", f0(mh)) + lab(400, 612, "Grain LNG", f0(gr)) +
        lab(535, 505, r.cont < -0.5 ? "To the continent" : "From the continent", f0(Math.abs(r.cont)), "end") + lab(60, 385, "To Ireland", f0(r.ireland)) + lab(215, 470, st < -0.5 ? "Into storage" : "From storage", f0(Math.abs(st)), "middle") + `</svg>`;
    }
    function paint() {
      const r = now, tight = r.spare < K.n1, v = $("wi-verdict");
      v.className = "callout " + (r.short ? "bad" : tight ? "warn" : "good");
      v.innerHTML = r.short ? `<b>Short of gas by ${f0(r.short)} million cubic metres.</b> Every source is at its limit. National Gas would have to call on emergency steps such as cutting large users.`
        : tight ? `<b>Tight.</b> Demand is met with ${f0(r.spare)} million cubic metres to spare. That is less than the largest single loss National Gas plans for (${K.n1}).`
        : `<b>Not short.</b> Demand is met with ${f0(r.spare)} million cubic metres a day to spare.`;
      Lab.kpis($("wi-kpis"), [
        { l: "Demand", v: f0(r.demand), d: `${sg(r.demand - base.demand)} on the day` }, { l: "Spare supply", v: r.short ? "0" : f0(r.spare), d: `was ${f0(base.spare)}`, cls: r.short || tight ? "neg" : "" },
        { l: "Storage lasts", v: r.days == null ? "filling" : r.days > 365 ? "over a year" : f0(r.days) + " days", d: "at this rate" },
        { l: "Gas price", v: "£" + r.gas.toFixed(0), d: `was £${d.gas.toFixed(0)} per MWh${d.gd ? ", price of " + day(d.gd, { year: undefined }) : ""}` },
        { l: "Gas cost of power", v: "£" + (r.gas / 0.49).toFixed(0), d: `was £${(d.gas / 0.49).toFixed(0)} per MWh` }]);
      const L = [];
      const col = (x, keys, r) => { let y = 0; for (const k of keys) { const v = val(r, k); if (v < 0.05) continue; const a = y; y += v; L.push({ type: "custom", skipDomain: true, k, x, a, b: y }); } return y; };
      const tops = [col(0, SUP, base), col(1, SUP, r), col(2.1, DEM, base), col(3.1, DEM, r)];
      P.set([{ type: "points", x: [0, 3.1], y: [0, Math.max(...tops) * 1.03], r: 0.01 }, ...L.map((b) => ({ type: "custom", skipDomain: true, draw: (g, p) => { const w = p.X(0.8) - p.X(0), x = p.X(b.x) - w / 2, y = p.Y(b.b), h = p.Y(b.a) - y; g.fillStyle = c(COL[b.k]); g.fillRect(x, y + 1, w, Math.max(1, h - 2)); if (h > 17) { g.fillStyle = "#fff"; g.font = "600 11px " + c("--sans"); g.textAlign = "center"; g.textBaseline = "middle"; g.fillText(f0(b.b - b.a), x + w / 2, y + h / 2); } } })),
        ...(r.short ? [{ type: "custom", skipDomain: true, draw: (g, p) => { const w = p.X(0.8) - p.X(0), y = p.Y(tops[1] + r.short), h = p.Y(tops[1]) - y; g.strokeStyle = c("--neg"); g.lineWidth = 2; g.setLineDash([4, 3]); g.strokeRect(p.X(1) - w / 2, y, w, h); g.setLineDash([]); } }] : [])]);
      const parts = ["lng", "storage", "cont"].map((k) => [NM[k], r[k] - base[k], COL[k]]).concat(r.short ? [["Not covered", r.short, "--neg"]] : []), mx = Math.max(5, ...parts.map((p) => Math.abs(p[1])));
      $("wi-fill").innerHTML = `<div class="fill">${parts.map(([n, v, k]) => `<span>${n}</span><span class="track"><i style="background:${c(k)};${v >= 0 ? "left:50%" : "right:50%"};width:${(Math.abs(v) / mx) * 50}%"></i></span><b>${sg(v)}</b>`).join("")}</div>`;
      map(r);
    }
    const lg = () => { legend("wi-map-l", [...SUP, "ldz", "power", "industry", "ireland"].slice(0, 5).map((k) => [NM[k], COL[k]])); if (now) paint(); };
    Lab.onLock.push(lg); pick(last[0].d); lg();
    const dl = document.createElement("div"); dl.className = "legend"; $("wi-stack").parentElement.after(dl);
    const dleg = () => (dl.innerHTML = "Demand: " + ["ldz", "power", "industry", "ireland", "export", "inject"].map((k) => `<span><i style="background:${c(COL[k])}"></i>${NM[k]}</span>`).join("")); redraw(dleg);
  };

  // ------------------------------------------------------------------ history
  Lab.hooks.history = async () => {
    const H = await load("history"), x = dates(H.start, H.n), P = new Plot("hi-chart", { xType: "time", pad: { l: 46, r: 12, t: 12, b: 28 } });
    $("hi-lede").textContent = H.lede;
    const roll = (a, n) => a.map((_, i) => { let s = 0, k = 0; for (let j = Math.max(0, i - n + 1); j <= i; j++) if (a[j] != null) { s += a[j]; k++; } return k ? s / k : null; });
    const SETS = { supply: ["fields", "norway", "lng", "storage", "cont"], demand: ["ldz", "power", "industry", "ireland", "export", "inject"] };
    const src = { ...H, storage: H.storage.map((v) => Math.max(0, v)), cont: H.cont.map((v) => Math.max(0, v)), export: H.cont.map((v) => Math.max(0, -v)), inject: H.storage.map((v) => Math.max(0, -v)) };
    const V = Lab.seg("hi-view", () => draw()), S = Lab.seg("hi-span", () => draw());
    function draw() {
      const keys = SETS[V.get()], from = S.get() === "5" ? 0 : H.n - 365, n = S.get() === "5" ? 7 : 1, xs = x.slice(from), L = [];
      let lo = xs.map(() => 0);
      for (const k of keys) { const y = roll(src[k], n).slice(from), hi = lo.map((v, i) => v + (y[i] || 0)); L.push({ type: "area", x: xs, y: hi, y2: lo, color: c(COL[k]), alpha: 0.85, name: NM[k], tip: true, val: y }); lo = hi; }
      P.set(L.map((l) => ({ ...l, name: null, tip: null })).concat(L.map((l) => ({ type: "line", x: xs, y: l.y, color: c("--panel"), width: 1, name: null }))).concat([{ type: "line", x: xs, y: lo, color: c("--text"), width: 1, alpha: 0.5, name: "Total" }]),
        { tipHead: (t) => day(new Date(t).toISOString().slice(0, 10)) + (n > 1 ? ", 7-day average" : "") });
      legend("hi-chart-l", keys.map((k) => [NM[k], COL[k]]));
    }
    redraw(draw);
    table("hi-table", ["", ...H.years.map((y) => y.name)], H.rows.map(([k, n]) => [n, ...H.years.map((y) => (y[k] == null ? "" : y[k].toFixed(1).replace("-", "−")))]));
    const sc = (id, xs, ys, col, un, ux) => { const Q = new Plot(id, { xFmt: (v) => v.toFixed(0) + ux, pad: { l: 42, r: 12, t: 12, b: 28 } }); redraw(() => Q.set([{ type: "points", x: xs, y: ys, color: c(col), r: 2.2, alpha: 0.4, tip: (i) => `<div class="tt-h">${day(new Date(x[i]).toISOString().slice(0, 10))}</div>${ys[i] == null ? "" : Math.round(ys[i])} mcm at ${xs[i].toFixed(1)}${ux}` }])); };
    sc("hi-heat", H.temp, H.ldz, COL.ldz, "", " °C"); sc("hi-power", H.wind, H.power, COL.power, "", " GW");
    $("hi-st-p").textContent = H.station_note;
    const mx = H.stations[0].y1;
    table("hi-stations", ["Station", "Last 12 months, mcm", "Share", "Year before", "Highest day, mcm", "Days running"], H.stations.map((s) => [s.n, `<i class="barcell" style="width:${(s.y1 / mx) * 90}px;background:${c(COL.power)}"></i>${f0(s.y1)}`, (100 * s.share).toFixed(1) + "%", s.y0 == null ? "" : f0(s.y0), s.max.toFixed(1), s.days]));
  };

  // ------------------------------------------------------------------ stocks
  Lab.hooks.stocks = async () => {
    const S = await load("stocks");
    $("sk-lede").textContent = S.lede;
    const P = new Plot("sk-years", { xTickVals: [0, 61, 122, 181, 242, 303], xFmt: (v) => ({ 0: "Oct", 61: "Dec", 122: "Feb", 181: "Apr", 242: "Jun", 303: "Aug" })[v], tipHead: (v) => new Date(Date.UTC(2023, 9, 1 + v)).toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" }) });
    const cols = ["--faint", "--s4", "--s3", "--s7", "--s1", "--s2"];
    redraw(() => { const Y = S.years.slice(-5), k = cols.slice(-Y.length); P.set(Y.map((y, i) => ({ type: "line", x: y.y.map((_, j) => j), y: y.y, color: c(k[i]), width: i === Y.length - 1 ? 3 : 1.7, name: y.n }))); legend("sk-years-l", Y.map((y, i) => [y.n, k[i], 1])); });
    const Q = new Plot("sk-tanks", { xType: "time" }), x = dates(S.tanks.start, S.tanks.sh.length), T = [["South Hook", "sh", "--s1"], ["Dragon", "dr", "--s2"], ["Isle of Grain", "gr", "--s3"]];
    redraw(() => { Q.set(T.map(([n, k, col]) => ({ type: "line", x, y: S.tanks[k], color: c(col), name: n, width: 1.8 }))); legend("sk-tanks-l", T.map(([n, , col]) => [n, col, 1])); });
    table("sk-sites", ["Site", "In store, mcm", "Most in last year", "Most it can send a day", "Days at full rate", "Sent out in last year"], S.sites.map((s) => [s.n, f0(s.now), f0(s.max), s.rate ? s.rate.toFixed(0) : "", s.rate && s.now > 0 ? (s.now / s.rate).toFixed(0) : "0", f0(s.out)]));
  };

  // ------------------------------------------------------------------ winter
  const fan = (P, x, q, col, extra = []) => P.set([{ type: "area", x, y: q.p95, y2: q.p05, color: c(col), alpha: 0.16 }, { type: "area", x, y: q.p75, y2: q.p25, color: c(col), alpha: 0.26 }, { type: "line", x, y: q.p95, color: c(col), width: 0.01, name: "One in 20 above" }, { type: "line", x, y: q.p50, color: c(col), name: "Middle" }, { type: "line", x, y: q.p05, color: c(col), width: 0.01, name: "One in 20 below" }, ...extra]);
  Lab.hooks.winter = async () => {
    const W = await load("winter"), n = W.now, x = n.days.map(ms), pc = (v) => (v === 0 ? "0%" : v < 0.001 ? "under 0.1%" : (100 * v).toFixed(v < 0.1 ? 1 : 0) + "%");
    $("wn-lede").textContent = W.lede;
    Lab.kpis($("wn-kpis"), W.kpis);
    const A = new Plot("wn-stock", { xType: "time" }), B = new Plot("wn-margin", { xType: "time" });
    $("wn-case").innerHTML = `<button data-v="" class="on">Now</button>` + Object.entries(W.cases).map(([k, v]) => `<button data-v="${k}">${v.short}</button>`).join("");
    const S = Lab.seg("wn-case", () => draw());
    function draw() { const k = S.get(), q = k ? W.cases[k].stock : n.stock; fan(A, x, q, "--s7"); fan(B, x, n.margin, "--s1", [{ type: "hline", y0: W.n1, color: c("--neg"), label: "Tight below this" }]);
      legend("wn-stock-l", [["Middle run", "--s7", 1], ["Half of runs, and 9 in 10 runs, shaded", "--s7"]]); legend("wn-margin-l", [["Middle run", "--s1", 1], [`Tight, ${W.n1}`, "--neg", 1]]); }
    redraw(draw);
    table("wn-cases", ["Case", "Shortage", "Tight day", "Tight days, average", "Storage below 270 mcm", "End of March storage"], [["As things stand", pc(n.p_short), pc(n.p_tight), n.tight_days.toFixed(1), pc(n.p_stock_low), f0(n.stock.p50.at(-1))], ...Object.values(W.cases).map((v) => [v.name, pc(v.p_short), pc(v.p_tight), v.tight_days.toFixed(1), pc(v.p_stock_low), f0(v.stock.p50.at(-1))])]);
    const Y = Object.keys(n.by_year).map(Number), P = new Plot("wn-years", { xFmt: (v) => String(Math.round(v)) });
    redraw(() => P.set([{ type: "bar", x: Y, y: Y.map((y) => n.by_year[y].low_margin), color: (v) => c(v < W.n1 ? "--neg" : "--s1"), tip: (i) => `<div class="tt-h">Weather of ${W.label[Y[i]]}</div>Lowest spare supply ${f0(n.by_year[Y[i]].low_margin)}<br>Highest demand ${f0(n.by_year[Y[i]].peak_demand)}` }, { type: "hline", y0: W.n1, color: c("--neg") }]));
    $("wn-check").innerHTML = W.check.map((k, i) => `<div class="card"><div class="mini-t">${k.winter}</div><div class="chart short"><canvas id="wn-c${i}" aria-label="Storage in ${k.winter}"></canvas></div><p class="note">${k.note}</p></div>`).join("");
    W.check.forEach((k, i) => { const Q = new Plot("wn-c" + i, { xType: "time", xTicks: 4, pad: { l: 46, r: 8, t: 10, b: 26 } }), t = k.days.map(ms); redraw(() => fan(Q, t, k.stock, "--s7", [{ type: "line", x: t, y: k.actual, color: c("--text"), width: 2, name: "What happened" }])); });
  };

  // ------------------------------------------------------------------ prices
  Lab.hooks.price = async () => {
    const R = await load("price");
    $("pr-lede").textContent = R.lede; $("pr-sur-n").textContent = R.note;
    const P = new Plot("pr-sur", { xTickVals: R.bins.map((_, i) => i), xFmt: (i) => (innerWidth < 700 ? ["<−20", "−15", "−5", "5", "15", ">20"][i] : R.bins[i]?.n) ?? "", yFmt: (v) => v.toFixed(1), barPad: 0.6 });
    redraw(() => P.set([{ type: "bar", x: R.bins.map((_, i) => i), y: R.bins.map((b) => b.v), color: c("--s2"), frac: 0.7, tip: (i) => `<div class="tt-h">${R.bins[i].t}</div>${sg(R.bins[i].v, 1)}% on average, ${R.bins[i].k} days` }]));
    $("pr-gap-n").textContent = R.gap_note;
    const G = new Plot("pr-gap", { xTickVals: R.gap.map((_, i) => i), xFmt: (i) => (innerWidth < 700 ? ["Out", "<10", "10–20", "20–30", "30–50", ">50"][i] : R.gap[i]?.n) ?? "", yFmt: (v) => v.toFixed(0), barPad: 0.6 });
    redraw(() => G.set([{ type: "bar", x: R.gap.map((_, i) => i), y: R.gap.map((b) => b.v), color: c("--s1"), frac: 0.7, tip: (i) => `<div class="tt-h">${R.gap[i].n}</div>${sg(R.gap[i].v, 1)}% on average, ${R.gap[i].k} days` }]));
    const Q = new Plot("pr-both", { xType: "time" }), x = R.week.d.map(ms);
    redraw(() => { Q.set([{ type: "line", x, y: R.week.power, color: c("--s1"), name: "Power" }, { type: "line", x, y: R.week.gas, color: c("--s2"), name: "Gas" }]); legend("pr-both-l", [["Power, market index", "--s1", 1], ["Gas, system average price", "--s2", 1]]); });
    $("pr-table").innerHTML = `<thead><tr><th>Question</th><th>Result</th></tr></thead><tbody>${R.table.map((r) => `<tr><td class="nm">${r[0]}</td><td class="why">${r[1]}</td></tr>`).join("")}</tbody>`;
  };

  // ------------------------------------------------------------------ test
  Lab.hooks.test = async () => {
    const T = await load("test");
    $("te-lede").textContent = T.lede;
    $("te-marks").innerHTML = `<thead><tr><th>Mark</th><th></th><th>Result</th></tr></thead><tbody>${T.marks.map((m) => `<tr><td class="nm">${m[0]}</td><td><span class="tag ${m[1] ? "kept" : "cut"}">${m[1] ? "Met" : "Not met"}</span></td><td class="why">${m[2]}</td></tr>`).join("")}</tbody>`;
    const x = dates(T.start, T.y.length), P = new Plot("te-chart", { xType: "time" }), V = Lab.seg("te-view", () => draw());
    function draw() { if (V.get() === "demand") { P.set([{ type: "line", x, y: T.y, color: c("--text"), width: 1.6, name: "Metered" }, { type: "line", x, y: T.own, color: c("--s2"), width: 1.6, name: "This model" }, { type: "line", x, y: T.ng, color: c("--s1"), width: 1.4, name: "National Gas" }]); legend("te-chart-l", [["Metered", "--text", 1], ["This model", "--s2", 1], ["National Gas", "--s1", 1]]); }
      else { P.set([{ type: "area", x, y: T.hi, y2: T.lo, color: c("--s2"), alpha: 0.2 }, { type: "line", x, y: T.call, color: c("--text"), width: 1.6, name: "Metered" }, { type: "line", x, y: T.callf, color: c("--s2"), width: 1.6, name: "This model" }]); legend("te-chart-l", [["Metered", "--text", 1], ["This model, with its 80% range", "--s2", 1]]); } }
    redraw(draw);
    table("te-parts", ["Part", "Average flow", "Model error", "Last known value", "Improvement"], T.parts.map((p) => [p.n, f0(p.mean), p.model.toFixed(1), p.last.toFixed(1), `<span class="${p.model < p.last ? "pos" : "neg"}">${sg(100 * (1 - p.model / p.last))}%</span>`]));
  };

  Lab.hooks.method = async () => {
    const T = await load("method");
    $("me-steps").innerHTML = T.steps.map((s, i) => `<div class="card stepcard"><h3><span class="step">${i + 1}</span>${s[0]}</h3><p>${s[1]}</p></div>`).join("");
    $("me-limits").innerHTML = T.limits.map((l) => `<li>${l}</li>`).join("");
  };
})();
