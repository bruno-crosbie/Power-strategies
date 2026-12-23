// Market-making referee: half-hourly clock, trade-by-trade matching, settlement at the imbalance price.
// Runs in the browser and in Node. market-making/engine.py is the reference version;
// market-making/tests/test_parity.py checks that both give the same result to the penny.
(function (root) {
  const LEADS = 12, CLIP = 5, HOURS = 0.5;              // quotes per slot, MW per trade, hours per slot
  // counter-based random numbers, identical in Python (engine.py: uniforms)
  function u(seed, n) {
    let t = (seed + Math.imul(n + 1, 0x6d2b79f5)) | 0;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  }
  // D: { slot0, sip[n], unc[n], start[nd+1] (first slot of each day), maker[n*12], trader[n*12], ref[n*12] }
  //    forecasts are indexed slot*12 + (lead-1); slot0 is the number of the first slot since 1 Jul 2021
  // R: rules { cap, hmin, lambda, kappa, limit }
  // M: maker { base, width, react, more, keep, spill, skew, near }: `more` is the move after a further trade in the same
  //    direction (default: react), `near` the shift per MW held in the three slots either side (default 0)     T: trader { theta, trust, mode, step, decay, smooth }
  //    trust: weight on its own view; step: extra gain needed after each trade in the same half-hour; decay: share of its own
  //    price impact still in the quote half an hour later; smooth: weight on its previous view of the slot
  // Every delivery day is a separate session, so any day can be replayed alone.
  function day(D, R, M, T, seed, d, log, acc) {
    const s0 = D.start[d], s1 = D.start[d + 1], m = s1 - s0;
    const carry = new Float64Array(m), inv = new Float64Array(m), pos = new Float64Array(m);
    const cm = new Float64Array(m), ct = new Float64Array(m), cc = new Float64Array(m), cap = new Float64Array(m);
    const sj = [M.spill, M.spill ** 2, M.spill ** 3], pump = T.mode === "pump", more = M.more ?? M.react, near = M.near || 0;
    const step = T.step || 0, decay = T.decay || 0, smooth = T.smooth || 0, impact = new Float64Array(m), seen = new Float64Array(m).fill(NaN);
    for (let t = -LEADS; t < m; t++) {
      const a = Math.max(0, t + 1), b = Math.min(m - 1, t + LEADS);
      for (let s = a; s <= b; s++) carry[s] *= M.keep;
      for (let s = a; s <= b; s++) {
        const L = s - t, g = s0 + s, i = g * LEADS + L - 1, f = D.maker[i], v = D.trader[i], ref = D.ref[i], unc = D.unc[g];
        if (!(D.sip[g] === D.sip[g]) || !(f === f) || !(v === v) || !(ref === ref) || !(unc === unc)) continue;
        const h = Math.min(R.cap, Math.max(R.hmin, M.base + M.width * unc));
        let prev = 0, c;                                 // prev: direction of the last trade in this quoting step
        const centre = () => {
          let k = 0; if (near) for (let j = 1; j <= 3; j++) k += 0.5 ** (j - 1) * ((s + j < m ? inv[s + j] : 0) + (s >= j ? inv[s - j] : 0));
          c = f + carry[s] - M.skew * inv[s] - near * k;
        };
        centre();
        acc.w += h; acc.n++;
        const rec = log && { t, s, L, h, fair: f, view: v, ref, carry: carry[s], bid: c - h, ask: c + h, inv0: inv[s], pos0: pos[s], ev: [] };
        const fill = (side, who) => {                    // side +1: buys from the maker at the offer; who 1: trader, 0: customer
          const px = side > 0 ? c + h : c - h, cash = side * CLIP * px * HOURS;
          inv[s] -= side * CLIP; cm[s] += cash; cap[s] += side * CLIP * (px - f) * HOURS;
          if (who) { pos[s] += side * CLIP; ct[s] -= cash; acc.nt++; } else { cc[s] -= cash; acc.nc++; }
          const mv = side * (side === prev ? more : M.react); prev = side; carry[s] += mv;
          for (let j = 1; j <= 3; j++) { if (s + j <= b) carry[s + j] += mv * sj[j - 1]; if (s - j >= a) carry[s - j] += mv * sj[j - 1]; }
          centre();
          if (Math.abs(inv[s]) > acc.maxInv) acc.maxInv = Math.abs(inv[s]);
          if (rec) rec.ev.push({ side, who, px, bid: c - h, ask: c + h });
        };
        const customer = (q) => {
          const k = ((D.slot0 + g) * LEADS + L - 1) * 4 + q * 2, side = u(seed, k) < 0.5 ? 1 : -1, dist = side > 0 ? c + h - ref : ref - (c - h);
          if (u(seed, k + 1) < R.lambda * Math.exp(-Math.max(0, dist) / R.kappa)) fill(side, 0);
        };
        customer(0);
        let anchor = c, was = c;
        if (!pump) { seen[s] = seen[s] === seen[s] ? (1 - smooth) * v + smooth * seen[s] : v; impact[s] *= decay; anchor = c - impact[s]; }
        if (rec) { rec.own = seen[s]; rec.anchor = anchor; rec.met = { bid: c - h, ask: c + h }; }
        for (let q = 0; q < 4; q++) {
          let side = 0;
          if (pump) side = L > 8 ? 1 : pos[s] > 0 ? -1 : 0;      // pushes the price up, then sells back
          else {
            if (q) impact[s] += c - was; was = c;          // the change since its last order is its own impact
            const e = decay ? T.trust * seen[s] + (1 - T.trust) * anchor - c : T.trust * (seen[s] - c); if (Math.abs(e) - h > T.theta + step * q) side = e > 0 ? 1 : -1;
          }
          if (!side || Math.abs(pos[s] + side * CLIP) > R.limit) break;
          fill(side, 1);
        }
        customer(1);
        if (rec) { rec.bid1 = c - h; rec.ask1 = c + h; rec.inv = inv[s]; rec.pos = pos[s]; log.push(rec); }
      }
    }
    const out = { maker: 0, trader: 0, customers: 0, spread: 0, inv, pos, slots: log && [] };
    for (let s = 0; s < m; s++) {                        // settle every slot at the imbalance price
      const S = D.sip[s0 + s]; if (!(S === S)) continue;
      const net = -inv[s] - pos[s], x = cm[s] + inv[s] * S * HOURS, y = ct[s] + pos[s] * S * HOURS;
      out.maker += x; out.trader += y; out.customers += cc[s] + net * S * HOURS; out.spread += cap[s];
      if (log) out.slots.push({ maker: x, trader: y, customers: cc[s] + net * S * HOURS });
    }
    return out;
  }
  function run(D, R, M, T, seed, o = {}) {
    const nd = D.start.length - 1, d0 = o.d0 ?? 0, d1 = o.d1 ?? nd, k = d1 - d0;
    const acc = { w: 0, n: 0, nt: 0, nc: 0, maxInv: 0 }, r = {};
    for (const q of ["maker", "trader", "customers", "spread"]) r[q] = new Float64Array(k);
    for (let d = d0; d < d1; d++) { const x = day(D, R, M, T, seed, d, null, acc); for (const q in r) r[q][d - d0] = x[q]; }
    return Object.assign(r, { nTrader: acc.nt, nCustomer: acc.nc, width: acc.w / acc.n, maxInv: acc.maxInv, quotes: acc.n });
  }
  function replay(D, R, M, T, seed, d) { const log = [], acc = { w: 0, n: 0, nt: 0, nc: 0, maxInv: 0 }, r = day(D, R, M, T, seed, d, log, acc); return Object.assign(r, { log, acc }); }
  const sum = (a, i0 = 0, i1 = a.length) => { let s = 0; for (let i = i0; i < i1; i++) s += a[i]; return s; };
  const api = { run, replay, u, sum, LEADS, CLIP, HOURS };
  if (typeof module !== "undefined" && module.exports) module.exports = api; else root.MM = api;
})(typeof window !== "undefined" ? window : globalThis);
