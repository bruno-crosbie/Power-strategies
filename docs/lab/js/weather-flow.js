// Weather fade, round 3: animated pipeline (data in -> cut-off -> features -> ridge -> fair price and limit orders
// -> auction -> settlement -> portfolio book), synchronised charts for the day being processed, and a
// variation panel that re-scores both models from the exported walk-forward predictions.
(function () {
  const { Plot, gbp, gbpShort, fmtNum } = LabPlot;
  const $ = Lab.$;
  let F, N, days = [], dayStart = [], dayLen = [], refitOf = {}, betaOf = {};
  let plots = {}, seq = [], cur = 0, t = 0, playing = true, speed = 1, range = "recent";
  let parts = [], lastTs = 0, lastChart = 0, wShown = null, refitFlash = 0, booted = false;
  const DAY_SECONDS = 10;           // one delivery day per 10 s at 1x
  const WEIGHTS = { s: 3, l: 0.5 }; // live portfolio weights (portfolio.json)

  // ------------------------------------------------------------------ data
  // The full history is refreshed by hand; the paper-trade job writes the last 45 days to a small file.
  // Days in the small file replace the same days in the full file.
  function merge(full, rec) {
    if (!rec || !rec.day.length) return full;
    const first = rec.day[0], cut = full.day.findIndex((d) => d >= first), n = cut < 0 ? full.day.length : cut;
    const out = Object.assign({}, full, { generated_utc: rec.generated_utc, split: rec.split, params: rec.params });
    const cat = (a, b) => a.slice(0, n).concat(b);
    for (const k of Object.keys(full)) if (Array.isArray(full[k]) && full[k].length === full.day.length) out[k] = cat(full[k], rec[k]);
    out.contrib10 = {}; for (const c of Object.keys(full.contrib10)) out.contrib10[c] = cat(full.contrib10[c], rec.contrib10[c]);
    const seen = new Set(rec.refits.map((r) => r.month));
    out.refits = full.refits.filter((r) => !seen.has(r.month)).concat(rec.refits);
    return out;
  }
  function prep(d) {
    F = d; N = d.day.length;
    const tenth = (a) => a.map((v) => (v == null ? null : v / 10));
    d.hour_eff = tenth(d.hour_eff10); d.contrib = {};
    for (const k of Object.keys(d.contrib10)) d.contrib[k] = tenth(d.contrib10[k]);
    for (let i = 0; i < N; i++) if (i === 0 || d.day[i] !== d.day[i - 1]) { days.push(d.day[i]); dayStart.push(i); }
    for (let k = 0; k < days.length; k++) dayLen.push((k + 1 < days.length ? dayStart[k + 1] : N) - dayStart[k]);
    d.refits.forEach((r, k) => { refitOf[r.month] = k; betaOf[r.month] = r.beta; });
    // cumulative P&L per day, both models
    F.dayPnl = days.map((_, k) => { let s = 0, l = 0; for (let i = dayStart[k]; i < dayStart[k] + dayLen[k]; i++) { s += F.pnl_s[i] || 0; l += F.pnl_l[i] || 0; } return [s, l]; });
  }
  const period = (day) => (day <= F.split.train_end ? "train" : day <= F.split.valid_end ? "val" : day < F.split.live_start ? "test" : "live");
  const visible = (day) => period(day) !== "test" || Lab.testOpen;
  function buildSeq() {
    const lo = range === "all" ? "" : range === "recent" ? "2026-01-01" : F.split.live_start;
    seq = days.map((d, k) => k).filter((k) => days[k] >= lo && visible(days[k]));
    if (!seq.length) seq = days.map((d, k) => k).filter((k) => visible(days[k]));
    cur = Math.min(cur, seq.length - 1);
  }

  // ------------------------------------------------------------------ layout of the diagram
  const COLS = { src: [0.01, 0.16], gate: [0.205, 0.265], feat: [0.31, 0.53], mod: [0.575, 0.765], out: [0.81, 0.99] };
  function layout(W, H) {
    const top = 46, bot = H - 10, rows = 5, rh = (bot - top) / rows;
    const box = (c, y0, y1) => ({ x: COLS[c][0] * W, w: (COLS[c][1] - COLS[c][0]) * W, y: top + y0 * rh + 5, h: (y1 - y0) * rh - 10 });
    return {
      src: [0, 1, 2, 3, 4].map((r) => box("src", r, r + 1)),
      gate: box("gate", 0, 5),
      feat: box("feat", 0, 5),
      model: box("mod", 0, 2.5),
      orders: box("mod", 2.5, 5),
      auction: box("out", 0, 1.55),
      settle: box("out", 1.55, 3.2),
      book: box("out", 3.2, 5),
    };
  }
  const SRC = [
    { t: "Elexon WINDFOR", s: "GB wind forecast", c: "--s3" },
    { t: "Elexon NDF", s: "national demand forecast", c: "--s7" },
    { t: "ONS gas SAP", s: "daily gas price, 10-day lag", c: "--s4" },
    { t: "N2EX day-ahead", s: "D-1 prices, price level", c: "--s1" },
    { t: "Elexon MID", s: "intraday index, D-2 spread", c: "--s2" },
  ];
  // stage boundaries within one day cycle
  const ST = { gate: 0.22, feat: 0.32, model: 0.42, auction: 0.52, deliv: 0.56, delivEnd: 0.9 };
  const STAGES = [["Ingest", 0, ST.gate], ["Features", ST.gate, ST.feat], ["Model", ST.feat, ST.model], ["Orders + auction", ST.model, ST.deliv], ["Delivery + settlement", ST.deliv, ST.delivEnd], ["Feedback", ST.delivEnd, 1]];

  function clockText(k, tt) {
    const D = new Date(days[k] + "T00:00:00Z"), prev = new Date(D - 864e5);
    const f = (d) => d.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" });
    const hm = (m) => String(Math.floor(m / 60)).padStart(2, "0") + ":" + String(Math.floor(m % 60)).padStart(2, "0");
    if (tt < ST.gate) return `D-1 ${f(prev)} ${hm(360 + (tt / ST.gate) * 180)}`;
    if (tt < ST.auction) return `D-1 ${f(prev)} ${hm(540 + ((tt - ST.gate) / (ST.auction - ST.gate)) * 50)}`;
    if (tt < ST.deliv) return `D-1 ${f(prev)} ${hm(590 + ((tt - ST.auction) / (ST.deliv - ST.auction)) * 200)}`;
    if (tt < ST.delivEnd) return `D ${f(D)} ${hm(((tt - ST.deliv) / (ST.delivEnd - ST.deliv)) * 1440)}`;
    return `D+1 ${f(new Date(+D + 864e5))} 06:00`;
  }
  const delivHour = (k, tt) => (tt < ST.deliv ? -1 : tt >= ST.delivEnd ? dayLen[k] : Math.floor(((tt - ST.deliv) / (ST.delivEnd - ST.deliv)) * dayLen[k]));
  function focusRow(k, tt) {
    const h = delivHour(k, tt);
    if (h >= 0 && h < dayLen[k]) return dayStart[k] + h;
    // before delivery: the hour with the strongest signal that day
    let best = dayStart[k] + Math.min(17, dayLen[k] - 1), bv = -1;
    for (let i = dayStart[k]; i < dayStart[k] + dayLen[k]; i++) { const v = Math.abs(F.pred[i] || 0) + (F.pos_l[i] ? 5 : 0); if (v > bv) { bv = v; best = i; } }
    return best;
  }

  // ------------------------------------------------------------------ drawing helpers
  function rr(g, x, y, w, h, r) { g.beginPath(); g.moveTo(x + r, y); g.arcTo(x + w, y, x + w, y + h, r); g.arcTo(x + w, y + h, x, y + h, r); g.arcTo(x, y + h, x, y, r); g.arcTo(x, y, x + w, y, r); g.closePath(); }
  function node(g, b, title, sub, on, col) {
    g.save();
    rr(g, b.x, b.y, b.w, b.h, 9);
    g.fillStyle = Lab.c("--panel-2"); g.fill();
    g.lineWidth = on ? 1.8 : 1; g.strokeStyle = on ? Lab.c(col || "--s1") : Lab.c("--border-2");
    if (on) { g.shadowColor = Lab.alpha(Lab.c(col || "--s1"), 0.55); g.shadowBlur = 14; }
    g.stroke(); g.restore();
    g.fillStyle = Lab.c("--text"); g.font = "600 12px " + Lab.c("--sans"); g.textAlign = "left"; g.textBaseline = "top";
    g.fillText(title, b.x + 9, b.y + 7, b.w - 14);
    if (sub) { g.fillStyle = Lab.c("--muted"); g.font = "11px " + Lab.c("--sans"); g.fillText(sub, b.x + 9, b.y + 22, b.w - 14); }
  }
  const mono = (g, px, w) => (g.font = `${w || 500} ${px}px ` + Lab.c("--mono"));
  function edge(a, b, bend) {
    const x0 = a.x + a.w, y0 = a.y + a.h / 2, x1 = b.x, y1 = b.y + b.h / 2, dx = (x1 - x0) * (bend || 0.5);
    return [x0, y0, x0 + dx, y0, x1 - dx, y1, x1, y1];
  }
  function bez(P, u) {
    const v = 1 - u;
    return [v * v * v * P[0] + 3 * v * v * u * P[2] + 3 * v * u * u * P[4] + u * u * u * P[6], v * v * v * P[1] + 3 * v * v * u * P[3] + 3 * v * u * u * P[5] + u * u * u * P[7]];
  }
  function drawEdge(g, P, on, col, dash) {
    g.save(); g.beginPath(); g.moveTo(P[0], P[1]); g.bezierCurveTo(P[2], P[3], P[4], P[5], P[6], P[7]);
    g.strokeStyle = on ? Lab.alpha(Lab.c(col), 0.55) : Lab.alpha(Lab.c("--muted"), 0.22); g.lineWidth = on ? 1.6 : 1;
    if (dash) g.setLineDash([5, 5]);
    g.stroke(); g.restore();
  }
  function spawn(P, col, n, sp) { for (let j = 0; j < n; j++) parts.push({ P, u: -Math.random() * 0.25, sp: sp || 0.9 + Math.random() * 0.4, col }); }

  // ------------------------------------------------------------------ main canvas
  let cv, g, W = 0, H = 0, L, E;
  function resize() {
    const r = cv.parentElement.getBoundingClientRect(), dpr = devicePixelRatio || 1;
    W = Math.max(940, r.width); H = 520;
    if (cv.width !== Math.round(W * dpr)) { cv.width = W * dpr; cv.height = H * dpr; cv.style.width = W + "px"; cv.style.height = H + "px"; }
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    L = layout(W, H);
    E = {
      src: L.src.map((s) => edge(s, L.gate)),
      gate: edge(L.gate, L.feat),
      feat: edge(L.feat, L.model),
      featOrd: edge(L.feat, L.orders),
      mod: [L.model.x + L.model.w / 2, L.model.y + L.model.h, L.model.x + L.model.w / 2, L.model.y + L.model.h + 8, L.orders.x + L.orders.w / 2, L.orders.y - 8, L.orders.x + L.orders.w / 2, L.orders.y],
      ord: edge(L.orders, L.auction),
      auct: [L.auction.x + L.auction.w / 2, L.auction.y + L.auction.h, L.auction.x + L.auction.w / 2, L.auction.y + L.auction.h + 6, L.settle.x + L.settle.w / 2, L.settle.y - 6, L.settle.x + L.settle.w / 2, L.settle.y],
      settle: [L.settle.x + L.settle.w / 2, L.settle.y + L.settle.h, L.settle.x + L.settle.w / 2, L.settle.y + L.settle.h + 6, L.book.x + L.book.w / 2, L.book.y - 6, L.book.x + L.book.w / 2, L.book.y],
      // feedback: settlement -> features (D-2 spread, wind error) and -> model (monthly refit), routed along the bottom
      fbFeat: [L.settle.x, L.settle.y + L.settle.h * 0.7, L.settle.x - 120, H - 4, L.feat.x + L.feat.w * 0.7, H + 30, L.feat.x + L.feat.w * 0.55, L.feat.y + L.feat.h],
      fbModel: [L.settle.x, L.settle.y + L.settle.h * 0.35, L.settle.x - 30, L.settle.y + L.settle.h * 0.35, L.model.x + L.model.w + 30, L.model.y + L.model.h * 0.6, L.model.x + L.model.w, L.model.y + L.model.h * 0.6],
    };
  }

  function weightsFor(k) {
    const r = F.refits[refitOf[days[k].slice(0, 7)]];
    return r ? r.w : null;
  }

  function draw(dt) {
    const k = seq[cur], tt = t, i0 = dayStart[k], n = dayLen[k], fi = focusRow(k, tt), dh = delivHour(k, tt);
    g.clearRect(0, 0, W, H);
    // stage strip
    const sx = 10, sw = W - 20;
    STAGES.forEach(([name, a, b]) => {
      const x = sx + a * sw, w = (b - a) * sw, on = tt >= a && tt < b;
      rr(g, x + 2, 6, w - 4, 22, 6); g.fillStyle = on ? Lab.alpha(Lab.c("--s1"), 0.22) : Lab.c("--panel-2"); g.fill();
      if (tt >= a) { g.save(); rr(g, x + 2, 6, (w - 4) * Math.min(1, (tt - a) / (b - a)), 22, 6); g.fillStyle = Lab.alpha(Lab.c("--s1"), on ? 0.35 : 0.12); g.fill(); g.restore(); }
      g.fillStyle = on ? Lab.c("--text") : Lab.c("--muted"); g.font = (on ? "600 " : "") + "11.5px " + Lab.c("--sans"); g.textAlign = "center"; g.textBaseline = "middle";
      g.fillText(name, x + w / 2, 17);
    });
    g.textAlign = "right"; g.fillStyle = Lab.c("--muted"); g.font = "11px " + Lab.c("--sans");

    const inStage = (a, b) => tt >= a && tt < b;
    // edges
    E.src.forEach((P, j) => drawEdge(g, P, inStage(0, ST.gate), SRC[j].c));
    drawEdge(g, E.gate, inStage(ST.gate, ST.feat), "--s1");
    drawEdge(g, E.feat, inStage(ST.feat, ST.model), "--s1");
    drawEdge(g, E.featOrd, inStage(ST.feat, ST.model), "--s1");
    drawEdge(g, E.mod, inStage(ST.feat, ST.model), "--s1");
    drawEdge(g, E.ord, inStage(ST.model, ST.deliv), "--s2");
    drawEdge(g, E.auct, inStage(ST.deliv, ST.delivEnd), "--s2");
    drawEdge(g, E.settle, inStage(ST.deliv, 1), "--pos");
    drawEdge(g, E.fbFeat, inStage(ST.delivEnd, 1), "--s4", true);
    drawEdge(g, E.fbModel, inStage(ST.delivEnd, 1) && refitNext(), "--s4", true);

    // ---------------- sources
    const wf = dayMean(F.wind_fc, k), dm = dayMean(F.demand_fc, k);
    const vals = [`${(wf / 1000).toFixed(1)} GW mean`, `${(dm / 1000).toFixed(1)} GW mean`, F.gas[i0] != null ? `${F.gas[i0].toFixed(0)} p/therm` : "–", `£${(F.level[i0] || 0).toFixed(0)}/MWh D-1 mean`, F.sp_d2m[i0] != null ? `${F.sp_d2m[i0] >= 0 ? "+" : "−"}£${Math.abs(F.sp_d2m[i0]).toFixed(1)} D-2 spread` : "–"];
    L.src.forEach((b, j) => {
      node(g, b, SRC[j].t, SRC[j].s, inStage(0, ST.gate), SRC[j].c);
      mono(g, 12.5, 600); g.fillStyle = Lab.c(SRC[j].c); g.textAlign = "left"; g.textBaseline = "bottom";
      g.fillText(vals[j], b.x + 9, b.y + b.h - 6, b.w - 14);
      // sparkline of the day's forecast for wind and demand
      if (j < 2) {
        const arr = j ? F.demand_fc : F.wind_fc; let lo = Infinity, hi = -Infinity;
        for (let q = i0; q < i0 + n; q++) { const v = arr[q]; if (v != null) { lo = Math.min(lo, v); hi = Math.max(hi, v); } }
        const x0 = b.x + b.w * 0.58, w = b.w * 0.38, y0 = b.y + b.h - 8, h = b.h * 0.42;
        g.beginPath(); for (let q = 0; q < n; q++) { const v = arr[i0 + q]; const X = x0 + (q / (n - 1)) * w, Y = y0 - ((v - lo) / Math.max(1, hi - lo)) * h; q ? g.lineTo(X, Y) : g.moveTo(X, Y); }
        g.strokeStyle = Lab.c(SRC[j].c); g.lineWidth = 1.3; g.stroke();
      }
    });

    // ---------------- cut-off gate with clock
    const gb = L.gate, closed = tt >= ST.gate;
    node(g, gb, "Cut-off", "", Math.abs(tt - ST.gate) < 0.03, "--warn");
    g.fillStyle = Lab.c("--muted"); g.font = "11px " + Lab.c("--sans"); g.textAlign = "center"; g.textBaseline = "top";
    ["09:00 UK", "on D-1"].forEach((s, q) => g.fillText(s, gb.x + gb.w / 2, gb.y + 24 + q * 13));
    const cx = gb.x + gb.w / 2, cy = gb.y + gb.h * 0.36, R = Math.min(gb.w * 0.36, 24);
    const mins = tt < ST.gate ? 360 + (tt / ST.gate) * 180 : tt < ST.deliv ? 540 + ((tt - ST.gate) / (ST.deliv - ST.gate)) * 250 : ((tt - ST.deliv) / (1 - ST.deliv)) * 1440;
    g.beginPath(); g.arc(cx, cy, R, 0, 7); g.strokeStyle = Lab.c("--border-2"); g.lineWidth = 1.5; g.stroke();
    const ha = ((mins / 60) % 12) / 12 * 2 * Math.PI - Math.PI / 2, ma = ((mins % 60) / 60) * 2 * Math.PI - Math.PI / 2;
    g.strokeStyle = Lab.c("--text"); g.lineWidth = 2; g.beginPath(); g.moveTo(cx, cy); g.lineTo(cx + Math.cos(ha) * R * 0.55, cy + Math.sin(ha) * R * 0.55); g.stroke();
    g.lineWidth = 1.2; g.beginPath(); g.moveTo(cx, cy); g.lineTo(cx + Math.cos(ma) * R * 0.85, cy + Math.sin(ma) * R * 0.85); g.stroke();
    // gate bars
    const gy = gb.y + gb.h * 0.55, gh = gb.h * 0.38;
    for (let q = 0; q < 5; q++) {
      const yy = gy + (q / 4) * gh;
      g.strokeStyle = closed ? Lab.c("--warn") : Lab.alpha(Lab.c("--pos"), 0.8); g.lineWidth = 3; g.beginPath();
      if (closed) { g.moveTo(gb.x + 8, yy); g.lineTo(gb.x + gb.w - 8, yy); } else { g.moveTo(gb.x + 8, yy); g.lineTo(gb.x + 14, yy); g.moveTo(gb.x + gb.w - 14, yy); g.lineTo(gb.x + gb.w - 8, yy); }
      g.stroke();
    }
    g.fillStyle = closed ? Lab.c("--warn") : Lab.c("--pos"); g.font = "600 10.5px " + Lab.c("--sans"); g.textAlign = "center"; g.textBaseline = "bottom";
    g.fillText(closed ? "closed" : "open", cx, gb.y + gb.h - 6);

    // ---------------- features: contribution to the predicted spread, focus hour
    const fb = L.feat;
    node(g, fb, "Feature build", `contribution to predicted spread, ${hourLabel(fi)} · £/MWh`, inStage(ST.gate, ST.model), "--s1");
    const fe = F.feats, rowH = (fb.h - 46) / (fe.length + 1), grow = clamp((tt - ST.gate) / (ST.feat - ST.gate) * 1.2, 0, 1);
    const cmax = 8, mid = fb.x + fb.w * 0.64, half = fb.w * 0.17;
    g.strokeStyle = Lab.c("--border-2"); g.lineWidth = 1; g.beginPath(); g.moveTo(mid, fb.y + 40); g.lineTo(mid, fb.y + fb.h - 6); g.stroke();
    const rowsC = fe.map((f) => F.contrib[f.id][fi] || 0).concat([F.hour_eff[fi] || 0]);
    const SHORT = { res_rel: "Residual vs 28 d, hour", res_day_rel: "Residual vs 28 d, day", res_vs_prev: "Residual vs yesterday", wind_share: "Wind share of demand", dem: "Demand level", ihr_prev: "Heat rate, D-1", dprev_rel: "D-1 price shape", sp_d2: "D-2 spread, hour", sp_d2m: "D-2 spread, day", werr: "D-2 wind error", weekend: "Weekend" };
    const labels = fe.map((f) => SHORT[f.id] || f.label).concat(["Hour + intercept"]);
    rowsC.forEach((v, q) => {
      const y = fb.y + 42 + q * rowH;
      g.fillStyle = Lab.c("--muted"); g.font = "11px " + Lab.c("--sans"); g.textAlign = "left"; g.textBaseline = "middle";
      g.fillText(labels[q], fb.x + 9, y + rowH / 2);
      const w = clamp(v / cmax, -1, 1) * half * grow;
      g.fillStyle = v >= 0 ? Lab.c("--long") : Lab.c("--short"); g.globalAlpha = 0.85;
      g.fillRect(Math.min(mid, mid + w), y + rowH * 0.22, Math.abs(w), rowH * 0.56); g.globalAlpha = 1;
      mono(g, 10.5); g.fillStyle = Lab.c("--text"); g.textAlign = "right";
      if (grow > 0.5) g.fillText((v >= 0 ? "+" : "−") + Math.abs(v).toFixed(1), fb.x + fb.w - 8, y + rowH / 2);
    });

    // ---------------- model: weights at the current refit, animated on refit
    const mb = L.model, wt = weightsFor(k), rf = F.refits[refitOf[days[k].slice(0, 7)]];
    if (wt) {
      if (!wShown) wShown = Object.assign({}, wt);
      for (const f of fe) wShown[f.id] += (wt[f.id] - wShown[f.id]) * Math.min(1, dt * 4);
    }
    node(g, mb, "Ridge regression", rf ? `refit ${rf.month} on ${rf.n_train_days.toLocaleString()} days (to ${rf.train_to})` : "", inStage(ST.feat, ST.model) || refitFlash > 0, refitFlash > 0 ? "--s4" : "--s1");
    if (wShown) {
      const bx = mb.x + 12, bw = mb.w - 24, by = mb.y + 44, bh = mb.h - 70, zero = by + bh / 2, wmax = 4;
      g.strokeStyle = Lab.c("--border-2"); g.beginPath(); g.moveTo(bx, zero); g.lineTo(bx + bw, zero); g.stroke();
      const cw = bw / fe.length;
      fe.forEach((f, q) => {
        const v = wShown[f.id], h = clamp(v / wmax, -1, 1) * (bh / 2);
        g.fillStyle = v >= 0 ? Lab.c("--long") : Lab.c("--short");
        g.fillRect(bx + q * cw + cw * 0.18, Math.min(zero, zero - h), cw * 0.64, Math.abs(h) || 1);
      });
      g.fillStyle = Lab.c("--faint"); g.font = "10.5px " + Lab.c("--sans"); g.textAlign = "left"; g.textBaseline = "bottom";
      g.fillText("weight per 1σ of each input, £/MWh · α = " + F.params.spread.alpha, mb.x + 10, mb.y + mb.h - 6);
      if (refitFlash > 0) { g.fillStyle = Lab.c("--warn"); g.font = "600 11px " + Lab.c("--sans"); g.textAlign = "right"; g.fillText("refit", mb.x + mb.w - 10, mb.y + mb.h - 6); }
    }

    // ---------------- orders
    const ob = L.orders, show = tt >= ST.feat + 0.03;
    node(g, ob, "Fair price and orders", hourLabel(fi) + ", set before the auction", inStage(ST.model, ST.deliv), "--s2");
    if (show) {
      const pr = F.pred[fi], fair = F.fair[fi], bb = F.buy_below[fi], sa = F.sell_above[fi];
      const line = (y, lab, val, col) => { g.font = "11px " + Lab.c("--sans"); g.fillStyle = Lab.c("--muted"); g.textAlign = "left"; g.textBaseline = "middle"; g.fillText(lab, ob.x + 10, y); mono(g, 12, 600); g.fillStyle = col ? Lab.c(col) : Lab.c("--text"); g.textAlign = "right"; g.fillText(val, ob.x + ob.w - 10, y); };
      const y0 = ob.y + 50, dy = Math.min(22, (ob.h - 60) / 5);
      line(y0, "Predicted MID − DA", pr == null ? "–" : (pr >= 0 ? "+" : "−") + "£" + Math.abs(pr).toFixed(1), pr > F.params.spread.th ? "--long" : pr < -F.params.spread.th ? "--short" : null);
      line(y0 + dy, "Spread model order", sideTxt(F.pos_s[fi]), F.pos_s[fi] > 0 ? "--long" : F.pos_s[fi] < 0 ? "--short" : "--muted");
      line(y0 + 2 * dy, "Fair day-ahead price", fair == null ? "no order" : "£" + fair.toFixed(1));
      line(y0 + 3 * dy, "Buy 10 MW if DA below", bb == null ? "–" : "£" + bb.toFixed(1), "--long");
      line(y0 + 4 * dy, "Sell 10 MW if DA above", sa == null ? "–" : "£" + sa.toFixed(1), "--short");
    }

    // ---------------- auction
    const ab = L.auction, cleared = tt >= ST.auction;
    node(g, ab, "N2EX auction 09:50 D-1", cleared ? `${hourLabel(fi)} cleared` : "awaiting result", inStage(ST.model, ST.deliv), "--s2");
    if (cleared) {
      mono(g, 18, 650); g.fillStyle = Lab.c("--text"); g.textAlign = "left"; g.textBaseline = "bottom";
      g.fillText("£" + (F.da[fi] != null ? F.da[fi].toFixed(2) : "–"), ab.x + 10, ab.y + ab.h - 8);
      chip(g, ab.x + ab.w - 10, ab.y + ab.h - 10, "spread " + sideTxt(F.pos_s[fi]), F.pos_s[fi]);
      chip(g, ab.x + ab.w - 10, ab.y + ab.h - 30, "limit " + sideTxt(F.pos_l[fi]), F.pos_l[fi]);
    }

    // ---------------- settlement
    const sb = L.settle, settled = dh > fi - i0 || tt >= ST.delivEnd;
    let ds = 0, dl = 0;
    for (let q = 0; q < Math.min(n, Math.max(0, dh)); q++) { ds += F.pnl_s[i0 + q] || 0; dl += F.pnl_l[i0 + q] || 0; }
    node(g, sb, "Settlement on day D", dh >= 0 ? `${Math.min(dh, n)} of ${n} hours settled at MID` : "delivery not started", inStage(ST.deliv, ST.delivEnd), "--pos");
    if (dh >= 0) {
      const yy = sb.y + 44, dy2 = Math.min(19, (sb.h - 50) / 3);
      const ln = (y, lab, val, v) => { g.font = "11px " + Lab.c("--sans"); g.fillStyle = Lab.c("--muted"); g.textAlign = "left"; g.textBaseline = "middle"; g.fillText(lab, sb.x + 10, y); mono(g, 12, 600); g.fillStyle = v == null ? Lab.c("--text") : Lab.c(v > 0 ? "--pos" : v < 0 ? "--neg" : "--muted"); g.textAlign = "right"; g.fillText(val, sb.x + sb.w - 10, y); };
      ln(yy, `MID ${hourLabel(fi)}`, settled && F.mid[fi] != null ? "£" + F.mid[fi].toFixed(2) : "…");
      ln(yy + dy2, "Day P&L, spread", gbp(ds), ds);
      ln(yy + 2 * dy2, "Day P&L, limit", gbp(dl), dl);
    }

    // ---------------- portfolio book
    const pb = L.book;
    let cs = 0, cl = 0;
    for (let q = 0; q < cur; q++) { cs += F.dayPnl[seq[q]][0]; cl += F.dayPnl[seq[q]][1]; }
    if (tt >= ST.deliv) { cs += ds; cl += dl; }
    const book = WEIGHTS.s * cs + WEIGHTS.l * cl;
    node(g, pb, "Portfolio book", `weights ${WEIGHTS.s}× spread, ${WEIGHTS.l}× limit`, inStage(ST.deliv, 1), "--pos");
    mono(g, 17, 650); g.fillStyle = Lab.c(book >= 0 ? "--pos" : "--neg"); g.textAlign = "left"; g.textBaseline = "top";
    g.fillText(gbp(book), pb.x + 10, pb.y + 40);
    g.font = "11px " + Lab.c("--sans"); g.fillStyle = Lab.c("--muted");
    g.fillText(`since ${days[seq[0]]}, with imbalance and REMIT`, pb.x + 10, pb.y + 62, pb.w - 18);
    g.fillText("daily P&L feeds the weight search", pb.x + 10, pb.y + 76, pb.w - 18);

    // feedback labels
    if (inStage(ST.delivEnd, 1)) {
      g.fillStyle = Lab.c("--s4"); g.font = "600 11px " + Lab.c("--sans"); g.textAlign = "center"; g.textBaseline = "bottom";
      g.fillText("realised spread and wind error become D+2 inputs", (L.feat.x + L.feat.w + L.settle.x) / 2 - 20, H - 6);
      if (refitNext()) g.fillText("month end: refit on all settled days", (L.model.x + L.model.w + L.settle.x) / 2 + 10, L.model.y + L.model.h * 0.6 - 8);
    }

    // particles
    for (const p of parts) {
      p.u += dt * p.sp * speedMul();
      if (p.u < 0 || p.u > 1) continue;
      const [x, y] = bez(p.P, p.u);
      g.beginPath(); g.arc(x, y, 3.2, 0, 7); g.fillStyle = Lab.c(p.col); g.shadowColor = Lab.c(p.col); g.shadowBlur = 8; g.fill(); g.shadowBlur = 0;
    }
    parts = parts.filter((p) => p.u <= 1);
  }
  const speedMul = () => Math.min(4, Math.sqrt(speed));
  function chip(g, xr, yb, txt, pos) {
    g.font = "600 10.5px " + Lab.c("--sans"); const w = g.measureText(txt).width + 12;
    rr(g, xr - w, yb - 15, w, 16, 8); g.fillStyle = pos > 0 ? Lab.alpha(Lab.c("--long"), 0.25) : pos < 0 ? Lab.alpha(Lab.c("--short"), 0.25) : Lab.c("--panel"); g.fill();
    g.fillStyle = pos ? Lab.c("--text") : Lab.c("--muted"); g.textAlign = "center"; g.textBaseline = "middle"; g.fillText(txt, xr - w / 2, yb - 7);
  }
  const sideTxt = (p) => (p > 0 ? "buy" : p < 0 ? "sell" : "none");
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const hourLabel = (i) => String(F.hour_uk[i]).padStart(2, "0") + ":00";
  function dayMean(arr, k) { let s = 0, c = 0; for (let i = dayStart[k]; i < dayStart[k] + dayLen[k]; i++) if (arr[i] != null) { s += arr[i]; c++; } return c ? s / c : 0; }
  function refitNext() { const k = seq[cur], nk = seq[cur + 1]; return nk != null && days[nk].slice(0, 7) !== days[k].slice(0, 7); }

  // spawn particles on stage entry
  let lastStage = -1, lastDh = -1;
  function events(prevT) {
    const k = seq[cur];
    const st = STAGES.findIndex(([, a, b]) => t >= a && t < b);
    if (st !== lastStage) {
      if (st === 1) spawn(E.gate, "--s1", 6);
      if (st === 2) { spawn(E.feat, "--s1", 5); spawn(E.featOrd, "--s1", 4); spawn(E.mod, "--s1", 3, 1.4); }
      if (st === 3) spawn(E.ord, "--s2", 5);
      if (st === 5) { spawn(E.fbFeat, "--s4", 5, 0.8); if (refitNext()) spawn(E.fbModel, "--s4", 5, 0.8); }
      lastStage = st;
    }
    if (st === 0 && Math.random() < 0.35 * speedMul()) { const j = Math.floor(Math.random() * 5); spawn(E.src[j], SRC[j].c, 1); }
    const dh = delivHour(k, t);
    if (dh !== lastDh && dh >= 0 && dh <= dayLen[k]) {
      const i = dayStart[k] + dh - 1;
      if (dh > 0 && (F.pos_s[i] || F.pos_l[i])) { spawn(E.auct, "--s2", 1, 1.6); spawn(E.settle, (F.pnl_s[i] || 0) + (F.pnl_l[i] || 0) >= 0 ? "--pos" : "--neg", 2, 1.6); }
      lastDh = dh;
    }
  }

  // ------------------------------------------------------------------ synchronised charts
  function chartsDay() {
    const k = seq[cur], i0 = dayStart[k], n = dayLen[k], tt = t, dh = delivHour(k, tt);
    const xs = [...Array(n).keys()], at = (arr) => xs.map((q) => arr[i0 + q]);
    const cleared = tt >= ST.auction, fi = focusRow(k, tt) - i0;
    const fair = at(F.fair), bb = at(F.buy_below), sa = at(F.sell_above), da = at(F.da), mid = at(F.mid), pr = at(F.pred);
    const exp = xs.map((q) => (cleared && da[q] != null && pr[q] != null ? da[q] + pr[q] : null));
    const midShown = xs.map((q) => (q < dh || tt >= ST.delivEnd ? mid[q] : null));
    const vals = [...fair, ...da, ...mid].filter((v) => v != null);
    const lo = Math.min(...vals), hi = Math.max(...vals), padv = (hi - lo) * 0.12 + 5;
    plots.day.set([
      { type: "custom", draw: (g, P) => {   // no-trade zone of the limit model
        g.fillStyle = Lab.alpha(Lab.c("--muted"), 0.13); g.beginPath(); let pen = false;
        const up = [], dn = [];
        xs.forEach((q) => { if (bb[q] != null && sa[q] != null) { up.push([P.X(q), P.Y(clamp(sa[q], lo - padv, hi + padv))]); dn.push([P.X(q), P.Y(clamp(bb[q], lo - padv, hi + padv))]); } });
        up.forEach(([x, y], j) => (j ? g.lineTo(x, y) : g.moveTo(x, y))); dn.reverse().forEach(([x, y]) => g.lineTo(x, y)); if (up.length) { g.closePath(); g.fill(); }
        if (dh >= 0 && dh < n) { g.strokeStyle = Lab.alpha(Lab.c("--pos"), 0.6); g.setLineDash([3, 3]); g.beginPath(); g.moveTo(P.X(dh), P.o.pad.t); g.lineTo(P.X(dh), P.H - P.o.pad.b); g.stroke(); g.setLineDash([]); }
        void pen;
      } },
      { type: "line", x: xs, y: fair, color: Lab.c("--s4"), width: 2, dash: [6, 4], name: "Fair day-ahead (limit model)" },
      { type: "line", x: xs, y: exp, color: Lab.c("--s7"), width: 1.5, dash: [2, 3], name: "Expected MID (spread model)" },
      { type: "line", x: xs, y: midShown, color: Lab.c("--pos"), width: 2.2, name: "Intraday MID" },
      { type: "points", x: xs, y: cleared ? da : [], r: 4, alpha: 1, color: Lab.c("--s1"), tip: (q) => tipHour(i0 + q) },
      { type: "custom", draw: (g, P) => {
        if (!cleared) return;
        xs.forEach((q) => {
          const ps = F.pos_s[i0 + q], pl = F.pos_l[i0 + q]; if (!ps && !pl) return;
          const x = P.X(q), y = P.Y(da[q]);
          const tri = (dir, off, fill) => { g.beginPath(); g.moveTo(x, y + dir * (off)); g.lineTo(x - 6, y + dir * (off + 9)); g.lineTo(x + 6, y + dir * (off + 9)); g.closePath(); g.fillStyle = fill; g.fill(); };
          if (pl) tri(pl > 0 ? 1 : -1, 7, Lab.c(pl > 0 ? "--long" : "--short"));
          if (ps) { g.strokeStyle = Lab.c(ps > 0 ? "--long" : "--short"); g.lineWidth = 2; g.beginPath(); g.arc(x, y, 8, 0, 7); g.stroke(); }
        });
        if (fi >= 0 && fi < n && da[fi] != null) { g.strokeStyle = Lab.c("--text"); g.lineWidth = 1; g.setLineDash([2, 2]); g.beginPath(); g.arc(P.X(fi), P.Y(da[fi]), 12, 0, 7); g.stroke(); g.setLineDash([]); }
      } },
    ], { xTickVals: xs.filter((q) => F.hour_uk[i0 + q] % 3 === 0), xFmt: (q) => String(F.hour_uk[i0 + q]).padStart(2, "0") + "h", yFmt: (v) => "£" + fmtNum(v), yDomain: [lo - padv, hi + padv], xDomain: [-0.5, n - 0.5], crosshair: false });
    $("wfl-day-t").textContent = new Date(days[k] + "T00:00:00Z").toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: "UTC" }) + " · " + periodName(period(days[k]));

    const wfc = at(F.wind_fc).map((v) => v / 1000), dem = at(F.demand_fc).map((v) => v / 1000), res = xs.map((q) => dem[q] - wfc[q]);
    const met = xs.map((q) => (q < dh || tt >= ST.delivEnd) && F.wind_mw[i0 + q] != null ? F.wind_mw[i0 + q] / 1000 : null);
    plots.inp.set([
      { type: "area", x: xs, y: res, color: Lab.c("--s7"), alpha: 0.12 },
      { type: "line", x: xs, y: dem, color: Lab.c("--s7"), width: 2, name: "Demand forecast" },
      { type: "line", x: xs, y: res, color: Lab.c("--s7"), width: 1.2, dash: [4, 3], name: "Residual (demand − wind)" },
      { type: "line", x: xs, y: wfc, color: Lab.c("--s3"), width: 2, name: "Wind forecast" },
      { type: "line", x: xs, y: met, color: Lab.c("--text"), width: 1.4, dash: [2, 2], name: "Metered wind" },
    ], { xTickVals: xs.filter((q) => F.hour_uk[i0 + q] % 6 === 0), xFmt: (q) => String(F.hour_uk[i0 + q]).padStart(2, "0") + "h", yFmt: (v) => v.toFixed(0) + " GW", xDomain: [0, n - 1], yDomain: [0, Math.max(45, ...dem) * 1.05] });

    // cumulative P&L over the sequence with a cursor
    if (!plots.cumData || plots.cumData.key !== seq.join(",").length + "|" + seq[0]) {
      let a = 0, b = 0; const x = [], ys = [], yl = [], yb = [];
      seq.forEach((kk) => { a += F.dayPnl[kk][0]; b += F.dayPnl[kk][1]; x.push(Date.parse(days[kk] + "T12:00:00Z")); ys.push(a); yl.push(b); yb.push(WEIGHTS.s * a + WEIGHTS.l * b); });
      plots.cumData = { key: seq.join(",").length + "|" + seq[0], x, ys, yl, yb };
    }
    const C = plots.cumData, cx = Date.parse(days[k] + "T12:00:00Z");
    const bands = [];
    const live = Date.parse(F.split.live_start), vEnd = Date.parse(F.split.valid_end + "T23:00:00Z");
    if (C.x[0] < vEnd) bands.push({ type: "band", from: Math.max(C.x[0], Date.parse(F.split.train_end + "T23:00:00Z")), to: vEnd, color: Lab.bandColor("val"), label: "Validation" });
    if (Lab.testOpen && C.x[C.x.length - 1] > vEnd) bands.push({ type: "band", from: vEnd, to: live, color: Lab.bandColor("test"), label: "Hold-out" });
    bands.push({ type: "band", from: live, to: C.x[C.x.length - 1] + 864e5, color: Lab.bandColor("live"), label: "Live" });
    plots.cum.set([...bands,
      { type: "line", x: C.x, y: C.yb, color: Lab.c("--text"), width: 2, name: "Book (3× + 0.5×)" },
      { type: "line", x: C.x, y: C.ys, color: Lab.c("--s1"), width: 1.5, name: "Spread model, 1×" },
      { type: "line", x: C.x, y: C.yl, color: Lab.c("--s2"), width: 1.5, name: "Limit model, 1×" },
      { type: "vline", x0: cx, color: Lab.c("--warn"), width: 1.5, dash: [] },
    ], { xType: "time", yFmt: gbpShort, xDomain: [C.x[0] - 864e5, C.x[C.x.length - 1] + 864e5] });
  }
  const periodName = (p) => ({ train: "training period (walk-forward)", val: "validation period", test: "hold-out", live: "live paper trading" }[p]);
  function tipHour(i) {
    return `<div class="tt-h">${F.day[i]} ${hourLabel(i)}</div><div class="tt-r">Day-ahead<b>£${F.da[i]}</b></div><div class="tt-r">Fair (limit model)<b>${F.fair[i] == null ? "–" : "£" + F.fair[i]}</b></div><div class="tt-r">Predicted spread<b>${F.pred[i] == null ? "–" : "£" + F.pred[i]}</b></div><div class="tt-r">MID<b>${F.mid[i] == null ? "–" : "£" + F.mid[i]}</b></div><div class="tt-r">P&L spread / limit<b>${gbp(F.pnl_s[i] || 0)} / ${gbp(F.pnl_l[i] || 0)}</b></div>`;
  }

  function drawAdapt() {
    // heat strip: one row per input, one column per monthly refit; the refit in use is outlined
    const k = seq[cur], rk = refitOf[days[k].slice(0, 7)], R = F.refits, fe = F.feats;
    const c = $("wfl-adapt"), gg = c.getContext("2d"), r = c.parentElement.getBoundingClientRect(), dpr = devicePixelRatio || 1;
    const Wd = r.width, Hd = r.height;
    if (c.width !== Math.round(Wd * dpr) || c.height !== Math.round(Hd * dpr)) { c.width = Wd * dpr; c.height = Hd * dpr; c.style.width = Wd + "px"; c.style.height = Hd + "px"; }
    gg.setTransform(dpr, 0, 0, dpr, 0, 0); gg.clearRect(0, 0, Wd, Hd);
    const p = { l: 200, r: 10, t: 6, b: 22 }, w = (Wd - p.l - p.r) / R.length, h = (Hd - p.t - p.b) / fe.length;
    R.forEach((rf, j) => fe.forEach((f, q) => {
      const v = clamp(rf.w[f.id] / 2.5, -1, 1);
      gg.fillStyle = Lab.alpha(Lab.c(v >= 0 ? "--long" : "--short"), Math.abs(v) * 0.9 + 0.05);
      gg.fillRect(p.l + j * w, p.t + q * h, Math.ceil(w), Math.ceil(h) - 1);
    }));
    gg.fillStyle = Lab.c("--muted"); gg.font = "11px " + Lab.c("--sans"); gg.textAlign = "right"; gg.textBaseline = "middle";
    fe.forEach((f, q) => gg.fillText(f.label, p.l - 8, p.t + (q + 0.5) * h));
    gg.textAlign = "left"; gg.textBaseline = "top";
    R.forEach((rf, j) => { if (rf.month.endsWith("-01")) { gg.fillText(rf.month.slice(0, 4), p.l + j * w + 2, Hd - p.b + 5); gg.fillRect(p.l + j * w, Hd - p.b, 1, 5); } });
    if (rk != null) { gg.strokeStyle = Lab.c("--text"); gg.lineWidth = 2; gg.strokeRect(p.l + rk * w, p.t - 1, w, Hd - p.t - p.b + 2); }
    const rf = R[rk];
    $("wfl-adapt-s").textContent = rf ? `refit ${rf.month}: ${rf.n_train_days.toLocaleString()} training days, limit-model β ${rf.beta}` : "";
  }

  // ------------------------------------------------------------------ loop
  function tick(ts) {
    requestAnimationFrame(tick);
    if (!cv.isConnected || cv.offsetParent === null) { lastTs = ts; return; }
    const dt = Math.min(0.1, (ts - lastTs) / 1000 || 0); lastTs = ts;
    if (playing) {
      t += (dt * speed) / DAY_SECONDS;
      if (refitFlash > 0) refitFlash -= dt;
      if (t >= 1) { const before = days[seq[cur]].slice(0, 7); t = 0; cur = (cur + 1) % seq.length; lastStage = -1; lastDh = -1; if (days[seq[cur]].slice(0, 7) !== before) { refitFlash = 1.4; drawAdapt(); } kpis(); }
      events();
    }
    resizeIfNeeded();
    draw(dt);
    if (ts - lastChart > 90) { lastChart = ts; chartsDay(); }
    $("wfl-clock").textContent = clockText(seq[cur], t);
  }
  let lastW = 0;
  function resizeIfNeeded() { const w = cv.parentElement.getBoundingClientRect().width; if (w !== lastW) { lastW = w; resize(); } }

  function kpis() {
    const k = seq[cur]; let cs = 0, cl = 0, n = 0;
    for (let q = 0; q <= cur; q++) { cs += F.dayPnl[seq[q]][0]; cl += F.dayPnl[seq[q]][1]; }
    for (let i = dayStart[k]; i < dayStart[k] + dayLen[k]; i++) if (F.pos_s[i] || F.pos_l[i]) n++;
    const [ds, dl] = F.dayPnl[k];
    Lab.kpis($("wfl-kpis"), [
      { l: "Delivery day", v: days[k], d: periodName(period(days[k])) },
      { l: "Hours with an order", v: String(n), d: `of ${dayLen[k]}, either model` },
      { l: "Day P&L spread / limit", v: `${gbpShort(ds)} / ${gbpShort(dl)}`, cls: Lab.cls(ds + dl), d: "10 MW, after £3/MWh" },
      { l: "Cumulative, book", v: gbp(WEIGHTS.s * cs + WEIGHTS.l * cl), cls: Lab.cls(WEIGHTS.s * cs + WEIGHTS.l * cl), d: `since ${days[seq[0]]}` },
      { l: "Model version", v: days[k].slice(0, 7), d: "monthly walk-forward refit" },
    ]);
  }
  function jump(k) { const j = seq.indexOf(k); if (j >= 0) { cur = j; t = 0; lastStage = -1; parts = []; drawAdapt(); kpis(); chartsDay(); } }

  // ------------------------------------------------------------------ variation panel
  const vs = { th: F_TH(), cost: 3, side: "both", hrs: "all", size: "fixed" };
  function F_TH() { return 6; }
  function hourOk(h) { return vs.hrs === "peak" ? h >= 16 && h <= 19 : vs.hrs === "day" ? h >= 7 && h <= 19 : vs.hrs === "night" ? h >= 23 || h <= 6 : true; }
  function vrun() {
    const per = ["train", "val", "test", "live"], res = { s: {}, l: {} }, daily = { s: new Map(), l: new Map() };
    for (const m of ["s", "l"]) for (const p of per) res[m][p] = { pnl: 0, n: 0, win: 0 };
    for (let i = 0; i < N; i++) {
      if (F.mid[i] == null || F.da[i] == null || !hourOk(F.hour_uk[i])) continue;
      const p = period(F.day[i]), sp = F.mid[i] - F.da[i];
      // spread model
      const pr = F.pred[i];
      let qs = pr > vs.th ? 1 : pr < -vs.th ? -1 : 0;
      if (qs && vs.size === "scaled") qs *= Math.min(3, Math.abs(pr) / vs.th);
      // limit model: buy below fair + th / beta, sell above fair - th / beta
      const beta = betaOf[F.day[i].slice(0, 7)], fair = F.fair[i];
      let ql = 0;
      if (fair != null && beta < -1e-3) { const bb = fair + vs.th / beta, sa = fair - vs.th / beta; ql = F.da[i] < bb ? 1 : F.da[i] > sa ? -1 : 0; }
      for (const [m, q0] of [["s", qs], ["l", ql]]) {
        let q = q0;
        if ((vs.side === "long" && q < 0) || (vs.side === "short" && q > 0)) q = 0;
        if (!q) continue;
        const v = q * sp * 10 - vs.cost * 10 * Math.abs(q), a = res[m][p];
        a.pnl += v; a.n++; if (v > 0) a.win++;
        daily[m].set(F.day[i], (daily[m].get(F.day[i]) || 0) + v);
      }
    }
    for (const m of ["s", "l"]) for (const p of per) res[m][p].st = Lab.dailyStats(days.filter((d) => period(d) === p).map((d) => daily[m].get(d) || 0));
    return { res, daily };
  }
  let vtrial;
  function vrender() {
    const { res, daily } = vrun(), open = Lab.testOpen;
    const cell = (a, lock) => (lock ? "🔒" : `<span class="${Lab.cls(a.pnl)}">${gbp(a.pnl)}</span><br><span class="faint">${a.n} h · Sh ${a.st.sharpe.toFixed(2)}</span>`);
    $("wfv-table").innerHTML = `<tr><th>Model</th><th>Train (to Dec 25)</th><th>Validation (H1 26)</th><th>Hold-out (Jul–14 Dec 26)</th><th>Live (from 15 Dec)</th></tr>` +
      [["s", "Ridge spread"], ["l", "Ridge limit"]].map(([m, nm]) => `<tr><td>${nm}</td><td>${cell(res[m].train)}</td><td>${cell(res[m].val)}</td><td>${cell(res[m].test, !open)}</td><td>${cell(res[m].live)}</td></tr>`).join("");
    const xs = [], s = [], l = []; let a = 0, b = 0;
    let gap = false;
    for (const d of days) { if (!visible(d)) { if (!gap) { xs.push(Date.parse(d + "T12:00:00Z")); s.push(null); l.push(null); gap = true; } continue; } a += daily.s.get(d) || 0; b += daily.l.get(d) || 0; xs.push(Date.parse(d + "T12:00:00Z")); s.push(a); l.push(b); }
    const tv = Date.parse(F.split.train_end + "T23:00:00Z"), vv = Date.parse(F.split.valid_end + "T23:00:00Z"), lv = Date.parse(F.split.live_start), end = xs[xs.length - 1];
    plots.veq.set([
      { type: "band", from: tv, to: vv, color: Lab.bandColor("val"), label: "Validation" },
      { type: "band", from: vv, to: lv, color: Lab.bandColor("test"), label: open ? "Hold-out" : "Hold-out: locked 🔒" },
      { type: "band", from: lv, to: end + 864e5, color: Lab.bandColor("live"), label: "Live" },
      { type: "line", x: xs, y: s, color: Lab.c("--s1"), name: "Ridge spread" },
      { type: "line", x: xs, y: l, color: Lab.c("--s2"), name: "Ridge limit" },
    ], { xType: "time", yFmt: gbpShort });
    vtrial(JSON.stringify(vs), (res.s.val.st.sharpe + res.l.val.st.sharpe) / 2);
  }

  // ------------------------------------------------------------------ init
  Lab.hooks["weather"] = ((orig) => async () => {
    const p = orig ? orig() : null;
    const [full, recent] = await Promise.all([Lab.load("weather_flow"), Lab.load("weather_flow_live").catch(() => null)]);
    prep(merge(full, recent));
    cv = $("wfl-canvas"); g = cv.getContext("2d");
    plots.day = new Plot("wfl-day", { pad: { l: 52, r: 12, t: 12, b: 26 } });
    plots.inp = new Plot("wfl-inp", { pad: { l: 52, r: 12, t: 12, b: 26 } });
    plots.cum = new Plot("wfl-cum", { xType: "time" });
    new ResizeObserver(() => drawAdapt()).observe($("wfl-adapt").parentElement);
    plots.veq = new Plot("wfv-eq", { xType: "time" });
    buildSeq();
    // start on the latest day with an order so the first cycle shows a trade
    cur = seq.length - 1; for (let j = seq.length - 1; j >= Math.max(0, seq.length - 20); j--) { const k = seq[j]; let any = false; for (let i = dayStart[k]; i < dayStart[k] + dayLen[k]; i++) if (F.pos_l[i] || F.pos_s[i]) any = true; if (any) { cur = j; break; } }
    const months = [...new Set(seq.map((k) => days[k].slice(0, 7)))];
    const sel = $("wfl-jump");
    const fill = () => { sel.innerHTML = [...new Set(seq.map((k) => days[k].slice(0, 7)))].map((m) => `<option value="${m}">${m}</option>`).join(""); };
    fill(); void months;
    sel.onchange = () => { const k = seq.find((kk) => days[kk].startsWith(sel.value)); if (k != null) jump(k); };
    $("wfl-play").onclick = () => { playing = !playing; $("wfl-play").textContent = playing ? "❚❚ Pause" : "▶ Play"; };
    $("wfl-next").onclick = () => { cur = (cur + 1) % seq.length; t = 0; lastStage = -1; parts = []; drawAdapt(); kpis(); };
    $("wfl-latest").onclick = () => jump(seq[seq.length - 1]);
    Lab.seg("wfl-speed", (v) => { speed = +v; });
    Lab.seg("wfl-range", (v) => { range = v; const k = seq[cur]; buildSeq(); fill(); const j = seq.indexOf(k); cur = j >= 0 ? j : 0; t = 0; plots.cumData = null; drawAdapt(); kpis(); });
    // variations
    vtrial = Lab.trials("wfv-trials", 181, "validation half-year");
    Lab.slider("wfv-th", (v) => `£${(vs.th = v).toFixed(1)}/MWh`, vrender);
    Lab.slider("wfv-cost", (v) => `£${(vs.cost = v).toFixed(2)}/MWh`, vrender);
    Lab.seg("wfv-side", (v) => { vs.side = v; vrender(); });
    Lab.seg("wfv-hrs", (v) => { vs.hrs = v; vrender(); });
    Lab.seg("wfv-size", (v) => { vs.size = v; vrender(); });
    Lab.onLock.push(() => { const k = seq[cur]; buildSeq(); fill(); const j = seq.indexOf(k); cur = j >= 0 ? j : 0; plots.cumData = null; vrender(); chartsDay(); });
    resize(); drawAdapt(); kpis(); vrender();
    if (!booted) { booted = true; requestAnimationFrame(tick); }
    await p;
  })(Lab.hooks["weather"]);
})();
