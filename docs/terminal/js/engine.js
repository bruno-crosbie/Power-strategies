// Referee of the multi-product contest for the browser. market-making/v2/engine2.py is the reference version;
// market-making/tests/test_v2.py checks that both give the same result. `Sim` moves one hour at a time and also accepts
// orders from the person at the screen, who has a pot of their own and trades after the hour's other business.
// That person may also leave orders at a price of their own (`place`). The contest does not have these: without them every
// step below is the same as in engine2.py.
(function (root) {
  function u(seed, n) {
    let t = (seed + Math.imul(n + 1, 0x6d2b79f5)) | 0; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  }
  // ---------------------------------------------------------------- options: same formulas as market-making/v2/options.py
  const FADE = 0.923, STRIKES = 5, PDF = 0.3989422804014327;
  function cdf(x) { const t = 1 / (1 + 0.2316419 * Math.abs(x)), y = Math.exp((-x * x) / 2) * PDF, p = y * t * (0.31938153 + t * (-0.356563782 + t * (1.781477937 + t * (-1.821255978 + t * 1.330274429)))); return x < 0 ? p : 1 - p; }
  // [price, delta] of a call (kind 1) or put (kind -1)
  function price(F, K, sd, kind) {
    if (!(sd > 1e-9)) return [Math.max(kind * (F - K), 0), kind * (F - K) > 0 ? kind : 0];
    const d = (F - K) / sd, n = Math.exp((-d * d) / 2) * PDF, c = cdf(d), call = Math.max((F - K) * c + sd * n, F - K, 0); return kind > 0 ? [call, c] : [Math.max(call - (F - K), 0), c - 1];
  }
  function greeks(F, K, sd, kind) { const d = (F - K) / sd, n = Math.exp((-d * d) / 2) * PDF, [p, delta] = price(F, K, sd, kind); return { price: p, delta, gamma: n / sd, vega: n, theta: price(F, K, sd * FADE, kind)[0] - p }; }
  // adds ten option contracts per week-ahead contract; option rows follow the other rows of the same hour
  function expand(B) {
    const n = B.prod.length, L = (a) => Array.from(a), prod = L(B.prod), start = L(B.start), end = L(B.end), hours = L(B.hours), settle = L(B.settle), kind = new Array(n).fill(0), strike = new Array(n).fill(0), under = prod.map((_, i) => i), of = {}, bad = (x) => x == null || x !== x;
    for (let c = 0; c < n; c++) { if (prod[c] !== "W1B" || bad(B.k0[c])) continue; of[c] = []; for (const kd of [1, -1]) for (let j = 0; j < STRIKES; j++) { const K = B.k0[c] + (j - 2) * B.kstep[c], S = settle[c]; of[c].push(prod.length); prod.push("OPT"); start.push(start[c]); end.push(end[c]); hours.push(hours[c]); settle.push(bad(S) ? NaN : Math.round(Math.max(kd * (S - K), 0) * 100) / 100); kind.push(kd); strike.push(K); under.push(c); } }
    const keys = ["clock", "c", "open", "final", "left", "maker", "trader", "public", "unc", "sdm", "sdt", "sdp"], out = { fm: [], ft: [] }; for (const q of keys) out[q] = []; const N = B.clock.length;
    for (let i = 0, j; i < N; i = j) {
      j = i; while (j < N && B.clock[j] === B.clock[i]) j++;
      for (let k = i; k < j; k++) { for (const q of keys) out[q].push(B[q][k]); out.fm.push(NaN); out.ft.push(NaN); }
      for (let k = i; k < j; k++) {
        const c = B.c[k]; if (!of[c] || bad(B.sdm[k])) continue;
        for (const o of of[c]) { for (const q of keys) out[q].push(B[q][k]); const z = out.c.length - 1; out.c[z] = o; for (const [who, s] of [["maker", "sdm"], ["trader", "sdt"], ["public", "sdp"]]) out[who][z] = price(B[who][k], strike[o], B[s][k], kind[o])[0]; out.fm.push(B.maker[k]); out.ft.push(B.trader[k]); }
      }
    }
    return { ...B, prod, start, end, hours, settle, kind, strike, under, ...out };
  }

  class Maker {
    constructor(p) { this.p = p; this.carry = {}; this.vol = {}; this.held = {}; }
    newHour() { for (const x of [this.carry, this.vol]) for (const c in x) x[c] *= this.p.keep; }
    shift(week) { let h = 0; const w = this.held[week]; for (const c in w) h += w[c]; return (this.carry[week] || 0) - this.p.skew * h; }
    quote(q) {
      const p = this.p, week = q.kind ? q.week : q.c, w = (this.held[week] = this.held[week] || {}); let mid, wide = 1; if (!(q.c in w)) w[q.c] = 0;
      if (q.kind) { w[q.c] = (price(q.forward, q.strike, q.sd, q.kind)[1] * q.position) / q.lot; const [m, d] = price(q.forward + q.unc * this.shift(week), q.strike, q.sd * Math.max(0.5, 1 + (this.vol[week] || 0)), q.kind); mid = m; wide = 0.4 + 0.6 * Math.abs(d); this.seen = [q.forward + q.unc * this.shift(week), q.sd * Math.max(0.5, 1 + (this.vol[week] || 0))]; }
      else { w[q.c] = q.position / q.lot; mid = q.forecast + q.unc * this.shift(week); this.seen = [mid, 0]; }
      const L = p.size.map((s, i) => [wide * q.unc * (p.half + i * p.step), s * q.lot]);
      return [L.map(([d, s]) => [mid - d, s]), L.map(([d, s]) => [mid + d, s])];
    }
    onTrade(q, side, mw) {
      const week = q.kind ? q.week : q.c, d = q.kind ? price(q.forward, q.strike, q.sd, q.kind)[1] : 1; this.carry[week] = (this.carry[week] || 0) + (side * d * this.p.react * mw) / q.lot;
      if (q.kind) this.vol[week] = (this.vol[week] || 0) + (side * this.p.vreact * mw) / q.lot;
    }
  }
  class Trader {
    constructor(p) { this.p = p; }
    act(q) {
      if (!q.bids.length || !q.offers.length) return 0;
      const p = this.p, b = q.bids[0], o = q.offers[0], mid = (b[0] + o[0]) / 2, view = p.trust * q.forecast + (1 - p.trust) * mid;
      for (const [side, px, mw] of [[1, o[0], o[1]], [-1, b[0], b[1]]]) {
        const closing = side * q.position < 0, g = (side * (view - px)) / q.unc - (closing ? 0 : p.theta);
        if (g <= 0) continue;
        if (!closing && q.free < (1 - p.share) * q.equity) return 0;
        return side * Math.min(mw, Math.ceil(g * p.gain) * q.lot, closing ? Math.abs(q.position) : Infinity);
      }
      return 0;
    }
  }
  // act() of market-making/v2/entries/ensemble: weighs its view against the first quote of the hour and waits for a larger gain while many quotes are left
  class PatientTrader {
    constructor(p) { this.p = p; this.anchor = {}; }
    act(q) {
      if (!q.bids.length || !q.offers.length) return 0; const p = this.p, a = this.anchor[q.c]; if (!a || a[0] !== q.left) this.anchor[q.c] = [q.left, (q.bids[0][0] + q.offers[0][0]) / 2];
      const t = q.kind ? p.option_trust : p.trust, view = t * q.forecast + (1 - t) * this.anchor[q.c][1], need = (q.kind ? p.option_theta : p.theta) + (p.patience * Math.min(q.left, 20)) / 20;
      for (const [side, L] of [[1, q.offers], [-1, q.bids]]) {
        const closing = side * q.position < 0, limit = closing ? p.close : need; let mw = 0; for (const [px, size] of L) { if ((side * (view - px)) / q.unc <= limit) break; mw += size; }
        if (mw <= 0) continue; if (closing) return side * Math.min(mw, Math.abs(q.position)); return q.free >= (1 - p.share) * q.equity ? side * mw : 0;
      }
      return 0;
    }
  }
  const trader = (p) => (p.patience == null ? new Trader(p) : new PatientTrader(p));
  const floorLot = (mw, lot) => Math.floor(mw / lot + 1e-9) * lot;
  // B: arrays of market-making/v2/book.py. Books are kept per contract in `book`: { bids, offers, mid, k }
  class Sim {
    constructor(B, R, M, T, seed, i0 = 0) {
      if (R.products.OPT && B.k0 && !B.kind) B = expand(B); const n = B.prod.length, z = () => new Float64Array(n);
      Object.assign(this, { B, R, M, T, seed, i: i0, N: B.clock.length, inv: z(), pos: [z(), z(), z()], cash: [z(), z(), z()], cm: z(), mark: z(), unc: z(), live: new Set(), book: {}, done: [0, 0, 0], total: { maker: 0, trader: 0, customers: 0, you: 0 }, trades: 0, low: Infinity, log: null, settled: {}, rest: [], ids: 0 });
    }
    // who 1: the trader, 2: the person at the screen
    account(who) {
      const { B, R } = this; let e = R.pot + this.done[who], m = 0; const pos = this.pos[who], ct = this.cash[who];
      for (const x of this.live) { e += ct[x] + pos[x] * this.mark[x] * B.hours[x]; m += Math.abs(pos[x]) * B.hours[x] * (B.kind && B.kind[x] && pos[x] > 0 ? Math.max(this.mark[x], 0.01) : R.deposit * this.unc[x]); }
      return [e, m];
    }
    _q(k, position, forecast, who = "m") { const { B, R } = this, c = B.c[k], o = B.kind && B.kind[c] ? { kind: B.kind[c], strike: B.strike[c], week: B.under[c], forward: B["f" + who][k], sd: B["sd" + who][k] } : { kind: 0 }; return { ...o, prod: B.prod[c], c, hours: B.hours[c], left: B.left[k], forecast, public: B.public[k], unc: B.unc[k], lot: R.products[B.prod[c]].lot, position }; }
    _quote(k) {
      const { B, R } = this, c = B.c[k], e = B.unc[k], P = R.products[B.prod[c]], [b, o] = this.M.quote(this._q(k, this.inv[c], B.maker[k])), mid = (b[0][0] + o[0][0]) / 2, h = Math.min(R.cap * e, Math.max(R.hmin * e, (o[0][0] - b[0][0]) / 2)), side = [];
      for (const [s, L] of [[-1, b], [1, o]]) {
        let room = P.limit + s * this.inv[c], px = mid + s * h; const z = [];
        L.slice(0, R.levels).forEach(([y, mw], x) => { if (x) px = s > 0 ? Math.max(px, y) : Math.min(px, y); else mw = Math.max(mw, P.lot); mw = Math.min(floorLot(mw, P.lot), room); if (mw > 0 && (px > 0 || !(B.kind && B.kind[c]))) { z.push([px, mw]); room -= mw; } });
        side.push(z);
      }
      return (this.book[c] = { bids: side[0], offers: side[1], mid, k, F: this.M.seen ? this.M.seen[0] : mid, sd: this.M.seen ? this.M.seen[1] : 0 });
    }
    _fill(k, side, mw, who) {
      const { B } = this, c = B.c[k], H = B.hours[c], L = side > 0 ? this.book[c].offers : this.book[c].bids; let need = mw, cost = 0, got = 0;
      for (const [px, z] of L) { const t = Math.min(z, need); cost += t * px; got += t; need -= t; if (need <= 0) break; }
      this.inv[c] -= side * got; this.cm[c] += side * cost * H; this.trades++;
      if (who) { this.pos[who][c] += side * got; this.cash[who][c] -= side * cost * H; }
      this.M.onTrade(this._q(k, this.inv[c], B.maker[k]), side, got); const q = this._quote(k);
      if (this.log) this.log.push({ kind: "trade", k, c, who, side, mw: got, price: cost / got, mid: q.mid, F: q.F, sd: q.sd, bids: q.bids, offers: q.offers });
      return got;
    }
    // the person's best resting order that a taker on `side` would hit before the market maker's price
    _mine(c, side) {
      let best = null; for (const o of this.rest) if (o.c === c && o.side === -side && (!best || side * (o.px - best.px) < 0)) best = o; if (!best) return null;
      const L = side > 0 ? this.book[c].offers : this.book[c].bids; return !L.length || side * (best.px - L[0][0]) < 0 ? best : null;
    }
    _hit(k, side, mw, who, o) {                           // customer or trader takes the person's resting order
      const { B } = this, c = B.c[k], H = B.hours[c], got = this._allowed(k, -side, Math.min(mw, o.mw), 2); if (!(got > 0)) { this._drop(o, k, "not enough free capital"); return 0; }
      this.pos[2][c] -= side * got; this.cash[2][c] += side * o.px * got * H; if (who === 1) { this.pos[1][c] += side * got; this.cash[1][c] -= side * o.px * got * H; }
      this.trades++; o.mw -= got; if (!(o.mw > 0)) this.rest = this.rest.filter((x) => x !== o); const b = this.book[c];
      if (this.log) this.log.push({ kind: "trade", k, c, who, side, mw: got, price: o.px, mid: b.mid, F: b.F, sd: b.sd, bids: b.bids, offers: b.offers, maker: 2, why: o.why }); return got;
    }
    _drop(o, k, why) { this.rest = this.rest.filter((x) => x !== o); if (this.log) this.log.push({ kind: "drop", k, c: o.c, side: o.side, mw: o.mw, px: o.px, why }); }
    _cross(k) {                                           // resting orders that the market maker's quote has reached
      const c = this.B.c[k]; for (const o of this.rest.filter((x) => x.c === c)) for (let n = 0; n < 50 && o.mw > 0; n++) {
        const L = o.side > 0 ? this.book[c].offers : this.book[c].bids; if (!L.length || o.side * (L[0][0] - o.px) > 0) break;
        const mw = this._allowed(k, o.side, Math.min(o.mw, L[0][1]), 2); if (!(mw > 0)) { this._drop(o, k, "not enough free capital"); break; }
        const at = this.log ? this.log.length : 0; o.mw -= this._fill(k, o.side, mw, 2); if (this.log) this.log[at].why = o.why; if (!(o.mw > 0)) this.rest = this.rest.filter((x) => x !== o);
      }
    }
    _allowed(k, side, mw, who) {                          // cut an order to what the pot allows; closing is always allowed
      const { B, R } = this, c = B.c[k], lot = R.products[B.prod[c]].lot, [eq, dep] = this.account(who), short = B.hours[c] * R.deposit * B.unc[k], per = [short, B.kind && B.kind[c] ? B.hours[c] * Math.max(B.public[k], 0.01) : short], shut = Math.max(0, -side * this.pos[who][c]);
      if (mw > shut) mw = eq > 0 ? Math.min(mw, shut + Math.max(0, floorLot((eq - dep + shut * per[side < 0 ? 1 : 0]) / per[side > 0 ? 1 : 0], lot))) : Math.min(mw, shut);
      return mw;
    }
    _customer(k, z) {
      const { B, R } = this, c = B.c[k], r = (q) => u(this.seed, k * 8 + z + q), side = (B.kind && B.kind[c] ? r(1) < R.flow : r(0) < 0.5 === r(1) < R.flow) ? 1 : -1, L = side > 0 ? this.book[c].offers : this.book[c].bids, o = this.rest.length ? this._mine(c, side) : null; if (!L.length && !o) return;
      const dist = Math.max(0, side * ((o ? o.px : L[0][0]) - B.public[k])) / B.unc[k];
      if (r(2) < R.lambda * (R.products[B.prod[c]].rate ?? 1) * Math.exp(-dist / (R.kappa * R.cap))) (o && this._hit(k, side, R.products[B.prod[c]].lot, 0, o)) || !L.length || this._fill(k, side, Math.min(R.products[B.prod[c]].lot, L.reduce((a, x) => a + x[1], 0)), 0);
    }
    step() {
      const { B, R } = this; if (this.i >= this.N) return false;
      let i = this.i, j = i; while (j < this.N && B.clock[j] === B.clock[i]) j++;
      this.clock = B.clock[i]; this.hour = [i, j]; this.now = {};
      for (let k = i; k < j; k++) {
        const c = B.c[k], S = B.settle[c]; this.mark[c] = B.public[k]; this.unc[c] = B.unc[k]; this.now[c] = k;
        if (B.final[k] && S != null && S === S) {
          const H = B.hours[c], a = this.cm[c] + this.inv[c] * S * H, b = this.cash[1][c] + this.pos[1][c] * S * H, y = this.cash[2][c] + this.pos[2][c] * S * H, had = [this.inv[c], this.pos[1][c], this.pos[2][c]];
          this.total.maker += a; this.total.trader += b; this.total.you += y; this.total.customers -= a + b + y; this.done[1] += b; this.done[2] += y; this.live.delete(c); delete this.book[c]; this.settled[c] = S;
          if (this.log) this.log.push({ kind: "settle", k, c, price: S, maker: a, trader: b, you: y, had });
          this.inv[c] = this.pos[1][c] = this.pos[2][c] = 0;
        }
      }
      for (const o of [...this.rest]) { const k = this.now[o.c]; if (k == null || !B.open[k] || B.final[k]) this._drop(o, k == null ? i : k, "no longer quoted"); }
      this.M.newHour();
      for (const c in this.book) if (!(c in this.now) || !B.open[this.now[c]]) delete this.book[c];
      for (let k = i; k < j; k++) {
        const c = B.c[k], f = B.maker[k], v = B.trader[k], p = B.public[k], e = B.unc[k], P = R.products[B.prod[c]];
        if (!P || !B.open[k] || B.final[k] || [f, v, p, e].some((x) => x == null || x !== x)) continue;
        this.live.add(c); const q0 = this._quote(k); if (this.log) this.log.push({ kind: "quote", k, c, mid: q0.mid, F: q0.F, sd: q0.sd, bids: q0.bids, offers: q0.offers, fair: f, view: v });
        if (P.display) continue; if (this.rest.length) this._cross(k); this._customer(k, 0);
        for (let n = 0; n < R.orders; n++) {
          const [eq, dep] = this.account(1); this.low = Math.min(this.low, eq); const b = this.rest.length ? this._merged(c) : this.book[c], x = this.T.act(Object.assign(this._q(k, this.pos[1][c], v, "t"), { bids: b.bids, offers: b.offers, equity: eq, free: eq - dep })), side = x > 0 ? 1 : -1, L = side > 0 ? b.offers : b.bids;
          const mw = this._allowed(k, side, Math.min(floorLot(Math.abs(x), P.lot), L.reduce((a, y) => a + y[1], 0)), 1); if (!(mw > 0)) break; if (b.own && b.own[side] && this._hit(k, side, Math.min(mw, b.own[side].mw), 1, b.own[side])) continue; if (!b.own || (side > 0 ? this.book[c].offers : this.book[c].bids).length) this._fill(k, side, mw, 1); else break;
        }
        this._customer(k, 4); if (this.rest.length) this._cross(k);
      }
      this.low = Math.min(this.low, this.account(1)[0]); this.i = j; return true;
    }
    _merged(c) {                                          // the book a taker sees, with the person's better prices in front
      const b = this.book[c], a = this._mine(c, 1), z = this._mine(c, -1); return { bids: z ? [[z.px, z.mw], ...b.bids] : b.bids, offers: a ? [[a.px, a.mw], ...b.offers] : b.offers, own: { 1: a, [-1]: z } };
    }
    // order at a price of the person's own: trades at once what the quote allows, the rest waits. Returns { mw, price, id }
    place(c, side, mw, px, why = "") {
      const b = this.book[c]; if (!b) return { mw: 0, why: "not quoted now" }; const P = this.R.products[this.B.prod[c]]; if (P.display) return { mw: 0, why: "shown for information, not traded" };
      mw = floorLot(mw, P.lot); if (!(mw > 0) || !isFinite(px)) return { mw: 0, why: "size or price missing" }; if (this.B.kind && this.B.kind[c] && !(px > 0)) return { mw: 0, why: "an option price must be above zero" };
      const o = { id: ++this.ids, c, side, mw, px, why }, before = this.cash[2][c]; this.rest.push(o); this._cross(b.k); const got = mw - o.mw;
      return { mw: got, price: got ? Math.abs(this.cash[2][c] - before) / got / this.B.hours[c] : null, id: this.rest.includes(o) ? o.id : null };
    }
    cancel(id) { const n = this.rest.length; this.rest = this.rest.filter((o) => o.id !== id); return this.rest.length < n; }
    // order from the screen on a contract that is quoted now; returns MW traded and the reason when cut or refused
    order(c, side, mw) {
      const b = this.book[c]; if (!b) return { mw: 0, why: "not quoted now" }; if (this.R.products[this.B.prod[c]].display) return { mw: 0, why: "shown for information, not traded" };
      const L = side > 0 ? b.offers : b.bids, lot = this.R.products[this.B.prod[c]].lot, shown = L.reduce((a, y) => a + y[1], 0), want = Math.min(floorLot(mw, lot), shown), ok = this._allowed(b.k, side, want, 2);
      if (!(ok > 0)) return { mw: 0, why: shown ? "not enough free capital" : "market maker is at its limit" };
      const n = this.log ? this.log.length : 0, got = this._fill(b.k, side, ok, 2); return { mw: got, price: this.log ? this.log[n].price : null, why: ok < want ? "cut to free capital" : want < mw ? "cut to size shown" : "" };
    }
  }
  const api = { Sim, Maker, Trader, PatientTrader, trader, u, price, greeks, expand };
  if (typeof module !== "undefined" && module.exports) module.exports = api; else root.Desk = api;
})(typeof window !== "undefined" ? window : globalThis);
