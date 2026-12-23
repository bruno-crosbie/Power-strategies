// Shared by all tabs: data decoding, reference settings, day pickers and small drawing helpers.
(function () {
  const EPOCH = Date.UTC(2021, 6, 1), HALF = 18e5, LEADS = 12;
  const M = (Lab.mm = { LEADS });
  function dec(p) {
    const bin = atob(p.data), b = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) b[i] = bin.charCodeAt(i);
    const q = p.type === "i4" ? new Int32Array(b.buffer) : new Int16Array(b.buffer), miss = p.type === "i4" ? -2147483648 : -32768, inv = Math.round(1 / p.scale);
    return Float64Array.from(q, (v) => (v === miss ? NaN : v / inv));
  }
  M.block = (j) => {
    const start = [0]; j.len.forEach((n) => start.push(start[start.length - 1] + n));
    const D = { days: j.days, why: j.why, start, len: j.len, slot0s: j.slot0, slot0: j.slot0[0] };
    for (const k of ["sip", "unc", "maker", "trader", "ref"]) D[k] = dec(j[k]);
    if (j.contrib) { D.groups = j.groups; D.contrib = Object.fromEntries(j.groups.map((g) => [g, dec(j.contrib[g])])); D.base = dec(j.base); D.inputs = Object.fromEntries(Object.entries(j.inputs).map(([k, v]) => [k, dec(v)])); }
    D.ms = (d, s) => EPOCH + (j.slot0[d] + s) * HALF;
    D.hm = (d, s) => Lab.ukHM(D.ms(d, s));
    return D;
  };
  let S, P, B;
  M.summary = () => (S ||= Lab.load("summary"));
  M.days = () => (P ||= Lab.load("days").then(M.block));
  M.backtest = () => (B ||= Lab.load("backtest").then(M.block));
  // days.json holds separate days, so the customer draw uses each day's own slot number
  M.replay = (D, R, K, T, d, seed = 1) => MM.replay({ ...D, slot0: D.slot0s[d] - D.start[d] }, R, K, T, seed, d);
  M.fmtDay = (s) => new Date(s + "T12:00Z").toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
  M.fillDays = (id, D, day) => { const el = Lab.$(id); el.innerHTML = D.days.map((d, i) => `<option value="${i}">${M.fmtDay(d)}: ${D.why[i]}</option>`).join(""); el.value = D.days.indexOf(day); return el; };
  M.DEFAULT = "2024-10-14";
  M.px = (v) => (v < 0 ? "−£" : "£") + Math.abs(v).toFixed(Math.abs(v) >= 1000 ? 0 : 2);
  M.k = (v) => (v < 0 ? "−£" : "£") + (Math.abs(v) >= 1e6 ? (Math.abs(v) / 1e6).toFixed(2) + "m" : Math.abs(v) >= 1e3 ? Math.round(Math.abs(v) / 1e3) + "k" : Math.round(Math.abs(v)));
  M.did = (v) => (v < 0 ? "lost " : "made ") + M.k(Math.abs(v));
  M.ahead = (L) => (L % 2 ? (L > 1 ? Math.floor(L / 2) + "½ h" : "30 min") : L / 2 + " h") + " ahead";
  M.tri = (g, x, y, up, col, r = 5) => { g.fillStyle = col; g.strokeStyle = Lab.c("--panel"); g.lineWidth = 1.5; g.beginPath(); g.moveTo(x, y + (up ? -r : r)); g.lineTo(x - r, y + (up ? r * 0.8 : -r * 0.8)); g.lineTo(x + r, y + (up ? r * 0.8 : -r * 0.8)); g.closePath(); g.stroke(); g.fill(); };
  // a slot with trades from both the trader and customers, for the first view of a day
  M.lively = (R, from = 28) => { let best = from, top = -1; const n = {}; for (const r of R.log) for (const e of r.ev) { const q = (n[r.s] ||= [0, 0]); q[e.who]++; } for (const s in n) if (+s >= from && +s < 44) { const v = Math.min(n[s][1], 4) * 2 + Math.min(n[s][0], 2); if (v > top) { top = v; best = +s; } } return best; };
  M.cum = (a) => { let s = 0; return Array.from(a, (v) => (s += v)); };
  // short animated strip, as on the Trading Lab overview
  M.strip = (id, steps, col) => {
    const cv = Lab.$(id), g = cv.getContext("2d"), still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const draw = (ts) => {
      requestAnimationFrame(draw);
      if (cv.offsetParent === null) return;
      const W = cv.parentElement.getBoundingClientRect().width, H = 78, dpr = devicePixelRatio || 1;
      if (cv.width !== Math.round(W * dpr)) { cv.width = Math.round(W * dpr); cv.height = H * dpr; cv.style.width = W + "px"; cv.style.height = H + "px"; }
      g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H);
      const n = steps.length, gap = 10, bw = (W - gap * (n - 1)) / n, lit = still ? -1 : Math.floor(ts / 1300) % n;
      g.strokeStyle = Lab.alpha(Lab.c(col), 0.35); g.lineWidth = 1.5; g.beginPath(); g.moveTo(bw / 2, 39); g.lineTo(W - bw / 2, 39); g.stroke();
      if (!still) for (let q = 0; q < 6; q++) { const u = (ts / 9000 + q / 6) % 1; g.fillStyle = Lab.c(col); g.beginPath(); g.arc(bw / 2 + u * (W - bw), 39, 2.6, 0, 7); g.fill(); }
      steps.forEach((s, i) => {
        const x = i * (bw + gap); Lab.flowHelpers.rr(g, x, 16, bw, 46, 8); g.fillStyle = Lab.c("--panel-2"); g.fill(); g.lineWidth = i === lit ? 1.8 : 1; g.strokeStyle = Lab.c(i === lit ? col : "--border-2"); g.stroke();
        const words = s.split(" "), lines = [""]; g.font = "11px " + Lab.c("--sans");
        for (const w of words) { const t = (lines[lines.length - 1] + " " + w).trim(); if (g.measureText(t).width > bw - 10 && lines[lines.length - 1]) lines.push(w); else lines[lines.length - 1] = t; }
        lines.slice(0, 3).forEach((t, q, a) => Lab.flowHelpers.text(g, t, x + bw / 2, 39 + (q - (a.length - 1) / 2) * 13, { align: "center", w: i === lit ? 600 : 400, col: i === lit ? "--text" : "--muted", max: bw - 6 }));
      });
    };
    requestAnimationFrame(draw);
  };
})();
