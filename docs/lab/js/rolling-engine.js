// Rolling (walk-forward) ridge engine for the Rolling ML tab. Same algorithm as rolling/engine.py.
// The model's memory is one table of daily sufficient statistics: for each day d,
//   A_d = sum over half-hours of z z'   with z = [1, x]   and   b_d = sum of z * y.
// With decay factor lam per day, E_d = lam * E_(d-1) + A_d, and any window of days [a, e) is
//   E_(e-1) - lam^(e-a) * E_(a-1),
// so a refit on any window, with or without decay, costs O(k^3) regardless of its length.
(function () {
  const E = (window.RollEngine = {});

  // ------------------------------------------------------------------ data
  function unpack(b64) {
    const bin = atob(b64), u = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i);
    return new Int16Array(u.buffer);
  }
  E.init = (J) => {
    const n = J.rows, k = J.feats.length, D = J.days;
    const X = new Float64Array(n * k), s = new Float64Array(n), ok = new Uint8Array(n);
    const sq = unpack(J.spread.data);
    for (let r = 0; r < n; r++) { s[r] = sq[r] === -32768 ? NaN : sq[r] * J.spread.scale; ok[r] = sq[r] !== -32768 ? 1 : 0; }
    J.feats.forEach((f, j) => {
      const q = unpack(f.data);
      for (let r = 0; r < n; r++) { if (q[r] === -32768) { ok[r] = 0; X[r * k + j] = 0; } else X[r * k + j] = q[r] * f.scale; }
    });
    for (let r = 0; r < n; r++) if (!ok[r]) s[r] = isFinite(s[r]) ? s[r] : 0;
    Object.assign(E, { J, n, k, D, X, s, ok, first: J.first, selEnd: J.sel_end, day0: J.day0, cache: new Map() });
    E.dayMs = (d) => J.day0 + d * 864e5;
  };

  // ------------------------------------------------------------------ daily sufficient statistics
  // small LRU cache: each entry is about 3 MB (days x 14 x 14 doubles)
  function touch(key) { const v = E.cache.get(key); E.cache.delete(key); E.cache.set(key, v); return v; }
  function put(key, v) { E.cache.set(key, v); while (E.cache.size > 14) E.cache.delete(E.cache.keys().next().value); return v; }
  function stats(clip, feats) {
    const key = "s" + clip + "|" + feats.join(",");
    if (E.cache.has(key)) return touch(key);
    const { n, k, D, X, s, ok } = E, f = feats, m = f.length + 1, mm = m * m;
    const A = new Float64Array(D * mm), b = new Float64Array(D * m), z = new Float64Array(m);
    const cl = clip > 0 ? clip : Infinity;
    for (let r = 0; r < n; r++) {
      if (!ok[r]) continue;
      const d = (r / 48) | 0, oA = d * mm, ob = d * m;
      z[0] = 1; for (let j = 0; j < f.length; j++) z[j + 1] = X[r * k + f[j]];
      const y = Math.max(-cl, Math.min(cl, s[r]));
      for (let i = 0; i < m; i++) { const zi = z[i]; b[ob + i] += zi * y; const row = oA + i * m; for (let j = 0; j <= i; j++) A[row + j] += zi * z[j]; }
    }
    for (let d = 0; d < D; d++) { const o = d * mm; for (let i = 0; i < m; i++) for (let j = 0; j < i; j++) A[o + j * m + i] = A[o + i * m + j]; }
    return put(key, { A, b, m });
  }
  function cum(clip, feats, hl) {
    const key = "c" + clip + "|" + feats.join(",") + "|" + hl;
    if (E.cache.has(key)) return touch(key);
    const S = stats(clip, feats), { A, b, m } = S, mm = m * m, D = E.D;
    const lam = hl > 0 ? Math.pow(0.5, 1 / hl) : 1;
    const EA = new Float64Array(D * mm), Eb = new Float64Array(D * m);
    for (let d = 0; d < D; d++) {
      const o = d * mm, p = (d - 1) * mm;
      for (let i = 0; i < mm; i++) EA[o + i] = (d ? lam * EA[p + i] : 0) + A[o + i];
      for (let i = 0; i < m; i++) Eb[d * m + i] = (d ? lam * Eb[(d - 1) * m + i] : 0) + b[d * m + i];
    }
    return put(key, { EA, Eb, lam, m });
  }
  E.stats = stats;

  // ------------------------------------------------------------------ ridge on standardised inputs
  // Fits from window sums WA (m x m, index 0 = intercept) and Wb. Returns null if too little data.
  function solveSPD(M, rhs, k) {
    const L = new Float64Array(k * k);
    for (let i = 0; i < k; i++) for (let j = 0; j <= i; j++) {
      let v = M[i * k + j]; for (let p = 0; p < j; p++) v -= L[i * k + p] * L[j * k + p];
      if (i === j) { if (v <= 1e-12) return null; L[i * k + i] = Math.sqrt(v); } else L[i * k + j] = v / L[j * k + j];
    }
    const y = new Float64Array(k), x = new Float64Array(k);
    for (let i = 0; i < k; i++) { let v = rhs[i]; for (let p = 0; p < i; p++) v -= L[i * k + p] * y[p]; y[i] = v / L[i * k + i]; }
    for (let i = k - 1; i >= 0; i--) { let v = y[i]; for (let p = i + 1; p < k; p++) v -= L[p * k + i] * x[p]; x[i] = v / L[i * k + i]; }
    return x;
  }
  function fit(WA, Wb, oA, ob, m, alpha) {
    const k = m - 1, n = WA[oA];
    if (!(n >= 4 * k + 8)) return null;
    const mu = new Float64Array(k), sd = new Float64Array(k);
    for (let i = 0; i < k; i++) mu[i] = WA[oA + i + 1] / n;
    const ybar = Wb[ob] / n;
    const M = new Float64Array(k * k), rhs = new Float64Array(k);
    for (let i = 0; i < k; i++) sd[i] = Math.sqrt(Math.max(WA[oA + (i + 1) * m + i + 1] / n - mu[i] * mu[i], 1e-12));
    for (let i = 0; i < k; i++) {
      for (let j = 0; j <= i; j++) {
        const c = (WA[oA + (i + 1) * m + j + 1] / n - mu[i] * mu[j]) / (sd[i] * sd[j]);
        M[i * k + j] = M[j * k + i] = c;
      }
      M[i * k + i] += alpha;
      rhs[i] = (Wb[ob + i + 1] / n - mu[i] * ybar) / sd[i];
    }
    const bs = solveSPD(M, rhs, k); if (!bs) return null;
    const beta = new Float64Array(k); let b0 = ybar;
    for (let i = 0; i < k; i++) { beta[i] = bs[i] / sd[i]; b0 -= mu[i] * beta[i]; }
    return { b0, beta, bs, mu, sd, n };
  }
  E.fit = fit;

  // ------------------------------------------------------------------ trading rule
  // position (MW) from the predicted spread; P&L per half-hour = pos * 0.5 h * (SIP - MID) - cost * |pos| * 0.5 h
  function trade(pred, c) {
    const a = Math.abs(pred);
    if (a < c.theta || a === 0) return 0;
    return Math.sign(pred) * c.mw * Math.min(1, a / c.full);
  }
  E.trade = trade;
  E.defaults = { window: 365, halflife: 0, alpha: 0.1, every: 7, gap: 1, clip: 100, xclip: 3, theta: 5, full: 20, mw: 50, cost: 1, feats: null };

  // ------------------------------------------------------------------ walk-forward backtest
  // cfg.window in days (0 = all history). opts.detail adds per-hour P&L and prediction buckets.
  E.run = (cfg, opts = {}) => {
    const c = Object.assign({}, E.defaults, cfg);
    const feats = c.feats || [...Array(E.k).keys()];
    const C = cum(c.clip, feats, c.halflife), { EA, Eb, lam, m } = C, mm = m * m, k = m - 1, D = E.D;
    const pnl = new Float64Array(D), mwh = new Float64Array(D), ntr = new Float64Array(D), nhit = new Float64Array(D);
    const WA = new Float64Array(mm), Wb = new Float64Array(m);
    const fits = [];
    const det = opts.detail ? { hour: [new Float64Array(48), new Float64Array(48)], bins: [] } : null;
    if (det) for (let i = 0; i < 21; i++) det.bins.push({ n: 0, s: 0, p: 0 });
    const W = c.window > 0 ? c.window : 1e9, X = E.X, S = E.s, OK = E.ok, K = E.k, fo = Int32Array.from(feats), cost = c.cost, selEnd = E.selEnd;
    const start = opts.start ?? E.first, end = opts.end ?? D;
    for (let r = start; r < end; r += c.every) {
      const e = r - c.gap, a = Math.max(0, e - W);
      if (e <= 0) continue;
      const f = lam ** (e - a);
      for (let i = 0; i < mm; i++) WA[i] = EA[(e - 1) * mm + i] - (a > 0 ? f * EA[(a - 1) * mm + i] : 0);
      for (let i = 0; i < m; i++) Wb[i] = Eb[(e - 1) * m + i] - (a > 0 ? f * Eb[(a - 1) * m + i] : 0);
      const F = fit(WA, Wb, 0, 0, m, c.alpha);
      if (!F) continue;
      fits.push({ d: r, b0: F.b0, bs: F.bs, n: F.n });
      const lo = new Float64Array(k), hi = new Float64Array(k);
      for (let i = 0; i < k; i++) { lo[i] = c.xclip > 0 ? F.mu[i] - c.xclip * F.sd[i] : -Infinity; hi[i] = c.xclip > 0 ? F.mu[i] + c.xclip * F.sd[i] : Infinity; }
      const r1 = Math.min(end, r + c.every);
      const beta = F.beta, b0 = F.b0, theta = c.theta, full = c.full, mw = c.mw;
      for (let row = r * 48; row < r1 * 48; row++) {
        if (!OK[row]) continue;
        let p = b0; const o = row * K;
        for (let i = 0; i < k; i++) { let x = X[o + fo[i]]; x = x < lo[i] ? lo[i] : x > hi[i] ? hi[i] : x; p += beta[i] * x; }
        if (det) { const bi = Math.max(0, Math.min(20, Math.round(p / 5) + 10)); const B = det.bins[bi]; if ((row / 48 | 0) < selEnd) { B.n++; B.s += S[row]; B.p += p; } }
        const ap = p < 0 ? -p : p;
        if (ap < theta || ap === 0) continue;
        const pos = (p < 0 ? -mw : mw) * (ap < full ? ap / full : 1);
        const d = (row / 48) | 0, sp = S[row], am = (pos < 0 ? -pos : pos) * 0.5, v = pos * 0.5 * sp - cost * am;
        pnl[d] += v; mwh[d] += am; ntr[d]++; if (pos * sp > 0) nhit[d]++;
        if (det) det.hour[d < selEnd ? 0 : 1][row % 48] += v;
      }
    }
    return { pnl, mwh, ntr, nhit, fits, cfg: c, det };
  };

  // ------------------------------------------------------------------ summaries
  E.summary = (res, a, e) => {
    const x = res.pnl || res; let s = 0, s2 = 0, cumv = 0, peak = 0, dd = 0, tr = 0, hit = 0, mw = 0;
    const n = Math.max(0, e - a);
    for (let d = a; d < e; d++) { const v = x[d]; s += v; s2 += v * v; cumv += v; if (cumv > peak) peak = cumv; if (cumv - peak < dd) dd = cumv - peak; if (res.ntr) { tr += res.ntr[d]; hit += res.nhit[d]; mw += res.mwh[d]; } }
    const mean = n ? s / n : 0, sd = n > 1 ? Math.sqrt(Math.max(0, (s2 - n * mean * mean) / (n - 1))) : 0;
    return { pnl: s, sharpe: sd > 0 ? (mean / sd) * Math.sqrt(365) : 0, dd, trades: tr, hit: tr ? hit / tr : 0, mwh: mw, perMwh: mw ? s / mw : 0, days: n };
  };
  E.sharpe = (x, a, e) => { let s = 0, s2 = 0; const n = e - a; for (let d = a; d < e; d++) { s += x[d]; s2 += x[d] * x[d]; } const m = s / n, sd = Math.sqrt(Math.max(0, (s2 - n * m * m) / (n - 1))); return sd > 0 ? (m / sd) * Math.sqrt(365) : 0; };

  // ------------------------------------------------------------------ adaptive selection between candidates
  // P: array of daily P&L arrays (one per candidate). At each decision day d the score of every candidate is
  // computed from its P&L on days [d-1-L, d-1) (the day before d is left out: its last periods settle after
  // the first decisions of day d). Rule "leader": hold the best-scoring candidate, switch only when another one
  // beats it by `margin` cross-sectional standard deviations. Rule "hedge": weights proportional to exp(eta * z).
  E.adaptive = (P, o) => {
    const C = P.length, D = E.D, L = o.lookback, start = o.start ?? E.first, every = o.every || 1;
    const out = new Float64Array(D), choice = new Int16Array(D).fill(-1), switches = [], wts = [];
    const cs = P.map((p) => { const c1 = new Float64Array(D + 1), c2 = new Float64Array(D + 1); for (let d = 0; d < D; d++) { c1[d + 1] = c1[d] + p[d]; c2[d + 1] = c2[d] + p[d] * p[d]; } return [c1, c2]; });
    let w = new Float64Array(C).fill(1 / C), cur = -1, lastScore = null;
    const score = new Float64Array(C);
    for (let d = start; d < D; d++) {
      const e = d - 1, a = Math.max(start, e - L);
      if ((d - start) % every === 0 && e - a >= Math.min(L, 5)) {
        const n = e - a;
        for (let j = 0; j < C; j++) {
          const s1 = cs[j][0][e] - cs[j][0][a], s2 = cs[j][1][e] - cs[j][1][a];
          if (o.score === "sharpe") { const m = s1 / n, v = Math.max(0, (s2 - n * m * m) / Math.max(1, n - 1)); score[j] = v > 0 ? (m / Math.sqrt(v)) * Math.sqrt(365) : 0; }
          else score[j] = s1 / n;
        }
        let mean = 0; for (let j = 0; j < C; j++) mean += score[j]; mean /= C;
        let sd = 0; for (let j = 0; j < C; j++) sd += (score[j] - mean) ** 2; sd = Math.sqrt(sd / C) || 1;
        let best = 0; for (let j = 1; j < C; j++) if (score[j] > score[best]) best = j;
        if (o.rule === "hedge") {
          let mx = -Infinity; for (let j = 0; j < C; j++) mx = Math.max(mx, o.eta * (score[j] - mean) / sd);
          let tot = 0; w = new Float64Array(C); for (let j = 0; j < C; j++) { w[j] = Math.exp(o.eta * (score[j] - mean) / sd - mx); tot += w[j]; }
          for (let j = 0; j < C; j++) w[j] /= tot;
          if (best !== cur) { switches.push({ d, from: cur, to: best, z: cur >= 0 ? (score[best] - score[cur]) / sd : null }); cur = best; }
        } else if (cur < 0 || (score[best] - score[cur]) / sd > o.margin) {
          if (best !== cur) switches.push({ d, from: cur, to: best, sFrom: cur >= 0 ? score[cur] : null, sTo: score[best], z: cur >= 0 ? (score[best] - score[cur]) / sd : null });
          cur = best; w = new Float64Array(C); w[cur] = 1;
        }
        wts.push({ d, w: Float32Array.from(w) });
        lastScore = Float64Array.from(score);
      }
      let v = 0; for (let j = 0; j < C; j++) if (w[j]) v += w[j] * P[j][d];
      out[d] = v; choice[d] = cur;
    }
    return { pnl: out, choice, switches, wts, lastScore };
  };
  // trailing score of every candidate at day d (for the moving landscape)
  E.trailing = (P, d, L, kind) => P.map((p) => {
    const e = d - 1, a = Math.max(E.first, e - L), n = e - a; if (n < 2) return 0;
    let s = 0, s2 = 0; for (let t = a; t < e; t++) { s += p[t]; s2 += p[t] * p[t]; }
    if (kind === "sharpe") { const m = s / n, v = Math.max(0, (s2 - n * m * m) / (n - 1)); return v > 0 ? (m / Math.sqrt(v)) * Math.sqrt(365) : 0; }
    return s;
  });

  // ------------------------------------------------------------------ Bayesian optimisation on a grid (GP + expected improvement)
  // f(idx) returns the objective for grid cell idx (0..nx*ny-1). Coordinates are scaled to [0, 1].
  E.BO = class {
    constructor(nx, ny, f, seed = 1, nInit = 4) {
      Object.assign(this, { nx, ny, f, X: [], y: [], ids: [], rnd: mulberry(seed), nInit, N: nx * ny });
      this.coords = []; for (let i = 0; i < nx; i++) for (let j = 0; j < ny; j++) this.coords.push([nx > 1 ? i / (nx - 1) : 0, ny > 1 ? j / (ny - 1) : 0]);
    }
    step() {
      let id;
      if (this.ids.length < this.nInit) { do id = Math.floor(this.rnd() * this.N); while (this.ids.includes(id)); }
      else { this.posterior(); id = this.next; }
      if (id == null || this.ids.includes(id)) { this.done = true; return this; }
      this.ids.push(id); this.X.push(this.coords[id]); this.y.push(this.f(id));
      this.posterior();
      return this;
    }
    posterior() {
      const n = this.y.length, N = this.N; if (!n) return;
      const ym = this.y.reduce((a, b) => a + b, 0) / n, ys = Math.sqrt(this.y.reduce((a, b) => a + (b - ym) ** 2, 0) / Math.max(1, n - 1)) || 1;
      const yn = this.y.map((v) => (v - ym) / ys);
      let bestLL = -Infinity, bestFit = null;
      for (const ell of [0.12, 0.2, 0.3, 0.45]) {
        const K = new Float64Array(n * n), kf = (p, q) => Math.exp(-((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2) / (2 * ell * ell));
        for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) K[i * n + j] = kf(this.X[i], this.X[j]) + (i === j ? 0.02 : 0);
        const Lc = chol(K, n); if (!Lc) continue;
        const alpha = cholSolve(Lc, yn, n);
        let ll = 0; for (let i = 0; i < n; i++) ll += -0.5 * yn[i] * alpha[i] - Math.log(Lc[i * n + i]);
        if (ll > bestLL) { bestLL = ll; bestFit = { ell, Lc, alpha, kf }; }
      }
      const { Lc, alpha, kf, ell } = bestFit;
      const mu = new Float64Array(N), sd = new Float64Array(N), ei = new Float64Array(N);
      const fbest = Math.max(...yn);
      let next = null, bestEI = -1;
      const kv = new Float64Array(n);
      for (let t = 0; t < N; t++) {
        const p = this.coords[t];
        for (let i = 0; i < n; i++) kv[i] = kf(p, this.X[i]);
        let m = 0; for (let i = 0; i < n; i++) m += kv[i] * alpha[i];
        const v = fwdSolve(Lc, kv, n); let vv = 1; for (let i = 0; i < n; i++) vv -= v[i] * v[i];
        const s = Math.sqrt(Math.max(vv, 1e-9));
        const z = (m - fbest - 0.01) / s, e = (m - fbest - 0.01) * ncdf(z) + s * npdf(z);
        mu[t] = m * ys + ym; sd[t] = s * ys; ei[t] = this.ids.includes(t) ? 0 : e;
        if (!this.ids.includes(t) && e > bestEI) { bestEI = e; next = t; }
      }
      Object.assign(this, { mu, sd, ei, next, ell, bestEI });
    }
    best() { let b = 0; for (let i = 1; i < this.y.length; i++) if (this.y[i] > this.y[b]) b = i; return { id: this.ids[b], y: this.y[b], at: b }; }
  };
  function chol(K, n) { const L = new Float64Array(n * n); for (let i = 0; i < n; i++) for (let j = 0; j <= i; j++) { let v = K[i * n + j]; for (let p = 0; p < j; p++) v -= L[i * n + p] * L[j * n + p]; if (i === j) { if (v <= 0) return null; L[i * n + i] = Math.sqrt(v); } else L[i * n + j] = v / L[j * n + j]; } return L; }
  function fwdSolve(L, b, n) { const y = new Float64Array(n); for (let i = 0; i < n; i++) { let v = b[i]; for (let p = 0; p < i; p++) v -= L[i * n + p] * y[p]; y[i] = v / L[i * n + i]; } return y; }
  function cholSolve(L, b, n) { const y = fwdSolve(L, b, n), x = new Float64Array(n); for (let i = n - 1; i >= 0; i--) { let v = y[i]; for (let p = i + 1; p < n; p++) v -= L[p * n + i] * x[p]; x[i] = v / L[i * n + i]; } return x; }
  function npdf(z) { return Math.exp(-0.5 * z * z) / Math.sqrt(2 * Math.PI); }
  function ncdf(z) { const t = 1 / (1 + 0.2316419 * Math.abs(z)), d = 0.3989423 * Math.exp(-z * z / 2); const p = d * t * (0.3193815 + t * (-0.3565638 + t * (1.781478 + t * (-1.821256 + t * 1.330274)))); return z > 0 ? 1 - p : p; }
  function mulberry(a) { return () => { a |= 0; a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
  E.rand = mulberry;

  // ------------------------------------------------------------------ probability of backtest overfitting (CSCV, Bailey et al. 2017)
  // The period [a, e) is cut into S blocks. For every way of choosing S/2 blocks as "in-sample", the candidate with
  // the best in-sample Sharpe is located in the out-of-sample ranking. PBO = share of splits where it ranks below the median.
  E.pbo = (P, a, e, S = 10) => {
    const C = P.length, len = Math.floor((e - a) / S), blk = [];
    for (let j = 0; j < C; j++) { const r = []; for (let b = 0; b < S; b++) { let s = 0, s2 = 0; for (let d = a + b * len; d < a + (b + 1) * len; d++) { s += P[j][d]; s2 += P[j][d] ** 2; } r.push([s, s2]); } blk.push(r); }
    const combos = []; (function rec(st, acc) { if (acc.length === S / 2) { combos.push(acc.slice()); return; } for (let i = st; i < S; i++) { acc.push(i); rec(i + 1, acc); acc.pop(); } })(0, []);
    const sh = (j, set) => { let s = 0, s2 = 0; for (const b of set) { s += blk[j][b][0]; s2 += blk[j][b][1]; } const n = set.length * len, m = s / n, v = (s2 - n * m * m) / (n - 1); return v > 0 ? (m / Math.sqrt(v)) * Math.sqrt(365) : 0; };
    const logits = [], pairs = [];
    for (const ins of combos) {
      const oos = [...Array(S).keys()].filter((b) => !ins.includes(b));
      const isS = [], osS = []; for (let j = 0; j < C; j++) { isS.push(sh(j, ins)); osS.push(sh(j, oos)); }
      let best = 0; for (let j = 1; j < C; j++) if (isS[j] > isS[best]) best = j;
      let below = 0; for (let j = 0; j < C; j++) if (osS[j] < osS[best]) below++;
      const w = (below + 1) / (C + 1); logits.push(Math.log(w / (1 - w))); pairs.push({ is: isS[best], oos: osS[best], best });
    }
    return { pbo: logits.filter((l) => l <= 0).length / logits.length, logits, pairs, S, combos: combos.length };
  };

  // ------------------------------------------------------------------ validation designs on the selection period
  // Each design estimates out-of-sample performance of the same model inside [first, selEnd). Fixed window, no decay.
  E.validation = (cfg, K = 5, embargo = 7) => {
    const c = Object.assign({}, E.defaults, cfg), feats = c.feats || [...Array(E.k).keys()];
    const S = stats(c.clip, feats), { A, b, m } = S, mm = m * m, a0 = E.first, e0 = E.selEnd;
    const sumDays = (days) => { const WA = new Float64Array(mm), Wb = new Float64Array(m); for (const d of days) { for (let i = 0; i < mm; i++) WA[i] += A[d * mm + i]; for (let i = 0; i < m; i++) Wb[i] += b[d * m + i]; } return [WA, Wb]; };
    const range = (p, q) => { const r = []; for (let d = Math.max(0, p); d < Math.min(E.D, q); d++) r.push(d); return r; };
    const predictDays = (F, days, out, rowFilter) => {
      const k = m - 1;
      for (const d of days) for (let row = d * 48; row < d * 48 + 48; row++) {
        if (!E.ok[row] || (rowFilter && !rowFilter(row))) continue;
        let p = F.b0; for (let i = 0; i < k; i++) { let x = E.X[row * E.k + feats[i]]; if (c.xclip > 0) x = Math.max(F.mu[i] - c.xclip * F.sd[i], Math.min(F.mu[i] + c.xclip * F.sd[i], x)); p += F.beta[i] * x; }
        const pos = trade(p, c); if (pos) out[d] += pos * 0.5 * E.s[row] - c.cost * Math.abs(pos) * 0.5;
      }
    };
    const res = [];
    const sel = range(a0, e0);
    // 1. in-sample: fit and score on the whole selection period
    { const out = new Float64Array(E.D); const [WA, Wb] = sumDays(sel); const F = fit(WA, Wb, 0, 0, m, c.alpha); predictDays(F, sel, out); res.push({ id: "insample", out }); }
    // 2. shuffled K-fold: half-hours assigned to folds at random, so neighbours of every test row are in training
    {
      const out = new Float64Array(E.D), rnd = mulberry(7), fold = new Uint8Array(E.n); for (let r = 0; r < E.n; r++) fold[r] = Math.floor(rnd() * K);
      const FA = [], Fb = []; for (let f = 0; f < K; f++) { FA.push(new Float64Array(mm)); Fb.push(new Float64Array(m)); }
      const z = new Float64Array(m), cl = c.clip > 0 ? c.clip : Infinity;
      for (const d of sel) for (let row = d * 48; row < d * 48 + 48; row++) {
        if (!E.ok[row]) continue; const f = fold[row]; z[0] = 1; for (let j = 0; j < m - 1; j++) z[j + 1] = E.X[row * E.k + feats[j]];
        const y = Math.max(-cl, Math.min(cl, E.s[row])); for (let i = 0; i < m; i++) { Fb[f][i] += z[i] * y; for (let j = 0; j < m; j++) FA[f][i * m + j] += z[i] * z[j]; }
      }
      const [TA, Tb] = sumDays(sel);
      for (let f = 0; f < K; f++) { const WA = TA.map((v, i) => v - FA[f][i]), Wb = Tb.map((v, i) => v - Fb[f][i]); const F = fit(WA, Wb, 0, 0, m, c.alpha); predictDays(F, sel, out, (row) => fold[row] === f); }
      res.push({ id: "kfold", out });
    }
    // 3. blocked K-fold (contiguous blocks, past and future both used for training), with and without an embargo
    for (const emb of [0, embargo]) {
      const out = new Float64Array(E.D), len = Math.ceil(sel.length / K);
      for (let f = 0; f < K; f++) {
        const t0 = a0 + f * len, t1 = Math.min(e0, t0 + len);
        const train = sel.filter((d) => d < t0 - emb || d >= t1 + emb);
        const [WA, Wb] = sumDays(train); const F = fit(WA, Wb, 0, 0, m, c.alpha); predictDays(F, range(t0, t1), out);
      }
      res.push({ id: emb ? "purged" : "blocked", out });
    }
    // 4. walk-forward, expanding and rolling (the model never sees data from after the traded day)
    res.push({ id: "wf_expanding", out: E.run(Object.assign({}, c, { window: 0, halflife: 0 })).pnl });
    res.push({ id: "wf_rolling", out: E.run(Object.assign({}, c, { halflife: 0 })).pnl });
    return res.map((r) => Object.assign(r, E.summary(r.out, a0, e0)));
  };
})();
