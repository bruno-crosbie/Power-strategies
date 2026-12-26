// GB Weather Engine page. All numbers come from data/latest.json (live), data/summary.json and data/replay.json (backtest).
(function () {
  const { $, c, alpha, kpis } = Lab, { Plot } = LabPlot;
  const N = { wind: "Wind", solar: "Solar", demand: "Demand", residual: "Residual demand" }, T = ["wind", "solar", "demand", "residual"];
  const int = (v) => (v == null || !isFinite(v) ? "–" : Math.round(v).toLocaleString("en-GB").replace("-", "−"));
  const pc = (v, d = 0) => (v == null ? "–" : (v * 100).toFixed(d) + "%"), gw = (v) => (v / 1000).toFixed(0) + " GW";
  const hm = (t) => new Date(t).toLocaleString("en-GB", { timeZone: "Europe/London", weekday: "short", hour: "2-digit", minute: "2-digit" });
  const full = (t) => new Date(t).toLocaleString("en-GB", { timeZone: "Europe/London", weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  const dm = (s) => new Date(s).toLocaleDateString("en-GB", { day: "numeric", month: "long" });
  const redraw = [], plots = {};
  Lab.onLock.push(() => redraw.forEach((f) => f()));
  const plot = (id, o) => (plots[id] ||= new Plot(id, o));
  const seg = (id, v, f) => { let cur = v; Lab.seg(id, (x) => { cur = x; f(); }); return () => cur; };
  const ticks = (x, h) => x.filter((t) => +Lab.ukHM(t).slice(0, 2) % h === 0 && Lab.ukHM(t).slice(3) === "00");
  const mix = (a, b, f) => { const p = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)), A = p(a), B = p(b); return `rgb(${A.map((v, i) => Math.round(v + (B[i] - v) * f)).join()})`; };
  const light = () => document.documentElement.dataset.theme === "light";
  const seq = (f) => mix(light() ? "#e3eefb" : "#1b2b3f", light() ? "#0f4f9e" : "#7fbaf7", Math.max(0, Math.min(1, f)));
  const div = (f) => (f >= 0 ? mix(light() ? "#eceef1" : "#232934", light() ? "#c4511a" : "#e76624", Math.min(1, f)) : mix(light() ? "#eceef1" : "#232934", light() ? "#1d63b3" : "#338ced", Math.min(1, -f)));
  const ink = (f) => (light() ? (f > 0.55 ? "#fff" : "#16191d") : f > 0.6 ? "#0b0d11" : "#e8ebf0");
  const band = (x, lo, hi, a) => { const k = x.map((_, i) => i).filter((i) => lo[i] != null && hi[i] != null); return { type: "area", x: k.map((i) => x[i]), y: k.map((i) => hi[i]), y2: k.map((i) => lo[i]), color: c("--s1"), alpha: a }; };
  const fail = (id, e) => { $(id).textContent = "The data for this section could not be loaded."; console.error(e); };

  // ---------------------------------------------------------------- live forecast
  Lab.hooks.overview = async () => {
    let L; try { L = await Lab.load("latest"); } catch (e) { return fail("fc-lede", e); }
    const main = plot("fc-chart", { yFmt: gw, xFmt: (t) => new Date(t).toLocaleString("en-GB", { timeZone: "Europe/London", weekday: "short", hour: "2-digit" }), tipHead: full, padBottom: true, xTicks: 8 });
    const conf = plot("fc-conf", { yDomain: [0, 100], yTicks: 3, xFmt: (t) => new Date(t).toLocaleString("en-GB", { timeZone: "Europe/London", weekday: "short", hour: "2-digit" }), xTicks: 8 });
    const now = Date.parse(L.made), age = (Date.now() - now) / 36e5;
    $("fc-lede").textContent = `Made ${full(now)} UK time from the ECMWF ensemble of ${dm(L.runs.ens)}, the US ensemble of ${dm(L.runs.gefs)}, ${L.version === 2 ? `the Met Office 2 km model of ${dm(L.runs.ukv)}, three more model runs` : "two single model runs"} and the system operator's own forecast (NESO). The operator's forecast is what the market sees for free. The engine corrects it and states how sure it is.` + (age > 14 ? ` This forecast is ${Math.round(age)} hours old.` : "");
    const get = seg("fc-target", "residual", draw);
    redraw.push(draw);
    function draw() {
      const n = get(), d = L.targets[n], x = d.t.map(Date.parse), last = Lab.ukDay(x[x.length - 1]);
      const tm = x.map((_, i) => i).filter((i) => Lab.ukDay(x[i]) === last && d.p[i] != null && (n !== "solar" || d.op[i] > 100));
      const fut = x.map((_, i) => i).filter((i) => x[i] >= now && d.p[i] != null);
      const avg = (k, ii = tm) => { const v = ii.map((i) => d[k][i]).filter((z) => z != null); return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null; };
      const gap = avg("p") - avg("op"), hi = fut.filter((i) => d.op_big[i] > 0.4).length;
      $("fc-title").textContent = `${N[n]}, MW`;
      kpis($("fc-kpis"), [
        { l: "Tomorrow, engine", v: int(avg("p")), d: tm.length ? `MW average, ${last}` : "not made yet" },
        { l: "Against operator", v: tm.length ? (gap >= 0 ? "+" : "−") + int(Math.abs(gap)) : "–", d: "MW, engine minus operator" },
        { l: "Expected miss", v: int(avg("miss")), d: "MW, tomorrow" },
        { l: "Confidence", v: int(avg("conf")), d: "0 to 100, tomorrow" },
        { l: "Chance operator too high", v: pc(avg("op_high")), d: "average of tomorrow's hours" },
        { l: "Hours at risk", v: hi, d: `over 40% chance of a miss above ${d.big.toLocaleString()} MW` }]);
      main.o.xTickVals = conf.o.xTickVals = ticks(x, innerWidth < 700 ? 24 : 12);
      main.set([band(x, d.q10, d.q90, 0.2), band(x, d.q25, d.q75, 0.28), { type: "line", x, y: d.op, color: c("--s2"), name: "Operator" }, { type: "line", x, y: d.p, color: c("--s1"), width: 2.4, name: "Engine", tip: (i) => `<div class="tt-r">80% range<b>${int(d.q10[i])} to ${int(d.q90[i])}</b></div><div class="tt-r">Confidence<b>${int(d.conf[i])}</b></div>` },
        { type: "line", x, y: d.actual, color: c("--text"), name: "Outturn" }, { type: "vline", x0: now, label: "made" }], { tipFmt: int });
      main.layers.forEach((l) => (l.tipFmt = (v) => int(v) + " MW")); main.draw();
      conf.set([{ type: "bar", x, y: d.conf, width: 36e5, color: (v) => seq(v / 100), tip: (i) => `<div class="tt-h">${full(x[i])}</div><div class="tt-r">Confidence<b>${int(d.conf[i])}</b></div><div class="tt-r">Expected miss<b>${int(d.miss[i])} MW</b></div>` }]);
      const f = fut.slice().sort((a, b) => d.op_big[b] - d.op_big[a]).slice(0, 6).sort((a, b) => a - b);
      $("fc-flags").innerHTML = `<thead><tr><th>UK time</th><th>Operator</th><th>Engine</th><th>80% range</th><th>Chance of a miss above ${d.big.toLocaleString()} MW</th><th>Likely side</th></tr></thead><tbody>` + f.map((i) => `<tr><td>${hm(x[i])}</td><td>${int(d.op[i])}</td><td>${int(d.p[i])}</td><td>${int(d.q10[i])} to ${int(d.q90[i])}</td><td>${pc(d.op_big[i])}</td><td>${d.op_high[i] > 0.5 ? "too high" : "too low"} (${pc(Math.max(d.op_high[i], 1 - d.op_high[i]))})</td></tr>`).join("") + "</tbody>";
    }
    draw();
    const wk = plot("fc-week", { yFmt: gw, tipHead: full, xFmt: (t) => new Date(t).toLocaleString("en-GB", { timeZone: "UTC", weekday: "short", day: "numeric" }) });
    const week = () => { const x = [], q = { q10: [], q50: [], q90: [] }; L.week.forEach((d) => d.q50.forEach((_, i) => { x.push(Date.parse(d.day) + i * 36e5); for (const k in q) q[k].push(d[k][i]); }));
      wk.o.xTickVals = L.week.map((d) => Date.parse(d.day));
      wk.set([band(x, q.q10, q.q90, 0.22), { type: "line", x, y: q.q50, color: c("--s1"), name: "Median", tipFmt: (v) => int(v) + " MW", tip: (i) => `<div class="tt-r">80% range<b>${int(q.q10[i])} to ${int(q.q90[i])}</b></div>` }]); };
    if (L.week.length) week(); else $("fc-week").parentElement.outerHTML = '<p class="note">Shown once this morning\'s runs are published.</p>'; if (L.week.length) redraw.push(week);
    $("fc-recent").innerHTML = "<thead><tr><th></th><th>Engine</th><th>Operator</th><th>Cut</th><th>In 80% range</th></tr></thead><tbody>" + T.map((n) => { const r = L.recent[n]; return `<tr><td>${N[n]}</td><td>${int(r.mae)}</td><td>${int(r.op_mae)}</td><td class="${r.cut > 0 ? "pos" : "neg"}">${pc(r.cut).replace("-", "−")}</td><td>${pc(r.cover["80"])}</td></tr>`; }).join("") + "</tbody>";
    const nm = { auction: "Before the auction", noon: "Noon", "2h": "2 hours ahead" };
    $("fc-live").innerHTML = L.live.length ? `<p class="note">Live record, forecasts saved before delivery and never changed:</p><table class="t"><thead><tr><th>Forecast</th><th></th><th>Version</th><th>Hours</th><th>Engine</th><th>Operator</th><th>In 80% range</th></tr></thead><tbody>` + L.live.map((r) => `<tr><td>${N[r.target]}</td><td class="txt">${nm[r.issue]}</td><td>${r.version || 1}</td><td>${r.hours}</td><td>${int(r.mae)}</td><td>${int(r.op_mae)}</td><td>${pc(r.in80)}</td></tr>`).join("") + "</tbody></table>" : '<p class="note">The live record starts with the first forecast saved on 26 December 2026. Scores appear after 24 finished hours.</p>';
    if (L.map) map(L);
  };

  async function map(L) {
    const Z = await fetch("../battery/data/zones.json").then((r) => r.json()), M = L.map, cv = $("mp"), g = cv.getContext("2d"), tip = $("mp-tip"), s = $("mp-t");
    s.max = M.t.length - 1; let k = Math.max(0, M.t.findIndex((t) => Date.parse(t) >= Date.parse(L.made))), timer = 0, X, Y, W, H;
    const top = Math.max(...M.sites.map((p) => p.w)), R = (p) => 4 + 17 * Math.sqrt(p.w / top);
    function draw() {
      const b = cv.parentElement.getBoundingClientRect(), dpr = devicePixelRatio || 1; if (!b.width) return;
      W = b.width; H = b.height; cv.width = W * dpr; cv.height = H * dpr; cv.style.width = W + "px"; cv.style.height = H + "px"; g.setTransform(dpr, 0, 0, dpr, 0, 0);
      const q = Math.cos((55 * Math.PI) / 180), u = Math.min((H - 30) / 10.9, (W - 16) / (11.4 * q)), ox = (W - 11.4 * q * u) / 2;
      X = (lon) => ox + (lon + 7.9) * u * q; Y = (lat) => 14 + (60.6 - lat) * u;
      g.clearRect(0, 0, W, H); g.fillStyle = c("--border");
      Z.forEach((z) => { g.beginPath(); z.rings.forEach((r) => { r.forEach(([a, l], i) => (i ? g.lineTo(X(a), Y(l)) : g.moveTo(X(a), Y(l)))); g.closePath(); }); g.fill("evenodd"); });
      M.sites.forEach((p) => { const r = R(p), v = p.p[k] / 100; g.beginPath(); g.arc(X(p.lon), Y(p.lat), r, 0, 7); g.fillStyle = seq(v); g.fill(); g.lineWidth = 1.5; g.strokeStyle = c("--panel"); g.stroke();
        if (p.sd[k] >= 20) { g.beginPath(); g.arc(X(p.lon), Y(p.lat), r + 3.5, 0, 7); g.setLineDash([3, 3]); g.strokeStyle = c("--s2"); g.stroke(); g.setLineDash([]); } });
      for (let i = 0; i < 50; i++) { g.fillStyle = seq(i / 49); g.fillRect(10 + i * 2, H - 24, 2.4, 8); }
      g.fillStyle = c("--muted"); g.font = "11px " + c("--mono"); g.textBaseline = "top"; g.fillText("0%", 10, H - 13); g.textAlign = "right"; g.fillText("100%", 112, H - 13); g.textAlign = "left";
      $("mp-time").textContent = full(M.t[k]) + " UK"; s.value = k; s.style.setProperty("--p", (k / s.max) * 100 + "%");
    }
    s.oninput = () => { k = +s.value; draw(); };
    $("mp-play").onclick = () => { if (timer) { clearInterval(timer); timer = 0; } else timer = setInterval(() => { k = (k + 1) % M.t.length; draw(); }, 350); $("mp-play").textContent = timer ? "❚❚ Pause" : "▶ Play"; };
    cv.onmousemove = (e) => { const b = cv.getBoundingClientRect(), x = e.clientX - b.left, y = e.clientY - b.top, p = M.sites.find((q) => Math.hypot(X(q.lon) - x, Y(q.lat) - y) < R(q) + 3); if (!p) { tip.style.opacity = 0; return; }
      tip.innerHTML = `<div class="tt-h">${p.name}</div><div class="tt-r">Expected output<b>${p.p[k]}%</b></div><div class="tt-r">Ensemble spread<b>±${p.sd[k]} points</b></div>`; tip.style.opacity = 1; tip.style.left = Math.min(x + 12, W - tip.offsetWidth - 4) + "px"; tip.style.top = Math.max(0, y - 30) + "px"; };
    cv.onmouseleave = () => (tip.style.opacity = 0);
    redraw.push(draw); addEventListener("resize", draw); draw();
  }

  // ---------------------------------------------------------------- track record
  Lab.hooks.record = async () => {
    const S = await Lab.load("summary"), B = S.backtest, n9 = B.issue_9, n12 = B.issue_12, W = B.within_day;
    const w = n12.wind.test, r2 = W["2"].residual.test;
    $("rc-lede").textContent = `On unseen hours of 2025 and 2026 the engine's day-ahead wind forecast missed by ${int(w.mae)} MW on average against ${int(w.op_mae)} MW for the operator, ${pc(w.cut)} less. Two hours ahead, the miss on residual demand was ${pc(r2.cut)} smaller.`;
    const row = (a, n, x) => { const t = x.test, y5 = x["2025"], y6 = x["2026"]; return `<tr><td class="txt">${a}</td><td class="txt">${N[n]}</td><td>${int(t.op_mae)}</td><td>${int(t.mae)}</td><td class="${t.cut > 0 ? "pos" : "neg"}">${pc(t.cut, 1)}</td><td>${t.t.toFixed(1)}</td><td>${pc(y5.cut, 1)}</td><td>${pc(y6.cut, 1)}</td><td>${pc(t.cover["50"], 1)}</td><td>${pc(t.cover["80"], 1)}</td><td>${pc(t.cover["90"], 1)}</td></tr>`; };
    $("rc-table").innerHTML = `<thead><tr><th>Made</th><th>Target</th><th>Operator miss, MW</th><th>Engine miss, MW</th><th>Cut</th><th>t</th><th>Cut 2025</th><th>Cut 2026</th><th>In 50%</th><th>In 80%</th><th>In 90%</th></tr></thead><tbody>` + T.map((n) => row("09:00, day before", n, n9[n])).join("") + T.map((n) => row("12:00, day before", n, n12[n])).join("") + ["wind", "demand", "residual"].map((n) => row("2 hours ahead", n, W["2"][n])).join("") + "</tbody>";
    const mp = plot("rc-month", { yFmt: int, xType: "time", tipHead: (t) => new Date(t).toLocaleDateString("en-GB", { month: "long", year: "numeric" }), yDomain: null });
    const months = () => { const m = S.monthly[tg()], x = m.m.map((s) => Date.parse(s + "-01")); mp.set([{ type: "line", x, y: m.op, color: c("--s2"), name: "Operator" }, { type: "line", x, y: m.p, color: c("--s1"), name: "Engine" }, { type: "vline", x0: Date.parse("2025-01-01"), label: "unseen from here" }], { yDomain: [0, Math.max(...m.op, ...m.p) * 1.1] }); };
    const tg = seg("rc-target", "wind", months);
    const lead = plot("rc-lead", { yFmt: int, xLabel: "hours ahead", xTickVals: [2, 4, 6, 8, 12], xFmt: (v) => v, tipHead: (v) => v + " hours ahead" }), days = plot("rc-days", { yFmt: int, xLabel: "days ahead", xTickVals: [1, 2, 3, 4, 5, 6], xFmt: (v) => v, barPad: 0.6 });
    const cf = plot("rc-conf", { yFmt: int, xTickVals: [0, 1, 2, 3, 4], xFmt: (i) => ["80–100", "60–80", "40–60", "20–40", "0–20"][i] || "", barPad: 0.6, xLabel: "" }), cal = plot("rc-cal", { yFmt: (v) => pc(v), xFmt: (v) => pc(v), xDomain: [0, 1], yDomain: [0, 1], tipHead: (v) => "Stated " + pc(v) });
    const draw = () => {
      months(); const ks = Object.keys(W).map(Number), D = Object.keys(B.week_ahead).map(Number);
      const op = ks.map((k) => W[k].wind.test.op_mae); lead.set([{ type: "line", x: ks, y: op, color: c("--s2"), name: "Operator", dots: 4 }, { type: "line", x: ks, y: ks.map((k) => W[k].wind.test.mae), color: c("--s1"), name: "Engine", dots: 4 }], { yDomain: [0, Math.max(...op) * 1.15] });
      days.set([{ type: "bar", x: D, y: D.map((k) => B.week_ahead[k].test.mae), color: c("--s1"), frac: 0.6, tip: (i) => `<div class="tt-h">${D[i]} days ahead</div><div class="tt-r">Miss<b>${int(B.week_ahead[D[i]].test.mae)} MW</b></div><div class="tt-r">Inside 80% range<b>${pc(B.week_ahead[D[i]].test.cover["80"])}</b></div>` }]);
      const b = n12.wind.test.by_conf, i5 = [0, 1, 2, 3, 4], tip = (i) => `<div class="tt-r">Engine<b>${int(b[i][0])} MW</b></div><div class="tt-r">Operator<b>${int(b[i][1])} MW</b></div>`;
      cf.set([{ type: "bar", x: i5, y: b.map((v) => v[0]), color: c("--s1"), offset: -0.19, frac: 0.36, tip }, { type: "bar", x: i5, y: b.map((v) => v[1]), color: c("--s2"), offset: 0.19, frac: 0.36, tip }]);
      cal.set([{ type: "line", x: [0, 1], y: [0, 1], color: c("--muted"), dash: [4, 4], width: 1 }, ...[["wind", "--s1"], ["solar", "--s4"], ["demand", "--s3"], ["residual", "--s7"]].map(([n, k]) => ({ type: "line", x: S.calib.stated, y: S.calib[n], color: c(k), name: N[n] }))]);
    };
    $("rc-cf-t").textContent = "Wind miss by stated confidence";
    const Q = B.learning_stopped, a = n12.wind.test.mae, z = Q.wind.test.mae;
    $("rc-stop-s").textContent = `The same engine was scored with all learning stopped on 31 December 2024. Its wind miss was ${int(z)} MW against ${int(a)} MW when it kept learning.`;
    $("rc-stop").innerHTML = `<thead><tr><th>Mean absolute miss, MW</th><th>Operator</th><th>Learning stopped</th><th>Updated daily</th><th>2026: stopped</th><th>2026: updated</th><th>80% range holds, stopped</th><th>80% range holds, updated</th></tr></thead><tbody>` + T.map((n) => `<tr><td>${N[n]}</td><td>${int(n12[n].test.op_mae)}</td><td>${int(Q[n].test.mae)}</td><td><b>${int(n12[n].test.mae)}</b></td><td>${int(Q[n]["2026"].mae)}</td><td>${int(n12[n]["2026"].mae)}</td><td>${pc(Q[n].test.cover["80"], 1)}</td><td>${pc(n12[n].test.cover["80"], 1)}</td></tr>`).join("") + "</tbody>";
    if (S.v2) second(S);
    redraw.push(draw); draw();
  };

  // version 2 next to version 1, same hours
  function second(S) {
    const V = S.v2, W2 = V.within_day["2"], V0 = V.without, sg = (v) => pc(v, 1).replace("-", "−");
    const w = V.issue_12.wind.test, r = W2.residual.test, d = V.issue_12.demand.test;
    $("v2-lede").textContent = `At noon the day before, version 2 missed wind by ${int(w.v2)} MW against ${int(w.v1)} MW for version 1. Two hours ahead, it missed residual demand by ${int(r.v2)} MW against ${int(r.v1)} MW. Demand at noon did not improve (${int(d.v2)} against ${int(d.v1)} MW). Version 2 reads wind at 99 farms instead of 27 sites and sunshine at 32 points instead of 8. It adds the Met Office 2 km model, ECMWF's AI ensemble and each farm's own declared output.`;
    const row = (a, n, x) => { const t = x.test, g = (p) => `<td class="${x[p].gain > 0 ? "pos" : "neg"}">${sg(x[p].gain)}</td><td>${x[p].t.toFixed(1).replace("-", "−")}</td>`; return `<tr><td class="txt">${a}</td><td class="txt">${N[n]}</td><td>${int(t.op)}</td><td>${int(t.v1)}</td><td><b>${int(t.v2)}</b></td>${g("test")}${g("2025")}${g("2026")}<td>${pc(t.cover["80"], 1)}</td></tr>`; };
    $("v2-table").innerHTML = `<thead><tr><th>Made</th><th>Target</th><th>Operator miss, MW</th><th>Version 1</th><th>Version 2</th><th>Gain on version 1</th><th>t</th><th>2025</th><th>t</th><th>2026</th><th>t</th><th>In 80%</th></tr></thead><tbody>` + T.map((n) => row("09:00, day before", n, V.issue_9[n])).join("") + T.map((n) => row("12:00, day before", n, V.issue_12[n])).join("") + ["wind", "demand", "residual"].map((n) => row("2 hours ahead", n, W2[n])).join("") + "</tbody>";
    if (V0) $("v2-without").textContent = `Without the Met Office model and the AI ensemble, whose archives start in December 2024 and July 2025, the noon wind miss was ${int(V0.issue_12.wind.test.v2)} MW and the residual demand miss ${int(V0.issue_12.residual.test.v2)} MW, against ${int(w.v2)} and ${int(V.issue_12.residual.test.v2)} MW with them.`;
    const p = plot("v2-lead", { yFmt: int, xLabel: "hours ahead", xTickVals: [2, 4, 6, 8, 12], xFmt: (v) => v, tipHead: (v) => v + " hours ahead" }), m = plot("v2-month", { yFmt: int, xType: "time", tipHead: (t) => new Date(t).toLocaleDateString("en-GB", { month: "long", year: "numeric" }) });
    const draw = () => {
      const n = get(), ks = Object.keys(V.within_day).map(Number), nl = n === "solar" ? "residual" : n, L = (q) => ks.map((h) => V.within_day[h][nl].test[q]);
      $("v2-lead-t").textContent = `Miss by hours ahead, ${N[nl].toLowerCase()}`;
      p.set([["op", "--s2", "Operator"], ["v1", "--s3", "Version 1"], ["v2", "--s1", "Version 2"]].map(([q, k, name]) => ({ type: "line", x: ks, y: L(q), color: c(k), name, dots: 4 })), { yDomain: [0, Math.max(...L("op")) * 1.15] });
      const M = S.monthly[n], x = M.m.map((z) => Date.parse(z + "-01"));
      m.set([{ type: "line", x, y: M.op, color: c("--s2"), name: "Operator" }, { type: "line", x, y: M.p, color: c("--s3"), name: "Version 1" }, { type: "line", x, y: V.monthly[n], color: c("--s1"), name: "Version 2" }], { yDomain: [0, Math.max(...M.op, ...M.p) * 1.1] });
    };
    const get = seg("v2-target", "wind", draw);
    redraw.push(draw); draw();
  }

  // ---------------------------------------------------------------- when it goes wrong
  Lab.hooks.wrong = async () => {
    const S = await Lab.load("summary"), M = S.map, g = S.signs;
    $("wr-lede").textContent = `The operator's wind forecast is most reliable in calm weather and overnight. Its misses grow through the day, because later hours are further from the last weather run, and are largest when output is between a third and three quarters of capacity, where a small change in wind speed moves output most.`;
    const get = seg("wr-v", "miss", draw), se = plot("wr-season", { yFmt: int, xTickVals: [1, 3, 5, 7, 9, 11], xFmt: (m) => ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][m - 1], tipHead: (m) => ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"][m - 1] });
    function draw() {
      const v = get(), A = M[v], hi = Math.max(...[...M.miss, ...M.engine].flat().filter(isFinite)), bi = Math.max(...M.bias.flat().map(Math.abs));
      $("wr-map").innerHTML = `<thead><tr><th>Forecast output</th>${M.hours.map((h) => `<th>${String(h).padStart(2, "0")}–${String(h + 2).padStart(2, "0")}</th>`).join("")}</tr></thead><tbody>` + A.map((r, i) => `<tr><th>${M.levels[i]}</th>${r.map((x, j) => { const f = v === "bias" ? x / bi : x / hi; return `<td title="${M.n[i][j]} hours" style="background:${v === "bias" ? div(f) : seq(f)};color:${v === "bias" ? c("--text") : ink(f)}">${int(x)}</td>`; }).join("")}</tr>`).join("") + "</tbody>";
      $("wr-note").textContent = { miss: "Mean absolute miss of the operator's wind forecast, MW, by forecast share of capacity and UK hour, 2022 to 2026.", bias: "Average of forecast minus outturn, MW. Positive means the operator forecast too much wind.", engine: "Mean absolute miss of the engine on the same colour scale." }[v];
      const x = S.season.wind.map((_, i) => i + 1); se.set([["wind", "--s1"], ["solar", "--s4"], ["demand", "--s3"]].map(([n, k]) => ({ type: "line", x, y: S.season[n], color: c(k), name: N[n] })), { yDomain: [0, Math.max(...S.season.wind, ...S.season.demand) * 1.12] });
    }
    $("wr-signs").innerHTML = "<thead><tr><th>Sign</th><th>Low</th><th>High</th><th>Ratio</th></tr></thead><tbody>" + g.map((r) => `<tr><td class="txt">${r.name}</td><td>${int(r.low)}</td><td>${int(r.high)}</td><td>${(r.high / r.low).toFixed(1)}×</td></tr>`).join("") + "</tbody>";
    redraw.push(draw); draw();
  };

  // ---------------------------------------------------------------- replay
  Lab.hooks.replay = async () => {
    const R = await Lab.load("replay"), t0 = Date.parse(R.t0), n = R.wind.p.length, X = Array.from({ length: n }, (_, i) => t0 + i * 36e5), days = {};
    X.forEach((t, i) => (days[Lab.ukDay(t)] ||= []).push(i));
    const D = Object.keys(days).filter((d) => days[d].length > 22), p = plot("rp-chart", { yFmt: gw, tipHead: full, padBottom: true, xFmt: (t) => Lab.ukHM(t), xTicks: 8 });
    let day = D[D.length - 5]; const inp = $("rp-day"); inp.min = D[0]; inp.max = D[D.length - 1];
    const st = (d, k) => { const x = R[k], ii = days[d].filter((i) => x.p[i] != null && x.y[i] != null && x.op[i] != null); if (ii.length < 20) return null; const m = (f) => ii.reduce((a, i) => a + f(i), 0) / ii.length; return { e: m((i) => Math.abs(x.p[i] - x.y[i])), o: m((i) => Math.abs(x.op[i] - x.y[i])), in: m((i) => +(x.y[i] >= x.q10[i] && x.y[i] <= x.q90[i])), c: m((i) => x.conf[i] ?? 0), b: m((i) => x.op[i] - x.y[i]) }; };
    const get = seg("rp-target", "wind", draw), pick = (f) => { let b = null, bv = -Infinity; D.forEach((d) => { const s = st(d, get()); if (s && f(s) > bv) { bv = f(s); b = d; } }); day = b; draw(); };
    function draw() {
      inp.value = day; const k = get(), x = R[k], ii = days[day], T0 = ii.map((i) => X[i]), y = (q) => ii.map((i) => x[q][i]), s = st(day, k), mw = (v) => int(v) + " MW";
      p.o.xTickVals = ticks(T0, innerWidth < 700 ? 6 : 3);
      p.set([band(T0, y("q10"), y("q90"), 0.22), { type: "line", x: T0, y: y("op"), color: c("--s2"), name: "Operator", tipFmt: mw }, { type: "line", x: T0, y: y("p"), color: c("--s1"), name: "Engine", tipFmt: mw, width: 2.4 }, { type: "line", x: T0, y: y("y"), color: c("--text"), name: "Outturn", tipFmt: mw }]);
      if (s) kpis($("rp-kpis"), [{ l: "Operator miss", v: int(s.o), d: "MW, mean absolute" }, { l: "Engine miss", v: int(s.e), d: "MW, mean absolute" }, { l: "Difference", v: (s.o - s.e >= 0 ? "−" : "+") + int(Math.abs(s.o - s.e)), cls: s.o > s.e ? "pos" : "neg", d: "MW, engine against operator" }, { l: "Inside 80% range", v: pc(s.in), d: "of hours" }, { l: "Stated confidence", v: int(s.c), d: "average of the day" }, { l: "Operator was", v: s.b > 0 ? "too high" : "too low", d: `by ${int(Math.abs(s.b))} MW on average` }]);
    }
    inp.onchange = () => { if (days[inp.value]) { day = inp.value; draw(); } };
    const mv = (k) => { day = D[Math.max(0, Math.min(D.length - 1, D.indexOf(day) + k))]; draw(); };
    $("rp-prev").onclick = () => mv(-1); $("rp-next").onclick = () => mv(1); $("rp-rand").onclick = () => { day = D[Math.floor(Math.random() * D.length)]; draw(); };
    $("rp-best").onclick = () => pick((s) => s.o - s.e); $("rp-worst").onclick = () => pick((s) => s.e); redraw.push(draw); draw();
  };

  // ---------------------------------------------------------------- trading
  Lab.hooks.trading = async () => {
    const S = await Lab.load("summary"), P = S.price, B = S.backtest, A = B.price_A, I = B.price_B, C = B.price_C, D = B.price_D, eng = "+ wind and demand parts";
    const mean = Object.values(P.slope).reduce((a, b) => a + b, 0) / Object.values(P.slope).length;
    $("tr-lede").textContent = `When the operator's residual demand forecast is 1 GW too low, power later trades about £${mean.toFixed(0)}/MWh above the day-ahead price. The question is whether the part of that miss that can be seen in advance is already in the price.`;
    $("tr-gap-n").textContent = `Horizontal axis: residual demand outturn minus the operator's forecast, GW. Slope by year, £/MWh per GW: ${Object.entries(P.slope).map(([y, v]) => `${y} ${v}`).join(", ")}.`;
    const g = plot("tr-gap", { yFmt: (v) => "£" + v, xTickVals: P.gw, xFmt: (v) => (v > 0 ? "+" + v : v), barPad: 0.6 }), q = plot("tr-conf", { yFmt: (v) => "£" + v, xTickVals: [0, 1, 2, 3, 4], xFmt: (i) => ["0–20", "20–40", "40–60", "60–80", "80–100"][i] || "", barPad: 0.6 });
    const draw = () => { g.set([{ type: "bar", x: P.gw, y: P.gap, frac: 0.7, color: c("--s1"), tip: (i) => `<div class="tt-h">Miss of about ${P.gw[i]} GW</div><div class="tt-r">Market index minus day-ahead<b>£${P.gap[i]}</b></div><div class="tt-r">Imbalance minus day-ahead<b>£${P.imb[i]}</b></div><div class="tt-r">Hours<b>${P.n[i]}</b></div>` }]);
      q.set([{ type: "bar", x: P.by_conf.map((v) => v[0]), y: P.by_conf.map((v) => v[1]), frac: 0.6, color: c("--s1"), tip: (i) => `<div class="tt-r">Mean gap<b>£${P.by_conf[i][1]}</b></div>` }]); };
    const v = (ok) => (ok === null ? '<span class="tag lock">record only</span>' : ok ? '<span class="tag kept">passed</span>' : '<span class="tag cut">not passed</span>'), gbp = LabPlot.gbp, ib = I.test.base, ie = I.test[eng], pos = (o) => Object.values(o).every((x) => x > 0);
    $("tr-table").innerHTML = `<thead><tr><th>Use</th><th>Without engine</th><th>With engine</th><th>t of the gain</th><th>Result</th></tr></thead><tbody>
      <tr><td class="txt">Day-ahead price forecast at 09:00, mean miss, £/MWh</td><td>${A.test.mae_operator_inputs.toFixed(2)}</td><td>${A.test.mae_engine_inputs.toFixed(2)}</td><td>${A.test.t.toFixed(2)}</td><td>${v(A.test.t > 2)}</td></tr>
      <tr><td class="txt">Range of the later market price around day-ahead, quantile loss, £/MWh</td><td>${D.test["operator inputs"].loss}</td><td>${D.test["engine inputs"].loss}</td><td>${D.test.t.toFixed(2)}</td><td>${v(false)}</td></tr>
      <tr><td class="txt">Imbalance direction 90 minutes ahead, 50 MW, profit after £1/MWh</td><td>${gbp(ib.pnl)}</td><td>${gbp(ie.pnl)}</td><td>${ie.gain_t.toFixed(2)}</td><td>${v(ie.gain_t > 2 && pos(ie.by_year))}</td></tr>
      ${S.v2 && S.v2.price_B ? ((e) => `<tr><td class="txt">The same imbalance rule with version 2 of the engine</td><td>${gbp(ib.pnl)}</td><td>${gbp(e.pnl)}</td><td>${e.gain_t.toFixed(2)}</td><td>${v(e.gain_t > 2 && pos(e.by_year))}</td></tr>`)(S.v2.price_B.test[eng]) : ""}
      <tr><td class="txt">Day-ahead against market index when engine and operator differ by over 1 GW, per MWh after £1</td><td>–</td><td>${C.test.gbp_per_mwh < 0 ? "−" : ""}£${Math.abs(C.test.gbp_per_mwh).toFixed(2)}</td><td>${C.test.t.toFixed(2)}</td><td>${v(C.test.t > 2)}</td></tr></tbody>`;
    redraw.push(draw); draw();
  };

  // ---------------------------------------------------------------- how it works
  Lab.hooks.how = async () => {
    const S = await Lab.load("summary"), col = ["--s2", "--s3", "--s1", "--s4", "--s7"], ST = [["Five forecasts", "Each weather model is turned into GB wind through 27 sites"], ["Blend", "Weights come from recent misses"], ["Expected miss", "Warning signs set the width of the range"], ["Outturn", "The day happens"], ["Update", "Weights and ranges are refitted, two days later"]];
    $("hw-steps").innerHTML = ST.map((s, i) => `<li data-i="${i}"><b>Step ${i + 1}</b>${s[0]}</li>`).join("");
    const p = plot("hw-chart", { yFmt: gw, xTickVals: [0, 4, 8, 12, 16, 20], xFmt: (h) => String(h).padStart(2, "0") + ":00", tipHead: (h) => String(h).padStart(2, "0") + ":00" }); let d = 0, s = 0, on = !matchMedia("(prefers-reduced-motion: reduce)").matches;
    const mae = (v, y) => { const ii = v.map((_, i) => i).filter((i) => v[i] != null && y[i] != null); return ii.length ? ii.reduce((a, i) => a + Math.abs(v[i] - y[i]), 0) / ii.length : null; };
    function draw() {
      const Q = S.demo[d], x = Q.p.map((_, i) => i), L = [], mw = (v) => int(v) + " MW", ex = Q.experts.map((e, i) => ({ ...e, c: c(col[i]) })).filter((e) => e.v.some((v) => v != null));
      if (s >= 2) { L.push(band(x, Q.q10, Q.q90, 0.2), band(x, Q.q25, Q.q75, 0.26)); }
      ex.forEach((e) => L.push({ type: "line", x, y: e.v, color: e.c, alpha: s ? 0.3 : 1, width: s ? 1.3 : 2, name: s ? null : e.name, tipFmt: mw }));
      if (s >= 1) L.push({ type: "line", x, y: Q.p, color: c("--s1"), width: 3, name: "Engine", tipFmt: mw });
      if (s >= 3) L.push({ type: "line", x, y: Q.y, color: c("--text"), width: 2.4, name: "Outturn", tipFmt: mw });
      const all = [...ex.flatMap((e) => e.v), ...Q.q90, ...Q.y].filter((v) => v != null); p.set(L, { yDomain: [0, Math.min(Q.cap * 1.02, Math.max(...all) * 1.12)] });
      document.querySelectorAll("#hw-steps li").forEach((li, i) => li.classList.toggle("on", i === s));
      $("hw-clock").textContent = new Date(Q.day).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric" });
      const bar = (rows, mx, f) => rows.map((r) => `<div class="wrow"><span>${r.name}</span><div class="wbar" style="width:${Math.max(1, (100 * Math.max(0, r.x)) / mx)}%;background:${r.c}"></div><span>${f(r.x)}</span></div>`).join(""), av = Q.conf.filter((v) => v != null);
      $("hw-side").innerHTML = `<h3>${ST[s][0]}</h3><p class="muted">${ST[s][1]}.</p>` + (s < 1 ? bar(ex.map((e) => ({ ...e, x: e.v.reduce((a, b) => a + (b || 0), 0) / e.v.length })), Q.cap, (v) => int(v)) + '<p class="note">Average of the day, MW.</p>' : s < 2 ? bar(ex.map((e) => ({ ...e, x: e.w || 0 })), 0.6, (v) => pc(v)) + '<p class="note">Weight that day. Small trees then correct what the weighted sum leaves out.</p>' : s < 3 ? `<div class="kpis">${`<div class="kpi"><div class="l">Confidence</div><div class="v">${int(av.reduce((a, b) => a + b, 0) / av.length)}</div><div class="d">0 to 100</div></div><div class="kpi"><div class="l">80% range</div><div class="v">±${int(Q.p.reduce((a, _, i) => a + (Q.q90[i] - Q.q10[i]) / 2, 0) / Q.p.length)}</div><div class="d">MW, average</div></div>`}</div>` : bar([...ex.map((e) => ({ ...e, x: mae(e.v, Q.y) })), { name: "Engine", c: c("--text"), x: mae(Q.p, Q.y) }], Math.max(...ex.map((e) => mae(e.v, Q.y)), mae(Q.p, Q.y)), (v) => int(v)) + '<p class="note">Mean absolute miss that day, MW. The engine is not the best forecast every day. It is the best on average.</p>');
    }
    const step = (k) => { s += k; if (s > 4) { s = 0; d = (d + 1) % S.demo.length; } if (s < 0) { s = 4; d = (d + S.demo.length - 1) % S.demo.length; } draw(); }, lab = () => ($("hw-play").textContent = on ? "❚❚ Pause" : "▶ Play");
    setInterval(() => on && $("tab-how").classList.contains("on") && step(1), 2600);
    $("hw-play").onclick = () => { on = !on; lab(); }; const stop = (f) => () => { on = false; lab(); f(); };
    $("hw-prev").onclick = stop(() => step(-1)); $("hw-next").onclick = stop(() => step(1)); $("hw-day").onclick = stop(() => { d = (d + 1) % S.demo.length; s = 0; draw(); });
    $("hw-steps").onclick = (e) => { const li = e.target.closest("li"); if (li) stop(() => { s = +li.dataset.i; draw(); })(); }; lab();
    const wp = plot("hw-weights", { xType: "time", yFmt: (v) => pc(v), tipHead: (t) => new Date(t).toLocaleDateString("en-GB", { month: "long", year: "numeric" }) }), names = { operator: "Operator", gefs: "US ensemble", ens: "ECMWF ensemble", gfs: "US GFS", aifs: "ECMWF AI model" };
    const wd = () => { const W = S.weights[wg()], x = W.m.map((m) => Date.parse(m + "-01")), k = Object.keys(names).filter((n) => W[n]); wp.set(k.map((n) => ({ type: "line", x, y: W[n], color: c(col[Object.keys(names).indexOf(n)]), name: names[n] })), { yDomain: [0, Math.max(...k.flatMap((n) => W[n])) * 1.1] }); $("hw-wl").innerHTML = k.map((n) => `<span><i class="ln" style="background:${c(col[Object.keys(names).indexOf(n)])}"></i>${names[n]}</span>`).join(""); };
    const wg = seg("hw-w", "wind", wd); redraw.push(draw, wd); draw(); wd();
  };

  Lab.hooks.method = () => { $("method").innerHTML = METHOD; };
  const METHOD = `<h1>Method</h1>
  <h2>Data</h2><ul>
  <li><b>Weather forecasts as issued.</b> NOAA GEFS (31 members) and GFS, ECMWF ensemble (51 members) and AIFS, 00Z runs, from the dynamical.org archives (CC BY 4.0). Wind is read at 27 sites, temperature at 8 and sunshine at 8.</li>
  <li><b>Operator forecasts.</b> Wind and demand from Elexon with publish times, solar from NESO with issue times. Only versions published before the decision time are used.</li>
  <li><b>Outturn.</b> Metered transmission wind plus the output NESO paid wind farms to cut, so the target is what the weather could deliver. Adding this back reduced the operator's apparent bias from more than 1,000 MW in 2024 and 2025 to 200 MW or less. Solar is Sheffield Solar PV_Live, demand is Elexon's initial national demand.</li></ul>
  <h2>Model</h2><ol>
  <li>Wind speed at each site becomes output through one smooth power curve. Site weights are fitted to GB output, are never negative, and are refitted daily. The half-life of past data is 45 days, so new farms and outages are picked up without a list of farms.</li>
  <li>The operator and the weather models are blended with weights refitted daily, half-life 30 days for wind. Small gradient-boosted trees, refitted monthly, correct what the weighted sum leaves out.</li>
  <li>The expected miss of each hour is a weighted sum of warning signs: ensemble spread, disagreement, rate of change, output level and recent misses.</li>
  <li>Past misses divided by the expected miss give the ranges, by output level. An online step widens or narrows them when coverage drifts from 80%.</li>
  <li>Within the day, the newest runs, the operator's newest forecast and the misses of the last hours correct the next 2 to 12 hours.</li></ol>
  <h2>Test</h2><p>Settings were chosen on 2022 to 2024. The rules, the settings and the pass marks were committed before 2025 and 2026 were scored. The test was scored a second time after a fault was corrected that left the first and last hour of each day without a range. No setting changed and the results moved by less than half a percentage point. Every fitted number uses past days only, in both periods.</p>
  <h2>Version 2</h2><p>Version 2 keeps the same chain and changes the inputs. Its rules were committed before any new result was seen, and its settings before 2025 and 2026 were scored.</p><ul>
  <li><b>More places.</b> Wind at 99 farms that have their own meter, with refitted weights, and sunshine and temperature at 32 points.</li>
  <li><b>More models.</b> The Met Office 2 km UK model (03Z run) and ECMWF's AI ensemble. Their archives start in December 2024 and July 2025. They could not be tuned and join the blend by the rule used for every other model.</li>
  <li><b>More inputs to the wind correction.</b> Output by area, disagreement between models, and the shape of the day.</li>
  <li><b>Declared output.</b> Each wind farm files its planned output up to one hour before a half-hour starts. The sum is compared with the forecast and the gap is carried forward 2 to 12 hours.</li>
  <li><b>Rejected.</b> About 30 variants were tried on 2022 to 2024. A power curve fitted to each farm's meter, the previous day's ECMWF run as an extra model, bank holidays and more demand and solar inputs gave no reliable gain.</li>
  <li><b>Exceptions to the rule.</b> The 32 points cut the solar miss of each weather model on its own, but in tuning the gain in the finished noon solar forecast was below the threshold (t 1.5), and demand was slightly worse (t −1.1). The points were kept for both. In 2025 and 2026 solar improved and noon demand did not.</li></ul>
  <p>2025 and 2026 had been scored for version 1, so the comparison is not an unseen test of version 2. The live record is, and both versions are saved in it side by side.</p>
  <p class="note">Contains Met Office data, CC BY-SA 4.0, processed to site averages.</p>
  <h2>Limitations</h2><ul>
  <li>The archive's ECMWF ensemble was a paid product for part of the period. It is free now, but a trader in 2022 would have paid for the same information.</li>
  <li>Solar outturn is itself an estimate and its capacity is revised later, so the solar comparison flatters neither side precisely. Part of the solar gain is a capacity correction.</li>
  <li>The day-ahead comparison is with the operator's public forecast. Trading desks buy better forecasts, and the price tests suggest that the market already uses information of similar quality.</li>
  <li>2025 and 2026 prices had been seen by other studies on this site. The weather results are unseen, the price results are weaker evidence.</li>
  <li>The expected miss is an average. A single storm can exceed the range by several GW.</li></ul>`;
})();
