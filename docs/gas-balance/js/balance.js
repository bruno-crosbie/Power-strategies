// One gas day rebalanced after a change. All flows in million cubic metres a day (mcm).
(function () {
  const at = (tab, x) => { // straight lines between table points
    const { x0, step, y } = tab, k = Math.min(Math.max((x - x0) / step, 0), y.length - 1.0001), i = Math.floor(k);
    return y[i] + (y[i + 1] - y[i]) * (k - i);
  };
  const GB = (window.GasBalance = {});
  GB.limits = (K, d, s) => {
    const tank = d.tank * (s.tank ?? 100) / 100, stock = d.stock * (s.store ?? 100) / 100;
    return { tank, stock, lng: Math.max(0, Math.min(K.lng_max, (tank - K.tank_heel) / 2)), storage: Math.min(d.dl, stock), cont: s.cont ? 0 : K.cont_max };
  };
  GB.solve = (K, d, s = {}) => {
    const T = d.temp + (s.temp || 0), wind = Math.max(0, d.wind + (s.wind || 0));
    const r = {
      ldz: d.ldz + at(K.heat, T) - at(K.heat, d.temp), industry: d.industry,
      power: Math.min(K.power_max, Math.max(d.power * 0.1, d.power - (wind - d.wind) * K.power_gw + (s.temp || 0) * K.power_c)),
      ireland: Math.max(0, d.ireland + (s.temp || 0) * K.ireland_c - (wind - d.wind) * K.ireland_gw),
      norway: d.norway * (1 + (s.nor || 0) / 100), fields: d.fields * (1 + (s.ukcs || 0) / 100),
    };
    const L = GB.limits(K, d, s), low = { lng: 0, storage: -K.inject_max, cont: -K.cont_max };
    const need = (x) => x.ldz + x.industry + x.power + x.ireland - x.norway - x.fields;
    const change = need(r) - need(d), f = { lng: d.lng, storage: d.storage, cont: d.cont };
    const share = change >= 0 ? K.share_up : K.share_down;
    for (const k in f) f[k] += change * share[k];
    // keep every source inside its limits and pass what is left to the others
    let left = 0;
    const clip = (k) => { const v = Math.min(L[k], Math.max(low[k], f[k])); left += f[k] - v; f[k] = v; };
    ["lng", "storage", "cont"].forEach(clip);
    for (const k of ["storage", "lng", "cont"]) { const v = f[k]; f[k] = Math.min(L[k], Math.max(low[k], v + left)); left -= f[k] - v; }
    Object.assign(r, f, { short: left > 0.05 ? left : 0, change, limits: L, temp: T, wind_gw: wind });
    r.demand = r.ldz + r.power + r.industry + r.ireland + Math.max(0, -r.cont) + Math.max(0, -r.storage);
    r.can = L.lng + L.storage + L.cont; r.used = r.lng + r.storage + r.cont;
    r.spare = r.can - r.used - r.short;
    r.gas = d.gas == null ? null : d.gas * Math.exp((change / 10) * K.gas_pct / 100);
    r.days = r.storage > 0.5 ? L.stock / r.storage : null;
    return r;
  };
})();
