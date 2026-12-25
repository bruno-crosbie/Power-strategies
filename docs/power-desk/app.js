// Power desk search page. All figures come from data/results.json, written by power-desk-search/build.py.
(function () {
  const $ = (i) => document.getElementById(i), root = document.documentElement;
  const sgn = (v) => (v < 0 ? "−" : ""), money = (v, u = "$") => { const a = Math.abs(v); return sgn(v) + u + (a >= 1e6 ? (a / 1e6).toFixed(2) + "m" : a >= 1e4 ? Math.round(a / 1e3) + "k" : Math.round(a).toLocaleString("en-GB")); };
  const tip = $("tip"), show = (e, h) => { tip.innerHTML = h; tip.style.opacity = 1; tip.style.left = Math.min(e.clientX + 14, innerWidth - 200) + "px"; tip.style.top = e.clientY + 14 + "px"; }, hide = () => (tip.style.opacity = 0);
  $("theme").addEventListener("click", () => { const t = root.dataset.theme === "light" ? "dark" : "light"; root.dataset.theme = t; try { localStorage.setItem("lab-theme", t); } catch (e) {} });
  const VD = { pass: "Passed", lead: "Lead", fail: "Failed" };

  function line(el, dates, series, unit, lock) {                       // cumulative profit lines with a crosshair
    const W = el.clientWidth, H = el.clientHeight, L = 58, R = 12, T = 12, B = 26, all = series.flatMap((s) => s.v), n = dates.length;
    let hi = Math.max(...all, 0), lo = Math.min(...all, 0); const st = [1, 2, 2.5, 5, 10].map((k) => k * 10 ** Math.floor(Math.log10((hi - lo) / 4))).find((k) => (hi - lo) / k <= 5); hi = Math.ceil(hi / st) * st; lo = Math.floor(lo / st) * st;
    const x = (i) => L + ((W - L - R) * i) / (n - 1), y = (v) => T + ((H - T - B) * (hi - v)) / (hi - lo); let s = "";
    for (let v = lo; v <= hi + st / 9; v += st) s += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="var(--${Math.abs(v) < st / 9 ? "axis" : "grid"})"/><text x="${L - 8}" y="${y(v) + 4}" text-anchor="end">${money(v, unit)}</text>`;
    let last = -99; dates.forEach((d, i) => { const q = d.slice(5, 7), k = d.slice(0, 7); if ((q === "01" || (n < 130 && q === "07")) && (i === 0 || dates[i - 1].slice(0, 7) !== k) && x(i) - last > 60 && x(i) < W - 40) { last = x(i); s += `<text x="${x(i)}" y="${H - 7}">${q === "01" ? d.slice(0, 4) : "July"}</text>`; } });
    if (lock) { const i = dates.findIndex((d) => d >= lock); s += `<line x1="${x(i)}" x2="${x(i)}" y1="${T}" y2="${H - B}" stroke="var(--axis)" stroke-dasharray="4 4"/><text x="${x(i) - 7}" y="${T + 12}" text-anchor="end">Search</text><text x="${x(i) + 7}" y="${T + 12}">Locked</text>`; }
    series.forEach((c) => (s += `<path fill="none" stroke="${c.c}" stroke-width="2" stroke-linejoin="round" d="M${c.v.map((v, i) => x(i).toFixed(1) + " " + y(v).toFixed(1)).join("L")}"/>`));
    el.innerHTML = `<svg viewBox="0 0 ${W} ${H}">${s}<line class="cr" y1="${T}" y2="${H - B}" stroke="var(--axis)" opacity="0"/></svg>`;
    const cr = el.querySelector(".cr"); el.onpointermove = (e) => { const i = Math.max(0, Math.min(n - 1, Math.round(((e.clientX - el.getBoundingClientRect().left - L) / (W - L - R)) * (n - 1)))); cr.setAttribute("x1", x(i)); cr.setAttribute("x2", x(i)); cr.setAttribute("opacity", 1); show(e, dates[i] + series.map((c) => `<br>${c.n}: <b>${money(c.v[i], unit)}</b>`).join("")); };
    el.onpointerleave = () => { hide(); cr.setAttribute("opacity", 0); };
  }

  const COL = { "New York": "var(--s1)", MISO: "var(--s2)", "New England": "var(--s3)", GB: "var(--s4)", California: "var(--s7)" };
  function bars(el, b) {                                                // stacked monthly profit by desk
    const W = el.clientWidth, H = el.clientHeight, L = 34, R = 6, T = 10, B = 26, n = b.months.length, up = b.months.map((_, i) => b.desks.reduce((a, d) => a + Math.max(b.values[d][i] || 0, 0), 0)), dn = b.months.map((_, i) => b.desks.reduce((a, d) => a + Math.min(b.values[d][i] || 0, 0), 0));
    const hi = Math.ceil(Math.max(...up) / 5) * 5, lo = Math.floor(Math.min(...dn) / 5) * 5, y = (v) => T + ((H - T - B) * (hi - v)) / (hi - lo), bw = (W - L - R) / n; let s = "";
    for (let v = lo; v <= hi; v += 5) s += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="var(--${v ? "grid" : "axis"})"/><text x="${L - 7}" y="${y(v) + 4}" text-anchor="end">${v < 0 ? "−" + -v : v}</text>`;
    b.months.forEach((m, i) => { let p = 0, q = 0; b.desks.forEach((d) => { const v = b.values[d][i]; if (!v) return; const a = v > 0 ? p : q, z = a + v, h = Math.abs(y(a) - y(z)); if (v > 0) p = z; else q = z; s += `<rect x="${L + i * bw + 2}" width="${Math.max(bw - 4, 2)}" y="${Math.min(y(a), y(z)) + (v > 0 ? 0 : 1)}" height="${Math.max(h - 1.5, 0.5)}" fill="${COL[d]}"/>`; }); if (i % (W < 600 ? 6 : 3) === 0) s += `<text x="${L + i * bw}" y="${H - 7}">${new Date(m + "-15").toLocaleString("en-GB", { month: "short" })} ${m.slice(2, 4)}</text>`; });
    el.innerHTML = `<svg viewBox="0 0 ${W} ${H}">${s}</svg>`;
    el.onpointermove = (e) => { const i = Math.floor((e.clientX - el.getBoundingClientRect().left - L) / bw); if (i < 0 || i >= n) return hide(); show(e, b.months[i] + b.desks.map((d) => (b.values[d][i] == null ? "" : `<br>${d}: <b>${b.values[d][i].toFixed(1)}</b>`)).join("") + `<br>Book: <b>${b.values.book[i].toFixed(1)}</b>`); }; el.onpointerleave = hide;
  }

  fetch("data/results.json").then((r) => r.json()).then((D) => {
    const P = D.rows.filter((r) => r.verdict === "pass"), N = D.rows.length, pos = D.rows.filter((r) => r.net > 0).length, b = D.book, g = D.gb, ny = D.ny, w = { 8: "Eight", 9: "Nine" }[N];
    $("upd").textContent = D.updated;
    $("lede").textContent = `${w} strategies from five power markets were scored once on prices kept locked until the end. One holds up as a pass: zone spreads in New York, at small size. A GB auction trade made £4.08/MWh in 2026 and is the strongest lead for a GB desk.`;
    $("kpis").innerHTML = [[`${P.length} of ${N}`, "passed and survived the audit"], [`${pos} of ${N}`, "made money after costs"], [money(ny.size[1].year), "a year in New York at a 25 MW cap, after own price impact"], [`${b.wins} of ${b.n}`, "months positive with all desks combined"]].map((k) => `<div><b>${k[0]}</b><span>${k[1]}</span></div>`).join("");
    const X = (t) => Math.max(0, Math.min(100, (t / 6.6) * 100));
    $("board").innerHTML = D.rows.map((r) => `<div class="r ${r.verdict}"><div><div class="n">${r.name}<span class="vd">${VD[r.verdict]}</span></div><div class="x">${r.note}</div></div><div class="trk"><div class="mark" style="left:${X(3.2)}%"></div><div class="bar" style="width:${X(r.t)}%"></div><div class="dot" style="left:${X(r.search)}%"></div></div><div class="v"><b>t ${r.t.toFixed(2)}</b>${money(r.net, r.unit)}${r.per_unit ? " " + r.per_unit : ""}</div></div>`).join("") + '<div class="legend"><span>Dashed line: pass mark of 3.2</span><span>Hollow dot: search period</span></div>';

    const heat = $("heat"); heat.innerHTML = '<span></span>' + Array.from({ length: 24 }, (_, h) => `<span class="h">${h % 3 ? "" : h}</span>`).join("") + ny.zones.map((z) => `<span class="z">${z}</span>` + '<div class="c"></div>'.repeat(24)).join("");
    const cells = [...heat.querySelectorAll(".c")]; let k = ny.days.length - 1, timer = null;
    const paint = () => { ny.orders[k].forEach((v, i) => (cells[i].style.background = v ? `color-mix(in srgb, var(--${v > 0 ? "long" : "short"}) ${Math.round(18 + 82 * Math.min(Math.abs(v) / 50, 1))}%, var(--panel-2))` : "")); $("nyday").textContent = new Date(ny.days[k] + "T12:00").toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" }); $("nypnl").textContent = money(ny.pnl[k]); $("nypnl").className = "num " + (ny.pnl[k] < 0 ? "neg" : "pos"); $("day").value = k; $("day").style.setProperty("--p", (k / (ny.days.length - 1)) * 100 + "%"); };
    heat.addEventListener("pointermove", (e) => { const i = cells.indexOf(e.target); if (i < 0) return hide(); const v = ny.orders[k][i]; show(e, `${ny.zones[Math.floor(i / 24)]}, ${String(i % 24).padStart(2, "0")}:00<br><b>${v ? (v > 0 ? "Sell " : "Buy ") + Math.abs(v) + " MW" : "No order"}</b>`); }); heat.addEventListener("pointerleave", hide);
    const stop = () => { clearInterval(timer); timer = null; $("play").textContent = "Play"; };
    $("day").max = ny.days.length - 1; $("day").addEventListener("input", (e) => { stop(); k = +e.target.value; paint(); });
    $("play").addEventListener("click", () => { if (timer) return stop(); if (k === ny.days.length - 1) k = 0; $("play").textContent = "Pause"; timer = setInterval(() => { if (k >= ny.days.length - 1) return stop(); k++; paint(); }, 260); }); paint();

    $("nysize").innerHTML = "<tr><th>Cap, MW</th><th>Profit a year</th><th>t</th><th>Worst day</th></tr>" + ny.size.map((s) => `<tr><td>${s.cap}</td><td>${money(s.year)}</td><td>${s.t.toFixed(1)}</td><td>${money(s.worst)}</td></tr>`).join("");
    const top = Math.max(...g.years.map((y) => y.per)); $("gbyr").innerHTML = g.years.map((y) => `<div class="yr"><span>${y.y}${y.y === "2026" ? ", locked" : ""}</span><i style="width:${(100 * y.per) / top}%"></i><b>£${y.per.toFixed(2)}</b></div>`).join("");
    $("gbsize").innerHTML = "<tr><th>MW</th><th>Profit</th><th>t</th></tr>" + g.size.map((s) => `<tr><td>${s.mw}</td><td>${money(s.net, "£")}</td><td>${s.t.toFixed(1)}</td></tr>`).join("");
    $("order").innerHTML = '<div class="ord"><div><b style="background:var(--short)">Buy</b><span>Auction clears below the buy limit</span></div><div><b class="no">No trade</b><span>Auction clears between the limits</span></div><div><b style="background:var(--long)">Sell</b><span>Auction clears above the sell limit</span></div></div><p class="note">Both limits are fixed at 09:15, before the auction closes at 09:50. The expected gain must exceed £2/MWh.</p>';

    $("booktxt").textContent = `Every strategy that was scored is included, winners and losers. The desks move almost independently (average correlation ${b.corr < 0 ? "−" : ""}${Math.abs(b.corr).toFixed(2)}), so the combination is steadier than any one of them: ${b.wins} of ${b.n} months were positive and the t-statistic is ${b.t.toFixed(1)}. MISO counts tradeable nodes only. GB joins in January 2026.`;
    $("bookleg").innerHTML = b.desks.map((d) => `<span><i style="background:${COL[d]}"></i>${d}, t ${b.desk_t[d].toFixed(1)}</span>`).join("");
    const cr = D.rows.find((r) => r.name.startsWith("California"));
    const cuts = [["MISO node spreads", "The rule passed as scored, at t 3.4. The audit then found that 11.5% of its trades were at nodes listed by the grid operator as disconnected, where no virtual trade can clear. They made 35% of gross profit. Without them the t-statistic is 2.2."],
      ["Next-day broker prices", "Selling at the morning broker price and buying in the auction earned a premium only in California, and that was payment for price spikes. About 295 versions were compared and none was sent to the locked test."],
      ["Trading GB imbalance at the last minute", "This looked excellent on paper. The market index price is an eight-hour average, and it already moves by £0.66 to £0.84 for each £1 of late news. The price needed for the trade would not have been available."],
      ["The New York rule in Texas and New England", "Settings were left unchanged. Texas lost $0.58/MWh over 2013 to 2024. New England made under $17,000 in 2024."]];
    if (cr && cr.verdict === "fail") cuts.unshift(["California transmission rights", `The rule copied last month's purchases by profitable traders. On locked data the t-statistic was ${cr.t.toFixed(1)}, with a net result of ${money(cr.net)}.`]);
    $("cuts").innerHTML = cuts.map((c) => `<div class="card"><b>${c[0]}</b><p>${c[1]}</p></div>`).join("");
    $("qas").innerHTML = [["Why does the GB trade make money?", "Suppliers and generators want certainty and pay to avoid the imbalance price. When the auction clears a long way from what the forecasts imply, the imbalance price gives part of that gap back on average. Always buying or always selling made nothing in 2026, so the profit is not a standing risk premium."],
      ["How is it known that this is not luck?", "The rules and the pass mark were written before the results. Prices after the cut-off were locked, and each strategy was scored once. The mark was raised to 3.2 to allow for the number of tests. New York passed it. GB did not, and is described as a lead for that reason."],
      ["What is the weakest part of the New York result?", "Size and trend. In some zones the 50 MW cap is as large as all other virtual trades on that side, and 2026 made a quarter of the 2025 profit. A trial at 10 MW would measure the real fills and fees before any increase."],
      ["What went wrong during the work?", "MISO passed the test and was then rejected. The model had been drawn to nodes with large price gaps that never closed. They never closed because nobody could trade them. The lesson is to check that an order can fill before trusting a persistent gap."],
      ["What would be done next?", "New York and GB would be paper traded with unchanged rules, with every order recorded before the auction. MISO would be rebuilt without disconnected nodes and tested on new prices."]].map((q) => `<details><summary>${q[0]}</summary><p>${q[1]}</p></details>`).join("");

    const draw = () => { line($("nych"), ny.dates, [{ n: "As scored", v: ny.scored, c: "var(--s1)" }, { n: "25 MW cap, with impact", v: ny.half, c: "var(--s3)" }], "$"); line($("gbch"), g.dates, [{ n: "Profit", v: g.cum, c: "var(--s1)" }], "£", g.lock); bars($("bookch"), b); };
    draw(); let rt; addEventListener("resize", () => { clearTimeout(rt); rt = setTimeout(draw, 120); });
  }).catch(() => ($("lede").textContent = "The results file could not be loaded."));
})();
