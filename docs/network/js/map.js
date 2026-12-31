// Map of Scotland and northern England: farms, boundaries and, for a replay day, what is switched off.
(function () {
  const X0 = -7.6, X1 = 1.9, Y0 = 53.4, Y1 = 60.75, c = (n) => LabPlot.css(n);
  const my = (la) => Math.log(Math.tan(Math.PI / 4 + (la * Math.PI) / 360)) * 180 / Math.PI;
  const LAB = { B2: [-7.3, 56.0], B4: [-6.45, 55.34], B5: [-6.05, 55.1], B6: [-0.55, 56.18], B7: [0.95, 54.77], B7a: [1.05, 54.39] };
  class NetMap {
    constructor(id, geo, farms) { this.c = document.getElementById(id); this.g = this.c.getContext("2d"); this.geo = geo; this.at = Object.fromEntries(farms.map((f) => [f.n, f])); new ResizeObserver(() => this.draw()).observe(this.c.parentElement); 
      this.tip = document.createElement("div"); this.tip.className = "plot-tip"; this.c.parentElement.appendChild(this.tip);
      this.c.addEventListener("mousemove", (e) => this.hover(e)); this.c.addEventListener("mouseleave", () => (this.tip.style.opacity = 0)); }
    set(day, t) { this.day = day; this.t = t; this.draw(); }
    p(lo, la) { return [this.ox + (lo - X0) * this.k, this.oy + (my(Y1) - my(la)) * this.k]; }
    draw() {
      if (!this.day || this.c.offsetParent === null) return;
      const r = this.c.parentElement.getBoundingClientRect(), d = devicePixelRatio || 1, g = this.g, W = r.width, H = r.height;
      this.c.width = W * d; this.c.height = H * d; this.c.style.width = W + "px"; this.c.style.height = H + "px"; g.setTransform(d, 0, 0, d, 0, 0); g.clearRect(0, 0, W, H);
      this.k = Math.min(W / (X1 - X0), H / (my(Y1) - my(Y0))); this.ox = (W - this.k * (X1 - X0)) / 2; this.oy = (H - this.k * (my(Y1) - my(Y0))) / 2;
      g.save(); g.beginPath(); g.rect(0, 0, W, H); g.clip();
      g.fillStyle = c("--panel-2"); g.strokeStyle = c("--border-2"); g.lineWidth = 1;
      for (const l of this.geo.land) { g.beginPath(); l.forEach(([a, b], i) => { const [x, y] = this.p(a, b); i ? g.lineTo(x, y) : g.moveTo(x, y); }); g.closePath(); g.fill(); g.stroke(); }
      g.font = "600 12px " + c("--sans"); g.textBaseline = "middle";
      for (const b of ["B2", "B4", "B5", "B6", "B7", "B7a"]) {
        const f = this.day.flow[b][this.t], m = this.day.lim[b][this.t], over = f > m;
        g.strokeStyle = over ? c("--s2") : c("--muted"); g.lineWidth = over ? 3.5 : 1.5; g.globalAlpha = over ? 1 : 0.75;
        for (const l of this.geo.lines[b]) { g.beginPath(); l.forEach(([lo, la], i) => { const [x, y] = this.p(lo, la); i ? g.lineTo(x, y) : g.moveTo(x, y); }); g.stroke(); }
        g.globalAlpha = 1; const [x, y] = this.p(...LAB[b]), w = g.measureText(b).width; g.textAlign = "center";
        g.fillStyle = c("--panel"); g.fillRect(x - w / 2 - 4, y - 8, w + 8, 16); g.fillStyle = over ? c("--s2") : c("--text"); g.fillText(b, x, y);
      }
      this.hit = [];
      const list = Object.entries(this.day.farms).map(([n, v]) => [n, v[0][this.t], v[1][this.t]]).filter((v) => this.at[v[0]]).sort((a, b) => b[1] - a[1]);
      const s = this.k / 88;
      for (const [n, mw, off] of list) {
        const f = this.at[n], [x, y] = this.p(f.lon, f.lat), R = Math.max(2.5, Math.sqrt(Math.max(mw, 0)) * 0.95 * s + 1), q = mw > 0 ? Math.min(1, off / mw) : 0;
        g.globalAlpha = 0.85; g.fillStyle = c("--s3"); g.beginPath(); g.arc(x, y, R, 0, 7); g.fill();
        if (q > 0.01) { g.globalAlpha = 1; g.fillStyle = c("--s2"); g.beginPath(); g.moveTo(x, y); g.arc(x, y, R, -Math.PI / 2, -Math.PI / 2 + q * 2 * Math.PI); g.closePath(); g.fill(); }
        g.globalAlpha = 1; g.strokeStyle = c("--panel"); g.lineWidth = 1; g.beginPath(); g.arc(x, y, R, 0, 7); g.stroke();
        this.hit.push([x, y, R, n, mw, off]);
      }
      g.textAlign = "left"; g.font = "12px " + c("--sans"); g.fillStyle = c("--muted");
      const [sx, sy] = this.p(-1.05, 60.2); g.fillText("Shetland", sx + 14, sy);
      g.fillStyle = c("--s3"); g.beginPath(); g.arc(14, 16, 5, 0, 7); g.fill(); g.fillStyle = c("--s2"); g.beginPath(); g.arc(14, 36, 5, 0, 7); g.fill(); g.fillStyle = c("--muted"); g.fillText("running", 26, 16); g.fillText("switched off", 26, 36);
      g.restore();
    }
    hover(e) {
      const r = this.c.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top, h = (this.hit || []).filter((h) => Math.hypot(h[0] - x, h[1] - y) < h[2] + 4).pop();
      if (!h) return (this.tip.style.opacity = 0);
      this.tip.innerHTML = `<div class="tt-h">${h[3]}</div>declared ${Math.round(h[4])} MW<br>switched off ${Math.round(h[5])} MW`; this.tip.style.opacity = 1;
      this.tip.style.left = Math.min(x + 14, r.width - this.tip.offsetWidth) + "px"; this.tip.style.top = Math.max(0, y - 30) + "px";
    }
  }
  window.NetMap = NetMap;
})();
