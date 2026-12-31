// The linked model of europe-model/model.py, solved in the browser for one typical day.
(function (root) {
  const NG = 7, NC = 4, NL = 3, K = 23, H = 24;
  const at = (v, t) => (typeof v === "number" ? v : v[t]);
  const DEG = { GB: 0.8, FR: 2.2, DE: 0.6, BE: 0.12, NL: 0.12 };                     // GW of demand per degree colder, winter
  const LABEL = { chp: "Gas", gas: "Gas", coal: "Coal", lignite: "Lignite", oil: "Oil", nuclear: "Nuclear", ren: "Wind and solar", fixed: "Hydro, biomass, waste", storage: "Storage and reservoirs", last: "Demand giving way" };

  // Inputs of the day after the changes in s
  function scenario(D, day, s = {}) {
    const v = {}, g = (s.gas || 0) / 100, w = 1 + (s.wind || 0) / 100, cold = s.cold || 0;
    for (const k in day.v) v[k] = Array.from({ length: H }, (_, t) => at(day.v[k], t));
    const map = (k, f) => (v[k] = v[k].map(f));
    if (g) { map("Fg", (x) => x + day.gas * g); map("GB_F", (x) => 15.6 + (x - 15.6) * (1 + g)); }
    if (s.carbon) { map("Fg", (x) => x + 0.202 * s.carbon); map("Fc", (x) => x + 0.34 * s.carbon); map("Fl", (x) => x + 0.4 * s.carbon); }
    for (const z of D.zones) {
      map(z + "_wind", (x) => x * w);
      if (cold) map(z === "GB" ? "GB_demand" : z + "_load", (x) => x + DEG[z] * cold);
      if (cold && z !== "GB") map(z + "_hdd", (x) => x + cold);
    }
    if (s.nuclear) map("FR_nuc", (x) => Math.max(0, x + s.nuclear));
    if (s.belgium === "open") map("BE_nuc", () => 0.93 * 2.056);
    if (s.belgium === "shut") map("BE_nuc", () => 0);
    if (s.lignite) for (let j = 0; j < NL; j++) map("DE_l" + j, () => 0);
    for (const o of s.out || []) { const S = D.stations[o]; map(`${S[0]}_${S[6]}`, (x) => Math.max(0, x - S[3] / 1000)); }
    const op = D.markets.map((m) => Array.from({ length: H }, (_, t) => at(day.op[m], t) + (at(day.g50[m], t) * g) / 0.5 + (at(day.w50[m], t) * (1 - w)) / 0.5));
    return { v, op, season: day.season, cut: s.cut || [] };
  }

  function blocks(D, I) {
    const P = D.q, v = I.v, Z = D.zones, out = [];
    const load = (z, t) => (z === "GB" ? v.GB_demand[t] : v[z + "_load"][t]), wind = (z, t) => v[z + "_wind"][t] * (z === "NL" ? P.nl_wind : 1), sun = (z, t) => (z === "GB" ? 0 : v[z + "_sun"][t] * (z === "NL" ? P.nl_sun : 1));
    const res = Z.map((z, i) => Array.from({ length: H }, (_, t) => load(z, t) - wind(z, t) - sun(z, t)));
    const mean = res.map((r) => r.reduce((a, b) => a + b, 0) / H);
    const sum = (p, n, t) => { let s = 0; for (let j = 0; j < n; j++) s += v[p + j][t]; return s; };
    for (let t = 0; t < H; t++) {
      const A = [], C = [], W = [], T = [], net = [], cs = [], fix = [];
      const firm = Z.map((z) => z === "GB" ? sum("GB_g", 11, t) + v.GB_coal[t] + v.GB_bio[t] + v.GB_nuclear[t] + v.GB_ps[t] + v.cap_GBFR[t] + v.cap_GBBE[t] + v.cap_GBNL[t]
        : sum(z + "_g", NG, t) * P[`av_${z}_g`] + sum(z + "_c", NC, t) * 0.7 + sum(z + "_l", NL, t) * 0.8 + v[z + "_nuc"][t] + v[z + "_run"][t] + v[z + "_res"][t] * 2 + v[z + "_sto"][t] * 0.8);
      const reg = res.reduce((a, r) => a + r[t], 0) / firm.reduce((a, b) => a + b, 0);
      Z.forEach((z, i) => {
        const a = new Float64Array(K), c = new Float64Array(K), w = new Float64Array(K).fill(1), k = new Array(K).fill("");
        const put = (j, q, cost, wid, type) => { a[j] = q; c[j] = cost; w[j] = wid; k[j] = type; };
        const tight = P.tight * Math.max(0.5 * (res[i][t] / firm[i] + reg) - P.tight0, 0) ** 2 * 100, sh = (P.shape * (res[i][t] - mean[i])) / D.size[i];
        if (z === "GB") {
          D.gb_eff.forEach((e, j) => { const q = (v.GB_F[t] / e) * P.gb_heat + P.gb_add; put(j, v["GB_g" + j][t] * P.av_GB_g, q + sh + tight, P.wg * q, "gas"); });
          put(11, v.GB_coal[t] * 0.8, v.Fc[t] / 0.36 + 15 + sh, 10, "coal"); put(12, v.GB_bio[t] * 0.65, P.gb_bio_c, 20, "fixed");
          const r = v.GB_wind[t] * P.gb_ren * 0.5; put(21, r, -1, 3, "ren"); put(22, r, P.ren2_c, 12, "ren");
          const chp = Math.min(v.GB_must[t], 4), f = { nuclear: v.GB_nuclear[t], fixed: v.GB_hydro[t] + v.GB_bio[t] * 0.35, chp, ren: v.GB_wind[t] * (1 - P.gb_ren), storage: 0 };
          fix.push(f); net.push(v.GB_demand[t] + P.off_GB - f.nuclear - f.fixed - f.chp - f.ren); cs.push((v.GB_ps[t] + 0.7 * v.GB_bat[t]) * P.sto);
        } else {
          const s = sh + tight, inst = sum(z + "_g", NG, t) * P[`av_${z}_g`], chp = Math.min(P["chp0_" + z] + P["chp1_" + z] * v[z + "_hdd"][t], 0.8 * inst), left = P[`av_${z}_g`] * (1 - chp / inst);
          D.gas_eff.forEach((e, j) => { const q = (v.Fg[t] / e) * P.heat_g + P.add_g; put(j, v[`${z}_g${j}`][t] * left, q + s, P.wg * q, "gas"); });
          const ac = P[`av_${z}_c`] ?? 0.5, al = P[`av_${z}_l`] ?? 0.8; let cm = 0, lm = 0;
          D.coal_eff.forEach((e, j) => { const q = (v.Fc[t] / e) * P.heat_c + P.add_c, n = v[`${z}_c${j}`][t] * ac; put(NG + j, n * (1 - P.coal_min), q + s, P.wg * q, "coal"); cm += n * P.coal_min; });
          D.lig_eff.forEach((e, j) => { const q = v.Fl[t] / e + P.add_l, n = v[`${z}_l${j}`][t] * al; put(NG + NC + j, n * (1 - P.lig_min), q + s, 1.6 * P.wg * q, "lignite"); lm += n * P.lig_min; });
          put(14, lm, -25, 12, "lignite"); put(15, v[z + "_oil"][t] * P.av_oil, v.Fo[t] / 0.36 + 20, 25, "oil"); put(16, v[z + "_nuc"][t] * P.fl, P.fl_p + P.fl_s * I.season, P.fl_w, "nuclear");
          const r = wind(z, t) + sun(z, t), r2 = Math.min(P.ren2, 1 - P.ren1), rs = v[z + "_res"][t]; put(21, r * P.ren1, -1, 3, "ren"); put(22, r * r2, P.ren2_c, 15, "ren");
          const f = { nuclear: v[z + "_nuc"][t] * (1 - P.fl), fixed: v[z + "_run"][t], chp, coal: cm, ren: r * (1 - P.ren1 - r2), storage: rs };
          fix.push(f); net.push(load(z, t) + P["off_" + z] - Object.values(f).reduce((x, y) => x + y, 0)); cs.push(v[z + "_sto"][t] * P.sto + P.res * Math.min(rs, Math.max(8 - rs, 0)));
        }
        A.push(a); C.push(c); W.push(w); T.push(k);
      });
      const sc = 1 + P.cap_s * I.season, lk = [[v.cap_GBFR[t], v.cap_GBFR[t]], [v.cap_GBBE[t], v.cap_GBBE[t]], [v.cap_GBNL[t], v.cap_GBNL[t]], [P.c_FRBE * sc, P.c_FRBE * sc], [P.c_DEFR * sc, P.c_FRDE * sc], [1, 1], [P.c_BENL * sc, P.c_BENL * sc], [P.c_NLDE * sc, P.c_NLDE * sc]];
      I.cut.forEach((j) => (lk[j] = [0, 0]));
      const GBC = { NO: "cap_GBNO", DK_1: "cap_GBDK", IE_SEM: "cap_GBIE" };
      const ox = D.out.map(([z, m, a, b]) => [a ?? v[GBC[m]][t], b ?? v[GBC[m]][t], I.op[D.markets.indexOf(m)][t] + P["d_" + m]]);
      out.push({ A, C, W, T, net, cs, fix, lk, ox, top: Math.max(v.Fg[t] / D.gas_eff[0], v.Fo[t] / 0.36) + P.lc });
    }
    return out;
  }

  const sig = (u) => (u > 30 ? 1 : u < -30 ? 0 : 1 / (1 + Math.exp(-u)));
  function flow(d, w, up, dn) { const y = Math.tanh(d / w), c = d > 0 ? up : dn; return [c * y, (c * (1 - y * y)) / w]; }

  // Supply of one market at price p, cables left out: [GW, slope]
  function supply(D, B, i, p, pb) {
    const P = D.q; let g = 0, h = 0;
    for (let k = 0; k < K; k++) if (B.A[i][k] > 0) { const y = sig((p - B.C[i][k]) / B.W[i][k]); g += B.A[i][k] * y; h += (B.A[i][k] * y * (1 - y)) / B.W[i][k]; }
    const s = flow(p - pb, 2 * P.ws, B.cs[i], B.cs[i]); g += s[0]; h += s[1];
    const L = P.lg * D.size[i], u = (p - B.top) / 25, e = Math.exp(Math.min(u, 30)); if (u > -30) { g += L * (u > 30 ? u : Math.log1p(e)); h += (L * sig(u)) / 25; }
    const nm = 0.1 * Math.max(...B.net), x = -(p + 90) / 15; if (x > -30) { g -= nm * Math.log1p(Math.exp(Math.min(x, 30))); h += (nm * sig(x)) / 15; }
    return [g, h];
  }
  function excess(D, B, p, pb) {
    const P = D.q, E = new Float64Array(5), J = Array.from({ length: 5 }, () => new Float64Array(5)), fl = [], fo = [], Z = D.zones;
    for (let i = 0; i < 5; i++) { const s = supply(D, B, i, p[i], pb[i]); E[i] = s[0] - B.net[i]; J[i][i] = s[1] + 1e-4; }
    D.links.forEach(([a, b], j) => { a = Z.indexOf(a); b = Z.indexOf(b); const [y, d] = flow(p[a] - p[b], j < 3 ? P.wgb : P.wi, B.lk[j][0], B.lk[j][1]); fl.push(y); E[a] += y; E[b] -= y; J[a][a] += d; J[b][b] += d; J[a][b] -= d; J[b][a] -= d; });
    D.out.forEach(([z], j) => { const a = Z.indexOf(z), [y, d] = flow(p[a] - B.ox[j][2], P.we, B.ox[j][0], B.ox[j][1]); fo.push(y); E[a] += y; J[a][a] += d; });
    return { E, J, fl, fo, m: E.reduce((s, e) => s + Math.abs(e), 0) };
  }
  function step(J, E) {
    const M = J.map((r) => Float64Array.from(r)), x = Float64Array.from(E, (e) => -e);
    for (let i = 0; i < 5; i++) for (let r = i + 1; r < 5; r++) { const f = M[r][i] / M[i][i]; for (let c = i; c < 5; c++) M[r][c] -= f * M[i][c]; x[r] -= f * x[i]; }
    for (let i = 4; i >= 0; i--) { for (let c = i + 1; c < 5; c++) x[i] -= M[i][c] * x[c]; x[i] /= M[i][i]; }
    return x;
  }

  function clear(D, I) {
    const B = blocks(D, I), P = D.q, p = B.map((b) => new Float64Array(5).fill(B[0].top * 0.35)), pb = new Float64Array(5).fill(B[0].top * 0.35), lo = new Float64Array(5).fill(-150), hi = new Float64Array(5).fill(3000), S = [];
    for (let it = 0; it < 16; it++) {
      const bal = new Float64Array(5), der = new Float64Array(5);
      for (let t = 0; t < H; t++) {
        let x = p[t], r = excess(D, B[t], x, pb);
        for (let n = 0; n < 60 && r.m > 2e-3; n++) {
          const d = step(r.J, r.E), big = Math.max(...d.map(Math.abs)); let f = big < 60 ? 1 : 60 / big, q, r2;
          for (let h = 0; h < 7; h++) { q = x.map((a, i) => a + f * d[i]); r2 = excess(D, B[t], q, pb); if (r2.m < r.m) break; f *= 0.5; }
          x = q; r = r2;
        }
        p[t] = x; S[t] = r;
        for (let z = 0; z < 5; z++) { const y = Math.tanh((x[z] - pb[z]) / (2 * P.ws)); bal[z] += y > 0 ? y : y * P.eta; der[z] += ((1 - y * y) / (2 * P.ws)) * (y > 0 ? 1 : P.eta); }
      }
      if (Math.max(...bal.map(Math.abs)) < 0.012 * H || it === 15) break;
      for (let z = 0; z < 5; z++) {
        if (bal[z] > 0) lo[z] = Math.max(lo[z], pb[z] - 1); else hi[z] = Math.min(hi[z], pb[z] + 1);
        const st = (bal[z] / Math.max(der[z], (0.02 * H) / P.ws)) * 1.4;
        pb[z] = Math.min(Math.max(pb[z] + Math.min(Math.max(st, -80), 80), lo[z] - 5), hi[z] + 5);
      }
    }
    return { p, pb, B, links: S.map((s) => s.fl), outer: S.map((s) => s.fo) };
  }

  // GW by source in market i, hour t; imports are net
  function mix(D, R, i, t) {
    const o = {}, B = R.B[t], add = (k, v) => (o[LABEL[k]] = (o[LABEL[k]] || 0) + v), p = R.p[t][i], z = D.zones[i];
    for (const k in B.fix[i]) add(k, B.fix[i][k]);
    for (let k = 0; k < K; k++) if (B.A[i][k] > 0) add(B.T[i][k], B.A[i][k] * sig((p - B.C[i][k]) / B.W[i][k]));
    add("storage", B.cs[i] * Math.tanh((p - R.pb[i]) / (2 * D.q.ws)));
    add("last", D.q.lg * D.size[i] * Math.log1p(Math.exp(Math.min((p - B.top) / 25, 30))));
    D.links.forEach(([a, b], j) => { if (a === z) o["Imports, " + b] = R.links[t][j]; if (b === z) o["Imports, " + a] = -R.links[t][j]; });
    o["Imports, other countries"] = D.out.reduce((s, [a], j) => s + (a === z ? R.outer[t][j] : 0), 0);
    return o;
  }
  root.EM = { scenario, clear, supply, mix };
})(typeof window === "undefined" ? globalThis : window);
