// Battery dispatch engine: the same dynamic programme as battery/core.py and battery/backtest.py, for the browser.
// battery/test_engine.py runs both on the same days and checks that the income agrees.
// Units: MW, MWh, £/MWh, £/MW/h. Export is positive. Half-hour steps.
(function (root) {
  const PRODUCTS = ["DCL", "DCH", "DML", "DMH", "DRL", "DRH", "PQR", "NQR", "PBR", "NBR", "PSR", "NSR"];
  const DUR = [0.25, 0.25, 0.5, 0.5, 1, 1, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5];
  const LEVELS = [0.5, 0.75, 1], NS = 61, PEN = 400, BUFFER = 0.04, ROOM = 0.14;
  const isLow = (i) => i % 2 === 0;

  const MENU = (() => {
    const rows = [new Float64Array(12)];
    const add = (lo, hi) => {
      for (const a of [null, ...lo]) for (const x of a == null ? [0] : LEVELS) for (const b of [null, ...hi]) for (const y of b == null ? [0] : LEVELS) {
        if (a == null && b == null) continue;
        const r = new Float64Array(12);
        if (a != null) r[a] = x;
        if (b != null) r[b] = y;
        rows.push(r);
      }
    };
    add([0, 2, 4], [1, 3, 5]);
    for (const f of [6, 8, 10]) add([f], [f + 1]);
    return rows;
  })();
  const M = MENU.length;
  const sum = (r, f) => { let s = 0; for (let i = 0; i < 12; i++) s += r[i] * f(i); return s; };
  const LOW = MENU.map((r) => sum(r, (i) => (isLow(i) ? 1 : 0)));
  const HIGH = MENU.map((r) => sum(r, (i) => (isLow(i) ? 0 : 1)));
  const ELOW = MENU.map((r) => sum(r, (i) => (isLow(i) ? DUR[i] : 0)));
  const EHIGH = MENU.map((r) => sum(r, (i) => (isLow(i) ? 0 : DUR[i])));

  function interp(V, x) {
    const i = Math.floor(x);
    if (i >= NS - 1) return V[NS - 1];
    const f = x - i;
    return V[i] * (1 - f) + V[i + 1] * f;
  }
  function limits(B, m) {
    let lo = (ELOW[m] + (ELOW[m] > 0 ? (BUFFER * B.E) / B.P * B.eta : 0)) * B.P / B.eta;
    let hi = B.E - (EHIGH[m] + (EHIGH[m] > 0 ? (BUFFER * B.E) / B.P / B.eta : 0)) * B.P * B.eta;
    if (lo > hi) lo = hi = (lo + hi) / 2;
    return [lo, hi];
  }

  // one half-hour backwards; V is the value at the end of the step, out receives the value at its start
  function step(V, price, q, cost, B, lo, hi, smin, smax, drift, out) {
    const { P, E, eta, wear } = B, ds = E / (NS - 1), a0 = -(P - hi) - 1e-9, a1 = P - lo + 1e-9;
    for (let i = 0; i < NS; i++) {
      const s = i * ds;
      let best = -1e18;
      for (let k = 0; k < 19; k++) {
        const a = k < 17 ? (-1 + k / 8) * P : k === 17 ? (s + drift - smin) * eta * 2 : (-(smax - s - drift) / eta) * 2;
        if (a < a0 || a > a1) continue;
        let s2 = s + drift - (a > 0 ? a / eta : a * eta) * 0.5;
        if (s2 < -1e-9 || s2 > E + 1e-9) { if (a !== 0) continue; s2 = Math.min(Math.max(s2, 0), E); }
        const tr = a - q;
        let v = (tr * price - Math.abs(tr) * cost) * 0.5 - (a > 0 ? wear * a * 0.5 : 0) + interp(V, Math.max(s2, 0) / ds);
        if (s2 < smin - 1e-9) v -= PEN * (smin - s2);
        else if (s2 > smax + 1e-9) v -= PEN * (s2 - smax);
        if (v > best) best = v;
      }
      out[i] = best;
    }
  }
  function actAt(V, s, price, q, cost, B, lo, hi, smin, smax, drift) {
    const { P, E, eta, wear } = B, ds = E / (NS - 1);
    let best = -1e18, ba = 0, bs = s;
    for (let k = 0; k < 35; k++) {
      const a = k < 33 ? (-1 + k / 16) * P : k === 33 ? (s + drift - smin) * eta * 2 : (-(smax - s - drift) / eta) * 2;
      if (a < -(P - hi) - 1e-9 || a > P - lo + 1e-9) continue;
      let s2 = s + drift - (a > 0 ? a / eta : a * eta) * 0.5;
      if (s2 < -1e-9 || s2 > E + 1e-9) { if (a !== 0) continue; s2 = Math.min(Math.max(s2, 0), E); }
      const tr = a - q;
      let v = (tr * price - Math.abs(tr) * cost) * 0.5 - (a > 0 ? wear * a * 0.5 : 0) + interp(V, Math.max(s2, 0) / ds);
      v -= PEN * (Math.max(smin - s2, 0) + Math.max(s2 - smax, 0));
      if (v > best) { best = v; ba = a; bs = s2; }
    }
    return [ba, bs];
  }
  const terminal = (B, lam) => Float64Array.from({ length: NS }, (_, i) => lam * i * (B.E / (NS - 1)) * B.eta);

  function plan(price, q, blk, rev, dr, cost, B, lam, allowed) {
    const T = price.length, ds = B.E / (NS - 1), cont = [], pick = [];
    let V = terminal(B, lam), A = new Float64Array(NS);
    for (let b = 5; b >= 0; b--) {
      const best = new Float64Array(NS).fill(-1e18), pk = new Int32Array(NS), row = [];
      let t0 = T, t1 = -1;
      for (let t = 0; t < T; t++) if (blk[t] === b) { if (t < t0) t0 = t; if (t > t1) t1 = t; }
      for (let m = 0; m < M; m++) {
        if (!allowed[m]) { row.push(null); continue; }
        let W = Float64Array.from(V);
        const lo = LOW[m] * B.P, hi = HIGH[m] * B.P, [smin, smax] = limits(B, m);
        for (let t = t1; t >= t0; t--) { step(W, price[t], q[t], cost, B, lo, hi, smin, smax, dr(t, m), A); const x = W; W = A; A = x; }
        for (let i = 0; i < NS; i++) {
          const s = i * ds;
          if (s < smin) W[i] -= PEN * (smin - s); else if (s > smax) W[i] -= PEN * (s - smax);
          if (W[i] + rev[b][m] > best[i]) { best[i] = W[i] + rev[b][m]; pk[i] = m; }
        }
        row.push(W); 
        if (W === A) A = new Float64Array(NS);
      }
      cont[b] = row; pick[b] = pk; V = best;
      A = new Float64Array(NS);
    }
    return { V, cont, pick };
  }

  function follow(price, q, blk, sel, dr, cost, B, lam, s0, t0 = 0) {
    const T = price.length, ds = B.E / (NS - 1), Vs = new Array(T + 1);
    Vs[T] = terminal(B, lam);
    for (let t = T - 1; t >= t0; t--) {
      const m = sel[blk[t]], [smin, smax] = limits(B, m);
      Vs[t] = new Float64Array(NS);
      step(Vs[t + 1], price[t], q[t], cost, B, LOW[m] * B.P, HIGH[m] * B.P, smin, smax, dr(t, m), Vs[t]);
      if (t > t0 && sel[blk[t - 1]] !== m) for (let i = 0; i < NS; i++) { const s = i * ds; Vs[t][i] -= PEN * (Math.max(smin - s, 0) + Math.max(s - smax, 0)); }
    }
    const net = new Float64Array(T), soc = new Float64Array(T + 1);
    soc[t0] = s0;
    for (let t = t0; t < T; t++) {
      const m = sel[blk[t]], [smin, smax] = limits(B, m);
      [net[t], soc[t + 1]] = actAt(Vs[t + 1], soc[t], price[t], q[t], cost, B, LOW[m] * B.P, HIGH[m] * B.P, smin, smax, dr(t, m));
    }
    return { net, soc };
  }

  // Three decision stages of one delivery day.
  // D: {blk, da, dafc, mid, basis, recent, u[t][6], uexp[6], real[b][12], fcam[b][12], fcpm[b][12], rho[], acc[t] = [of, op, bf, bp] | null}
  // B: {P, E, eta, wear, idCost}   opt: {hurdle, response, reserve, intraday, foresight, bm}
  function runDay(D, B, opt, state) {
    const T = D.da.length, blk = D.blk, hrs = [0, 0, 0, 0, 0, 0];
    for (const b of blk) hrs[b] += 0.5;
    const allowed = MENU.map((r, m) => {
      if (m === 0) return true;
      if (B.E - EHIGH[m] * B.P * B.eta - ELOW[m] * B.P / B.eta < ROOM * B.E) return false;
      const res = r.slice(6).some((x) => x > 0);
      return res ? opt.reserve !== false : opt.response !== false;
    });
    const drift = (u) => {
      const cache = new Map();
      return (t, m) => {
        const key = t * 1000 + m;
        let v = cache.get(key);
        if (v === undefined) {
          v = 0; const r = MENU[m], x = u(t);
          for (let i = 0; i < 6; i++) if (r[i]) v += r[i] * (isLow(i) ? -x[i] / B.eta : x[i] * B.eta) * 0.5;
          v *= B.P; cache.set(key, v);
        }
        return v;
      };
    };
    const drExp = drift(() => D.uexp), drReal = drift((t) => D.u[t]);
    const drE = MENU.map((_, m) => drExp(0, m)), dE = (t, m) => drE[m];
    const revOf = (p) => p.map((row, b) => MENU.map((r) => sum(r, (i) => row[i] || 0) * hrs[b] * B.P));
    const zero = new Float64Array(T);
    const low8 = (p) => { const s = Array.from(p).sort((a, b) => a - b); return (s[0] + s[1] + s[2] + s[3] + s[4] + s[5] + s[6] + s[7]) / 8; };
    const near = (s) => { const x = (s / B.E) * (NS - 1), r = Math.floor(x), f = x - r; const i = f > 0.5 ? r + 1 : f < 0.5 ? r : r % 2 ? r + 1 : r; return Math.min(i, NS - 1); };
    const path = (pick, price, q, cost, s, lam) => {
      const sel = new Array(6).fill(0);
      for (let k = 0; k < 6; k++) {
        sel[k] = pick[k][near(s)];
        const tmp = sel.map((v, j) => (j > k ? sel[k] : v));
        const { soc } = follow(price, q, blk, tmp, dE, cost, B, lam, s);
        s = soc[blk.lastIndexOf(k) + 1];
      }
      return sel;
    };
    // 09:00 the day before: forecast prices, day-ahead position
    const pda = opt.foresight ? D.da : D.dafc;
    let lam = low8(pda);
    const p1 = plan(pda, zero, blk, revOf(opt.foresight ? D.real : D.fcam), dE, 0, B, lam, allowed);
    const sel1 = path(p1.pick, pda, zero, 0, state.am, lam);
    const n1 = follow(pda, zero, blk, sel1, dE, 0, B, lam, state.am).net;
    const q = new Float64Array(T);
    for (let t = 0; t < T; t += 2) q[t] = q[t + 1] = (n1[t] + n1[t + 1]) / 2;
    // 14:00: ancillary auction at opportunity cost
    lam = low8(D.da);
    const mid = D.mid;
    const fc0 = opt.foresight ? mid : opt.intraday === false ? D.da : D.da.map((x, i) => x + D.basis[i]);
    const p2 = plan(fc0, q, blk, revOf(opt.foresight ? D.real : D.fcpm), dE, opt.hurdle, B, lam, allowed);
    const selPlan = path(p2.pick, fc0, q, opt.hurdle, state.pm, lam);
    const socPlan = follow(fc0, q, blk, selPlan, dE, opt.hurdle, B, lam, state.pm).soc;
    const real = revOf(D.real), sel = [], bids = [];
    for (let b = 0; b < 6; b++) {
      const i = near(socPlan[blk.indexOf(b)]), base = p2.cont[b][0][i];
      let bm = 0, bs = 0;
      const c = MENU.map((_, m) => (allowed[m] ? base - p2.cont[b][m][i] : 1e9));
      for (let m = 1; m < M; m++) if (allowed[m] && real[b][m] - c[m] > bs) { bs = real[b][m] - c[m]; bm = m; }
      sel.push(bm); bids.push(c);
    }
    // delivery day: re-plan before every half-hour
    const net = new Float64Array(T), bm = new Float64Array(T), bmGbp = new Float64Array(T), soc = new Float64Array(T + 1), short = [];
    const ds = B.E / (NS - 1), rowFc = (t) => opt.foresight ? mid : opt.intraday === false ? D.da : fc0.map((x, k) => x + (opt.shrink ?? 1) * D.rho[Math.min(Math.max(k - t, 0), 49)] * D.recent[t]);
    const cost = opt.foresight ? B.idCost : opt.intraday === false ? 500 : opt.hurdle;
    soc[0] = state.s;
    let V, A = new Float64Array(NS);
    const plans = opt.trace ? [] : null;
    for (let t = 0; t < T; t++) {
      const fc = rowFc(t);
      V = terminal(B, lam);
      for (let k = T - 1; k > t; k--) {
        const m = sel[blk[k]], [smin, smax] = limits(B, m);
        step(V, fc[k], q[k], cost, B, LOW[m] * B.P, HIGH[m] * B.P, smin, smax, dE(k, m), A);
        const x = V; V = A; A = x;
        if (sel[blk[k - 1]] !== m) for (let i = 0; i < NS; i++) { const s = i * ds; V[i] -= PEN * (Math.max(smin - s, 0) + Math.max(s - smax, 0)); }
      }
      const m = sel[blk[t]], lo = LOW[m] * B.P, hi = HIGH[m] * B.P, [smin, smax] = limits(B, m);
      let [a, s2] = actAt(V, soc[t], fc[t], q[t], cost, B, lo, hi, smin, smax, dE(t, m));
      if (plans) plans.push(follow(fc, q, blk, sel, dE, cost, B, lam, soc[t], t));
      s2 = Math.min(Math.max(s2 + drReal(t, m) - dE(t, m), 0), B.E);
      net[t] = a;
      const h = 0.05, u1 = Math.min(s2 + h, B.E), u0 = Math.max(s2 - h, 0), up = (interp(V, u1 / ds) - interp(V, u0 / ds)) / (u1 - u0);
      const ac = opt.bm && D.acc ? D.acc[t] : null;
      if (ac && ac[0] > 0) {
        const x = Math.min(ac[0] * (B.P - lo - a) * 0.5, Math.max(s2 - Math.max(smin, 0), 0) * B.eta);
        if (x > 1e-6 && ac[1] > up / B.eta + B.wear) { bm[t] += x; bmGbp[t] += x * ac[1]; s2 -= x / B.eta; }
      }
      if (ac && ac[2] > 0) {
        const x = Math.min(ac[2] * (B.P - hi + a) * 0.5, Math.max(Math.min(smax, B.E) - s2, 0) / B.eta);
        if (x > 1e-6 && ac[3] < up * B.eta) { bm[t] -= x; bmGbp[t] -= x * ac[3]; s2 += x * B.eta; }
      }
      soc[t + 1] = s2;
      short.push([s2 < (ELOW[m] * B.P) / B.eta - 1e-6 ? 1 : 0, s2 > B.E - EHIGH[m] * B.P * B.eta + 1e-6 ? 1 : 0]);
    }
    // expected end-of-day charge as seen at 09:00 and 14:00, used by tomorrow's two plans
    const ends = [20, 30].map((t0) => { const x = follow(rowFc(t0), q, blk, sel, dE, cost, B, lam, soc[t0], t0).soc; return x[T]; });
    const g = { da: 0, id: 0, bm: 0, response: 0, reserve: 0, dis: 0, product: new Float64Array(12) };
    const hh = { da: [], id: [], anc: [], bm: [] };
    for (let t = 0; t < T; t++) {
      const tr = net[t] - q[t], r = MENU[sel[blk[t]]];
      const da = q[t] * D.da[t] * 0.5, id = tr * mid[t] * 0.5 - Math.abs(tr) * B.idCost * 0.5;
      let anc = 0;
      for (let i = 0; i < 12; i++) if (r[i]) {
        const v = r[i] * (D.real[blk[t]][i] || 0) * 0.5 * B.P * (1 - short[t][isLow(i) ? 0 : 1]);
        g.product[i] += v; anc += v; if (i < 6) g.response += v; else g.reserve += v;
        if (i < 6 && isLow(i)) g.dis += r[i] * D.u[t][i] * 0.5 * B.P;
      }
      g.da += da; g.id += id; g.bm += bmGbp[t];
      g.dis += Math.max(net[t], 0) * 0.5 + Math.max(bm[t], 0);
      hh.da.push(da); hh.id.push(id); hh.anc.push(anc); hh.bm.push(bmGbp[t]);
    }
    g.total = g.da + g.id + g.bm + g.response + g.reserve;
    return { g, hh, q, net, bm, soc, socPlan, sel, selPlan, sel1, bids, realRev: real, fc0, plans, short, state: { s: soc[T], am: ends[0], pm: ends[1] } };
  }

  // Compact day record (see battery/export.py) to the arrays above
  function unpack(d, uscale = 1000) {
    const T = d.mid.length, hour = (a) => Array.from({ length: T }, (_, t) => a[t >> 1]);
    const u = Array.from({ length: T }, (_, t) => d.u.map((c) => c[t] / uscale));
    return { day: d.d, blk: Array.from(d.blk, Number), da: hour(d.da), dafc: hour(d.fc), mid: d.mid, basis: d.bs, recent: d.rc, u, uexp: d.ue, real: d.ap, fcam: d.aa, fcpm: d.am, rho: d.rho, acc: null, t0: d.t0 };
  }
  const label = (m) => PRODUCTS.map((p, i) => (MENU[m][i] ? `${p} ${Math.round(MENU[m][i] * 100)}%` : "")).filter(Boolean).join(" + ") || "none";
  root.BatteryEngine = { PRODUCTS, MENU, M, NS, LOW, HIGH, ELOW, EHIGH, DUR, runDay, unpack, label, limits };
})(typeof self !== "undefined" ? self : globalThis);
if (typeof module !== "undefined") module.exports = (typeof self !== "undefined" ? self : globalThis).BatteryEngine;
