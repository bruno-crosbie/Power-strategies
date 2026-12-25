// Runs the optimiser off the main thread. Messages: {id, cmd: "init"} | {id, cmd: "day", day, B, opt, region} | {id, cmd: "range", days, B, opt, region} | {cmd: "stop"}
importScripts("engine.js");
const E = self.BatteryEngine;
let D = null, byDay = {}, stop = 0;
const acc = {};
const ready = fetch("../data/days.json").then((r) => r.json()).then((j) => { D = j; j.days.forEach((d) => (byDay[d.d] = d)); });
const loadAcc = (i) => (acc[i] ||= fetch(`../data/accept/${i}.json`).then((r) => r.json()));

async function prep(day, region) {
  const x = E.unpack(byDay[day]);
  x.rho = D.rho[day.slice(0, 7)] || D.rho[Object.keys(D.rho).pop()];
  if (region >= 0) { const a = (await loadAcc(region))[day]; if (a) x.acc = a[0].map((_, t) => a.map((c) => c[t])); }
  return x;
}
const start = (day, B) => { const s = byDay[day].s0; return { s: (s[0] * B.E) / 2, am: (s[1] * B.E) / 2, pm: (s[2] * B.E) / 2 }; };

onmessage = async (e) => {
  const m = e.data;
  if (m.cmd === "stop") { stop = m.id; return; }
  try {
    await ready;
    if (m.cmd === "init") return postMessage({ id: m.id, days: D.days.map((d) => d.d) });
    if (m.cmd === "day") {
      const x = await prep(m.day, m.region), r = E.runDay(x, m.B, { ...m.opt, bm: m.region >= 0, trace: true }, start(m.day, m.B));
      const blocks = r.sel.map((s, b) => {
        const order = r.bids[b].map((c, k) => [k, c, r.realRev[b][k]]).filter((o) => o[0] && o[1] < 1e8).sort((a, c) => c[2] - c[1] - (a[2] - a[1]));
        return { sel: s, name: E.label(s), cost: r.bids[b][s], rev: r.realRev[b][s], top: order.slice(0, 4).map((o) => [E.label(o[0]), o[1], o[2]]) };
      });
      const lim = r.sel.map((s) => E.limits(m.B, s));
      return postMessage({ id: m.id, day: m.day, x: { t0: x.t0, blk: x.blk, da: x.da, dafc: x.dafc, mid: x.mid }, g: { ...r.g, product: Array.from(r.g.product) }, hh: r.hh, q: r.q, net: r.net, bm: r.bm, soc: r.soc, fc0: r.fc0,
        plans: r.plans.map((p) => ({ net: Array.from(p.net, (v) => +v.toFixed(3)), soc: Array.from(p.soc, (v) => +v.toFixed(3)) })), blocks, lim, short: r.short });
    }
    if (m.cmd === "range") {
      let st = start(m.days[0], m.B), out = [];
      for (let i = 0; i < m.days.length; i++) {
        if (stop === m.id) break;
        const x = await prep(m.days[i], m.region), r = E.runDay(x, m.B, { ...m.opt, bm: m.region >= 0 }, st);
        st = r.state;
        out.push([m.days[i], r.g.da, r.g.id, r.g.bm, r.g.response, r.g.reserve, r.g.total, r.g.dis / m.B.E]);
        if (i % 4 === 3 || i === m.days.length - 1) { postMessage({ id: m.id, rows: out, done: i + 1, of: m.days.length, last: i === m.days.length - 1 }); out = []; await new Promise((f) => setTimeout(f)); }
      }
      if (stop === m.id) postMessage({ id: m.id, rows: out, stopped: true, last: true });
    }
  } catch (err) { postMessage({ id: m.id, error: String(err), last: true }); }
};
