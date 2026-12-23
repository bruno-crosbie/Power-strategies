// Profit breakdown, risk and trade results for the terminal. Pure calculations on the arrays and events of engine.js;
// market-making/tests/test_v2.py checks them.
(function (root) {
  const D = root.Desk || require("./engine.js"), FADE = 0.923;
  const worth = (B, c, F, sd) => (B.kind[c] ? D.price(F, B.strike[c], sd, B.kind[c])[0] : F);

  // Splits one account's result, valued at the market maker's mid-price, into:
  //   price   change of the price, including the market maker's reaction to trades
  //   vol     change of the standard deviation beyond its normal daily fall (options)
  //   time    the normal daily fall of the standard deviation, and its fall during delivery (options)
  //   spread  trade price against the mid-price just before
  class Explain {
    constructor(B, who) { this.B = B; this.who = who; this.pos = {}; this.at = {}; this.days = {}; this.seen = new Set(); }
    _add(day, k, v) { const d = (this.days[day] = this.days[day] || { price: 0, vol: 0, time: 0, spread: 0 }); d[k] += v; }
    _move(c, F, sd, clock, post) {
      const B = this.B, s = this.at[c], n = this.pos[c] || 0, day = Math.floor(clock / 11);
      if (s && n) {
        const w = n * B.hours[c]; if (!B.kind[c]) this._add(day, "price", w * (F - s.F));
        else { const a = worth(B, c, s.F, s.sd), b = worth(B, c, F, s.sd), t = post ? worth(B, c, F, sd) : worth(B, c, F, s.sd * (day > s.day ? FADE : 1)), z = worth(B, c, F, sd); this._add(day, "price", w * (b - a)); this._add(day, "time", w * (t - b)); this._add(day, "vol", w * (z - t)); }
      }
      this.at[c] = { F, sd, day };
    }
    event(e, clock) {
      const B = this.B, c = e.c; if (e.kind === "drop") return; this.seen.add(c); const day = Math.floor(clock / 11);
      if (e.kind === "settle") { const S = B.settle[B.under[c]], n = this.pos[c] || 0; if (n) { this._move(c, S, 0, clock, true); this._add(day, "price", n * B.hours[c] * (e.price - worth(B, c, S, 0))); } delete this.pos[c]; delete this.at[c]; return; }
      if (e.kind === "trade") {
        const side = e.who === this.who ? e.side : e.maker === this.who ? -e.side : 0, s = this.at[c];
        if (side) { this._add(day, "spread", side * e.mw * B.hours[c] * ((s ? worth(B, c, s.F, s.sd) : e.mid) - e.price)); this.pos[c] = (this.pos[c] || 0) + side * e.mw; }
      }
      this._move(c, e.F, e.sd, clock, false);
    }
    // contracts held but no longer quoted: valued at the market maker's forecast. `now`: contract -> row of this hour
    hourEnd(now, clock) { const B = this.B; for (const c in this.pos) if (this.pos[c] && !this.seen.has(+c)) { const k = now[c]; if (k != null) this._move(+c, B.kind[c] ? B.fm[k] : B.maker[k], B.kind[c] ? B.sdm[k] : 0, clock, true); } this.seen.clear(); }
    sum(from, to = Infinity) { const o = { price: 0, vol: 0, time: 0, spread: 0 }; for (const d in this.days) if (+d >= from && +d <= to) for (const k in o) o[k] += this.days[d][k]; o.total = o.price + o.vol + o.time + o.spread; return o; }
  }

  // one-day relative moves of every product, 13:00 to 13:00 of the next day or to settlement; large moves from last quote to settlement
  function shocks(B) {
    const at = {}, end = {}, out = [], last = {}; const base = (F) => Math.max(40, Math.abs(F));
    for (let k = 0; k < B.clock.length; k++) { const c = B.c[k], t = B.clock[k]; if (B.kind && B.kind[c]) continue; if (t % 11 === 6 && B.maker[k] === B.maker[k]) (at[c] = at[c] || {})[Math.floor(t / 11)] = [B.maker[k], B.open[k]]; if (B.final[k] && B.settle[c] === B.settle[c]) end[c] = t; if (B.open[k] && B.prod[c] === "W1B") last[c] = [t, B.maker[k]]; }
    const days = {}; for (const c in at) for (const d in at[c]) { const [F, open] = at[c][d]; if (!open) continue; const n = +d + 1, G = end[c] != null && end[c] <= n * 11 + 6 ? B.settle[c] : at[c][n] ? at[c][n][0] : null; if (G != null) (days[d] = days[d] || { day: +d })[B.prod[c]] = (G - F) / base(F); }
    for (const d in days) if (days[d].W1B != null) out.push(days[d]); out.sort((a, b) => a.day - b.day);
    let up = null, down = null; for (const c in last) { const S = B.settle[c]; if (S !== S || end[c] == null) continue; const x = { c: +c, from: last[c][1], to: S, rel: (S - last[c][1]) / base(last[c][1]) }; if (!up || x.rel > up.rel) up = x; if (!down || x.rel < down.rel) down = x; }
    return { days: out, up, down };
  }

  // P: [{ c, n, F, sd, left }] with n in MW and `left` the share of the delivery hours still unpriced
  function change(B, P, rel, vol = 1, expiry = false) {
    let v = 0; for (const p of P) { const x = typeof rel === "number" ? rel : B.kind[p.c] ? rel.W1B : rel[B.prod[p.c]] != null ? rel[B.prod[p.c]] : rel.DAB || 0, F = p.F + x * p.left * Math.max(40, Math.abs(p.F)); v += p.n * B.hours[p.c] * (worth(B, p.c, F, expiry ? 0 : p.sd * vol) - worth(B, p.c, p.F, p.sd)); } return v;
  }
  function dayRisk(B, P, X, before, n = 250) {
    const L = X.days.filter((d) => d.day + 1 < before).slice(-n).map((d) => ({ day: d.day, v: change(B, P, d, FADE) })).sort((a, b) => a.v - b.v); return L.length < 60 ? null : { n: L.length, bad: L[Math.floor(L.length * 0.05)].v, worst: L[0] };
  }
  const delta = (B, p) => (B.kind[p.c] ? D.price(p.F, B.strike[p.c], p.sd, B.kind[p.c])[1] : 1) * p.n;

  // J: [{ c, side, mw, price }]; value(c): settled or current price
  function score(J, value) {
    const L = J.map((j) => { const [v, settled] = value(j.c); return { ...j, now: v, settled, result: j.side * j.mw * j.hours * (v - j.price) }; }), S = L.filter((x) => x.settled), win = S.filter((x) => x.result > 0), lose = S.filter((x) => x.result <= 0), mean = (A) => (A.length ? A.reduce((a, x) => a + x.result, 0) / A.length : null);
    return { rows: L, trades: L.length, settled: S.length, hit: S.length ? win.length / S.length : null, win: mean(win), lose: mean(lose) };
  }
  const api = { Explain, shocks, change, dayRisk, delta, score, worth };
  if (typeof module !== "undefined" && module.exports) module.exports = api; else root.Tools = api;
})(typeof window !== "undefined" ? window : globalThis);
