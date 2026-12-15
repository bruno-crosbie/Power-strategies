// Shared pipeline animation for the strategy tabs. A diagram of nodes on a column/row grid, a stage strip
// along the top and particles that move along the edges of the active stage. The caller supplies the
// sequence of items (settlement periods, outages, days), how each node is drawn for the current item and
// stage, and a throttled hook for synchronised charts. Pauses when its tab is hidden.
(function () {
  const C = (n) => Lab.c(n);
  function rr(g, x, y, w, h, r) { g.beginPath(); g.moveTo(x + r, y); g.arcTo(x + w, y, x + w, y + h, r); g.arcTo(x + w, y + h, x, y + h, r); g.arcTo(x, y + h, x, y, r); g.arcTo(x, y, x + w, y, r); g.closePath(); }
  function bez(P, u) { const v = 1 - u; return [v * v * v * P[0] + 3 * v * v * u * P[2] + 3 * v * u * u * P[4] + u * u * u * P[6], v * v * v * P[1] + 3 * v * v * u * P[3] + 3 * v * u * u * P[5] + u * u * u * P[7]]; }

  // text and bar helpers handed to drawNode
  const H = {
    rr,
    clamp: (v, a, b) => Math.max(a, Math.min(b, v)),
    text(g, s, x, y, o = {}) {
      g.font = `${o.w || 400} ${o.px || 11}px ` + C(o.mono ? "--mono" : "--sans");
      g.fillStyle = C(o.col || "--muted"); g.textAlign = o.align || "left"; g.textBaseline = o.base || "middle";
      g.fillText(s, x, y, o.max);
    },
    // label on the left, value right-aligned
    row(g, b, y, label, val, col) {
      H.text(g, label, b.x + 10, y, { max: b.w * 0.55 });
      H.text(g, val, b.x + b.w - 10, y, { mono: true, w: 600, px: 12, col: col || "--text", align: "right" });
    },
    // horizontal bars around a zero line: items [{label, v}], scale = value for a full half-width
    hbars(g, b, items, scale, o = {}) {
      const top = b.y + (o.top || 42), rowH = (b.h - (o.top || 42) - 6) / items.length, mid = b.x + b.w * (o.mid || 0.6), half = b.w * (o.half || 0.2);
      g.strokeStyle = C("--border-2"); g.lineWidth = 1; g.beginPath(); g.moveTo(mid, top - 2); g.lineTo(mid, b.y + b.h - 6); g.stroke();
      items.forEach((it, q) => {
        const y = top + q * rowH, v = it.v || 0, w = H.clamp(v / scale, -1, 1) * half * (o.grow == null ? 1 : o.grow);
        H.text(g, it.label, b.x + 10, y + rowH / 2, { max: b.w * (o.mid || 0.6) - 18 });
        g.fillStyle = C(it.col || (v >= 0 ? "--long" : "--short")); g.globalAlpha = 0.85;
        g.fillRect(Math.min(mid, mid + w), y + rowH * 0.2, Math.abs(w), rowH * 0.6); g.globalAlpha = 1;
        if (o.fmt) H.text(g, o.fmt(v), b.x + b.w - 8, y + rowH / 2, { mono: true, px: 10.5, col: "--text", align: "right" });
      });
    },
    // vertical bars, e.g. model weights
    vbars(g, b, vals, scale, o = {}) {
      const bx = b.x + 12, bw = b.w - 24, by = b.y + (o.top || 44), bh = b.h - (o.top || 44) - (o.bottom || 22), zero = by + bh / 2, cw = bw / vals.length;
      g.strokeStyle = C("--border-2"); g.beginPath(); g.moveTo(bx, zero); g.lineTo(bx + bw, zero); g.stroke();
      vals.forEach((v, q) => {
        const h = H.clamp(v / scale, -1, 1) * (bh / 2);
        g.fillStyle = C(o.col ? o.col(q, v) : v >= 0 ? "--long" : "--short"); g.globalAlpha = o.alpha ? o.alpha(q) : 1;
        g.fillRect(bx + q * cw + cw * 0.18, Math.min(zero, zero - h), cw * 0.64, Math.abs(h) || 1); g.globalAlpha = 1;
        if (o.mark === q) { g.strokeStyle = C("--text"); g.lineWidth = 1.5; g.strokeRect(bx + q * cw + 1, by - 2, cw - 2, bh + 4); }
      });
    },
    chip(g, xr, yb, txt, pos) {
      g.font = "600 10.5px " + C("--sans"); const w = g.measureText(txt).width + 12;
      rr(g, xr - w, yb - 15, w, 16, 8); g.fillStyle = pos > 0 ? Lab.alpha(C("--long"), 0.25) : pos < 0 ? Lab.alpha(C("--short"), 0.25) : C("--panel"); g.fill();
      g.fillStyle = pos ? C("--text") : C("--muted"); g.textAlign = "center"; g.textBaseline = "middle"; g.fillText(txt, xr - w / 2, yb - 7);
    },
    // half-circle gauge for a probability, with a no-trade band around 0.5
    gauge(g, cx, cy, R, p, band) {
      g.lineWidth = 9; g.lineCap = "butt";
      const ang = (q) => Math.PI + q * Math.PI;
      g.strokeStyle = Lab.alpha(C("--short"), 0.5); g.beginPath(); g.arc(cx, cy, R, ang(0), ang(0.5 - band)); g.stroke();
      g.strokeStyle = Lab.alpha(C("--muted"), 0.3); g.beginPath(); g.arc(cx, cy, R, ang(0.5 - band), ang(0.5 + band)); g.stroke();
      g.strokeStyle = Lab.alpha(C("--long"), 0.5); g.beginPath(); g.arc(cx, cy, R, ang(0.5 + band), ang(1)); g.stroke();
      if (p == null || !isFinite(p)) return;
      const a = ang(p); g.strokeStyle = C("--text"); g.lineWidth = 2.5; g.beginPath(); g.moveTo(cx, cy); g.lineTo(cx + Math.cos(a) * (R + 4), cy + Math.sin(a) * (R + 4)); g.stroke();
      g.fillStyle = C("--text"); g.beginPath(); g.arc(cx, cy, 3.5, 0, 7); g.fill();
    },
    // mini timeline: [a, b] fractions highlighted
    span(g, x, y, w, h, a, b, col, alpha) { g.fillStyle = Lab.alpha(C(col), alpha == null ? 0.5 : alpha); g.fillRect(x + a * w, y, Math.max(2, (b - a) * w), h); },
  };

  Lab.flow = (o) => {
    const cv = Lab.$(o.canvas), g = cv.getContext("2d");
    let W = 0, Ht = o.height || 500, L = {}, E = [], parts = [], cur = 0, t = 0, playing = true, speed = 1;
    let lastTs = 0, lastChart = 0, lastStage = -1, lastW = -1, flash = 0;
    const rows = o.rows || 5, n = () => o.count();

    function layout() {
      const r = cv.parentElement.getBoundingClientRect(), dpr = devicePixelRatio || 1;
      W = Math.max(o.minWidth || 940, r.width);
      if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(Ht * dpr)) { cv.width = W * dpr; cv.height = Ht * dpr; cv.style.width = W + "px"; cv.style.height = Ht + "px"; }
      g.setTransform(dpr, 0, 0, dpr, 0, 0);
      const top = 44, bot = Ht - (o.bottomPad || 10), rh = (bot - top) / rows;
      L = {};
      for (const [k, nd] of Object.entries(o.nodes)) L[k] = { x: nd.c[0] * W, w: (nd.c[1] - nd.c[0]) * W, y: top + nd.r[0] * rh + 5, h: (nd.r[1] - nd.r[0]) * rh - 10 };
      E = o.edges.map((e) => {
        const a = L[e.a], b = L[e.b];
        let P;
        if (e.kind === "down") P = [a.x + a.w / 2, a.y + a.h, a.x + a.w / 2, a.y + a.h + 8, b.x + b.w / 2, b.y - 8, b.x + b.w / 2, b.y];
        else if (e.kind === "back") P = [a.x, a.y + a.h * (e.ya ?? 0.7), a.x - 120, Ht + 10, b.x + b.w * 0.7, Ht + 30, b.x + b.w * (e.xb ?? 0.55), b.y + b.h];
        else { const x0 = a.x + a.w, y0 = a.y + a.h * (e.ya ?? 0.5), x1 = b.x, y1 = b.y + b.h * (e.yb ?? 0.5), dx = (x1 - x0) * 0.5; P = [x0, y0, x0 + dx, y0, x1 - dx, y1, x1, y1]; }
        return Object.assign({ P }, e);
      });
    }
    const stageAt = (tt) => o.stages.findIndex(([, a, b]) => tt >= a && tt < b);
    function spawn(i, cnt, sp) { const e = E[i]; if (!e) return; for (let j = 0; j < cnt; j++) parts.push({ P: e.P, u: -Math.random() * 0.25, sp: sp || 0.9 + Math.random() * 0.4, col: e.col }); }
    const speedMul = () => Math.min(4, Math.sqrt(speed));

    function draw(dt) {
      const k = cur, tt = t, si = stageAt(tt);
      g.clearRect(0, 0, W, Ht);
      // stage strip
      const sx = 10, sw = W - 20;
      o.stages.forEach(([name, a, b], q) => {
        const x = sx + a * sw, w = (b - a) * sw, on = q === si;
        rr(g, x + 2, 6, w - 4, 22, 6); g.fillStyle = on ? Lab.alpha(C("--s1"), 0.22) : C("--panel-2"); g.fill();
        if (tt >= a) { rr(g, x + 2, 6, (w - 4) * Math.min(1, (tt - a) / (b - a)), 22, 6); g.fillStyle = Lab.alpha(C("--s1"), on ? 0.35 : 0.12); g.fill(); }
        H.text(g, name, x + w / 2, 17, { align: "center", w: on ? 600 : 400, px: 11.5, col: on ? "--text" : "--muted", max: w - 8 });
      });
      // edges
      for (const e of E) {
        const on = tt >= e.s[0] && tt < e.s[1] && (!e.when || e.when(k));
        g.save(); g.beginPath(); g.moveTo(e.P[0], e.P[1]); g.bezierCurveTo(e.P[2], e.P[3], e.P[4], e.P[5], e.P[6], e.P[7]);
        g.strokeStyle = on ? Lab.alpha(C(e.col), 0.55) : Lab.alpha(C("--muted"), 0.22); g.lineWidth = on ? 1.6 : 1;
        if (e.dash) g.setLineDash([5, 5]); g.stroke(); g.restore();
        if (on && e.label) H.text(g, e.label, (e.P[0] + e.P[6]) / 2 + (e.lx || 0), Math.max(e.P[1], e.P[7]) + (e.ly || -8), { col: e.col, w: 600, align: "center", base: "bottom" });
      }
      // nodes
      for (const [key, nd] of Object.entries(o.nodes)) {
        const b = L[key], on = nd.on ? nd.on(tt, k) : tt >= nd.s[0] && tt < nd.s[1];
        const col = typeof nd.color === "function" ? nd.color(k, tt) : nd.color || "--s1";
        g.save(); rr(g, b.x, b.y, b.w, b.h, 9); g.fillStyle = C("--panel-2"); g.fill();
        g.lineWidth = on ? 1.8 : 1; g.strokeStyle = on ? C(col) : C("--border-2");
        if (on) { g.shadowColor = Lab.alpha(C(col), 0.55); g.shadowBlur = 14; }
        g.stroke(); g.restore();
        H.text(g, typeof nd.title === "function" ? nd.title(k, tt) : nd.title, b.x + 9, b.y + 14, { w: 600, px: 12, col: "--text", max: b.w - 14 });
        const sub = nd.sub ? nd.sub(k, tt) : "";
        if (sub) H.text(g, sub, b.x + 9, b.y + 29, { max: b.w - 14 });
        g.save(); rr(g, b.x, b.y, b.w, b.h, 9); g.clip();
        if (o.drawNode) o.drawNode(key, b, g, k, tt, H, { flash });
        g.restore();
      }
      // particles
      for (const p of parts) {
        p.u += dt * p.sp * speedMul();
        if (p.u < 0 || p.u > 1) continue;
        const [x, y] = bez(p.P, p.u);
        g.beginPath(); g.arc(x, y, 3.2, 0, 7); g.fillStyle = C(p.col); g.shadowColor = C(p.col); g.shadowBlur = 8; g.fill(); g.shadowBlur = 0;
      }
      parts = parts.filter((p) => p.u <= 1);
    }

    function events() {
      const si = stageAt(t);
      if (si !== lastStage) {
        E.forEach((e, i) => { if (e.burst === si && (!e.when || e.when(cur))) spawn(i, e.n || 5, e.sp); });
        lastStage = si;
      }
      E.forEach((e, i) => { if (e.trickle && t >= e.s[0] && t < e.s[1] && Math.random() < e.trickle * speedMul()) spawn(i, 1); });
      if (o.events) o.events(cur, t, spawn);
    }
    function go(k) {
      const before = cur; cur = ((k % n()) + n()) % n(); t = 0; lastStage = -1; parts = [];
      if (o.isFlash && o.isFlash(before, cur)) flash = 1.4;
      if (o.onItem) o.onItem(cur);
    }
    function tick(ts) {
      requestAnimationFrame(tick);
      if (!cv.isConnected || cv.offsetParent === null) { lastTs = ts; return; }
      const dt = Math.min(0.1, (ts - lastTs) / 1000 || 0); lastTs = ts;
      if (!n()) return;
      if (playing) {
        t += (dt * speed) / (o.cycle || 8);
        if (flash > 0) flash -= dt;
        if (t >= 1) { const before = cur; cur = (cur + 1) % n(); t = 0; lastStage = -1; if (o.isFlash && o.isFlash(before, cur)) flash = 1.4; if (o.onItem) o.onItem(cur); }
        events();
      }
      const w = cv.parentElement.getBoundingClientRect().width; if (w !== lastW) { lastW = w; layout(); }
      draw(dt);
      if (o.onFrame && ts - lastChart > 90) { lastChart = ts; o.onFrame(cur, t); }
      if (o.ctl && o.ctl.clock && o.clock) Lab.$(o.ctl.clock).textContent = o.clock(cur, t);
    }
    if (o.ctl) {
      const c = o.ctl;
      if (c.play) Lab.$(c.play).onclick = () => { playing = !playing; Lab.$(c.play).textContent = playing ? "❚❚ Pause" : "▶ Play"; };
      if (c.next) Lab.$(c.next).onclick = () => go(cur + 1);
      if (c.prev) Lab.$(c.prev).onclick = () => go(cur - 1);
      if (c.speed) Lab.seg(c.speed, (v) => { speed = +v; });
    }
    layout();
    requestAnimationFrame(tick);
    return { go, get cur() { return cur; }, get t() { return t; }, set cur(v) { go(v); }, H };
  };
  Lab.flowHelpers = H;
})();
