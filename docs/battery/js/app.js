// Shared helpers of the battery page and the overview tab.
(function () {
  const { $, load } = Lab, { Plot, gbp } = LabPlot;
  const Bat = (window.Bat = {
    REF: { P: 1, E: 2, eta: 0.93, wear: 10, idCost: 1.5 },
    STREAMS: [["da", "Day-ahead", "--s1"], ["bm", "Balancing mechanism", "--s2"], ["response", "Response", "--s3"], ["reserve", "Reserve", "--s4"], ["id", "Intraday", "--s7"]],
    k: (v, dp = 1) => (v == null ? "–" : (v < 0 ? "−£" : "£") + Math.abs(v / 1000).toFixed(dp) + "k"),
    gk: (v) => (v < 0 ? "−£" : "£") + Math.abs(v) + "k",
    esc: (s) => String(s ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`),
    month: (m) => new Date(m + "-15").toLocaleDateString("en-GB", { month: "short", year: "2-digit", timeZone: "UTC" }),
    day: (d) => new Date(d + "T12:00Z").toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }),
    legend: (el, items) => ($(el).innerHTML = items.map(([, n, c]) => `<span><i style="background:var(${c})"></i>${n}</span>`).join("")),
  });

  // ---------------------------------------------------------------- worker
  let w = null, seq = 0;
  const wait = {};
  Bat.ask = (msg, onPart) => new Promise((ok, no) => {
    if (!w) { w = new Worker("js/worker.js"); w.onmessage = (e) => { const c = wait[e.data.id]; if (!c) return; if (e.data.error) { delete wait[e.data.id]; return c.no(new Error(e.data.error)); } if (c.onPart) { c.onPart(e.data); if (!e.data.last) return; } delete wait[e.data.id]; c.ok(e.data); }; w.onerror = (e) => Object.values(wait).forEach((c) => c.no(new Error(e.message))); }
    const id = ++seq; wait[id] = { ok, no, onPart }; Bat.lastId = id; w.postMessage({ ...msg, id });
  });
  Bat.stop = (id) => w && w.postMessage({ cmd: "stop", id });
  Bat.days = () => (Bat._days ||= Bat.ask({ cmd: "init" }).then((r) => r.days));

  // ---------------------------------------------------------------- stacked bars with positive and negative parts
  // keys: [[key, label, cssColour]], rows: {key: [..]}, x: positions
  Bat.stack = (plot, x, rows, keys, o = {}) => {
    const scale = o.scale || 1000, top = x.map(() => 0), bot = x.map(() => 0);
    const val = (k, i) => (rows[k][i] || 0) / scale;
    x.forEach((_, i) => keys.forEach(([k]) => { const v = val(k, i); v > 0 ? (top[i] += v) : (bot[i] += v); }));
    const tot = x.map((_, i) => top[i] + bot[i]);
    plot.set([
      ...(o.bands || []),
      { type: "custom", x, y: top, y2: bot, draw(g, p) {
        const bw = Math.max(2, Math.abs(p.X(1) - p.X(0)) * (o.width || 0.72));
        x.forEach((xv, i) => {
          let up = 0, dn = 0;
          keys.forEach(([k, , c]) => {
            const v = val(k, i); if (!v) return;
            const a = v > 0 ? up : dn, b = a + v; v > 0 ? (up = b) : (dn = b);
            const y0 = p.Y(Math.max(a, b)), h = Math.abs(p.Y(a) - p.Y(b));
            g.fillStyle = Lab.c(c); g.fillRect(p.X(xv) - bw / 2, y0 + (h > 3 ? 1 : 0), bw, Math.max(0.5, h - (h > 3 ? 1 : 0)));
          });
          if (o.total !== false) { g.fillStyle = Lab.c("--text"); g.fillRect(p.X(xv) - bw / 2 - 1, p.Y(tot[i]) - 1, bw + 2, 2); }
        });
      } },
      { type: "bar", x, y: tot, alpha: 0, color: "#000", tip: (i) => `<div class="tt-h">${o.head ? o.head(i) : ""}</div>` + keys.map(([k, n, c]) => `<div class="tt-r"><span class="sw" style="background:var(${c})"></span>${n}<b>${o.fmt ? o.fmt(val(k, i)) : Bat.k(val(k, i) * 1000)}</b></div>`).join("") + `<div class="tt-r"><span class="sw"></span>Total<b>${o.fmt ? o.fmt(tot[i]) : Bat.k(tot[i] * 1000)}</b></div>` },
    ], { xDomain: [x[0] - 0.6, x[x.length - 1] + 0.6], ...(o.plot || {}) });
  };
  const themed = []; Bat.redraw = (f) => { themed.push(f); Lab.onLock.push(f); f(); };

  // ---------------------------------------------------------------- overview
  Lab.hooks.overview = async () => {
    const S = await load("summary"), P = S.policies, t = P.model.test, n = P["model, no reserve"].test, pf = P.perfect.test, F = S.fleet.peers;
    const lr = S.region_lean["Midlands and East"].test.total;
    $("ov-lede").textContent = `The optimiser forecasts prices, then schedules a 1 MW, 2 MWh battery across the day-ahead, intraday, response, reserve and balancing markets. In the 2026 test year it earned ${gbp(t.total)} per MW, ${Math.round((t.total / pf.total) * 100)}% of the income available with perfect foresight. Without reserve, the fair comparison with real batteries, it earned ${gbp(n.total)}. The average real battery of similar duration earned ${gbp(F.mean)}.`;
    Lab.kpis($("ov-kpis"), [
      { l: "All markets", v: Bat.k(t.total), d: "£/MW/yr, 2026, 2 h" },
      { l: "Without reserve", v: Bat.k(n.total), d: "comparable with real units" },
      { l: "Perfect foresight", v: Bat.k(pf.total), d: `${Math.round((t.total / pf.total) * 100)}% captured` },
      { l: "Real 2 h batteries", v: Bat.k(F.mean), d: `average of ${F.n}; top tenth ${Bat.k(F.top)}` },
      { l: "Units beaten", v: Math.round(F.beaten["no reserve"] * 100) + "%", d: "without reserve" },
      { l: "Fixed-time rule", v: Bat.k(P["fixed times"].test.total), d: "charge at night, sell at 17:00" },
      { l: "Cycles per day", v: t.cycles.toFixed(2), d: "full discharges" },
    ]);
    const plot = new Plot("ov-stack", { yFmt: Bat.gk, yTicks: 6 });
    let view = "monthly";
    const draw = () => {
      const m = S[view], x = m.m.map((_, i) => i), a = m.m.indexOf("2026-01"), v = m.m.indexOf("2025-07");
      const keys = Bat.STREAMS.filter(([k]) => m[k].some((q) => q));
      Bat.stack(plot, x, m, keys, { head: (i) => Bat.month(m.m[i]), plot: { xFmt: (i) => (m.m[i] ? Bat.month(m.m[i]) : ""), xTicks: innerWidth < 700 ? 5 : 13 },
        bands: [{ type: "band", from: v - 0.5, to: a - 0.5, color: Lab.alpha(Lab.c("--s1"), 0.07), label: "Validation" }, { type: "band", from: a - 0.5, to: x.length, color: Lab.alpha(Lab.c("--s4"), 0.08), label: "Test 2026" }, { type: "band", from: -1, to: v - 0.5, color: "rgba(0,0,0,0)", label: "Training" }] });
      Bat.legend("ov-stack-l", keys);
    };
    Lab.seg("ov-stack-v", (v) => { view = v; draw(); });
    Bat.redraw(draw);
    const D = P["day-ahead only"].test, A = P["always DC"].test, an = S.ancillary;
    const zs = await Bat.zones(), rank = zs.map((z) => Bat.zoneIncome(S, z, { conn: "d", dur: "2.0", res: "lean", fy: "2027" })).sort((a, b) => b.net - a.net);
    const ranT = zs.map((z) => Bat.zoneIncome(S, z, { conn: "t", dur: "2.0", res: "lean", fy: "2027" })).sort((a, b) => b.net - a.net);
    const card = (h, p) => `<div class="card"><b>${h}</b><p class="muted" style="margin:6px 0 0">${p}</p></div>`;
    $("ov-find").innerHTML = [
      card("Combining markets matters more than forecasting", `Day-ahead trading alone earned ${gbp(D.total)}, already ${Math.round((D.total / P["perfect, day-ahead only"].test.total) * 100)}% of perfect foresight in that market. Adding response raised income to ${gbp(n.total)}. Holding full Dynamic Containment all year earned ${gbp(A.total)}.`),
      card("A negative response price is cheap charging", `High-frequency Dynamic Regulation cleared below zero for most of 2026. The battery paid ${gbp(-an.earned_lean.DRH)} per MW to hold it, received energy through the service and sold that energy in the day-ahead market.`),
      card("Network charges decide the location", `Market income differs by ${Bat.k(Math.max(...S.regions.map((r) => S.region_lean[r].test.total)) - Math.min(...S.regions.map((r) => S.region_lean[r].test.total)))} between regions. After losses and network payments, ${rank[0].name} (distribution connected) is highest at ${Bat.k(rank[0].net)} and ${ranT[ranT.length - 1].name} (transmission connected) lowest at ${Bat.k(ranT[ranT.length - 1].net)}, before the capacity market.`),
      card("Longer batteries earn more per MW", `Without reserve, income was ${Bat.k(S.duration_lean["1.0"].test.total)} for 1 h, ${Bat.k(S.duration_lean["2.0"].test.total)} for 2 h and ${Bat.k(S.duration_lean["4.0"].test.total)} for 4 h. Per MWh of storage the order is reversed.`),
      card("Reserve looks better than it is", `Reserve adds ${Bat.k(t.total - n.total)} per MW for one small battery. The real fleet earned about ${Bat.k(S.fleet.months.filter((m) => m.m >= "2026").reduce((s, m) => s + m.reserve, 0) / S.fleet.months.filter((m) => m.m >= "2026").length)} from it, because the volume bought is small compared with the fleet.`),
      card("Above average, below the best", `Without reserve the optimiser beats ${Math.round(F.beaten["no reserve"] * 100)}% of ${F.n} real batteries of 1.5 to 3 hours. The best tenth earned ${Bat.k(F.top)} or more. With regional balancing income added the figure is ${Bat.k(lr)}.`),
    ].join("");
    flow();
  };

  // ---------------------------------------------------------------- animation of one day
  async function flow() {
    const all = await Bat.days(), items = all.slice(-60).reverse(), res = {}, busy = {};
    const get = (k) => { const d = items[((k % items.length) + items.length) % items.length]; if (!res[d] && !busy[d]) { busy[d] = 1; Bat.ask({ cmd: "day", day: d, B: Bat.REF, opt: { hurdle: 8 }, region: 4 }).then((r) => { r.lo = Math.min(...r.x.da, ...r.x.mid, 0); r.hi = Math.max(...r.x.da, ...r.x.mid); res[d] = r; }); } return res[d]; };
    get(0); get(1);
    const D0 = 0.44, D1 = 0.9, hh = (tt, R) => Math.max(0, Math.min(R.x.mid.length, Math.floor(((tt - D0) / (D1 - D0)) * R.x.mid.length)));
    const hm = (R, i) => Lab.ukHM((R.x.t0 + i * 1800) * 1000);
    const line = (g, b, ys, lo, hi, col, o = {}) => {
      const x0 = b.x + 10, w = b.w - 20, y0 = b.y + (o.top || 40), h = b.h - (o.top || 40) - (o.bot || 14);
      g.strokeStyle = Lab.c(col); g.lineWidth = o.w || 1.8; g.setLineDash(o.dash || []); g.beginPath();
      const m = Math.max(1, Math.round((o.upto ?? 1) * ys.length));
      for (let i = o.from || 0; i < m; i++) { const X = x0 + (i / (ys.length - 1)) * w, Y = y0 + h * (1 - (ys[i] - lo) / (hi - lo || 1)); i === (o.from || 0) ? g.moveTo(X, Y) : g.lineTo(X, Y); }
      g.stroke(); g.setLineDash([]);
    };
    const bars = (g, b, ys, col, o = {}) => {
      const x0 = b.x + 10, w = b.w - 20, y0 = b.y + (o.top || 40), h = b.h - (o.top || 40) - 12, z = y0 + h / 2, cw = w / ys.length;
      g.strokeStyle = Lab.c("--border-2"); g.lineWidth = 1; g.beginPath(); g.moveTo(x0, z); g.lineTo(x0 + w, z); g.stroke();
      ys.forEach((v, i) => { if (i >= (o.upto ?? 1) * ys.length) return; g.globalAlpha = o.alpha ? o.alpha(i) : 1; g.fillStyle = Lab.c(col); g.fillRect(x0 + i * cw, v > 0 ? z - (v * h) / 2 : z, Math.max(1, cw - 0.8), (Math.abs(v) * h) / 2); g.globalAlpha = 1; });
    };
    Lab.flow({
      canvas: "ovf-canvas", height: 470, minWidth: 1000, rows: 6, cycle: 16, count: () => items.length, bottomPad: 12,
      ctl: { play: "ovf-play", prev: "ovf-prev", next: "ovf-next", speed: "ovf-speed", clock: "ovf-clock" },
      clock: (k, tt) => { const R = get(k); get(k + 1); return Bat.day(items[k]) + (R && tt >= D0 && tt < D1 ? "  " + hm(R, Math.min(47, hh(tt, R))) : ""); },
      stages: [["09:00 forecast", 0, 0.14], ["09:50 day-ahead auction", 0.14, 0.28], ["14:00 ancillary auction", 0.28, D0], ["Delivery: plan again every half-hour", D0, D1], ["Settlement", D1, 1]],
      nodes: {
        data: { c: [0.005, 0.135], r: [0.6, 5.4], title: "Public data", s: [0, 0.1], color: "--s1", sub: () => "known at 09:00, day before" },
        fc: { c: [0.18, 0.39], r: [0, 3], title: "Price forecast", s: [0.04, 0.28], color: "--s1", sub: (k, t) => (t < 0.14 ? "day-ahead, £/MWh" : "forecast (grey), auction result (blue)") },
        da: { c: [0.18, 0.39], r: [3, 6], title: "Day-ahead position", s: [0.14, 0.44], color: "--s1", sub: () => "sold above zero, bought below, MW" },
        eac: { c: [0.435, 0.645], r: [0, 3], title: "Ancillary auction", s: [0.28, 0.44], color: "--s3", sub: () => "basket held in each 4 h block" },
        id: { c: [0.435, 0.645], r: [3, 6], title: "Intraday plan", s: [D0, D1], color: "--s7", sub: () => "delivered, then current plan, MW" },
        bat: { c: [0.69, 0.81], r: [0.6, 5.4], title: "Battery", s: [D0, D1], color: "--s3", sub: (k, t) => { const R = get(k); return R ? "charge, MWh" : ""; } },
        pnl: { c: [0.85, 0.995], r: [0, 6], title: "Income", s: [D0, 1], color: "--s4", sub: () => "£ per MW, cumulative" },
      },
      edges: [
        { a: "data", b: "fc", yb: 0.5, col: "--s1", s: [0, 0.14], burst: 0, n: 8 }, { a: "fc", b: "da", kind: "down", col: "--s1", s: [0.1, 0.28], burst: 1, n: 6 },
        { a: "fc", b: "eac", col: "--s3", s: [0.28, D0], burst: 2, n: 6 }, { a: "da", b: "id", col: "--s1", s: [0.28, D1], burst: 3, n: 5 }, { a: "eac", b: "id", kind: "down", col: "--s3", s: [D0 - 0.05, D1], burst: 3, n: 5 },
        { a: "id", b: "bat", ya: 0.5, yb: 0.6, col: "--s7", s: [D0, D1], trickle: 0.12 }, { a: "eac", b: "bat", ya: 0.5, yb: 0.35, col: "--s3", s: [D0, D1], trickle: 0.06 }, { a: "bat", b: "pnl", col: "--s4", s: [D0, 1], trickle: 0.12 },
      ],
      drawNode(key, b, g, k, tt, H) {
        const R = get(k);
        if (key === "data") { ["Wind forecast", "Demand forecast", "Past prices", "Gas price", "Past auctions", "Frequency"].forEach((s, i) => { const y = b.y + 52 + (i * (b.h - 64)) / 6; H.rr(g, b.x + 8, y, b.w - 16, 24, 5); g.fillStyle = Lab.alpha(Lab.c("--s1"), tt > 0.01 + i * 0.012 ? 0.18 : 0.05); g.fill(); H.text(g, s, b.x + 15, y + 12, { px: 11, col: "--text", max: b.w - 30 }); }); return; }
        if (!R) { H.text(g, "solving", b.x + 10, b.y + 50); return; }
        const T = R.x.mid.length, i = hh(tt, R);
        if (key === "fc") { const v = [...R.x.da, ...R.x.dafc], lo = Math.min(...v), hi = Math.max(...v); line(g, b, R.x.dafc, lo, hi, "--muted", { upto: H.clamp((tt - 0.03) / 0.1, 0.05, 1) }); if (tt > 0.16) line(g, b, R.x.da, lo, hi, "--s1", { upto: H.clamp((tt - 0.16) / 0.08, 0.05, 1), w: 2.2 }); H.text(g, "£" + Math.round(hi), b.x + b.w - 8, b.y + 14, { align: "right", mono: true, px: 10.5 }); }
        if (key === "da" && tt > 0.12) bars(g, b, R.q, "--s1", { upto: H.clamp((tt - 0.12) / 0.1, 0, 1) });
        if (key === "eac") R.blocks.forEach((q, j) => { const rh = (b.h - 42) / 6, y = b.y + 38 + j * rh, on = tt > 0.3 + j * 0.018, cur = tt >= D0 && tt < D1 && +R.x.blk[Math.min(T - 1, i)] === j;
          if (cur) { g.fillStyle = Lab.alpha(Lab.c("--s3"), 0.2); g.fillRect(b.x + 5, y, b.w - 10, rh - 1); }
          H.text(g, `${String((23 + j * 4) % 24).padStart(2, "0")}:00`, b.x + 9, y + rh / 2, { mono: true, px: 10.5 }); if (on) H.text(g, q.name, b.x + 50, y + rh / 2, { px: 10.5, col: "--text", max: b.w - 106 }); if (on) H.text(g, "£" + Math.round(q.rev), b.x + b.w - 9, y + rh / 2, { mono: true, px: 10.5, align: "right", col: "--text" }); });
        if (key === "id" && tt >= D0 - 0.02) { const pl = R.plans[Math.min(T - 1, i)].net; bars(g, b, Array.from({ length: T }, (_, j) => (j < i ? R.net[j] + 2 * R.bm[j] : pl[j])), "--s7", { alpha: (j) => (j < i ? 1 : 0.35) }); const x = b.x + 10 + (i / T) * (b.w - 20); g.strokeStyle = Lab.c("--text"); g.lineWidth = 1; g.beginPath(); g.moveTo(x, b.y + 38); g.lineTo(x, b.y + b.h - 8); g.stroke(); }
        if (key === "bat") {
          const s = tt < D0 ? R.soc[0] : R.soc[Math.min(T, i)], bx = b.x + b.w * 0.24, bw = b.w * 0.52, by = b.y + 62, bh = b.h - 122;
          g.fillStyle = Lab.c("--border-2"); H.rr(g, bx + bw * 0.32, by - 9, bw * 0.36, 10, 3); g.fill();
          H.rr(g, bx, by, bw, bh, 8); g.lineWidth = 2; g.strokeStyle = Lab.c("--border-2"); g.stroke();
          g.save(); H.rr(g, bx + 3, by + 3, bw - 6, bh - 6, 6); g.clip(); const h = (bh - 6) * (s / 2); g.fillStyle = Lab.c("--s3"); g.globalAlpha = 0.85; g.fillRect(bx, by + bh - 3 - h, bw, h); g.restore();
          H.text(g, s.toFixed(2), b.x + b.w / 2, by + bh / 2, { align: "center", mono: true, w: 600, px: 16, col: "--text" });
          const a = tt < D0 || i >= T ? 0 : R.net[i]; H.text(g, a > 0.02 ? `▲ selling ${a.toFixed(2)} MW` : a < -0.02 ? `▼ buying ${(-a).toFixed(2)} MW` : "idle", b.x + b.w / 2, b.y + b.h - 40, { align: "center", px: 11.5, col: "--text", w: 600 });
          H.text(g, tt >= D0 ? `£${R.x.mid[Math.min(T - 1, i)].toFixed(0)}/MWh` : "", b.x + b.w / 2, b.y + b.h - 20, { align: "center", mono: true, px: 11 });
        }
        if (key === "pnl") {
          const sum = (a) => { let s = 0; for (let j = 0; j < i; j++) s += a[j]; return s; };
          const f = tt < D0 ? 0 : 1, anc = f * sum(R.hh.anc), v = [["Day-ahead", f * sum(R.hh.da), "--s1"], ["Ancillary", anc, "--s3"], ["Intraday", f * sum(R.hh.id), "--s7"], ["Balancing", f * sum(R.hh.bm), "--s2"]];
          const sc = Math.max(100, ...["da", "anc", "id", "bm"].map((q) => Math.abs(R.hh[q].reduce((s, z) => s + z, 0)))) * 1.3, rh = (b.h - 120) / 4, mid = b.x + b.w * 0.5;
          v.forEach(([n, x, c], j) => { const y = b.y + 44 + j * rh; H.text(g, n, b.x + 9, y + 6, { px: 11 }); H.text(g, gbp(x), b.x + b.w - 9, y + 6, { px: 11, mono: true, col: "--text", align: "right", w: 600 }); g.strokeStyle = Lab.c("--border-2"); g.lineWidth = 1; g.beginPath(); g.moveTo(mid, y + 16); g.lineTo(mid, y + 34); g.stroke(); const w = (H.clamp(x / sc, -1, 1) * (b.w - 24)) / 2; g.fillStyle = Lab.c(c); g.fillRect(Math.min(mid, mid + w), y + 19, Math.abs(w), 12); });
          const tot = v.reduce((s, x) => s + x[1], 0); H.text(g, "Total", b.x + 9, b.y + b.h - 52, { px: 12 }); H.text(g, gbp(tot), b.x + 9, b.y + b.h - 27, { px: 22, mono: true, w: 650, col: "--text" });
        }
      },
    });
  }
})();
