// Optimiser tab: solves any 2026 day in a worker and replays it.
(function () {
  const { $, load } = Lab, { Plot, gbp } = LabPlot;
  Lab.hooks.optimiser = async () => {
    const [S, days] = await Promise.all([load("summary"), Bat.days()]);
    const ref = Object.fromEntries(S.days.map((d, i) => [d, S.daily[i]])), known = days.filter((d) => ref[d] != null);
    const mean = S.policies.model.test.total / 365; let day = known.slice(-45).reduce((a, b) => (Math.abs(ref[b] - mean) < Math.abs(ref[a] - mean) ? b : a)), R = null, run = 0, playing = false;
    $("op-region").innerHTML = S.regions.map((r, i) => `<option value="${i}" ${r === "Midlands and East" ? "selected" : ""}>${Bat.esc(r)}</option>`).join("") + `<option value="-1">No balancing income</option>`;
    const E = $("op-day"); E.min = days[0]; E.max = days[days.length - 1]; E.value = day;
    const mw = Lab.slider("op-mw", (v) => v + " MW", () => paint()), dur = Lab.slider("op-dur", (v) => v + " h", queue), eff = Lab.slider("op-eff", (v) => v.toFixed(1) + "%", queue), wear = Lab.slider("op-wear", (v) => "£" + v + "/MWh", queue), hur = Lab.slider("op-hur", (v) => "£" + v + "/MWh", queue);
    const pos = Lab.slider("op-t", () => "", () => { playing = false; label(); charts(); });
    const label = () => ($("op-play").textContent = playing ? "❚❚ Pause" : "▶ Play the day");
    const tog = ["response", "reserve", "intraday", "foresight"];
    const B = () => ({ P: 1, E: dur.get(), eta: Math.sqrt(eff.get() / 100), wear: wear.get(), idCost: 1.5 });
    const opt = () => ({ hurdle: hur.get(), ...Object.fromEntries(tog.map((k) => [k, $("op-" + k).checked])) });
    let timer = 0; function queue() { clearTimeout(timer); timer = setTimeout(solve, 120); }
    async function solve() {
      const k = ++run; $("op-status").textContent = "solving";
      const t0 = performance.now();
      try { const r = await Bat.ask({ cmd: "day", day, B: B(), opt: opt(), region: +$("op-region").value }); if (k !== run) return; r.E = dur.get(); r.B = B(); R = r; $("op-status").textContent = `${Bat.day(day)}, solved in ${Math.round(performance.now() - t0)} ms`; pos.el.max = r.x.mid.length; if (!playing) pos.set(r.x.mid.length); paint(); }
      catch (e) { if (k === run) $("op-status").textContent = "The day could not be solved: " + e.message; }
    }
    const pl = { l: 46, r: 22, t: 10, b: 22 }, hm = (i) => Lab.ukHM((R.x.t0 + i * 1800) * 1000), ax = { pad: pl, xTickVals: [0, 8, 16, 24, 32, 40, 48], xFmt: (i) => (R ? hm(i) : ""), tipHead: (i) => hm(i) };
    const pr = new Plot("op-price", { ...ax, yFmt: (v) => "£" + v, yTicks: 4 }), nt = new Plot("op-net", { ...ax, yTicks: 4, yFmt: (v) => LabPlot.fmtNum(v) }), so = new Plot("op-soc", { ...ax, yTicks: 4, yFmt: (v) => LabPlot.fmtNum(v) });
    const inc = new Plot("op-inc", { yFmt: (v) => gbp(v), pad: { l: 60, r: 10, t: 16, b: 28 } }), cu = new Plot("op-cum", { ...ax, pad: { l: 60, r: 22, t: 10, b: 22 }, yFmt: (v) => gbp(v) }), lg = new Plot("op-long", { xType: "time", yFmt: (v) => gbp(v), pad: { l: 70, r: 14, t: 12, b: 28 } });
    const CU = [["da", "Day-ahead", "--s1"], ["anc", "Ancillary", "--s3"], ["id", "Intraday", "--s7"], ["bm", "Balancing mechanism", "--s2"]]; Bat.legend("op-cum-l", CU);
    function charts() {
      if (!R) return;
      const T = R.x.mid.length, n = pos.get(), xs = Array.from({ length: T }, (_, i) => i), M = mw.get(), dom = { xDomain: [0, T] }, now = n < T ? [{ type: "vline", x0: n, color: Lab.c("--text") }] : [];
      $("op-clock").textContent = n >= T ? "day complete" : hm(n);
      const hr = (a) => xs.map((i) => a[i >> 1]);
      pr.set([{ type: "line", x: xs, y: hr(R.x.dafc), color: Lab.c("--muted"), stepped: true, name: "Forecast at 09:00", width: 1.4, tipFmt: (v) => "£" + v.toFixed(1) }, { type: "line", x: xs, y: hr(R.x.da), color: Lab.c("--s1"), stepped: true, name: "Day-ahead", tipFmt: (v) => "£" + v.toFixed(1) }, { type: "line", x: xs, y: R.x.mid.map((v, i) => (i < n || n >= T ? v : null)), color: Lab.c("--s7"), stepped: true, name: "Intraday", tipFmt: (v) => "£" + v.toFixed(1) }, ...now], dom);
      const cur = n < T ? R.plans[n] : null, act = xs.map((i) => (i < n ? R.net[i] + 2 * R.bm[i] : cur ? cur.net[i] : 0) * M);
      nt.set([{ type: "bar", x: xs.map((i) => i + 0.5), y: act, color: Lab.c("--s3"), alpha: 1, tip: (i) => `<div class="tt-h">${hm(i)}${i < n ? "" : ", planned"}</div><div class="tt-r">Schedule<b>${act[i].toFixed(2)} MW</b></div><div class="tt-r">Day-ahead position<b>${(R.q[i] * M).toFixed(2)} MW</b></div>${i < n && R.bm[i] ? `<div class="tt-r">Balancing<b>${(2 * R.bm[i] * M).toFixed(2)} MW</b></div>` : ""}` },
        ...(n < T ? [{ type: "custom", draw(g, p) { g.fillStyle = Lab.alpha(Lab.c("--panel"), 0.62); g.fillRect(p.X(n), p.o.pad.t, p.X(T) - p.X(n), p.H - p.o.pad.t - p.o.pad.b); } }] : []), { type: "line", x: xs, y: xs.map((i) => R.q[i] * M), stepped: true, color: Lab.c("--s1"), width: 1.6 }, ...now], { ...dom, yDomain: [-1.08 * M, 1.08 * M], crosshair: false });
      const sx = Array.from({ length: T + 1 }, (_, i) => i), lim = R.lim;
      so.set([{ type: "custom", draw(g, p) { g.fillStyle = Lab.alpha(Lab.c("--s3"), 0.13); R.lim.forEach(([a, b], k) => { if (!R.blocks[k].sel) return; const i0 = R.x.blk.indexOf(k), i1 = R.x.blk.lastIndexOf(k) + 1; g.fillRect(p.X(i0), p.Y(b * M), p.X(i1) - p.X(i0), p.Y(a * M) - p.Y(b * M)); }); } },
        ...(cur ? [{ type: "line", x: sx, y: sx.map((i) => (i >= n ? cur.soc[i] * M : null)), color: Lab.c("--s3"), dash: [4, 4], width: 1.6, name: "Planned", tipFmt: (v) => v.toFixed(2) + " MWh" }] : []), { type: "line", x: sx, y: sx.map((i) => (i <= n ? R.soc[i] * M : null)), color: Lab.c("--s3"), name: "Charge", tipFmt: (v) => v.toFixed(2) + " MWh" }, ...now], { ...dom, yDomain: [0, R.E * M * 1.02] });
      const cums = {}; CU.forEach(([k]) => { let s = 0; cums[k] = [0, ...R.hh[k].map((v, i) => (s += v * M))]; });
      cu.set([...CU.map(([k, nm, c]) => ({ type: "line", x: sx, y: cums[k].map((v, i) => (i <= n ? v : null)), color: Lab.c(c), name: nm, tipFmt: (v) => gbp(v) })), ...now], dom);
      document.querySelectorAll("#op-blocks .blk").forEach((b, k) => b.classList.toggle("on", n < T && R.x.blk[n] === k));
    }
    function paint() {
      if (!R) return;
      const M = mw.get(), g = R.g, y = (g.total * 365) / 1;
      Lab.kpis($("op-kpis"), [{ l: "Income of the day", v: gbp(g.total * M), cls: Lab.cls(g.total), d: `${gbp(y)}/MW/yr at this rate` }, { l: "Reference battery", v: ref[day] == null ? "–" : gbp(ref[day] * M), d: "2 h, defaults, no balancing" }, { l: "Day-ahead", v: gbp(g.da * M) }, { l: "Ancillary", v: gbp((g.response + g.reserve) * M), d: `response ${gbp(g.response * M)}` }, { l: "Intraday", v: gbp(g.id * M) }, { l: "Balancing", v: gbp(g.bm * M) }, { l: "Cycles", v: (g.dis / R.E).toFixed(2), d: `${(g.dis * M).toFixed(1)} MWh discharged` }]);
      const st = Bat.STREAMS.map(([k, n, c]) => [n, g[k] * M, c]); $("op-inc-s").textContent = `total ${gbp(g.total * M)}`;
      inc.set([{ type: "bar", x: st.map((_, i) => i), y: st.map((s) => s[1]), frac: 0.6, color: (v, i) => Lab.c(st[i][2]), tip: (i) => `${st[i][0]} <b>${gbp(st[i][1])}</b>` }, { type: "custom", draw(c, p) { c.fillStyle = Lab.c("--text"); c.font = "600 11px " + Lab.c("--mono"); c.textAlign = "center"; st.forEach((s, i) => { c.textBaseline = s[1] >= 0 ? "bottom" : "top"; c.fillText(gbp(s[1]), p.X(i), p.Y(s[1]) + (s[1] >= 0 ? -3 : 3)); }); } }], { xDomain: [-0.6, 4.6], xTickVals: [0, 1, 2, 3, 4], xFmt: (i) => (st[i] ? st[i][0].replace(" mechanism", "") : "") });
      const T0 = (k) => hm(R.x.blk.indexOf(k)), T1 = (k) => hm(R.x.blk.lastIndexOf(k) + 1);
      $("op-blocks").innerHTML = R.blocks.map((b, k) => `<div class="blk" title="${b.top.map((t) => `${t[0]}: pays ${gbp(t[2] * M)}, offered at ${gbp(t[1] * M)}`).join("&#10;")}"><div class="h">${T0(k)} to ${T1(k)}</div><div class="n">${b.name}</div><div class="r">Pays<b>${gbp(b.rev * M)}</b></div><div class="r">Offered at<b>${gbp(b.cost * M)}</b></div><div class="r">Surplus<b>${gbp((b.rev - b.cost) * M)}</b></div></div>`).join("");
      charts();
    }
    const go = (d) => { if (!d || !days.includes(d)) return; day = d; E.value = d; solve(); };
    E.onchange = () => go(E.value);
    $("op-prev").onclick = () => go(days[days.indexOf(day) - 1]); $("op-next").onclick = () => go(days[days.indexOf(day) + 1]);
    const ext = (s) => known.reduce((a, b) => (s * ref[b] > s * ref[a] ? b : a));
    $("op-best").onclick = () => go(ext(1)); $("op-worst").onclick = () => go(ext(-1));
    $("op-region").onchange = solve; tog.forEach((k) => ($("op-" + k).onchange = solve));
    $("op-reset").onclick = () => { mw.set(1); dur.set(2); eff.set(86.5); wear.set(10); hur.set(8); tog.forEach((k) => ($("op-" + k).checked = k !== "foresight")); $("op-region").value = S.regions.indexOf("Midlands and East"); solve(); };
    $("op-play").onclick = () => { if (!R) return; playing = !playing; if (playing && pos.get() >= R.x.mid.length) pos.set(0); label(); if (playing) tick(); };
    function tick() { if (!playing || !R) return; const n = pos.get() + 1; pos.set(n); charts(); if (n >= R.x.mid.length) { playing = false; return label(); } setTimeout(tick, 230); }
    Lab.onLock.push(() => { paint(); drawLong(); });
    solve();

    // longer run
    let rows = [], M1 = 1, active = 0; const span = Lab.seg("op-span", () => {});
    function drawLong() {
      if (!rows.length) return;
      $("op-long-w").hidden = false;
      let a = 0, b = 0; const x = rows.map((r) => +new Date(r[0])), y = rows.map((r) => (a += r[6] * M1)), z = rows.map((r) => (b += (ref[r[0]] ?? 0) * M1));
      lg.set([{ type: "line", x, y: z, color: Lab.c("--muted"), name: "Reference", tipFmt: (v) => gbp(v) }, { type: "line", x, y, color: Lab.c("--s3"), name: "These settings", tipFmt: (v) => gbp(v) }]);
      const n = rows.length, yr = (k) => (rows.reduce((s, r) => s + r[k], 0) / n) * 365;
      Lab.kpis($("op-run-k"), [{ l: "Income", v: gbp(a), d: `${n} days, ${M1} MW` }, { l: "Annual rate", v: Bat.k(yr(6)), d: "£/MW/yr" }, { l: "Reference", v: Bat.k((b / M1 / n) * 365), d: "same days" }, ...Bat.STREAMS.map(([, nm], i) => ({ l: nm, v: Bat.k(yr([1, 3, 4, 5, 2][i])), d: "£/MW/yr" })), { l: "Cycles", v: (rows.reduce((s, r) => s + r[7], 0) / n).toFixed(2), d: "per day" }]);
    }
    $("op-run").onclick = async () => {
      if (active) Bat.stop(active);
      const list = days.slice(-Math.min(+span.get(), days.length)), t0 = performance.now(); rows = []; M1 = mw.get();
      const job = Bat.ask({ cmd: "range", days: list, B: B(), opt: opt(), region: +$("op-region").value }, (p) => {
        if (p.id !== active) return; rows.push(...p.rows); drawLong();
        if (p.done) { $("op-bar").style.width = (p.done / p.of) * 100 + "%"; const s = (performance.now() - t0) / 1000; $("op-run-s").textContent = p.last ? `${p.of} days solved in ${s.toFixed(0)} s` : `${p.done} of ${p.of} days, about ${Math.ceil((s / p.done) * (p.of - p.done))} s left`; } else $("op-run-s").textContent = `Stopped after ${rows.length} days`;
      }); active = Bat.lastId;
      try { await job; } catch (e) { $("op-run-s").textContent = e.message; }
    };
    $("op-stop").onclick = () => active && Bat.stop(active);
  };
})();
