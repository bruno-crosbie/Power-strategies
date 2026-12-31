// Strategy adaptation page. All numbers come from data/study.json, written by adaptation/build.py.
(function () {
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const neg = (s) => String(s).replace("-", "−");
  const gbp = (v) => { const a = Math.abs(v); return (v < 0 ? "−£" : "£") + (a >= 1e6 ? (a / 1e6).toFixed(2) + "m" : a >= 1000 ? Math.round(a / 1000) + "k" : a.toFixed(a < 100 ? 1 : 0)); };
  const NP = (p) => (p < 0 ? "Infinite" : p.toLocaleString("en-GB"));
  const pc = (v) => neg(v.toLocaleString("en-GB", { minimumFractionDigits: Math.abs(v) < 100 ? 1 : 0, maximumFractionDigits: Math.abs(v) < 100 ? 1 : 0 })) + "%";
  let S, per = "later", T = 30, lam = 0, pi = 0, timer;

  $("theme").addEventListener("click", () => {
    const t = document.documentElement.dataset.theme === "light" ? "dark" : "light";
    document.documentElement.dataset.theme = t; try { localStorage.setItem("lab-theme", t); } catch (e) {}
  });

  // ---------------------------------------------------------------- small SVG line chart
  // series: {name, color, pts:[[x,y]], dash, dots}. xs/ys are functions 0..1; ticks are [value, label].
  function lines(el, o) {
    const W = Math.max(320, el.clientWidth), H = o.h || 270, m = { l: 48, r: o.right || 16, t: 14, b: 40 };
    const X = (v) => m.l + (W - m.l - m.r) * o.x(v), Y = (v) => m.t + (H - m.t - m.b) * (1 - (Math.max(o.y0, Math.min(o.y1, v)) - o.y0) / (o.y1 - o.y0));
    let s = `<svg width="${W}" height="${H}" role="img" aria-label="${esc(o.label)}">`;
    o.yt.forEach(([v, l]) => { s += `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(${v === 0 ? "--axis" : "--grid"})"/><text x="${m.l - 7}" y="${Y(v) + 4}" text-anchor="end" class="ax">${l}</text>`; });
    o.xt.forEach(([v, l]) => { s += `<text x="${X(v)}" y="${H - m.b + 17}" text-anchor="middle" class="ax">${l}</text>`; });
    s += `<text x="${(m.l + W - m.r) / 2}" y="${H - 5}" text-anchor="middle" class="ax">${o.xl}</text>`;
    (o.marks || []).forEach((k) => { s += `<line x1="${X(k[0])}" x2="${X(k[0])}" y1="${m.t}" y2="${H - m.b}" stroke="var(--faint)" stroke-dasharray="3 4"/><text x="${X(k[0]) + 5}" y="${m.t + 9}" class="ax">${k[1]}</text>`; });
    o.series.forEach((q) => {
      s += `<polyline fill="none" stroke="var(${q.color})" stroke-width="2" stroke-linejoin="round" ${q.dash ? 'stroke-dasharray="5 4"' : ""} points="${q.pts.map((p) => X(p[0]).toFixed(1) + "," + Y(p[1]).toFixed(1)).join(" ")}"/>`;
      if (q.dots) q.pts.forEach((p) => { s += `<circle cx="${X(p[0])}" cy="${Y(p[1])}" r="3.5" fill="var(${q.color})"/>`; });
    });
    if (o.cur != null) s += `<g><line x1="${X(o.cur)}" x2="${X(o.cur)}" y1="${m.t}" y2="${H - m.b}" stroke="var(--text)" opacity=".35"/>${o.series.filter((q) => !q.dash).map((q) => { const p = q.pts.find((p) => p[0] === o.cur); return p ? `<circle cx="${X(p[0])}" cy="${Y(p[1])}" r="6" fill="var(${q.color})" stroke="var(--panel)" stroke-width="2"/>` : ""; }).join("")}</g>`;
    s += `<rect class="hit" x="${m.l}" y="0" width="${W - m.l - m.r}" height="${H}" fill="transparent"/></svg>`;
    el.innerHTML = s;
    const all = [...new Set(o.series.flatMap((q) => q.pts.map((p) => p[0])))];
    const near = (e) => { const x = e.clientX - el.getBoundingClientRect().left; return all.reduce((b, v) => (Math.abs(X(v) - x) < Math.abs(X(b) - x) ? v : b)); };
    const hit = el.querySelector(".hit");
    hit.onmousemove = (e) => { const v = near(e); say(`<div class="h">${o.tx(v)}</div>` + o.series.map((q) => { const p = q.pts.find((p) => p[0] === v); return p ? `<div><i style="background:var(${q.color})"></i>${q.name}<b>${o.ty(p[1])}</b></div>` : ""; }).join(""), e); };
    hit.onmouseleave = hide; if (o.pick) hit.onclick = (e) => o.pick(near(e));
  }
  const legend = (id, L) => { $(id).innerHTML = L.map((q) => `<span><i class="ln" style="background:var(${q[1]})"></i>${q[0]}</span>`).join(""); };

  // ---------------------------------------------------------------- income
  function income() {
    const bars = (f, fmt, name) => { const v = S.income.map(f), mx = Math.max(...v); return `<div class="mb"><div class="mb-t">${name}</div><div class="mb-b">${S.income.map((r, i) => `<div class="col" data-tip="${r.year}: ${fmt(v[i])}"><span class="v">${fmt(v[i])}</span><div class="b" style="height:${Math.max(1, (118 * v[i]) / mx)}px"></div><span class="y">${r.year}</span></div>`).join("")}</div></div>`; };
    $("income").innerHTML = bars((r) => r.spread, (v) => "£" + v.toFixed(0), "Average gap between the two prices, £/MWh") + bars((r) => r.mwh, (v) => (v / 1000).toFixed(v < 1e4 ? 1 : 0) + "k", "Energy traded, MWh") + bars((r) => r.per_mwh, (v) => "£" + v.toFixed(1), "Profit for each MWh traded") + bars((r) => r.pnl, gbp, "Profit in the year");
  }

  // ---------------------------------------------------------------- updating
  function ageing() {
    const A = S.ageing.filter((r) => r.period === "later" && r.age <= 540);
    const q = [{ name: "Left frozen", color: "--s2", pts: A.map((r) => [r.age, r.r2]) }, { name: "Refitted every month", color: "--s1", pts: A.map((r) => [r.age, r.r2_fresh]) }];
    legend("age-l", q.map((s) => [s.name, s.color]));
    lines($("age"), { label: "Forecast skill by age of the model", series: q, x: (v) => v / 540, y0: -0.7, y1: 0.6, yt: [-0.6, -0.3, 0, 0.3, 0.6].map((v) => [v, neg(v.toFixed(1)) + "%"]), xt: [0, 90, 180, 270, 360, 450, 540].map((v) => [v, v]), xl: "Days since the model was last fitted", tx: (v) => v + " days old", ty: (v) => neg(v.toFixed(2)) + "%" });
  }
  function heat() {
    const W = [30, 90, 180, 365, 730, 9999], E = [1, 7, 30, 90, 180, 365, 0], nm = { 9999: "All history", 730: "2 years", 365: "1 year" }, en = { 1: "Daily", 7: "Weekly", 30: "Monthly", 90: "Quarterly", 180: "Half-yearly", 365: "Yearly", 0: "Never" };
    const mx = per === "early" ? 5.5 : 2;
    $("heat").innerHTML = `<div class="hm"><span></span>${E.map((e) => `<span class="hh">${en[e]}</span>`).join("")}` + W.map((w) => `<span class="hr">${nm[w] || w + " days"}</span>` + E.map((e) => { const r = S.grid.find((g) => g.window === w && g.every === e)[per], v = r.sharpe; return `<div class="hc" style="background:color-mix(in srgb, var(${v < 0 ? "--s2" : "--s1"}) ${Math.round(8 + 72 * Math.min(1, Math.abs(v) / mx))}%, var(--panel-2))" data-tip="Memory ${nm[w] || w + " days"}, refit ${en[e].toLowerCase()}: Sharpe ${neg(v.toFixed(2))}, profit ${gbp(r.pnl)}, largest fall ${gbp(r.dd)}">${neg(v.toFixed(1))}</div>`; }).join("")).join("") + "</div>";
    document.querySelectorAll("#per button").forEach((b) => { b.classList.toggle("on", b.dataset.v === per); b.setAttribute("aria-pressed", b.dataset.v === per); });
  }

  // ---------------------------------------------------------------- ways of adapting
  const WAYS = [["Memory", "What the model remembers", [["all", "Keep all history", "Never forget anything"], ["fade", "Fade old data", "Each day counts less as it ages, by half every 90 days"], ["average", "Mix short and long memories", "Average six models trained on 2 to 24 months"], ["similar", "Similar days", "Learn from the 180 past days most like today"]]],
    ["Model", "How the model moves", [["kalman", "Drifting weights", "Nudge every weight a little each day (Kalman filter)"], ["bias", "Correct recent bias", "Shift and rescale forecasts using the last 28 days"], ["alarm", "Alarm, then forget", "Drop old data when errors jump"]]],
    ["Choice", "Which model is trusted", [["vote", "Weighted vote", "Models that were recently accurate count for more"], ["leader", "Follow the leader", "Use only the model that was recently best"]]],
    ["Trade", "How a forecast becomes a position", [["scaled", "Scale to price swings", "Learn in units of recent volatility"], ["risk", "Constant risk", "Trade less when results swing more"], ["threshold", "Moving entry point", "Change how large a gap must be before trading"]]],
    ["All", "One from each group", [["combined", "Combined", "Mixed memories, bias correction, scaling and constant risk"]]]];
  function ways() {
    const b = S.ways.base, sg = (v, d) => { const t = v.toFixed(d); return +t === 0 ? (0).toFixed(d) : (v > 0 ? "+" : "") + neg(t); };
    const cell = (r) => { if (!r) return `<td class="muted">not a forecast change</td>`; const ok = r.early.t > 2 && r.later.t > 2, bad = r.early.t < -2 && r.later.t < -2; return `<td data-tip="t ${sg(r.early.t, 1)} in 2022–23 and ${sg(r.later.t, 1)} in 2024–26">${sg(r.early.err, 1)}% / ${sg(r.later.err, 1)}% ${ok ? '<span class="tag kept">better</span>' : bad ? '<span class="tag cut">worse</span>' : '<span class="tag no">unclear</span>'}</td>`; };
    $("ways").innerHTML = `<table class="t"><thead><tr><th>Way of adapting</th><th>Price gap error</th><th>Market price error</th><th>Trade's Sharpe ratio</th></tr></thead><tbody>` + WAYS.map((g) => `<tr class="grp"><td colspan="4">${g[0]}: ${g[1].toLowerCase()}</td></tr>` + g[2].map((m) => { const w = S.ways[m[0]]; return `<tr><td class="txt"><b>${m[1]}</b><br><span class="muted">${m[2]}</span></td>${cell(w.early.err == null ? null : w)}${cell(S.ways_price[m[0]])}<td>${w.early.sharpe.toFixed(1)} / ${neg(w.later.sharpe.toFixed(1))}</td></tr>`; }).join("")).join("") + `<tr class="grp"><td colspan="4">For comparison</td></tr><tr><td class="txt"><b>Baseline</b><br><span class="muted">Last 365 days, refitted weekly</span></td><td>0</td><td>0</td><td>${b.early.sharpe.toFixed(1)} / ${b.later.sharpe.toFixed(1)}</td></tr></tbody></table>`;
  }

  // ---------------------------------------------------------------- losses
  function losses() {
    const H = [[30, "1 month"], [90, "3 months"], [180, "6 months"], [365, "1 year"]];
    $("normal").innerHTML = `<table class="t"><thead><tr><th>True Sharpe ratio</th>${H.map((h) => `<th>${h[1]}</th>`).join("")}<th>Longest spell below peak</th></tr></thead><tbody>` + S.losses.normal.map((r) => `<tr><td>${r.sharpe}</td>${H.map((h) => { const v = r.lose[h[0]]; return `<td style="background:color-mix(in srgb, var(--s2) ${Math.round(v * 0.9)}%, transparent)">${v < 0.1 ? "<0.1" : v.toFixed(v < 10 ? 1 : 0)}%</td>`; }).join("")}<td>${r.under_med} months</td></tr>`).join("") + "</tbody></table>";
    const R = S.losses.rules.filter((r) => r.rule !== "none"), base = S.losses.rules[0].later.sharpe, X = (v) => (100 * v) / 1.1;
    $("rules").innerHTML = R.map((r) => `<div class="rl"><span class="nm">${r.name}</span><div class="trk" data-tip="${r.name}: Sharpe ${r.later.sharpe.toFixed(2)}, same pattern on random dates ${r.later.placebo_sharpe.toFixed(2)}, nothing done ${base.toFixed(2)}"><div class="z0" style="left:${X(base)}%"></div><div class="ln" style="left:${X(Math.min(r.later.sharpe, r.later.placebo_sharpe))}%;width:${X(Math.abs(r.later.sharpe - r.later.placebo_sharpe))}%"></div><div class="dot o" style="left:${X(r.later.placebo_sharpe)}%"></div><div class="dot" style="left:${X(r.later.sharpe)}%"></div></div><span class="vals">${gbp(r.later.pnl)}</span><span class="vals">${gbp(r.later.dd)}</span></div>`).join("") + `<div class="rl"><span class="nm muted">Do nothing</span><div class="axis">${[0, 0.25, 0.5, 0.75, 1].map((v) => `<span style="left:${X(v)}%">${v}</span>`).join("")}</div><span class="vals">${gbp(S.losses.rules[0].later.pnl)}</span><span class="vals">${gbp(S.losses.rules[0].later.dd)}</span></div>`;
    const mx = 12; $("detect").innerHTML = S.losses.detect.map((d, i) => `<div class="db"><div>${["Watch the daily profit", "Watch every half-hourly forecast"][i]}</div><div class="bar"><div style="width:${(100 * d.median_months) / mx}%"></div></div><b>${d.median_months} months</b></div>`).join("");
  }

  // ---------------------------------------------------------------- overfitting
  const LP = (p) => (p < 0 ? 1 : ((Math.log10(p) - 1) / 5) * 0.9);
  const models = () => S.overfit.filter((m) => m.T === T && m.lam === lam);
  function overfit() {
    const M = models(), N = T * 48, R = S.ridge[T];
    pi = Math.min(pi, M.length - 1); $("p").max = M.length - 1; $("p").value = pi; $("p").style.setProperty("--p", (100 * pi) / (M.length - 1) + "%");
    const c = M[pi], q = ["early", "later"].map((k, i) => ({ name: ["2022 to 2023", "2024 to 2026"][i], color: ["--s1", "--s2"][i], pts: M.map((m) => [m.P, m[k].r2]), dots: 1 }));
    legend("of-l", q.map((s) => [s.name, s.color]));
    const xt = [[10, "10"], [100, "100"], [1000, "1k"], [1e4, "10k"], [1e5, "100k"], [1e6, "1m"], [-1, "∞"]].filter((t) => t[0] < 0 || t[0] <= Math.max(...M.map((m) => m.P)));
    lines($("of"), { h: 330, label: "Forecast skill on unseen half-hours by number of parameters", series: q, x: LP, ...(lam ? { y0: -6, y1: 2, yt: [2, 0, -2, -4, -6].map((v) => [v, neg(v) + "%"]) } : { y0: -400, y1: 40, yt: [0, -100, -200, -300, -400].map((v) => [v, neg(v) + "%"]) }), xt, xl: "Number of parameters (log scale)" + (lam ? "" : ". Values below −400% are drawn at −400%."), marks: [[N, "as many parameters as data points"]], cur: c.P, tx: (v) => NP(v) + " parameters", ty: pc, pick: (v) => { stop(); pi = M.findIndex((m) => m.P === v); overfit(); } });
    const K = [["Parameters", NP(c.P), c.P < 0 ? "exact limit" : (c.P / N).toFixed(c.P / N < 1 ? 2 : 0) + " per data point"], ["Fit to training data", (100 * c.fit).toFixed(0) + "%", c.fit > 0.999 ? "every point memorised" : "of the variation"], ["Unseen skill 2022–23", pc(c.early.r2), "simple model " + pc(R.early.r2)], ["Unseen skill 2024–26", pc(c.later.r2), "simple model " + pc(R.later.r2)], ["Profit 2024–26", gbp(c.later.pnl), "simple model " + gbp(R.later.pnl)], ["Typical forecast size", "£" + Math.round(c.size).toLocaleString("en-GB"), "per MWh"]];
    $("of-k").innerHTML = K.map((k) => `<div class="kpi"><div class="l">${k[0]}</div><div class="v">${k[1]}</div><div class="d">${k[2]}</div></div>`).join("");
    const sm = S.sample, f = sm.pred[T + "_" + lam + "_" + c.P];
    legend("sm-l", [["Actual price gap", "--s3"], ["Forecast", "--s2"]]);
    lines($("sm"), { h: 330, label: "Forecast and actual price gap on unseen days", series: [{ name: "Actual price gap", color: "--s3", pts: sm.actual.map((v, i) => [i, v]) }, { name: "Forecast", color: "--s2", pts: f.map((v, i) => [i, v]) }], x: (v) => v / (sm.actual.length - 1), y0: -150, y1: 150, yt: [-150, -75, 0, 75, 150].map((v) => [v, neg(v)]), xt: sm.days.map((d, i) => [i * 48 + 24, d]), xl: "Imbalance price minus market price, £/MWh", tx: (i) => sm.days[Math.floor(i / 48)] + " " + String(Math.floor((i % 48) / 2)).padStart(2, "0") + (i % 2 ? ":30" : ":00") + " UTC", ty: (v) => "£" + neg(v.toFixed(0)) });
    $("p-v").textContent = NP(c.P);
    [["win", String(T)], ["pen", String(lam)]].forEach(([id, v]) => document.querySelectorAll(`#${id} button`).forEach((b) => { b.classList.toggle("on", b.dataset.v === v); b.setAttribute("aria-pressed", b.dataset.v === v); }));
  }
  function price() {
    const g = (l) => S.price.filter((m) => m.lam === l).map((m) => [m.P, m.later.r2]), q = [{ name: "No penalty", color: "--s2", pts: g(0), dots: 1 }, { name: "Small penalty", color: "--s1", pts: g(0.001), dots: 1 }];
    legend("pr-l", q.map((s) => [s.name, s.color]));
    lines($("pr"), { h: 300, label: "Skill at forecasting the market price by number of parameters", series: q, x: (p) => (p < 0 ? 1 : ((Math.log10(p) - 1) / 3.6) * 0.9), y0: -20, y1: 80, yt: [-20, 0, 20, 40, 60, 80].map((v) => [v, neg(v) + "%"]), xt: [[10, "10"], [100, "100"], [1000, "1k"], [1e4, "10k"], [-1, "∞"]], xl: "Number of parameters (log scale). Values below −20% are drawn at −20%.", marks: [[1440, "as many parameters as data points"]], tx: (v) => NP(v) + " parameters", ty: pc });
  }
  const stop = () => { clearInterval(timer); timer = 0; $("play").textContent = "Play"; };
  $("play").onclick = () => { if (timer) return stop(); if (pi >= models().length - 1) pi = 0; $("play").textContent = "Pause"; overfit(); timer = setInterval(() => { if (pi >= models().length - 1) return stop(); pi++; overfit(); }, 900); };
  $("p").oninput = (e) => { stop(); pi = +e.target.value; overfit(); };
  const seg = (id, f) => $(id).addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) { stop(); f(b.dataset.v); } });
  seg("per", (v) => { per = v; heat(); });
  const keep = (g) => { const P = models()[pi].P; g(); const j = models().findIndex((m) => m.P === P); pi = j < 0 ? models().length - 1 : j; overfit(); };
  seg("win", (v) => keep(() => { T = +v; })); seg("pen", (v) => keep(() => { lam = +v; }));

  // ---------------------------------------------------------------- tooltip
  const tip = document.body.appendChild(Object.assign(document.createElement("div"), { className: "tip" }));
  const hide = () => { tip.style.opacity = 0; };
  function say(h, e) { tip.innerHTML = h; tip.style.opacity = 1; tip.style.left = Math.max(4, Math.min(innerWidth - tip.offsetWidth - 8, e.clientX + 12)) + "px"; tip.style.top = Math.max(8, e.clientY - tip.offsetHeight - 10) + "px"; }
  document.addEventListener("mousemove", (e) => { const t = e.target.closest("[data-tip]"); if (t) say(esc(t.dataset.tip), e); else if (!e.target.closest(".hit")) hide(); });

  const draw = () => { income(); ageing(); heat(); ways(); losses(); overfit(); price(); };
  fetch("data/study.json").then((r) => r.json()).then((d) => { S = d; pi = models().findIndex((m) => m.P === T * 48); draw(); let w = innerWidth; addEventListener("resize", () => { if (innerWidth !== w) { w = innerWidth; draw(); } }); });
})();
