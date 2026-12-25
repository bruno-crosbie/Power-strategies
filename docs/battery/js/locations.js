// Location tab: income of the optimiser per charging zone, after losses and network charges.
(function () {
  const { $, load } = Lab, { Plot, gbp } = LabPlot;
  const ALF = 0.0805, TRIAD = { "1.0": 0.33, "2.0": 0.85, "4.0": 1 };
  Bat.zones = () => load("zones");
  // o: {conn: "t"|"d", dur, res: "lean"|"full", fy, cm}
  Bat.zoneIncome = (S, z, o) => {
    const lean = o.res === "lean", base = (lean ? S.duration_lean : S.duration)[o.dur].test, reg = (lean ? S.region_lean : S.region)[z.region].test, ref = S.policies[lean ? "model, no reserve" : "model"].test;
    const bm = reg.total - ref.total, loss = z.tlf * (base.da + base.id), t = z.tnuos[o.fy];
    const tnuos = -(t[0] + ALF * t[1] + ALF * t[2] + t[3]) * 1000, eet = z.eet[o.fy] * 1000 * TRIAD[o.dur], net = o.conn === "t" ? tnuos : eet;
    const cm = o.cm ? o.cm.price * o.cm.derate[["1.0", "2.0", "4.0"].indexOf(o.dur)] * 1000 : 0;
    return { zone: z.zone, name: z.name, region: z.region, base: base.total, bm, loss, market: base.total + bm + loss, network: net, tnuos, eet, cm, net: base.total + bm + loss + net + cm, tlf: z.tlf };
  };

  Lab.hooks.locations = async () => {
    const [S, Z, sites] = await Promise.all([load("summary"), load("zones"), load("sites")]);
    const o = { conn: "t", dur: "2.0", res: "lean", fy: "2027", cm: null };
    let layer = "total", sel = 27, rows = [], hover = null;
    $("lo-lede").textContent = "Wholesale and ancillary prices are the same everywhere in Great Britain. Location changes three things: how often the system operator uses the battery in the balancing mechanism, the loss factor applied to traded energy, and network charges or credits. The table combines them for the 27 transmission charging zones.";
    const opts = S.cm.filter((c) => c.derate.every((d) => d));
    $("lo-cm").innerHTML = `<option value="">No capacity market</option>` + opts.map((c, i) => `<option value="${i}">Capacity market ${c.year} ${c.auction}, £${c.price}/kW</option>`).join("");
    const i0 = opts.findIndex((c) => c.year === "2026/27" && c.auction === "T-4"); $("lo-cm").value = i0; o.cm = opts[i0];

    const stack = new Plot("lo-stack", { yFmt: Bat.gk, pad: { l: 56, r: 10, t: 12, b: 34 } });
    const cv = $("lo-map"), g = cv.getContext("2d");
    const val = (r) => (layer === "total" ? r.net : layer === "market" ? r.market : r.network);
    let W, H, sx, ox, oy;
    const X = (lon) => ox + (lon + 8.2) * sx * Math.cos((55 * Math.PI) / 180), Y = (lat) => oy + (58.85 - lat) * sx;
    const mix = (a, b, f) => { const p = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)), A = p(a), B = p(b); return `rgb(${A.map((v, i) => Math.round(v + (B[i] - v) * f)).join()})`; };
    const shade = (v, lo, hi) => { const light = document.documentElement.dataset.theme === "light"; return mix(light ? "#e3eefb" : "#1b2b3f", light ? "#0f4f9e" : "#7fbaf7", hi > lo ? (v - lo) / (hi - lo) : 0.5); };
    function map() {
      const b = cv.parentElement.getBoundingClientRect(), dpr = devicePixelRatio || 1; if (!b.width) return;
      W = b.width; H = b.height; cv.width = W * dpr; cv.height = H * dpr; cv.style.width = W + "px"; cv.style.height = H + "px"; g.setTransform(dpr, 0, 0, dpr, 0, 0);
      const c = Math.cos((55 * Math.PI) / 180); sx = Math.min((H - 50) / 9.1, (W - 10) / (10.2 * c)); ox = (W - 10.2 * c * sx) / 2; oy = 4;
      g.clearRect(0, 0, W, H);
      const v = rows.map(val), lo = Math.min(...v), hi = Math.max(...v);
      const trace = (z) => { g.beginPath(); z.rings.forEach((r) => { r.forEach(([a, l], i) => (i ? g.lineTo(X(a), Y(l)) : g.moveTo(X(a), Y(l)))); g.closePath(); }); };
      Z.forEach((z) => { trace(z); g.fillStyle = shade(val(rows.find((r) => r.zone === z.zone)), lo, hi); g.fill("evenodd"); g.strokeStyle = Lab.c("--panel"); g.lineWidth = 1.2; g.stroke(); });
      const s = Z.find((z) => z.zone === sel); trace(s); g.strokeStyle = Lab.c("--text"); g.lineWidth = 2.2; g.stroke();
      sites.forEach((p) => { g.beginPath(); g.arc(X(p[5]), Y(p[4]), Math.max(2, Math.sqrt(p[2]) * 0.42), 0, 7); g.fillStyle = Lab.alpha(Lab.c("--s2"), 0.75); g.fill(); g.strokeStyle = Lab.c("--panel"); g.lineWidth = 1; g.stroke(); });
      for (let i = 0; i < 60; i++) { g.fillStyle = shade(i, 0, 59); g.fillRect(12 + i * 2.4, H - 26, 2.6, 9); }
      g.fillStyle = Lab.c("--muted"); g.font = "11px " + Lab.c("--mono"); g.textBaseline = "top"; g.textAlign = "left"; g.fillText(Bat.k(lo), 12, H - 14); g.textAlign = "right"; g.fillText(Bat.k(hi), 158, H - 14);
    }
    const inside = (z, px, py) => { let c = false; z.rings.forEach((r) => { for (let i = 0, j = r.length - 1; i < r.length; j = i++) { const xi = X(r[i][0]), yi = Y(r[i][1]), xj = X(r[j][0]), yj = Y(r[j][1]); if (yi > py !== yj > py && px < ((xj - xi) * (py - yi)) / (yj - yi) + xi) c = !c; } }); return c; };
    const tip = document.createElement("div"); tip.className = "plot-tip"; cv.parentElement.appendChild(tip);
    const at = (e) => { const b = cv.getBoundingClientRect(); return [e.clientX - b.left, e.clientY - b.top]; };
    cv.addEventListener("mousemove", (e) => {
      const [x, y] = at(e), p = sites.find((s) => Math.hypot(X(s[5]) - x, Y(s[4]) - y) < Math.max(5, Math.sqrt(s[2]) * 0.42)), z = Z.find((q) => inside(q, x, y));
      if (!p && !z) { tip.style.opacity = 0; return; }
      const r = z && rows.find((q) => q.zone === z.zone);
      tip.innerHTML = p ? `<div class="tt-h">${Bat.esc(p[1])}</div><div class="tt-r">Power<b>${p[2]} MW</b></div><div class="tt-r">Duration, estimated<b>${p[3]} h</b></div><div class="tt-r">2026 income, rebuilt<b>${Bat.k(p[7])}</b></div>` : `<div class="tt-h">${r.zone}. ${Bat.esc(r.name)}</div><div class="tt-r">Total<b>${Bat.k(r.net)}</b></div><div class="tt-r">Markets<b>${Bat.k(r.market)}</b></div><div class="tt-r">Network<b>${Bat.k(r.network)}</b></div>`;
      tip.style.opacity = 1; tip.style.left = Math.min(x + 12, W - tip.offsetWidth - 4) + "px"; tip.style.top = Math.max(0, y - 30) + "px"; cv.style.cursor = "pointer";
    });
    cv.addEventListener("mouseleave", () => (tip.style.opacity = 0));
    cv.addEventListener("click", (e) => { const [x, y] = at(e), z = Z.find((q) => inside(q, x, y)); if (z) { sel = z.zone; draw(); } });

    function draw() {
      rows = Z.map((z) => Bat.zoneIncome(S, z, o)).sort((a, b) => b.net - a.net);
      map();
      Bat.stack(stack, rows.map((_, i) => i), { market: rows.map((r) => r.market), cm: rows.map((r) => r.cm), network: rows.map((r) => r.network) }, [["market", "Markets, after losses", "--s1"], ["cm", "Capacity market", "--s4"], ["network", "Network", "--s3"]],
        { head: (i) => `${rows[i].zone}. ${Bat.esc(rows[i].name)}`, plot: { xFmt: (i) => (rows[i] ? rows[i].zone : ""), xTickVals: rows.map((_, i) => i).filter((i) => innerWidth > 700 || i % 3 === 0), xLabel: "charging zone number", onClick: (n) => { sel = rows[n.i].zone; draw(); } } });
      const r = rows.find((q) => q.zone === sel), k = rows.indexOf(r) + 1, near = sites.filter((s) => s[6] === sel && s[7] != null);
      const line = (n, v, d) => `<tr><td class="nm">${n}</td><td>${gbp(v)}</td><td class="txt muted">${d}</td></tr>`;
      $("lo-zone").innerHTML = `<div class="card-h"><span class="t">${r.zone}. ${Bat.esc(r.name)}</span><span class="s">rank ${k} of ${rows.length}</span></div><table class="t">` +
        line("Markets, no location effect", r.base, `${+o.dur} h battery, 2026`) + line("Balancing mechanism", r.bm, `acceptances in ${Bat.esc(r.region)}`) + line("Losses", r.loss, `factor ${(r.tlf * 100).toFixed(1)}% on traded energy`) +
        line(o.conn === "t" ? "Transmission charge" : "Embedded export credit", r.network, o.conn === "t" ? "positive is a payment to the battery" : "paid at the three winter peaks") + (o.cm ? line("Capacity market", r.cm, `${o.cm.year} ${o.cm.auction}, same in every zone`) : "") +
        `<tr class="on"><td class="nm"><b>Total</b></td><td><b>${gbp(r.net)}</b></td><td class="txt muted">per MW per year</td></tr></table>` +
        `<div class="note">${near.length ? `${near.length} operating ${near.length > 1 ? "batteries" : "battery"} here earned ${Bat.k(near.reduce((s, q) => s + q[7] * q[2], 0) / near.reduce((s, q) => s + q[2], 0))}/MW on average in 2026, before capacity market and network payments.` : "No operating battery with a full 2026 record in this zone."}</div>`;
      $("lo-table").innerHTML = `<thead><tr><th>Zone</th><th>Region</th><th>Balancing</th><th>Losses</th><th>Transmission charge</th><th>Embedded credit</th><th>Capacity</th><th>Total</th></tr></thead><tbody>` + rows.map((q) => `<tr class="click ${q.zone === sel ? "on" : ""}" data-z="${q.zone}"><td class="nm">${q.zone}. ${Bat.esc(q.name)}</td><td class="nm">${Bat.esc(q.region)}</td><td>${gbp(q.bm)}</td><td>${gbp(q.loss)}</td><td class="${o.conn === "t" ? "" : "faint"}">${gbp(q.tnuos)}</td><td class="${o.conn === "d" ? "" : "faint"}">${gbp(q.eet)}</td><td>${gbp(q.cm)}</td><td><b>${gbp(q.net)}</b></td></tr>`).join("") + "</tbody>";
    }
    $("lo-table").addEventListener("click", (e) => { const r = e.target.closest("tr[data-z]"); if (r) { sel = +r.dataset.z; draw(); } });
    for (const [id, k] of [["lo-conn", "conn"], ["lo-dur", "dur"], ["lo-res", "res"], ["lo-fy", "fy"]]) Lab.seg(id, (v) => { o[k] = v; draw(); });
    Lab.seg("lo-layer", (v) => { layer = v; $("lo-map-t").textContent = { total: "Total income by charging zone", market: "Market income after losses", net: "Network credit or charge" }[v]; draw(); });
    $("lo-cm").onchange = (e) => { o.cm = e.target.value === "" ? null : opts[+e.target.value]; draw(); };
    window.addEventListener("resize", map);
    Bat.redraw(draw);
    const R = S.regions.map((r) => [r, S.region[r].test, S.region_lean[r].test]);
    $("lo-reg").innerHTML = `<thead><tr><th>Region</th><th>With reserve</th><th>Without reserve</th><th>Gain from balancing</th><th>Cycles per day</th></tr></thead>` + R.map(([r, a, b]) => `<tr><td class="nm">${Bat.esc(r)}</td><td>${gbp(a.total)}</td><td>${gbp(b.total)}</td><td>${gbp(b.total - S.policies["model, no reserve"].test.total)}</td><td>${b.cycles.toFixed(2)}</td></tr>`).join("");
  };
})();
