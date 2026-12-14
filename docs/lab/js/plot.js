// Tiny canvas plotting library for the Trading Lab. No dependencies.
// A Plot owns one <canvas>, draws layers (lines, areas, bars, points, heatmaps, bands)
// on shared axes, and shows an HTML tooltip on hover.
(function () {
  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

  function niceStep(span, target) {
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const n = raw / mag;
    return (n < 1.5 ? 1 : n < 3 ? 2 : n < 7 ? 5 : 10) * mag;
  }
  function ticks(lo, hi, target) {
    if (!(hi > lo)) return [lo];
    const s = niceStep(hi - lo, target);
    const out = [];
    for (let v = Math.ceil(lo / s) * s; v <= hi + s * 1e-9; v += s) out.push(Math.abs(v) < s * 1e-9 ? 0 : v);
    return out;
  }
  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  function timeTicks(lo, hi, target) {
    // lo/hi in ms. Pick monthly / quarterly / yearly ticks.
    const months = (hi - lo) / (30.44 * 864e5);
    const step = months / target <= 1 ? 1 : months / target <= 3 ? 3 : months / target <= 6 ? 6 : 12;
    const d = new Date(lo);
    let y = d.getUTCFullYear(), m = Math.ceil((d.getUTCMonth() + (d.getUTCDate() > 1 ? 1 : 0)) / step) * step;
    const out = [];
    for (let k = 0; k < 400; k++) {
      const t = Date.UTC(y + Math.floor(m / 12), m % 12, 1);
      if (t > hi) break;
      if (t >= lo) out.push(t);
      m += step;
    }
    if (out.length < 2 && hi - lo < 62 * 864e5) { // short ranges: weekly-ish ticks
      out.length = 0;
      const s = niceStep((hi - lo) / 864e5, target) * 864e5;
      for (let t = Math.ceil(lo / s) * s; t <= hi; t += s) out.push(t);
    }
    return out;
  }
  function fmtTime(t, span) {
    const d = new Date(t);
    if (span < 62 * 864e5) return d.getUTCDate() + " " + MONTHS[d.getUTCMonth()];
    return MONTHS[d.getUTCMonth()] + (d.getUTCMonth() === 0 || span > 400 * 864e5 ? " " + String(d.getUTCFullYear()).slice(2) : "");
  }

  class Plot {
    constructor(canvas, opts = {}) {
      this.c = typeof canvas === "string" ? document.getElementById(canvas) : canvas;
      this.ctx = this.c.getContext("2d");
      this.o = Object.assign({ pad: { l: 56, r: 14, t: 12, b: 28 }, xType: "num", yFmt: (v) => fmtNum(v), xFmt: null, yTicks: 5, xTicks: 6 }, opts);
      this.layers = [];
      this.hoverX = null;
      this.tip = document.createElement("div");
      this.tip.className = "plot-tip";
      this.c.parentElement.style.position = "relative";
      this.c.parentElement.appendChild(this.tip);
      this.c.addEventListener("mousemove", (e) => this._hover(e));
      this.c.addEventListener("mouseleave", () => { this.hoverX = null; this.tip.style.opacity = 0; this.draw(); });
      this.c.addEventListener("click", (e) => { if (this.o.onClick && this._near) this.o.onClick(this._near); });
      new ResizeObserver(() => this.draw()).observe(this.c.parentElement);
    }
    set(layers, opts) { this.layers = layers; if (opts) Object.assign(this.o, opts); this.draw(); return this; }

    _size() {
      const r = this.c.parentElement.getBoundingClientRect();
      const dpr = window.devicePixelRatio || 1;
      const w = Math.max(50, r.width), h = Math.max(50, this.o.height || r.height);
      if (this.c.width !== Math.round(w * dpr) || this.c.height !== Math.round(h * dpr)) {
        this.c.width = Math.round(w * dpr); this.c.height = Math.round(h * dpr);
        this.c.style.width = w + "px"; this.c.style.height = h + "px";
      }
      this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      this.W = w; this.H = h;
    }
    _domain() {
      let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
      for (const L of this.layers) {
        if (L.skipDomain) continue;
        const xs = L.x || [], ys = L.y || [];
        for (let i = 0; i < xs.length; i++) {
          const x = xs[i], y = ys[i];
          if (x == null || !isFinite(x)) continue;
          if (x < x0) x0 = x; if (x > x1) x1 = x;
          if (y == null || !isFinite(y)) continue;
          if (y < y0) y0 = y; if (y > y1) y1 = y;
          if (L.type === "bar" || L.type === "area") { if (0 < y0) y0 = 0; if (0 > y1) y1 = 0; }
          if (L.y2) { const v = L.y2[i]; if (v < y0) y0 = v; if (v > y1) y1 = v; }
        }
      }
      if (this.o.xDomain) [x0, x1] = this.o.xDomain;
      if (this.o.yDomain) [y0, y1] = this.o.yDomain;
      if (!isFinite(x0)) { x0 = 0; x1 = 1; }
      if (!isFinite(y0)) { y0 = 0; y1 = 1; }
      if (x0 === x1) { x0 -= 1; x1 += 1; }
      if (y0 === y1) { y0 -= 1; y1 += 1; }
      if (!this.o.yDomain) { const p = (y1 - y0) * 0.06; y1 += p; if (y0 < 0 || this.o.padBottom) y0 -= p; }
      if (this.o.barPad) { x0 -= this.o.barPad; x1 += this.o.barPad; }
      this.x0 = x0; this.x1 = x1; this.y0 = y0; this.y1 = y1;
    }
    X(v) { const p = this.o.pad; return p.l + (v - this.x0) / (this.x1 - this.x0) * (this.W - p.l - p.r); }
    Y(v) { const p = this.o.pad; return this.H - p.b - (v - this.y0) / (this.y1 - this.y0) * (this.H - p.t - p.b); }
    invX(px) { const p = this.o.pad; return this.x0 + (px - p.l) / (this.W - p.l - p.r) * (this.x1 - this.x0); }
    invY(py) { const p = this.o.pad; return this.y0 + (this.H - p.b - py) / (this.H - p.t - p.b) * (this.y1 - this.y0); }

    draw() {
      if (!this.c.isConnected || this.c.parentElement.offsetParent === null) return;
      this._size(); this._domain();
      const g = this.ctx, p = this.o.pad;
      g.clearRect(0, 0, this.W, this.H);
      const grid = css("--grid"), muted = css("--muted"), axis = css("--axis");
      g.font = "11px " + css("--mono");
      // heatmaps and bands first
      for (const L of this.layers) if (L.type === "heat") this._heat(L);
      for (const L of this.layers) if (L.type === "band") {
        g.fillStyle = L.color; const a = this.X(Math.max(L.from, this.x0)), b = this.X(Math.min(L.to, this.x1));
        g.fillRect(a, p.t, b - a, this.H - p.t - p.b);
        if (L.label) { g.fillStyle = muted; g.textAlign = "left"; g.fillText(L.label, a + 6, p.t + 12); }
      }
      // grid + y axis
      g.textAlign = "right"; g.textBaseline = "middle";
      for (const v of ticks(this.y0, this.y1, this.o.yTicks)) {
        const y = Math.round(this.Y(v)) + 0.5;
        g.strokeStyle = v === 0 ? axis : grid; g.lineWidth = 1;
        g.beginPath(); g.moveTo(p.l, y); g.lineTo(this.W - p.r, y); g.stroke();
        g.fillStyle = muted; g.fillText(this.o.yFmt(v), p.l - 6, y);
      }
      // x axis
      g.textAlign = "center"; g.textBaseline = "top";
      const xt = this.o.xType === "time" ? timeTicks(this.x0, this.x1, this.o.xTicks) : (this.o.xTickVals || ticks(this.x0, this.x1, this.o.xTicks));
      const span = this.x1 - this.x0;
      for (const v of xt) {
        const x = Math.round(this.X(v)) + 0.5;
        if (this.o.xGrid) { g.strokeStyle = grid; g.beginPath(); g.moveTo(x, p.t); g.lineTo(x, this.H - p.b); g.stroke(); }
        g.fillStyle = muted;
        const lab = this.o.xFmt ? this.o.xFmt(v) : this.o.xType === "time" ? fmtTime(v, span) : fmtNum(v);
        if (this.o.xRotate) { g.save(); g.translate(x, this.H - p.b + 6); g.rotate(-Math.PI / 5); g.textAlign = "right"; g.textBaseline = "middle"; g.fillText(lab, 0, 0); g.restore(); }
        else g.fillText(lab, x, this.H - p.b + 6);
      }
      if (this.o.xLabel) { g.textAlign = "right"; g.fillText(this.o.xLabel, this.W - p.r, this.H - 12); }
      if (this.o.yLabel) { g.save(); g.textAlign = "left"; g.textBaseline = "top"; g.fillStyle = muted; g.fillText(this.o.yLabel, p.l + 4, 2); g.restore(); }
      g.save(); g.beginPath(); g.rect(p.l, p.t - 2, this.W - p.l - p.r, this.H - p.t - p.b + 4); g.clip();
      for (const L of this.layers) {
        if (L.type === "area") this._area(L);
        if (L.type === "bar") this._bar(L);
      }
      for (const L of this.layers) {
        if (L.type === "line") this._line(L);
        if (L.type === "points") this._points(L);
        if (L.type === "hline") { g.strokeStyle = L.color || axis; g.setLineDash(L.dash || [4, 4]); g.lineWidth = 1; const y = this.Y(L.y0); g.beginPath(); g.moveTo(p.l, y); g.lineTo(this.W - p.r, y); g.stroke(); g.setLineDash([]); if (L.label) { g.fillStyle = muted; g.textAlign = "right"; g.textBaseline = "bottom"; g.fillText(L.label, this.W - p.r - 4, y - 3); } }
        if (L.type === "vline") { g.strokeStyle = L.color || axis; g.setLineDash(L.dash || [4, 4]); g.lineWidth = L.width || 1; const x = this.X(L.x0); g.beginPath(); g.moveTo(x, p.t); g.lineTo(x, this.H - p.b); g.stroke(); g.setLineDash([]); if (L.label) { g.fillStyle = muted; g.textAlign = "left"; g.textBaseline = "top"; g.fillText(L.label, x + 4, p.t + 2); } }
        if (L.type === "custom") L.draw(g, this);
      }
      // end labels for lines
      g.restore();
      for (const L of this.layers) if (L.type === "line" && L.endLabel && L.x.length) {
        let i = L.x.length - 1; while (i > 0 && (L.y[i] == null || !isFinite(L.y[i]))) i--;
        g.fillStyle = css("--text"); g.textAlign = "right"; g.textBaseline = "bottom"; g.font = "600 11px " + css("--sans");
        g.fillText(L.endLabel, Math.min(this.X(L.x[i]), this.W - p.r) - 2, this.Y(L.y[i]) - 5);
      }
      // crosshair
      if (this.hoverX != null && this.o.crosshair !== false && this.layers.some((L) => L.type === "line" || L.type === "area")) {
        g.strokeStyle = axis; g.lineWidth = 1; g.beginPath(); g.moveTo(this.hoverX + 0.5, p.t); g.lineTo(this.hoverX + 0.5, this.H - p.b); g.stroke();
        for (const m of this._marks || []) { g.fillStyle = m.color; g.strokeStyle = css("--panel"); g.lineWidth = 2; g.beginPath(); g.arc(m.x, m.y, 4, 0, 7); g.fill(); g.stroke(); }
      }
      if (this.o.after) this.o.after(g, this);
    }
    _line(L) {
      const g = this.ctx; g.strokeStyle = L.color; g.lineWidth = L.width || 2; g.lineJoin = "round"; g.setLineDash(L.dash || []);
      g.globalAlpha = L.alpha == null ? 1 : L.alpha;
      g.beginPath(); let pen = false;
      const step = L.x.length > this.W * 3 ? Math.floor(L.x.length / (this.W * 2)) : 1;
      for (let i = 0; i < L.x.length; i += step) {
        const y = L.y[i]; if (y == null || !isFinite(y)) { pen = false; continue; }
        const X = this.X(L.x[i]), Y = this.Y(y);
        if (!pen) { g.moveTo(X, Y); pen = true; } else if (L.stepped) { g.lineTo(X, this.Y(L.y[i - step])); g.lineTo(X, Y); } else g.lineTo(X, Y);
      }
      g.stroke(); g.setLineDash([]); g.globalAlpha = 1;
      if (L.dots) for (let i = 0; i < L.x.length; i++) { if (L.y[i] == null) continue; g.fillStyle = L.color; g.beginPath(); g.arc(this.X(L.x[i]), this.Y(L.y[i]), L.dots, 0, 7); g.fill(); }
    }
    _area(L) {
      const g = this.ctx; const base = L.y2 ? null : this.Y(Math.max(this.y0, Math.min(0, this.y1)));
      g.beginPath();
      for (let i = 0; i < L.x.length; i++) { const X = this.X(L.x[i]), Y = this.Y(L.y[i]); i ? g.lineTo(X, Y) : g.moveTo(X, Y); }
      if (L.y2) for (let i = L.x.length - 1; i >= 0; i--) g.lineTo(this.X(L.x[i]), this.Y(L.y2[i]));
      else { g.lineTo(this.X(L.x[L.x.length - 1]), base); g.lineTo(this.X(L.x[0]), base); }
      g.closePath(); g.fillStyle = L.color; g.globalAlpha = L.alpha == null ? 0.18 : L.alpha; g.fill(); g.globalAlpha = 1;
    }
    _bar(L) {
      const g = this.ctx, n = L.x.length;
      const unit = L.width || (n > 1 ? Math.abs(L.x[1] - L.x[0]) : 1);
      const pxw = Math.max(1, Math.abs(this.X(this.x0 + unit) - this.X(this.x0)) - 2);
      const z = this.Y(Math.max(this.y0, Math.min(0, this.y1)));
      for (let i = 0; i < n; i++) {
        const v = L.y[i]; if (v == null || !isFinite(v)) continue;
        const cx = this.X(L.x[i] + (L.offset || 0)), y = this.Y(v);
        const w = pxw * (L.frac || 1);
        g.fillStyle = typeof L.color === "function" ? L.color(v, i) : L.color;
        g.globalAlpha = L.alpha == null ? 1 : L.alpha;
        const top = Math.min(y, z), h = Math.max(1, Math.abs(z - y));
        roundRect(g, cx - w / 2, top, w, h, Math.min(3, w / 2), v >= 0);
      }
      g.globalAlpha = 1;
    }
    _points(L) {
      const g = this.ctx, r = L.r || 2.5;
      g.globalAlpha = L.alpha == null ? 0.75 : L.alpha;
      for (let i = 0; i < L.x.length; i++) {
        const y = L.y[i]; if (y == null || !isFinite(y)) continue;
        g.fillStyle = typeof L.color === "function" ? L.color(i) : L.color;
        const rr = typeof r === "function" ? r(i) : r;
        g.beginPath(); g.arc(this.X(L.x[i]), this.Y(y), rr, 0, 7); g.fill();
      }
      g.globalAlpha = 1;
      if (L.highlight != null && L.x[L.highlight] != null) {
        const i = L.highlight; g.strokeStyle = css("--text"); g.lineWidth = 2;
        g.beginPath(); g.arc(this.X(L.x[i]), this.Y(L.y[i]), 8, 0, 7); g.stroke();
      }
    }
    _heat(L) {
      // L.fn(x, y) -> css color string; drawn on a coarse grid
      const g = this.ctx, p = this.o.pad, cell = L.cell || 8;
      for (let px = p.l; px < this.W - p.r; px += cell) for (let py = p.t; py < this.H - p.b; py += cell) {
        g.fillStyle = L.fn(this.invX(px + cell / 2), this.invY(py + cell / 2));
        g.fillRect(px, py, cell + 0.5, cell + 0.5);
      }
    }
    _hover(e) {
      const r = this.c.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
      const p = this.o.pad;
      if (mx < p.l || mx > this.W - p.r) { this.hoverX = null; this.tip.style.opacity = 0; this.draw(); return; }
      let html = "", near = null;
      const pts = this.layers.filter((L) => L.type === "points" && L.tip);
      const bars = this.layers.filter((L) => L.type === "bar" && L.tip);
      const lines = this.layers.filter((L) => (L.type === "line" || L.type === "area") && (L.name || L.tip));
      this._marks = [];
      if (pts.length) {
        let best = 144;
        for (const L of pts) for (let i = 0; i < L.x.length; i++) {
          if (L.y[i] == null) continue;
          const d = (this.X(L.x[i]) - mx) ** 2 + (this.Y(L.y[i]) - my) ** 2;
          if (d < best) { best = d; near = { L, i }; }
        }
        if (near) html = near.L.tip(near.i);
        this.hoverX = null;
      } else if (bars.length) {
        const xv = this.invX(mx);
        let best = Infinity;
        for (const L of bars) for (let i = 0; i < L.x.length; i++) { const d = Math.abs(L.x[i] - xv); if (d < best) { best = d; near = { L, i }; } }
        if (near) html = near.L.tip(near.i);
        this.hoverX = null;
      } else if (lines.length) {
        const xv = this.invX(mx);
        const L0 = lines[0]; const i = bisect(L0.x, xv);
        if (i >= 0) {
          this.hoverX = this.X(L0.x[i]); near = { L: L0, i };
          const head = this.o.tipHead ? this.o.tipHead(L0.x[i], i) : (this.o.xType === "time" ? new Date(L0.x[i]).toISOString().slice(0, 10) : fmtNum(L0.x[i]));
          html = `<div class="tt-h">${head}</div>`;
          for (const L of lines) {
            const j = L === L0 ? i : bisect(L.x, L0.x[i]);
            if (j < 0 || L.y[j] == null) continue;
            if (L.name) { html += `<div class="tt-r"><span class="sw" style="background:${L.color}"></span>${L.name}<b>${(L.tipFmt || this.o.yFmt)(L.y[j])}</b></div>`; this._marks.push({ x: this.X(L.x[j]), y: this.Y(L.y[j]), color: L.color }); }
            if (L.tip) html += L.tip(j);
          }
        }
      }
      this._near = near;
      if (html) {
        this.tip.innerHTML = html; this.tip.style.opacity = 1;
        const tw = this.tip.offsetWidth, th = this.tip.offsetHeight;
        let lx = mx + 14; if (lx + tw > this.W) lx = mx - tw - 14;
        let ly = my - th / 2; ly = Math.max(0, Math.min(this.H - th, ly));
        this.tip.style.left = lx + "px"; this.tip.style.top = ly + "px";
      } else this.tip.style.opacity = 0;
      this.c.style.cursor = near && this.o.onClick ? "pointer" : "default";
      this.draw();
    }
  }
  function bisect(xs, v) {
    if (!xs.length) return -1;
    let lo = 0, hi = xs.length - 1;
    while (hi - lo > 1) { const m = (lo + hi) >> 1; if (xs[m] < v) lo = m; else hi = m; }
    return Math.abs(xs[lo] - v) <= Math.abs(xs[hi] - v) ? lo : hi;
  }
  function roundRect(g, x, y, w, h, r, topRounded) {
    g.beginPath();
    if (topRounded) { g.moveTo(x, y + h); g.lineTo(x, y + r); g.quadraticCurveTo(x, y, x + r, y); g.lineTo(x + w - r, y); g.quadraticCurveTo(x + w, y, x + w, y + r); g.lineTo(x + w, y + h); }
    else { g.moveTo(x, y); g.lineTo(x + w, y); g.lineTo(x + w, y + h - r); g.quadraticCurveTo(x + w, y + h, x + w - r, y + h); g.lineTo(x + r, y + h); g.quadraticCurveTo(x, y + h, x, y + h - r); }
    g.closePath(); g.fill();
  }
  function fmtNum(v, dp) {
    if (v == null || !isFinite(v)) return "–";
    const a = Math.abs(v);
    if (dp != null) return v.toLocaleString("en-GB", { minimumFractionDigits: dp, maximumFractionDigits: dp });
    if (a >= 1e6) return (v / 1e6).toFixed(a >= 1e7 ? 0 : 1) + "m";
    if (a >= 1e4) return (v / 1e3).toFixed(0) + "k";
    if (a >= 1e3) return (v / 1e3).toFixed(1) + "k";
    if (a >= 10 || a === 0) return v.toFixed(0);
    if (a >= 1) return v.toFixed(1);
    return v.toFixed(2);
  }
  function gbp(v, dp = 0) {
    if (v == null || !isFinite(v)) return "–";
    const s = Math.abs(v).toLocaleString("en-GB", { minimumFractionDigits: dp, maximumFractionDigits: dp });
    return (v < 0 ? "−£" : "£") + s;
  }
  function gbpShort(v) { return (v < 0 ? "−£" : "£") + fmtNum(Math.abs(v)); }
  window.LabPlot = { Plot, fmtNum, gbp, gbpShort, css };
})();
