// Network model in the browser. The same sums as network/model.py: expected need at each boundary, and the largest need decides.
(function () {
  const dec = (s, T) => { const b = atob(s), u = new Uint8Array(b.length); for (let i = 0; i < b.length; i++) u[i] = b.charCodeAt(i); return new T(u.buffer); };
  const pdf = (z) => Math.exp(-z * z / 2) / 2.5066282746;
  const cdf = (z) => { const t = 1 / (1 + 0.2316419 * Math.abs(z)), p = pdf(z) * t * (0.31938153 + t * (-0.356563782 + t * (1.781477937 + t * (-1.821255978 + t * 1.330274429)))); return z > 0 ? 1 - p : p; };
  const soft = (e, s) => { const z = e / s; return z > 6 ? e : z < -6 ? 0 : e * cdf(z) + s * pdf(z); };
  function open(y) {
    if (y.E) return y;
    y.E = y.ex.map((s) => dec(s, Int16Array)); y.N = dec(y.shape.north, Int16Array); y.S = dec(y.shape.south, Int16Array);
    y.P = dec(y.pay, Int16Array); y.G = dec(y.pg, Int16Array); y.M = dec(y.month, Int8Array);
    return y;
  }
  // o.lim: MW added at each boundary; wn, ws: GW of wind added; dem: MW of steady demand in the north; bat: MW of 8-hour storage; gas: change in replacement price
  function run(y, o) {
    open(y);
    const n = y.n, K = 6, month = new Float64Array(13), tight = new Float64Array(K), lim = o.lim || [0, 0, 0, 0, 0, 0], g = 1 + (o.gas || 0) / 100;
    let mwh = 0, gbp = 0, stored = 0, state = 0; const P = o.bat || 0, C = 8 * P;
    for (let i = 0; i < n; i++) {
      const wn = (o.wn || 0) * y.N[i] - (o.dem || 0), ws = (o.ws || 0) * y.S[i];
      let best = 0, at = 0, room = 1e9;
      for (let k = 0; k < K; k++) {
        const raw = y.E[k][i]; if (raw <= -20000) continue;
        const e = raw + y.slope * (-lim[k] + wn + (k >= 3 ? ws : 0)), v = soft(e, y.sigma[k]);
        if (v > best) { best = v; at = k; } if (-e < room) room = -e;
      }
      if (P) {
        if (best > 0 && room < 0) { const q = Math.min(P, best, (C - state) / 0.85); state += q * 0.85; best -= q; stored += q; }
        else if (room > 0) state -= Math.min(P, room, state);
      }
      mwh += best; month[y.M[i]] += best; tight[at] += best; gbp += best * (y.P[i] + y.G[i] * g) / 10;
    }
    return { mwh, gbp, month, tight, stored };
  }
  window.Net = { open, run };
})();
