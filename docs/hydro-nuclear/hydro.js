// Hydro and nuclear page. study.json is the backtest, latest.json is written each Friday by hydro-nuclear/live.py.
(() => {
  const { $, esc, sg } = R, V = (v, d = 1) => v.toFixed(d).replace("-", "−"), DAY = 864e5;
  const tip = $("tip"), tshow = (e, h) => { tip.innerHTML = h; tip.style.display = "block"; tip.style.left = Math.max(6, Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8)) + "px"; tip.style.top = (e.clientY + 16 + tip.offsetHeight > innerHeight ? e.clientY - tip.offsetHeight - 10 : e.clientY + 16) + "px"; }, thide = () => { tip.style.display = "none"; };
  const all = []; let w0 = innerWidth; const draw = f => { f(); all.push(f); }; addEventListener("resize", () => { if (innerWidth !== w0) { w0 = innerWidth; all.forEach(f => f()); } });
  const day = s => new Date(s + "T00:00Z").getTime(), fmt = t => new Date(t).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }), mon = t => new Date(t).toLocaleDateString("en-GB", { month: "short", timeZone: "UTC" });
  const ticks = (a, b, n = 5) => { const q = (b - a) / n, m = 10 ** Math.floor(Math.log10(q)), s = [1, 2, 5, 10].map(k => k * m).find(k => k >= q * .99), o = []; for (let v = Math.ceil(a / s - 1e-9) * s; v <= b + 1e-9; v += s) o.push(+v.toFixed(6)); return o; };
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;

  // line chart. lines: {x[], y[], c, w, dash, name}, bands: {x[], lo[], hi[], c, o}
  function chart(id, o) {
    const s = $(id), W = s.clientWidth, H = o.h || 280, L = 38, Rr = o.right || 12, T = 10, B = 24, [x0, x1] = o.xr, [y0, y1] = o.yr;
    const X = v => L + (v - x0) / (x1 - x0) * (W - L - Rr), Y = v => H - B - (v - y0) / (y1 - y0) * (H - T - B);
    let h = ticks(y0, y1).map(v => `<path d="M${L} ${Y(v)}H${W - Rr}" stroke="var(${v ? "--grid" : "--axis"})"/><text x="${L - 6}" y="${Y(v) + 4}" text-anchor="end">${V(v, Number.isInteger(v) ? 0 : 1)}</text>`).join("");
    const xt = o.xt || []; let lx = -99; h += xt.map(([v, l]) => { const p = X(v); if (p - lx < (o.gap || 44) || p < L - 1 || p > W - Rr + 1) return ""; lx = p; return `<text x="${p}" y="${H - 6}" text-anchor="middle">${l}</text>`; }).join("");
    const P = (x, y) => { let d = "", up = 1; x.forEach((v, i) => { if (y[i] == null) { up = 1; return; } d += (up ? "M" : "L") + X(v).toFixed(1) + " " + Y(y[i]).toFixed(1); up = 0; }); return d; };
    (o.bands || []).forEach(b => { h += `<path d="${P(b.x, b.hi)}L${b.x.map((v, i) => X(v).toFixed(1) + " " + Y(b.lo[i]).toFixed(1)).reverse().join("L")}Z" fill="${b.c}" opacity="${b.o || .18}"/>`; });
    if (o.rule) h += `<path d="M${X(o.rule)} ${T}V${H - B}" stroke="var(--axis)" stroke-dasharray="3 4"/>`;
    (o.lines || []).forEach(l => { h += `<path d="${P(l.x, l.y)}" fill="none" stroke="${l.c}" stroke-width="${l.w || 2}" ${l.dash ? `stroke-dasharray="${l.dash}"` : ""} stroke-linejoin="round"/>`; if (l.dot) h += l.x.map((v, i) => `<circle cx="${X(v)}" cy="${Y(l.y[i])}" r="4" fill="${l.c}" stroke="var(--panel)" stroke-width="2"/>`).join(""); if (l.end) h += `<text x="${X(l.x.at(-1)) + 7}" y="${Y(l.y.at(-1)) + 4 + (l.dy || 0)}">${esc(l.end)}</text>`; });
    s.setAttribute("height", H); s.innerHTML = h + `<path class="x" stroke="var(--axis)"/>`; const c = s.querySelector(".x"), ref = o.hx || o.lines[0].x;
    s.onpointermove = e => { const v = x0 + (e.clientX - s.getBoundingClientRect().left - L) / (W - L - Rr) * (x1 - x0); let i = 0; ref.forEach((q, k) => { if (Math.abs(q - v) < Math.abs(ref[i] - v)) i = k; });
      c.setAttribute("d", `M${X(ref[i])} ${T}V${H - B}`); const rows = o.lines.filter(l => l.name).map(l => { const k = l.x.indexOf(ref[i]); return k < 0 || l.y[k] == null ? "" : `${esc(l.name)}: ${V(l.y[k], o.d ?? 1)}${o.u || ""}`; }).filter(Boolean); rows.length ? tshow(e, `<b>${o.xl ? o.xl(ref[i]) : fmt(ref[i])}</b><br>` + rows.join("<br>")) : thide(); };
    s.onpointerleave = () => { thide(); c.removeAttribute("d"); };
  }
  // grouped horizontal bars around zero
  function hbars(id, rows, o = {}) {
    const s = $(id), W = s.clientWidth, n = rows[0].v.length, bh = 13, gh = n * (bh + 2) + 16, L = o.left || 118, pad = 82, v = rows.flatMap(r => r.v), a = Math.min(0, ...v), b = Math.max(o.min || 0, ...v), X = q => L + (a < 0 ? pad : 2) + (q - a) / (b - a || 1) * (W - L - pad - (a < 0 ? pad : 2));
    s.setAttribute("height", rows.length * gh + 4);
    s.innerHTML = rows.map((r, i) => `<text class="n" x="0" y="${i * gh + n * (bh + 2) / 2 + 8}">${esc(r.n)}</text>` + r.v.map((q, k) => { const y = i * gh + 4 + k * (bh + 2), w = Math.abs(X(q) - X(0)); return `<rect x="${Math.min(X(q), X(0))}" y="${y}" width="${Math.max(w, 1)}" height="${bh}" rx="3" fill="${(o.c || ["var(--s1)"])[k]}"/><text x="${q < 0 ? X(q) - 5 : X(q) + 5}" y="${y + 11}" text-anchor="${q < 0 ? "end" : "start"}">${sg(q, o.d ?? 1)}${o.u || ""}</text>`; }).join("")).join("") + `<path d="M${X(0)} 0V${rows.length * gh}" stroke="var(--axis)"/>`;
  }
  function player(btn, sl, step, ms) { let t = null; const stop = () => { clearInterval(t); t = null; $(btn).textContent = "Play"; }; sl.addEventListener("pointerdown", stop);
    $(btn).onclick = () => { if (t) return stop(); if (+sl.value >= +sl.max) sl.value = sl.min; $(btn).textContent = "Pause"; t = setInterval(() => { if (+sl.value >= +sl.max) return stop(); sl.value = +sl.value + 1; step(); fill(); }, ms); }; sl.addEventListener("input", step); return stop; }

  const fill = () => document.querySelectorAll('main input[type=range]').forEach(i => i.style.setProperty('--p', 100 * (i.value - i.min) / (i.max - i.min) + '%'));

  async function go(S) {
    const [M, N] = await Promise.all(["map", "latest"].map(f => fetch(`data/${f}.json`).then(r => { if (!r.ok) throw f; return r.json(); }))), nu = S.nuclear, hy = S.hydro, E = S.effects;

    // ---- what if
    const U = N.nuclear.units, out = new Map(U.map(u => [u.n, u.av])), H = N.hydro, alps = ["CH", "AT", "FR", "IT"], short0 = { N: H.NO.short, S: H.SE.short, A: alps.reduce((a, c) => a + H[c].short, 0) };
    const wk = Math.min(51, Math.floor((day(N.nuclear.dec) - Date.UTC(+N.nuclear.dec.slice(0, 4), 0, 1)) / DAY / 7)), nn = S.nnorm[wk], sites = Object.keys(M.sites);
    const lvl = (c, d) => Math.max(0, H[c].now - (d / H[c].cap * 100));
    $("map").innerHTML = Object.values(M.c).map(p => `<path class="land" d="${p}"/>`).join("") + `<g id="res"></g><g id="rx"></g>`;
    const res = () => { const add = { NO: $("sN").value - short0.N, SE: $("sS").value - short0.S }, da = $("sA").value - short0.A, ac = alps.reduce((a, c) => a + H[c].cap, 0);
      $("res").innerHTML = [["NO", 170, 190], ["SE", 236, 168], ["CH", 190, 400], ["AT", 252, 398], ["IT", 216, 452]].map(([c, x, y]) => { const v = Math.max(0, Math.min(100, lvl(c, add[c] ?? da * H[c].cap / ac))), h = 30 * v / 100; return `<g><rect x="${x}" y="${y - 22}" width="11" height="30" rx="2" fill="var(--panel)" stroke="var(--muted)" stroke-width=".8"/><rect x="${x + 1}" y="${y + 7 - h * .95}" width="9" height="${h * .95}" rx="1.5" fill="var(--s1)"/><text x="${x + 5.5}" y="${y - 25}">${Math.round(v)}%</text><text class="s" x="${x + 5.5}" y="${y + 17}">${H[c].name}</text></g>`; }).join(""); };
    const rx = () => { const f = document.activeElement?.dataset?.s;
      $("rx").innerHTML = sites.map(s => { const [x, y] = M.sites[s], u = U.filter(q => q.site === s), n = u.length, r = 6.2; const seg = u.map((q, i) => { const a0 = i / n * 6.2832 - 1.5708, a1 = (i + 1) / n * 6.2832 - 1.5708, on = out.get(q.n) > .5 * q.mw; return `<path class="seg" fill="var(${on ? "--s3" : "--s2"})" d="M${x} ${y}L${x + r * Math.cos(a0)} ${y + r * Math.sin(a0)}A${r} ${r} 0 ${a1 - a0 > 3.15 ? 1 : 0} 1 ${x + r * Math.cos(a1)} ${y + r * Math.sin(a1)}Z"/>`; }).join("");
        return `<g class="st" tabindex="0" role="button" data-s="${esc(s)}" aria-label="${esc(s)}, ${u.filter(q => out.get(q.n) > .5 * q.mw).length} of ${n} reactors running"><circle class="h" cx="${x}" cy="${y}" r="9" fill="transparent"/>${seg}</g>`; }).join(""); if (f) $("rx").querySelector(`[data-s="${CSS.escape(f)}"]`)?.focus(); };
    const flip = s => { const u = U.filter(q => q.site === s), i = u.findIndex(q => out.get(q.n) > .5 * q.mw); if (i >= 0) out.set(u[i].n, 0); else u.forEach(q => out.set(q.n, q.mw)); upd(); };
    $("map").onclick = e => { const g = e.target.closest(".st"); if (g) flip(g.dataset.s); }; $("map").onkeydown = e => { const g = e.target.closest?.(".st"); if (g && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); flip(g.dataset.s); } };
    $("map").onpointermove = e => { const g = e.target.closest(".st"); g ? tshow(e, `<b>${esc(g.dataset.s)}</b><br>` + U.filter(q => q.site === g.dataset.s).map(q => `${esc(q.n)}: ${V(out.get(q.n) / 1000, 2)} of ${V(q.mw / 1000, 2)} GW`).join("<br>")) : thide(); }; $("map").onpointerleave = thide;
    const word = (v, c) => `${V(Math.abs(v))} TWh ${v >= 0 ? "short" : "above normal"}`;
    function upd() { const [a, b, c, g] = ["sN", "sS", "sA", "sG"].map(i => +$(i).value); $("oN").textContent = word(a); $("oS").textContent = word(b); $("oA").textContent = word(c); $("oG").textContent = `€${g}/MWh`;
      const mc = g / .5 + .404 * S.fuel.co2, de = S.fuel.de * mc, av = [...out.values()].reduce((q, v) => q + v, 0) / 1000;
      hbars("wbars", [{ n: "France", v: [E.all.FR[0] / 100 * (av - nn) * mc] }, { n: "South Norway", v: [E.wall.NO1.NO[0] / 100 * a * de] }, { n: "Mid Sweden", v: [E.wall.SE3.SE[0] / 100 * b * de] }, { n: "Austria", v: [E.wall.AT.alps[0] / 100 * c * de] }], { d: 0, u: " €/MWh", min: 20 });
      $("wnote").textContent = `French nuclear: ${V(av)} GW available, ${V(Math.abs(av - nn))} GW ${av < nn ? "below" : "above"} normal for the week. Gas plant cost €${Math.round(mc)}/MWh. The German price is assumed at ${Math.round(S.fuel.de * 100)}% of that, its 2025 to 2026 average. Effects are assumed to grow in proportion to the shortage.`; res(); rx(); fill(); }
    const set = (a, b, c) => { $("sN").value = a; $("sS").value = b; $("sA").value = c; upd(); };
    $("sG").value = S.fuel.gas; ["sN", "sS", "sA", "sG"].forEach(i => $(i).addEventListener("input", upd));
    $("bNow").onclick = () => { U.forEach(u => out.set(u.n, u.av)); $("sG").value = S.fuel.gas; set(short0.N, short0.S, short0.A); }; $("bDry").onclick = () => set(20, 6, 3);
    $("bCor").onclick = () => { let k = 0; U.forEach(u => { if (k < 10 && out.get(u.n) > .5 * u.mw) { out.set(u.n, 0); k++; } }); upd(); }; set(short0.N, short0.S, short0.A); all.push(upd);

    // ---- nuclear fan
    const F = nu.frames, w0 = day(nu.w0), act = new Map(nu.actual.map((v, i) => [w0 + i * 7 * DAY, v == null ? null : v / 10])), fs = $("fs"); fs.max = F.length - 1; fs.value = F.findIndex(f => f[0] >= "2022-01");
    const fan = () => { const f = F[+fs.value], m = day(f[0]) + 4 * DAY, x = f[1].map((_, i) => m + i * 7 * DAY), q = k => f[k].map(v => v / 10), px = []; for (let i = -16; i < 26; i++) px.push(m + i * 7 * DAY); $("fd").textContent = fmt(day(f[0]));
      chart("fan", { h: 330, xr: [px[0], px.at(-1)], yr: [15, 65], u: " GW", rule: m - 3 * DAY, xt: px.filter(t => new Date(t).getUTCDate() <= 7).map(t => [t, mon(t)]), hx: px, bands: [{ x, lo: q(3), hi: q(4), c: "var(--s1)" }], lines: [{ x: px, y: px.map(t => act.get(t) ?? null), c: "var(--text)", name: "Actual" }, { x, y: q(1), c: "var(--s2)", name: "Declared" }, { x, y: q(2), c: "var(--s1)", name: "Forecast" }] }); };
    player("fplay", fs, fan, calm ? 900 : 260); draw(fan);
    draw(() => { const t = nu.test, x = t.h; chart("nmiss", { h: 240, xr: [0, 27], yr: [0, 7], d: 1, u: " GW", xt: x.map(v => [v, v]).concat([]), gap: 14, xl: v => `${v} weeks ahead`, lines: [{ x, y: t.N0, c: "var(--s2)", name: "Declared", dot: 1 }, { x, y: t.N1, c: "var(--s3)", name: "Less usual error", dot: 1 }, { x, y: t.N2, c: "var(--s1)", name: "Simulation", dot: 1 }] }); });
    draw(() => { const s = $("why"), W = s.clientWidth || 500, q = nu.why, Hh = 240, m = 8, bw = (W - 44) / 6; s.setAttribute("height", Hh); const Y = v => Hh - 26 - v / m * (Hh - 44); s.innerHTML = [0, 2, 4, 6].map(v => `<path d="M34 ${Y(v)}H${W}" stroke="var(--grid)"/><text x="28" y="${Y(v) + 4}" text-anchor="end">${v}</text>`).join("") + q.h.map((h, i) => { const x = 40 + i * bw + bw * .2, w = Math.min(bw * .6, 48), a = q.new[i], b = q.slip[i]; return `<rect x="${x}" y="${Y(a)}" width="${w}" height="${Y(0) - Y(a)}" fill="var(--s1)"/><rect x="${x}" y="${Y(a + b)}" width="${w}" height="${Math.max(1, Y(a) - Y(a + b) - 2)}" rx="3" fill="var(--s4)"/><text class="n" x="${x + w / 2}" y="${Y(a + b) - 6}" text-anchor="middle">${V(a + b)}</text><text x="${x + w / 2}" y="${Hh - 8}" text-anchor="middle">${h}${W > 420 ? " wk" : ""}</text>`; }).join(""); });
    const off = U.filter(u => u.av < .97 * u.mw).sort((a, b) => a.back < b.back ? -1 : 1), dd = s => fmt(day(s)); $("offh").textContent = `Reactors with reduced output on ${dd(N.nuclear.dec)}`;
    R.table("off", ["Reactor", "Missing, GW", "Type", "Since", "Declared return", "Usual return", "Late return"], off.map(u => [u.n, V((u.mw - u.av) / 1000, 2), { h: u.plan ? "Planned" : "Unplanned" }, dd(u.since), dd(u.back), dd(u.med), dd(u.late)]));

    // ---- a normal year in Norway
    const Yv = S.year, ys = $("ys"); ys.value = 0;
    const year = () => { const w = +ys.value, sn = Yv.snow[w] / 100, L = Yv.level[w], pr = Yv.level[(w + 51) % 52], up = L - pr, melt = Math.max(0, Yv.snow[(w + 51) % 52] - Yv.snow[w]) / 100, snowing = Yv.snow[w] > Yv.snow[(w + 51) % 52] && w; $("yd").textContent = mon(Date.UTC(2026, 0, 4 + w * 7)) + ", week " + (w + 1);
      const top = 240 - 1.25 * L, sl = (x, y) => y + (260 - y) * (1 - .9 * sn), fl = Array.from({ length: snowing ? 16 : 0 }, (_, i) => `<circle cx="${60 + (i * 67 + w * 23) % 330}" cy="${20 + (i * 41 + w * 31) % 90}" r="2.4" fill="var(--muted)"/>`).join("");
      $("yr").innerHTML = `<defs><clipPath id="mt"><path d="M20 260L130 90L190 150L265 45L420 260Z"/></clipPath></defs><path d="M20 260L130 90L190 150L265 45L420 260Z" fill="var(--panel-2)" stroke="var(--border-2)"/><rect clip-path="url(#mt)" x="0" y="0" width="430" height="${45 + 190 * sn}" fill="#dfe6ee" stroke="var(--border-2)"/>${fl}
        ${melt > .004 ? `<path d="M385 235Q430 240 462 ${top + 4}" fill="none" stroke="var(--s1)" stroke-width="${2 + 90 * melt}" stroke-linecap="round" opacity=".75"/>` : ""}
        <path d="M450 100V250H650V100" fill="none" stroke="var(--muted)" stroke-width="3"/><rect x="452" y="${top}" width="196" height="${249 - top}" fill="var(--s1)"/><text class="n" x="550" y="90" text-anchor="middle">Reservoirs ${Math.round(L)}% full</text>
        <path d="M650 238H742" stroke="var(--s1)" stroke-width="7"/><g transform="translate(770 238) rotate(${w * 47})">${[0, 60, 120].map(a => `<rect x="-24" y="-4" width="48" height="8" rx="3" fill="var(--s3)" transform="rotate(${a})"/>`).join("")}</g><circle cx="770" cy="238" r="30" fill="none" stroke="var(--muted)" stroke-width="2"/><text class="n" x="770" y="190" text-anchor="middle">Turbines</text>
        <text class="n" x="220" y="288" text-anchor="middle">Snow ${Math.round(sn * 100)}% of its peak</text><text x="550" y="282" text-anchor="middle">${up > .15 ? "Filling" : up < -.15 ? "Emptying" : "Steady"}: ${sg(up)} points a week</text>`; };
    player("yplay", ys, year, calm ? 900 : 220); year();

    // ---- reservoirs
    let cc = "NO", stopL; const ls = $("ls"); $("ccs").innerHTML = hy.cc.map(c => `<button class="btn" data-c="${c}" aria-pressed="${c === cc}">${hy.name[c]}</button>`).join("");
    const lev = () => { const fr = hy.frames[cc], now = +ls.value >= fr.length, h = H[cc], ser = hy.series[cc], s0 = day(ser.w0), am = new Map(ser.v.map((v, i) => [s0 + i * 7 * DAY, v])); h.past.forEach(([d, v]) => am.set(day(d), v)); const d0 = day(now ? h.date : fr[+ls.value][0]), mid = now ? h.mid : fr[+ls.value][1], x = [d0, ...mid.map((_, i) => d0 + (i + 1) * 7 * DAY)], b0 = am.get(d0), px = []; for (let i = -40; i <= 26; i++) px.push(d0 + i * 7 * DAY);
      const nm = k => px.map(t => { const d = new Date(t); return hy.norm[cc][k][Math.min(51, Math.floor((t - Date.UTC(d.getUTCFullYear(), 0, 1)) / DAY / 7))]; }); $("ld").textContent = now ? "Latest" : fmt(d0);
      chart("lev", { h: 330, xr: [px[0], px.at(-1)], yr: [0, 100], u: "%", rule: d0, xt: px.filter(t => new Date(t).getUTCDate() <= 7).map(t => [t, mon(t)]), hx: px, bands: [{ x: px, lo: nm(0), hi: nm(2), c: "var(--border-2)", o: .55 }, ...(now ? [{ x, lo: [b0, ...h.lo], hi: [b0, ...h.hi], c: "var(--s1)", o: .22 }] : [])], lines: [{ x: px, y: nm(1), c: "var(--muted)", w: 1.5, name: "Average" }, { x: px, y: px.map(t => am.get(t) ?? null), c: "var(--text)", name: "Actual" }, { x, y: [b0, ...mid], c: "var(--s1)", name: "Forecast" }] }); };
    const pick = c => { cc = c; ls.max = hy.frames[c].length; ls.value = ls.max; [...$("ccs").children].forEach(b => b.setAttribute("aria-pressed", b.dataset.c === c)); lev(); fill(); };
    $("ccs").onclick = e => { const b = e.target.closest("button"); if (b) { stopL(); pick(b.dataset.c); } }; stopL = player("lplay", ls, lev, calm ? 900 : 330); pick("NO"); all.push(lev);
    R.table("htab", ["Country", "Size, TWh", "Usual change, % of capacity", "Forecast, % of capacity", "Better by"], hy.cc.map(c => { const [a, b] = hy.test.c[c]; return [hy.name[c], V(hy.cap[c]), V(a), V(b), sg(100 * (1 - b / a), 0) + "%"]; }));

    // ---- memory
    draw(() => { const x = S.memory.nuclear.map((_, i) => i), W = $("mem").clientWidth, L = [["nuclear", "French nuclear", "--s1", 0], ["alpine reservoirs", "Alpine reservoirs", "--s3", -4], ["nordic reservoirs", "Nordic reservoirs", "--s4", 6], ["french demand", "French demand", "--s2", -7], ["german wind", "German wind", "--s7", 8]]; chart("mem", { h: 300, right: W > 620 ? 130 : 108, xr: [0, 26], yr: [-20, 100], d: 0, u: "%", xt: [0, 4, 8, 13, 20, 26].map(v => [v, v ? v + " wk" : "now"]), gap: 36, xl: v => `${v} weeks later`, lines: L.map(([k, n, c, dy]) => ({ x, y: S.memory[k].map(v => 100 * v), c: `var(${c})`, name: n, end: n, dy })) }); });

    // ---- prices
    draw(() => { const s = $("scat"), W = s.clientWidth, Hh = 460, D = S.scatter, X = v => 36 + (v + 15) / 32 * (W - 46), Y = v => Hh - 38 - Math.min(v, 200) / 200 * (Hh - 50); s.setAttribute("height", Hh); s.innerHTML = [0, 50, 100, 150, 200].map(v => `<path d="M36 ${Y(v)}H${W - 6}" stroke="var(${v === 100 ? "--axis" : "--grid"})"/><text x="30" y="${Y(v) + 4}" text-anchor="end">${v}</text>`).join("") + [-15, -10, -5, 0, 5, 10, 15].map(v => `<text x="${X(v)}" y="${Hh - 22}" text-anchor="middle">${v < 0 ? "−" + -v : v}</text>`).join("") + `<text x="${W / 2}" y="${Hh - 4}" text-anchor="middle">Norwegian reservoir shortfall, TWh</text>` + D.filter(d => d[0] > -15 && d[0] < 17).map(d => `<circle cx="${X(d[0]).toFixed(1)}" cy="${Y(d[1]).toFixed(1)}" r="4" fill="var(${d[2] < 2025 ? "--s1" : "--s2"})" fill-opacity=".62" data-t="<b>${fmt(day(d[3]))}</b><br>${V(d[0])} TWh short<br>${d[1]}% of the German price"/>`).join("");
      s.onpointermove = e => { const t = e.target.closest("[data-t]"); t ? tshow(e, t.dataset.t) : thide(); }; s.onpointerleave = thide; });
    const nz = { FR: "France", DE: "Germany", CH: "Switzerland", AT: "Austria", GB: "Great Britain", SE3: "Mid Sweden", NO1: "South Norway", BE: "Belgium", NL: "Netherlands", ITN: "North Italy" }, rows = [];
    ["NO1:NO", "SE3:SE", "AT:alps", "CH:alps", "ITN:alps"].forEach(k => { const [z, q] = k.split(":"); rows.push([`${nz[z]}, per TWh short in ${{ NO: "Norway", SE: "Sweden", alps: "the Alps" }[q]}`, ...E.wdev[z][q], ...E.wtest[z][q], "of the German price"]); });
    ["FR", "DE", "CH", "SE3", "GB"].forEach(z => rows.push([`${nz[z]}, per GW of French nuclear lost`, -E.dev[z].nuc, -E.dev[z].t, -E.test[z].nuc, -E.test[z].t, "of gas plant cost"]));
    const held = r => r[1] * r[3] > 0 && Math.abs(r[2]) >= 2 && Math.abs(r[4]) >= 2; rows.sort((a, b) => held(b) - held(a));
    R.table("eff", ["Price", "2019 to 2024", "2025 to 2026", "Held"], rows.map(r => [{ h: esc(r[0]) + `<br><span class="muted small">% ${r[5]}</span>` }, `${sg(r[1])}% (t ${V(r[2])})`, `${sg(r[3])}% (t ${V(r[4])})`, held(r) ? "Yes" : "No"])); [...$("eff").tBodies[0].rows].forEach((t, i) => { if (!held(rows[i])) t.className = "weak"; });
    draw(() => hbars("pf", ["FR", "DE", "CH", "AT", "NO1", "SE3", "GB"].map(z => ({ n: nz[z], v: [S.price.test[z][0], S.perfect[z][1]] })), { c: ["var(--s1)", "var(--s3)"], u: "%" }));
    const tn = { T1: "GB power on French nuclear news", T2: "GB power on reservoir change", T3: "Dutch gas on both" }; R.table("tr", ["Trade", "To 2024", "Unseen", "Unseen t", "Passed"], S.trades.test.map((t, i) => [{ h: tn[t[0]] }, sg(S.trades.dev[i][3], 0), sg(t[3], 0), V(t[4], 2), t[3] > 0 && t[4] > 2 ? "Yes" : "No"]));
    fill(); document.addEventListener("input", fill);
    const a = Object.values(N.nuclear.score).reduce((q, v) => q + v[0], 0), b = Object.values(N.hydro_score).reduce((q, v) => q + v[0], 0);
    $("livet").textContent = `New forecasts are saved each Friday and never changed. The latest nuclear forecast is dated ${dd(N.nuclear.dec)}. ` + (a + b ? `Scored so far: ${a} nuclear and ${b} reservoir forecasts. ` + (N.nuclear.score["4"] ? `At four weeks ahead the nuclear miss is ${V(N.nuclear.score["4"][3] / 1000)} GW against ${V(N.nuclear.score["4"][1] / 1000)} GW declared.` : "") : "The record began on 31 December 2026, so no forecast has been scored yet.");
  }
  R.load("data/study.json", S => go(S).catch(e => { console.error(e); const p = document.createElement("p"); p.className = "callout warn"; p.textContent = "Part of the page could not be loaded. Reload to try again."; document.querySelector("main").prepend(p); }));
})();
