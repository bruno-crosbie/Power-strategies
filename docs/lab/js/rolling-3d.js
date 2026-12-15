// 3D surface with contour lines, 2D contour map and 3D bar chart on plain canvas (no libraries).
(function () {
  const css = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const hex = (h) => { h = h.replace("#", ""); if (h.length === 3) h = h.split("").map((c) => c + c).join(""); const n = parseInt(h, 16); return [n >> 16, (n >> 8) & 255, n & 255]; };
  const mix = (a, b, t) => a.map((v, k) => Math.round(v + (b[k] - v) * t));
  const rgb = (c, a = 1) => `rgba(${c[0]},${c[1]},${c[2]},${a})`;

  // Colour scale: diverging (red - grey - green) when the range crosses zero, else one-hue sequential.
  function scale(zmin, zmax, invert) {
    const neg = hex(css("--neg")), pos = hex(css("--pos")), mid = hex(css("--panel-2")).map((v) => (v + 140) / 2), s1 = hex(css("--s1")), base = hex(css("--panel-2"));
    if (zmin < 0 && zmax > 0) {
      const M = Math.max(-zmin, zmax);
      return (z) => { let t = z / M; if (invert) t = -t; return t >= 0 ? mix(mid, pos, Math.min(1, t)) : mix(mid, neg, Math.min(1, -t)); };
    }
    return (z) => { let t = (z - zmin) / (zmax - zmin || 1); if (invert) t = 1 - t; return mix(base, s1, 0.18 + 0.82 * t); };
  }

  // Marching squares on one cell. Corners: a=(i,j) b=(i+1,j) c=(i+1,j+1) d=(i,j+1). Returns segments in grid coords.
  function cellSegs(i, j, a, b, c, d, L) {
    const code = (a > L ? 8 : 0) | (b > L ? 4 : 0) | (c > L ? 2 : 0) | (d > L ? 1 : 0);
    if (code === 0 || code === 15) return [];
    const t = (p, q) => (L - p) / (q - p || 1e-12);
    const AB = [i + t(a, b), j], BC = [i + 1, j + t(b, c)], CD = [i + 1 - t(c, d), j + 1], DA = [i, j + 1 - t(d, a)];
    const ctr = (a + b + c + d) / 4 > L;
    switch (code) {
      case 1: case 14: return [[CD, DA]];
      case 2: case 13: return [[BC, CD]];
      case 3: case 12: return [[BC, DA]];
      case 4: case 11: return [[AB, BC]];
      case 6: case 9: return [[AB, CD]];
      case 7: case 8: return [[AB, DA]];
      case 5: return ctr ? [[AB, DA], [BC, CD]] : [[AB, BC], [CD, DA]];
      case 10: return ctr ? [[AB, BC], [CD, DA]] : [[AB, DA], [BC, CD]];
    }
    return [];
  }
  function levels(zmin, zmax, n) { const out = []; for (let k = 1; k < n; k++) out.push(zmin + ((zmax - zmin) * k) / n); return out; }

  function setup(c) {
    const dpr = window.devicePixelRatio || 1, r = c.parentElement.getBoundingClientRect(), W = Math.max(50, r.width), H = Math.max(50, r.height);
    if (c.width !== Math.round(W * dpr) || c.height !== Math.round(H * dpr)) { c.width = Math.round(W * dpr); c.height = Math.round(H * dpr); c.style.width = W + "px"; c.style.height = H + "px"; }
    const g = c.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H);
    return { g, W, H };
  }
  function tipEl(c) { const t = document.createElement("div"); t.className = "plot-tip"; c.parentElement.style.position = "relative"; c.parentElement.appendChild(t); return t; }
  function showTip(tip, html, mx, my, W, H) {
    if (!html) { tip.style.opacity = 0; return; }
    tip.innerHTML = html; tip.style.opacity = 1;
    const tw = tip.offsetWidth, th = tip.offsetHeight; let lx = mx + 14; if (lx + tw > W) lx = mx - tw - 14;
    tip.style.left = lx + "px"; tip.style.top = Math.max(0, Math.min(H - th, my - th / 2)) + "px";
  }

  // ------------------------------------------------------------------ 3D surface
  class Surf3D {
    constructor(canvas, o = {}) {
      this.c = typeof canvas === "string" ? document.getElementById(canvas) : canvas;
      this.o = o; this.yaw = o.yaw ?? -0.7; this.pitch = o.pitch ?? 0.62; this.spin = o.spin ?? false; this.d = null;
      this.tip = tipEl(this.c);
      let drag = null, moved = 0;
      this.c.addEventListener("pointerdown", (e) => { drag = [e.clientX, e.clientY]; moved = 0; this.c.setPointerCapture(e.pointerId); });
      this.c.addEventListener("pointermove", (e) => {
        if (drag) { const dx = e.clientX - drag[0], dy = e.clientY - drag[1]; moved += Math.abs(dx) + Math.abs(dy); if (moved > 3) this.spin = false; this.yaw += dx * 0.01; this.pitch = Math.max(0.08, Math.min(1.5, this.pitch + dy * 0.01)); drag = [e.clientX, e.clientY]; this.draw(); return; }
        this.hover(e);
      });
      this.c.addEventListener("pointerup", (e) => { if (drag && moved < 4 && this.o.onClick && this.near) this.o.onClick(this.near.i, this.near.j); drag = null; });
      this.c.addEventListener("mouseleave", () => { this.tip.style.opacity = 0; });
      new ResizeObserver(() => this.draw()).observe(this.c.parentElement);
      const loop = () => { if (this.spin && this.c.offsetParent !== null) { this.yaw += 0.0035; this.draw(); } requestAnimationFrame(loop); };
      requestAnimationFrame(loop);
    }
    set(d) { this.d = d; this.draw(); return this; }
    proj(x, y, z) {
      const { W, H, zmin, zmax } = this, d = this.d;
      const px = x / Math.max(1, d.nx - 1) - 0.5, py = y / Math.max(1, d.ny - 1) - 0.5, pz = ((z - zmin) / (zmax - zmin || 1) - 0.5) * 0.62;
      const ca = Math.cos(this.yaw), sa = Math.sin(this.yaw), cb = Math.cos(this.pitch), sb = Math.sin(this.pitch);
      const x1 = px * ca - py * sa, y1 = px * sa + py * ca;
      const sy = pz * cb + y1 * sb, depth = y1 * cb - pz * sb;
      const f = 1 / (1 + depth * 0.3), sc = Math.min(W * 0.95, H * 1.25) * (this.o.scale || 0.62);
      return [W / 2 + x1 * sc * f, H * (this.o.cy || 0.52) - sy * sc * f, depth];
    }
    draw() {
      const d = this.d; if (!d || this.c.offsetParent === null) return;
      const { g, W, H } = setup(this.c); this.W = W; this.H = H;
      const { nx, ny, Z } = d, at = (i, j) => Z[i * ny + j];
      let zmin = d.zmin ?? Infinity, zmax = d.zmax ?? -Infinity;
      if (d.zmin == null) for (const v of Z) if (isFinite(v)) { zmin = Math.min(zmin, v); zmax = Math.max(zmax, v); }
      if (d.wire) for (const v of d.wire) if (isFinite(v)) { zmin = Math.min(zmin, v); zmax = Math.max(zmax, v); }
      if (!isFinite(zmin)) { zmin = 0; zmax = 1; }
      if (zmax - zmin < 1e-9) zmax = zmin + 1;
      this.zmin = zmin; this.zmax = zmax;
      const col = scale(zmin, zmax, d.invert), muted = css("--muted"), grid = css("--grid"), text = css("--text");
      g.font = "11px " + css("--mono"); g.lineWidth = 1;
      // floor and back walls
      const corners = [[0, 0], [nx - 1, 0], [nx - 1, ny - 1], [0, ny - 1]].map(([i, j]) => this.proj(i, j, zmin));
      g.fillStyle = rgb(hex(css("--panel-2")), 0.6); g.beginPath(); corners.forEach((p, k) => (k ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1]))); g.closePath(); g.fill();
      g.strokeStyle = grid;
      for (let i = 0; i < nx; i++) { const a = this.proj(i, 0, zmin), b = this.proj(i, ny - 1, zmin); g.beginPath(); g.moveTo(a[0], a[1]); g.lineTo(b[0], b[1]); g.stroke(); }
      for (let j = 0; j < ny; j++) { const a = this.proj(0, j, zmin), b = this.proj(nx - 1, j, zmin); g.beginPath(); g.moveTo(a[0], a[1]); g.lineTo(b[0], b[1]); g.stroke(); }
      // z axis on the corner farthest back
      let back = 0, bd = -Infinity; corners.forEach((p, k) => { if (p[2] > bd) { bd = p[2]; back = k; } });
      const bc = [[0, 0], [nx - 1, 0], [nx - 1, ny - 1], [0, ny - 1]][back];
      const zt = niceTicks(zmin, zmax, 4);
      g.textAlign = "right"; g.textBaseline = "middle";
      for (const v of zt) { const p = this.proj(bc[0], bc[1], v), q = this.proj(bc[0], bc[1], zmin); g.strokeStyle = grid; g.beginPath(); g.moveTo(q[0], q[1]); g.lineTo(p[0], p[1]); g.stroke(); g.fillStyle = muted; g.fillText((d.zFmt || fmt)(v), p[0] - 5, p[1]); g.beginPath(); g.moveTo(p[0] - 3, p[1]); g.lineTo(p[0] + 3, p[1]); g.stroke(); }
      { const p = this.proj(bc[0], bc[1], zmax); g.strokeStyle = css("--axis"); const q = this.proj(bc[0], bc[1], zmin); g.beginPath(); g.moveTo(q[0], q[1]); g.lineTo(p[0], p[1]); g.stroke(); }
      const lv = levels(zmin, zmax, d.levels || 9);
      // contour lines projected on the floor
      if (d.floor !== false) for (let i = 0; i < nx - 1; i++) for (let j = 0; j < ny - 1; j++) {
        const a = at(i, j), b = at(i + 1, j), c = at(i + 1, j + 1), e = at(i, j + 1);
        if (![a, b, c, e].every(isFinite)) continue;
        for (const L of lv) for (const s of cellSegs(i, j, a, b, c, e, L)) {
          const p = this.proj(s[0][0], s[0][1], zmin), q = this.proj(s[1][0], s[1][1], zmin);
          g.strokeStyle = rgb(col(L), 0.95); g.lineWidth = 1.4; g.beginPath(); g.moveTo(p[0], p[1]); g.lineTo(q[0], q[1]); g.stroke();
        }
      }
      // surface quads, back to front, each with its own contour segments (so hidden lines stay hidden)
      const quads = [];
      for (let i = 0; i < nx - 1; i++) for (let j = 0; j < ny - 1; j++) {
        const a = at(i, j), b = at(i + 1, j), c = at(i + 1, j + 1), e = at(i, j + 1);
        if (![a, b, c, e].every(isFinite)) continue;
        const pts = [this.proj(i, j, a), this.proj(i + 1, j, b), this.proj(i + 1, j + 1, c), this.proj(i, j + 1, e)];
        quads.push({ i, j, pts, dep: (pts[0][2] + pts[1][2] + pts[2][2] + pts[3][2]) / 4, z: (a + b + c + e) / 4, v: [a, b, c, e] });
      }
      quads.sort((p, q) => q.dep - p.dep);
      const edge = rgb(hex(css("--bg")), 0.35), alpha = d.alpha ?? 0.94;
      for (const q of quads) {
        g.beginPath(); q.pts.forEach((p, k) => (k ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1]))); g.closePath();
        const shade = 0.82 + 0.18 * Math.max(0, Math.min(1, 0.5 + (q.pts[0][1] - q.pts[2][1]) / 60));
        g.fillStyle = rgb(col(q.z).map((v) => Math.min(255, v * shade)), alpha); g.fill();
        g.strokeStyle = edge; g.lineWidth = 0.5; g.stroke();
        if (d.contours !== false) for (const L of lv) for (const s of cellSegs(q.i, q.j, q.v[0], q.v[1], q.v[2], q.v[3], L)) {
          const p = this.proj(s[0][0], s[0][1], L), r = this.proj(s[1][0], s[1][1], L);
          g.strokeStyle = rgb(hex(css("--bg")), 0.55); g.lineWidth = 1; g.beginPath(); g.moveTo(p[0], p[1]); g.lineTo(r[0], r[1]); g.stroke();
        }
      }
      // second surface drawn as a wireframe (e.g. the true surface behind a surrogate)
      if (d.wire) {
        g.strokeStyle = rgb(hex(text), 0.35); g.lineWidth = 0.8;
        for (let i = 0; i < nx; i++) { g.beginPath(); for (let j = 0; j < ny; j++) { const p = this.proj(i, j, d.wire[i * ny + j]); j ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1]); } g.stroke(); }
        for (let j = 0; j < ny; j++) { g.beginPath(); for (let i = 0; i < nx; i++) { const p = this.proj(i, j, d.wire[i * ny + j]); i ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1]); } g.stroke(); }
      }
      // axis labels on the two front edges
      g.fillStyle = muted; g.textAlign = "center"; g.textBaseline = "middle";
      const every = (n) => Math.max(1, Math.ceil(n / 7));
      for (let i = 0; i < nx; i += every(nx)) { const p = this.proj(i, -0.9, zmin); g.fillText(d.xl[i], p[0], p[1]); }
      for (let j = 0; j < ny; j += every(ny)) { const p = this.proj(-0.9, j, zmin); g.fillText(d.yl[j], p[0], p[1]); }
      g.fillStyle = text; g.font = "600 11px " + css("--sans");
      let p = this.proj((nx - 1) / 2, -2.1, zmin); g.fillText(d.xName, p[0], p[1]);
      p = this.proj(-2.1, (ny - 1) / 2, zmin); g.fillText(d.yName, p[0], p[1]);
      // path, points and marker
      const P = (i, j, z) => this.proj(i, j, z ?? at(Math.round(i), Math.round(j)));
      if (d.path && d.path.length) {
        g.strokeStyle = d.pathColor || css("--warn"); g.lineWidth = 2; g.beginPath();
        d.path.forEach(([i, j], k) => { const q = P(i, j); k ? g.lineTo(q[0], q[1] - 2) : g.moveTo(q[0], q[1] - 2); }); g.stroke();
      }
      for (const pt of d.points || []) {
        const z = pt.z ?? at(pt.i, pt.j); if (!isFinite(z)) continue; const q = P(pt.i, pt.j, z);
        if (pt.stem) { const q0 = P(pt.i, pt.j, zmin); g.strokeStyle = pt.color; g.globalAlpha = 0.5; g.beginPath(); g.moveTo(q0[0], q0[1]); g.lineTo(q[0], q[1]); g.stroke(); g.globalAlpha = 1; }
        g.fillStyle = pt.color; g.strokeStyle = css("--panel"); g.lineWidth = 2; g.beginPath(); g.arc(q[0], q[1] - 2, pt.r || 4, 0, 7); g.fill(); g.stroke();
      }
      if (d.marker && isFinite(at(d.marker[0], d.marker[1]))) {
        const [i, j] = d.marker, q = P(i, j), q0 = P(i, j, zmin);
        g.strokeStyle = text; g.setLineDash([3, 3]); g.lineWidth = 1; g.beginPath(); g.moveTo(q0[0], q0[1]); g.lineTo(q[0], q[1]); g.stroke(); g.setLineDash([]);
        g.fillStyle = text; g.strokeStyle = css("--panel"); g.lineWidth = 2; g.beginPath(); g.arc(q[0], q[1] - 2, 6, 0, 7); g.fill(); g.stroke();
        if (d.markerLabel) { g.font = "600 11px " + css("--sans"); g.textAlign = "left"; g.fillText(d.markerLabel, q[0] + 9, q[1] - 10); }
      }
      // header text
      g.font = "11px " + css("--mono"); g.textAlign = "left"; g.textBaseline = "top"; g.fillStyle = muted;
      (d.title || []).forEach((t, k) => g.fillText(t, 8, 8 + k * 15));
      // colour bar
      const cbx = W - 18, cby = 14, cbh = Math.min(140, H * 0.4);
      for (let k = 0; k < cbh; k++) { g.fillStyle = rgb(col(zmax - ((zmax - zmin) * k) / cbh)); g.fillRect(cbx, cby + k, 8, 1.2); }
      g.fillStyle = muted; g.textAlign = "right"; g.textBaseline = "middle";
      g.fillText((d.zFmt || fmt)(zmax), cbx - 4, cby + 2); g.fillText((d.zFmt || fmt)(zmin), cbx - 4, cby + cbh - 2);
      this.verts = null;
    }
    hover(e) {
      const d = this.d; if (!d || !this.W) return;
      const r = this.c.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
      let best = 196, near = null;
      for (let i = 0; i < d.nx; i++) for (let j = 0; j < d.ny; j++) {
        const z = d.Z[i * d.ny + j]; if (!isFinite(z)) continue;
        const p = this.proj(i, j, z), dd = (p[0] - mx) ** 2 + (p[1] - 2 - my) ** 2; if (dd < best) { best = dd; near = { i, j, z }; }
      }
      this.near = near;
      this.c.style.cursor = near && this.o.onClick ? "pointer" : "grab";
      showTip(this.tip, near ? (d.tip ? d.tip(near.i, near.j) : `${d.xName} ${d.xl[near.i]} · ${d.yName} ${d.yl[near.j]}<br><b>${(d.zFmt || fmt)(near.z)}</b>`) : "", mx, my, this.W, this.H);
    }
  }

  // ------------------------------------------------------------------ 2D contour map (heatmap + iso-lines)
  class Contour2D {
    constructor(canvas, o = {}) {
      this.c = typeof canvas === "string" ? document.getElementById(canvas) : canvas; this.o = o; this.tip = tipEl(this.c);
      this.c.addEventListener("mousemove", (e) => this.hover(e));
      this.c.addEventListener("mouseleave", () => { this.tip.style.opacity = 0; this.cell = null; });
      this.c.addEventListener("click", () => { if (this.cell && this.o.onClick) this.o.onClick(this.cell[0], this.cell[1]); });
      new ResizeObserver(() => this.draw()).observe(this.c.parentElement);
    }
    set(d) { this.d = d; this.draw(); return this; }
    geom() { const pad = { l: 58, r: 12, t: 10, b: 34 }; const cw = (this.W - pad.l - pad.r) / this.d.nx, ch = (this.H - pad.t - pad.b) / this.d.ny; return { pad, cw, ch }; }
    draw() {
      const d = this.d; if (!d || this.c.offsetParent === null) return;
      const { g, W, H } = setup(this.c); this.W = W; this.H = H;
      const { nx, ny, Z } = d, { pad, cw, ch } = this.geom(), at = (i, j) => Z[i * ny + j];
      let zmin = d.zmin ?? Infinity, zmax = d.zmax ?? -Infinity;
      if (d.zmin == null) for (const v of Z) if (isFinite(v)) { zmin = Math.min(zmin, v); zmax = Math.max(zmax, v); }
      if (!isFinite(zmin)) { zmin = 0; zmax = 1; } if (zmax - zmin < 1e-9) zmax = zmin + 1;
      const col = scale(zmin, zmax, d.invert), X = (i) => pad.l + (i + 0.5) * cw, Y = (j) => H - pad.b - (j + 0.5) * ch;
      for (let i = 0; i < nx; i++) for (let j = 0; j < ny; j++) {
        const v = at(i, j); g.fillStyle = isFinite(v) ? rgb(col(v)) : rgb(hex(css("--panel-2")));
        g.fillRect(pad.l + i * cw + 1, H - pad.b - (j + 1) * ch + 1, cw - 2, ch - 2);
      }
      // iso-lines through cell centres
      g.strokeStyle = rgb(hex(css("--text")), 0.55); g.lineWidth = 1.2;
      for (const L of levels(zmin, zmax, d.levels || 8)) for (let i = 0; i < nx - 1; i++) for (let j = 0; j < ny - 1; j++) {
        const a = at(i, j), b = at(i + 1, j), c = at(i + 1, j + 1), e = at(i, j + 1); if (![a, b, c, e].every(isFinite)) continue;
        for (const s of cellSegs(i, j, a, b, c, e, L)) { g.beginPath(); g.moveTo(X(s[0][0]), Y(s[0][1])); g.lineTo(X(s[1][0]), Y(s[1][1])); g.stroke(); }
      }
      if (d.values) { g.font = "10px " + css("--mono"); g.textAlign = "center"; g.textBaseline = "middle"; for (let i = 0; i < nx; i++) for (let j = 0; j < ny; j++) { const v = at(i, j); if (!isFinite(v)) continue; g.fillStyle = css("--text"); g.fillText(d.values(v), X(i), Y(j)); } }
      g.font = "11px " + css("--mono"); g.fillStyle = css("--muted"); g.textAlign = "center"; g.textBaseline = "top";
      const ev = (n, px) => Math.max(1, Math.ceil(n / Math.max(2, px / 42)));
      for (let i = 0; i < nx; i += ev(nx, W - pad.l)) g.fillText(d.xl[i], X(i), H - pad.b + 4);
      g.textAlign = "right"; g.textBaseline = "middle";
      for (let j = 0; j < ny; j += ev(ny, (H - pad.b) * 1.6)) g.fillText(d.yl[j], pad.l - 5, Y(j));
      g.fillStyle = css("--text"); g.font = "600 11px " + css("--sans"); g.textAlign = "right"; g.textBaseline = "bottom"; g.fillText(d.xName + " →", W - pad.r, H - 2);
      g.save(); g.translate(11, pad.t); g.rotate(-Math.PI / 2); g.textAlign = "right"; g.textBaseline = "top"; g.fillText(d.yName + " →", 0, -4); g.restore();
      if (d.path && d.path.length > 1) {
        g.strokeStyle = d.pathColor || css("--warn"); g.lineWidth = 2; g.globalAlpha = 0.9; g.beginPath();
        d.path.forEach(([i, j], k) => (k ? g.lineTo(X(i), Y(j)) : g.moveTo(X(i), Y(j)))); g.stroke(); g.globalAlpha = 1;
      }
      for (const p of d.points || []) { g.fillStyle = p.color; g.strokeStyle = css("--panel"); g.lineWidth = 2; g.beginPath(); g.arc(X(p.i), Y(p.j), p.r || 4, 0, 7); g.fill(); g.stroke(); if (p.label) { g.fillStyle = css("--text"); g.font = "10px " + css("--mono"); g.textAlign = "left"; g.textBaseline = "middle"; g.fillText(p.label, X(p.i) + 6, Y(p.j)); } }
      if (d.marker) { const [i, j] = d.marker; g.strokeStyle = css("--text"); g.lineWidth = 2; g.strokeRect(pad.l + i * cw + 1, H - pad.b - (j + 1) * ch + 1, cw - 2, ch - 2); }
    }
    hover(e) {
      const d = this.d; if (!d || !this.W) return;
      const r = this.c.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top, { pad, cw, ch } = this.geom();
      const i = Math.floor((mx - pad.l) / cw), j = Math.floor((this.H - pad.b - my) / ch);
      if (i < 0 || j < 0 || i >= d.nx || j >= d.ny) { this.tip.style.opacity = 0; this.cell = null; return; }
      this.cell = [i, j]; this.c.style.cursor = this.o.onClick ? "pointer" : "default";
      const v = d.Z[i * d.ny + j];
      showTip(this.tip, d.tip ? d.tip(i, j) : `${d.xName} ${d.xl[i]} · ${d.yName} ${d.yl[j]}<br><b>${isFinite(v) ? (d.zFmt || fmt)(v) : "not computed"}</b>`, mx, my, this.W, this.H);
    }
  }

  // ------------------------------------------------------------------ 3D bars (categorical x and y)
  class Bars3D extends Surf3D {
    draw() {
      const d = this.d; if (!d || this.c.offsetParent === null) return;
      const { g, W, H } = setup(this.c); this.W = W; this.H = H;
      const { nx, ny, Z } = d;
      let zmin = 0, zmax = 0; for (const v of Z) if (isFinite(v)) { zmin = Math.min(zmin, v); zmax = Math.max(zmax, v); }
      if (zmax - zmin < 1e-9) zmax = zmin + 1;
      this.zmin = zmin; this.zmax = zmax;
      const col = scale(zmin, zmax), muted = css("--muted");
      // grid with half-cell margins: bar (i, j) spans [i-0.35, i+0.35]
      const pr = (x, y, z) => this.proj(x + 0.5, y + 0.5, z);
      const save = [d.nx, d.ny]; d.nx = nx + 1; d.ny = ny + 1;
      g.strokeStyle = css("--grid"); g.lineWidth = 1;
      for (let i = 0; i <= nx; i++) { const a = this.proj(i, 0, 0), b = this.proj(i, ny, 0); g.beginPath(); g.moveTo(a[0], a[1]); g.lineTo(b[0], b[1]); g.stroke(); }
      for (let j = 0; j <= ny; j++) { const a = this.proj(0, j, 0), b = this.proj(nx, j, 0); g.beginPath(); g.moveTo(a[0], a[1]); g.lineTo(b[0], b[1]); g.stroke(); }
      const bars = [];
      for (let i = 0; i < nx; i++) for (let j = 0; j < ny; j++) { const v = Z[i * ny + j]; if (!isFinite(v)) continue; bars.push({ i, j, v, dep: pr(i, j, v / 2)[2] }); }
      bars.sort((a, b) => b.dep - a.dep);
      const w = 0.24;
      for (const b of bars) {
        const c0 = col(b.v), x0 = b.i - w, x1 = b.i + w, y0 = b.j - w, y1 = b.j + w, z0 = 0, z1 = b.v;
        const faces = [
          [[x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1], 1.0],
          [[x0, y0, z0], [x1, y0, z0], [x1, y0, z1], [x0, y0, z1], 0.8],
          [[x1, y0, z0], [x1, y1, z0], [x1, y1, z1], [x1, y0, z1], 0.68],
          [[x0, y1, z0], [x1, y1, z0], [x1, y1, z1], [x0, y1, z1], 0.8],
          [[x0, y0, z0], [x0, y1, z0], [x0, y1, z1], [x0, y0, z1], 0.68],
        ].map((f) => ({ p: f.slice(0, 4).map((q) => pr(q[0], q[1], q[2])), s: f[4] }));
        faces.sort((a, b2) => b2.p.reduce((s, q) => s + q[2], 0) - a.p.reduce((s, q) => s + q[2], 0));
        for (const f of faces) { g.beginPath(); f.p.forEach((q, k) => (k ? g.lineTo(q[0], q[1]) : g.moveTo(q[0], q[1]))); g.closePath(); g.fillStyle = rgb(c0.map((v) => v * f.s)); g.fill(); g.strokeStyle = rgb(hex(css("--bg")), 0.3); g.lineWidth = 0.5; g.stroke(); }
      }
      g.font = "11px " + css("--mono"); g.fillStyle = muted; g.textAlign = "center"; g.textBaseline = "middle";
      for (let i = 0; i < nx; i++) { const p = pr(i, -1.0, 0); g.fillText(d.xl[i], p[0], p[1]); }
      for (let j = 0; j < ny; j++) { const p = pr(-1.2, j, 0); g.fillText(d.yl[j], p[0], p[1]); }
      g.textAlign = "left"; g.textBaseline = "top"; (d.title || []).forEach((t, k) => g.fillText(t, 8, 8 + k * 15));
      d.nx = save[0]; d.ny = save[1];
    }
    hover(e) {
      const d = this.d; if (!d || !this.W) return;
      const r = this.c.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
      const save = [d.nx, d.ny]; d.nx += 1; d.ny += 1;
      let best = 400, near = null;
      for (let i = 0; i < save[0]; i++) for (let j = 0; j < save[1]; j++) { const v = d.Z[i * save[1] + j]; if (!isFinite(v)) continue; const p = this.proj(i + 0.5, j + 0.5, v); const dd = (p[0] - mx) ** 2 + (p[1] - my) ** 2; if (dd < best) { best = dd; near = { i, j, z: v }; } }
      d.nx = save[0]; d.ny = save[1]; this.near = near;
      showTip(this.tip, near ? (d.tip ? d.tip(near.i, near.j) : `${d.xl[near.i]} · ${d.yl[near.j]}<br><b>${(d.zFmt || fmt)(near.z)}</b>`) : "", mx, my, this.W, this.H);
    }
  }

  function niceTicks(lo, hi, n) { const raw = (hi - lo) / n, mag = Math.pow(10, Math.floor(Math.log10(raw))), f = raw / mag, s = (f < 1.5 ? 1 : f < 3 ? 2 : f < 7 ? 5 : 10) * mag; const out = []; for (let v = Math.ceil(lo / s) * s; v <= hi + 1e-9; v += s) out.push(v); return out; }
  function fmt(v) { return window.LabPlot ? LabPlot.fmtNum(v) : v.toFixed(2); }
  window.Lab3D = { Surf3D, Contour2D, Bars3D, scale, rgb };
})();
