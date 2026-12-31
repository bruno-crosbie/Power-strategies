// Browser version of gb-model/model.py. Same equations, one day at a time. Volumes in GW, prices in £/MWh.
(function () {
  const sg = (x) => (x > -40 ? 1 / (1 + Math.exp(-x)) : 0);
  const MM = (window.MM = { sg });

  MM.params = (D, q) => Object.fromEntries(D.names.map((n, i) => [n, D.par[q][i]]));

  // everything supplied at price p in hour t of day d
  MM.supply = (D, d, q, t, p, pbar, dev) => {
    const o = {}, F = d.F;
    o.nuclear = (d.nuclear[t] + d.hydro[t]) / 1e3;
    o.wind = (d.wind[t] / 1e3) * (1 - q.cfd * sg((-1 - p) / 3) - Math.min(q.ro, 1 - q.cfd) * sg((-55 - p) / 10));
    o.biomass = (d.bio / 1e3) * (q.bio_min + (1 - q.bio_min) * sg((p - q.bio_c) / q.bio_w));
    o.gas = Math.min((d.must / 1e3) * q.must, 4);
    let spare = 0;
    for (let j = 0; j < D.eff.length; j++) {
      const a = (d.g[j] / 1e3) * q.avail, c = (F / D.eff[j]) * q.heat + q.adder, x = a * sg((p - c - q.shape * dev) / (q.wg * c));
      o.gas += x; spare += a - x;
    }
    o.gas += (d.coal / 1e3) * 0.8 * sg((p - (0.8 * F + 25)) / 8);
    o.imports = 0;
    const dd = [q.d_FR, q.d_BE, q.d_NL, q.d_NO, q.d_DK, q.d_IE];
    for (let k = 0; k < D.mk.length; k++) {
      const a = d.cab[k] / 1e3, m = D.mk[k], x = a * (2 * sg((p - d["p_" + D.markets[m]][t] * q.eur - dd[m]) / q.wi) - 1);
      o.imports += x; spare += 0.5 * (a - x);
    }
    const cs = (d.ps / 1e3) * q.ps + (d.bat / 1e3) * q.bat;
    o.storage = cs * (2 * sg((p - pbar) / q.ws) - 1); spare += 0.5 * (cs - o.storage);
    const z = (p - 1.15 * (F / D.eff[0]) * q.heat - 40) / 25;
    o.last = 0.25 * (z < 30 ? Math.log1p(Math.exp(z)) : z);
    o.total = o.nuclear + o.wind + o.biomass + o.gas + o.imports + o.storage + o.last;
    o.spare = spare;
    return o;
  };

  // one station's output, GW
  MM.unit = (D, d, q, t, p, dev, code) => {
    const u = (D.units[d.q] || {})[code], av = (d.av[code] || 0) / 1e3;
    const eff = u ? u[0] : 0.45, always = u ? u[1] : 0, load = u ? u[2] : 0;
    let j = 0; D.eff.forEach((e, i) => { if (Math.abs(e - eff) < Math.abs(D.eff[j] - eff)) j = i; });
    const c = (d.F / D.eff[j]) * q.heat + q.adder, base = always ? load : 0;
    return { gw: av * (base * q.must + (1 - base) * q.avail * sg((p - c - q.shape * dev) / (q.wg * c))), cost: c, eff: D.eff[j], av };
  };

  MM.clear = (D, d) => {
    const q = MM.params(D, d.q), n = d.hr.length, res = d.demand.map((v, i) => (v - d.wind[i]) / 1e4), mean = res.reduce((a, b) => a + b, 0) / n;
    const dev = res.map((v) => v - mean);
    const root = (t, pbar) => {
      let lo = -150, hi = 3000; const need = d.demand[t] / 1e3 + q.off;
      for (let i = 0; i < 34; i++) { const m = (lo + hi) / 2; if (MM.supply(D, d, q, t, m, pbar, dev[t]).total < need) lo = m; else hi = m; }
      return (lo + hi) / 2;
    };
    // storage buys below pbar and sells above it; pbar is where the day's energy balances
    let a = -100, b = 1500, pbar = d.F / 0.5, p;
    for (let it = 0; it < 22; it++) {
      p = d.hr.map((_, t) => root(t, pbar));
      const bal = p.reduce((s, v) => { const x = 2 * sg((v - pbar) / q.ws) - 1; return s + (x > 0 ? x : x * q.eta); }, 0);
      if (Math.abs(bal) < 0.01 * n) break;
      if (bal > 0) a = pbar; else b = pbar;
      const step = pbar + bal * 3; pbar = step > a && step < b ? step : (a + b) / 2;
    }
    const parts = p.map((v, t) => MM.supply(D, d, q, t, v, pbar, dev[t]));
    return { q, dev, pbar, p, parts, price: p.map((v, t) => v + q.sc * Math.exp(-parts[t].spare / q.sb)), need: d.demand.map((v) => v / 1e3 + q.off) };
  };

  // s: {wind, demand, nuclear (GW), gas (%), neighbours (£), cables: [names out], out: [station codes]}
  MM.scenario = (D, d, s) => {
    const e = structuredClone(d), G = 1000;
    e.wind = d.wind.map((v) => Math.max(0, v + s.wind * G));
    e.demand = d.demand.map((v) => v + s.demand * G);
    e.nuclear = d.nuclear.map((v) => Math.max(0, v + s.nuclear * G));
    e.F = d.F + (d.gas * s.gas) / 100;
    D.markets.forEach((m) => (e["p_" + m] = d["p_" + m].map((v) => v + s.neighbours)));
    e.cab = d.cab.map((v, k) => (s.cables.includes(D.cables[k]) ? 0 : v));
    for (const c of s.out) {
      const u = (D.units[d.q] || {})[c], av = d.av[c] || 0, eff = u ? u[0] : 0.45, fix = u && u[1] ? u[2] : 0;
      let j = 0; D.eff.forEach((x, i) => { if (Math.abs(x - eff) < Math.abs(D.eff[j] - eff)) j = i; });
      e.g[j] = Math.max(0, e.g[j] - av * (1 - fix)); e.must = Math.max(0, e.must - av * fix); e.av[c] = 0;
    }
    return e;
  };
  if (typeof module !== "undefined") module.exports = MM;
})();
