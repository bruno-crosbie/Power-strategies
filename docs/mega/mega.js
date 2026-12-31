{
const $ = i => document.getElementById(i), css = v => `var(--${v})`;
const gbp = v => (v < 0 ? "-£" : "£") + Math.abs(Math.round(v)).toLocaleString("en-GB"), k = v => (v < 0 ? "-£" : "£") + Math.round(Math.abs(v) / 1000) + "k";
const tip = $("tip");
const show = (e, t) => { tip.textContent = t; tip.style.opacity = 1; const w = tip.offsetWidth; tip.style.left = Math.max(6, Math.min(innerWidth - w - 6, e.clientX + 12)) + "px"; tip.style.top = Math.max(6, e.clientY - tip.offsetHeight - 10) + "px"; };
const hide = () => { tip.style.opacity = 0; };
const ticks = (a, b, n = 4) => { const r = (b - a) / n, m = 10 ** Math.floor(Math.log10(r)), s = [1, 2, 5, 10].find(x => x * m >= r) * m, o = []; for (let v = Math.ceil(a / s) * s; v <= b + 1e-9; v += s) o.push(v); return o; };
const seg = (id, f) => $(id).addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; for (const x of $(id).children) { x.classList.toggle("on", x === b); x.setAttribute("aria-pressed", x === b); } f(b.dataset.v); });
let S, D, DAYS, LV = null, per = "new", stage = 3, di = 0;

// frame with y grid; returns scales
function frame(svg, lo, hi, n, fmt, L = 54) {
  const W = svg.clientWidth, H = +svg.getAttribute("height"), R = 8, T = 10, B = 24;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  const x = i => L + (W - L - R) * i / n, y = v => T + (H - T - B) * (hi - v) / (hi - lo);
  const g = ticks(lo, hi).map(v => `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="${css(v === 0 ? "mut" : "line")}"/><text x="${L - 8}" y="${y(v) + 4}" text-anchor="end">${fmt(v)}</text>`).join("");
  return { W, H, L, R, T, B, x, y, g };
}
const line = (v, f, c) => `<path fill="none" stroke="${css(c)}" stroke-width="2" stroke-linejoin="round" d="${v.map((z, i) => z == null ? "" : (i && v[i - 1] != null ? "L" : "M") + f.x(i).toFixed(1) + " " + f.y(z).toFixed(1)).join("")}"/>`;

function equity() {
  const d = D[per], sum = a => { let s = 0; return a.map(v => s += v); }, A = sum(d.auction), B = sum(d.both), n = A.length - 1, svg = $("eq");
  const day = i => { const t = new Date(d.first + "T00:00Z"); t.setUTCDate(t.getUTCDate() + i); return t; };
  const f = frame(svg, Math.min(0, ...A, ...B) * 1.05, Math.max(...A, ...B) * 1.05, n, k);
  let o = "";
  if (per === "new") { const i = Math.round((Date.UTC(2025, 0, 1) - day(0)) / 864e5); o += `<rect x="${f.x(i)}" y="${f.T}" width="${f.x(n) - f.x(i)}" height="${f.H - f.T - f.B}" fill="${css("pos")}" opacity=".09"/><text x="${f.x(i) + 8}" y="${f.H - f.B - 10}">Test</text><text x="${f.L + 8}" y="${f.T + 12}">Settings chosen here</text>`; }
  for (let i = 0; i <= n; i++) { const t = day(i); if (t.getUTCMonth() === 0 && t.getUTCDate() === 1) o += `<text x="${f.x(i)}" y="${f.H - 4}" text-anchor="middle">${t.getUTCFullYear()}</text>`; }
  svg.innerHTML = f.g + o + line(A, f, "b") + line(B, f, "a") + `<line id="cx" y1="${f.T}" y2="${f.H - f.B}" stroke="${css("mut")}" visibility="hidden"/>`;
  svg.onpointermove = e => { const r = svg.getBoundingClientRect(), i = Math.max(0, Math.min(n, Math.round((e.clientX - r.left - f.L) / (f.W - f.L - f.R) * n))), c = $("cx"); c.setAttribute("x1", f.x(i)); c.setAttribute("x2", f.x(i)); c.setAttribute("visibility", "visible"); show(e, `${day(i).toLocaleDateString("en-GB", { timeZone: "UTC", day: "numeric", month: "short", year: "numeric" })}\nBoth ${gbp(B[i])}\nAuction ${gbp(A[i])}`); };
  svg.onpointerleave = () => { hide(); $("cx").setAttribute("visibility", "hidden"); };
  const L = per === "new" ? S.score.lines : S.older.lines;
  $("eqsub").textContent = per === "new"
    ? `2025 and 2026: ${gbp(L.both.net)} with a Sharpe ratio of ${L.both.sharpe}. The auction alone made ${gbp(L.auction.net)} at ${L.auction.sharpe}, so the revision added nothing in these two years. In the years used to choose the settings it added ${gbp(S.score.choice_gain.gain)}.`
    : `Years on which the revision had never been run: ${gbp(L.both.net)} with a Sharpe ratio of ${L.both.sharpe}, against ${gbp(L.auction.net)} for the auction alone. The gain has t ${S.older.two_over_one.t}.`;
}

function dayView() {
  const d = DAYS[di], n = d.hr.length, q = stage === 1 ? d.qa : d.q2;
  const hrs = f => d.hr.map((h, i) => h % 3 ? "" : `<text x="${f.x(i + .5)}" y="${f.H - 4}" text-anchor="middle">${h}</text>`).join("");
  const hit = (svg, f, t) => { svg.onpointermove = e => { const i = Math.floor((e.clientX - svg.getBoundingClientRect().left - f.L) / (f.W - f.L - f.R) * n); if (i >= 0 && i < n) show(e, t(i)); else hide(); }; svg.onpointerleave = hide; };
  const bars = (v, f, col) => v.map((z, i) => z ? `<rect x="${f.x(i) + 1}" width="${Math.max(1, f.x(1) - f.x(0) - 2)}" y="${Math.min(f.y(0), f.y(z))}" height="${Math.abs(f.y(z) - f.y(0))}" rx="2" fill="${col(z)}"/>` : "").join("");
  const at = i => `${String(d.hr[i]).padStart(2, "0")}:00`;
  let f = frame($("dpos"), -10.5, 10.5, n, v => v);
  $("dpos").innerHTML = f.g + (stage > 1 ? d.qa.map((z, i) => `<rect x="${f.x(i) + 1}" width="${Math.max(1, f.x(1) - f.x(0) - 2)}" y="${Math.min(f.y(0), f.y(z))}" height="${Math.abs(f.y(z) - f.y(0))}" fill="none" stroke="${css("b")}" stroke-dasharray="3 2"/>`).join("") : "") + bars(q, f, () => css(stage === 1 ? "b" : "a")) + hrs(f);
  hit($("dpos"), f, i => `${at(i)}\nAfter auction ${d.qa[i]} MW${stage > 1 ? `\nAfter revision ${d.q2[i]} MW` : ""}`);
  const P = [["da", "b", "Auction"], ...(stage > 1 ? [["mid", "c", "Index"]] : []), ...(stage > 2 ? [["sip", "a", "System"]] : [])], all = [...d.da, ...d.mid, ...d.sip].filter(v => v != null), lo = Math.min(0, ...all), hi = Math.max(...all);
  f = frame($("dpx"), lo - (hi - lo) * .04, hi * 1.04, n, v => v);
  const g = { ...f, x: i => f.x(i + .5) };
  $("dpx").innerHTML = f.g + P.map(p => line(d[p[0]], g, p[1])).join("") + hrs(f);
  hit($("dpx"), f, i => at(i) + P.map(p => `\n${p[2]} £${d[p[0]][i]}`).join(""));
  $("dnetw").hidden = stage < 3;
  if (stage === 3) { const m = Math.max(10, ...d.net.map(Math.abs)) * 1.08; f = frame($("dnet"), -m, m, n, v => Math.abs(v) >= 1000 ? v / 1000 + "k" : v); $("dnet").innerHTML = f.g + bars(d.net, f, z => css(z > 0 ? "pos" : "neg")) + hrs(f); hit($("dnet"), f, i => `${at(i)}\n${gbp(d.net[i])}`); }
  const s = a => a.reduce((x, y) => x + y, 0), bought = s(d.qa.filter(v => v > 0)), sold = -s(d.qa.filter(v => v < 0)), moved = s(d.q2.map((v, i) => Math.abs(v - d.qa[i])));
  $("dtext").textContent = stage === 1 ? `09:15 the day before. Limit orders are fixed. ${bought.toFixed(0)} MWh was bought and ${sold.toFixed(0)} MWh sold at the auction price.`
    : stage === 2 ? `8.5 hours before each hour. The gap between system price and market index is forecast again, and ${moved.toFixed(0)} MWh is traded at the index. Dashed outlines show the auction position.`
      : `The remaining position is settled at the system price. Profit for the day: ${gbp(s(d.net))}.`;
}

function live() {
  if (!LV || !LV.latest_orders) return;
  const dt = v => new Date(v + "T12:00Z").toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }), b = LV.books, n = LV.dates.length;
  $("lvtext").textContent = `First orders for ${dt(LV.first)}, latest for ${dt(LV.latest_orders)}. ` + (n ? `${n} ${n === 1 ? "day" : "days"} settled: ${gbp(b.both.net)} for auction and revision, ${gbp(b.auction.net)} for the auction alone, ${gbp(b.flat.net)} with every position closed before settlement.` + (LV.missed.length ? ` ${LV.missed.length} missed and counted as zero.` : "") + (n < 90 ? " This is too short to judge." : "") : "A day is settled about two days after delivery.");
  $("lvbox").hidden = n < 2;
  if (n < 2) return;
  const cum = a => { let s = 0; return [0, ...a.map(v => s += v)]; }, C = ["both", "auction", "flat"].map(k => cum(b[k].daily)), all = C.flat(), svg = $("lv"), pad = Math.max(100, (Math.max(...all) - Math.min(...all)) * .05);
  const f = frame(svg, Math.min(...all) - pad, Math.max(...all) + pad, n, v => gbp(v), 66), step = Math.max(1, Math.ceil(n / Math.max(2, Math.floor(f.W / 130))));
  const lab = LV.dates.map((v, i) => i % step ? "" : `<text x="${f.x(i + 1)}" y="${f.H - 4}" text-anchor="middle">${new Date(v + "T12:00Z").toLocaleDateString("en-GB", { day: "numeric", month: "short" })}</text>`).join("");
  svg.innerHTML = f.g + line(C[2], f, "c") + line(C[1], f, "b") + line(C[0], f, "a") + lab;
  svg.onpointermove = e => { const i = Math.max(1, Math.min(n, Math.round((e.clientX - svg.getBoundingClientRect().left - f.L) / (f.W - f.L - f.R) * n))); show(e, `${dt(LV.dates[i - 1])}\nBoth ${gbp(C[0][i])}\nAuction ${gbp(C[1][i])}\nClosed ${gbp(C[2][i])}`); };
  svg.onpointerleave = hide;
}

function size() {
  const R = S.score.size.filter(r => r.period === "test"), i = +$("mw").value, r = R[i], svg = $("size");
  $("mwv").textContent = r.mw + " MW";
  $("sizek").innerHTML = [[gbp(r.per_year), "profit a year"], [r.sharpe, "Sharpe ratio"], [gbp(r.drawdown), "largest fall"], [gbp(r.worst), "worst day"]].map(x => `<div><b>${x[0]}</b>${x[1]}</div>`).join("");
  const f = frame(svg, 0, 200000, R.length, k), w = Math.min(70, (f.x(1) - f.x(0)) * .7);
  svg.innerHTML = f.g + R.map((q, j) => `<rect x="${f.x(j + .5) - w / 2}" width="${w}" y="${f.y(q.per_year)}" height="${f.y(0) - f.y(q.per_year)}" rx="4" fill="${css("b")}" opacity="${j === i ? 1 : .4}"/><text x="${f.x(j + .5)}" y="${f.H - 4}" text-anchor="middle">${q.mw}</text>`).join("");
  svg.onpointermove = e => { const j = Math.floor((e.clientX - svg.getBoundingClientRect().left - f.L) / (f.W - f.L - f.R) * R.length); if (R[j]) show(e, `${R[j].mw} MW\n${gbp(R[j].per_year)} a year\nSharpe ${R[j].sharpe}`); };
  svg.onpointerleave = hide;
}

function fixed() {
  const b = S.score.lines.both, a = S.score.lines.auction, o = S.older, K = S.score.book, B = S.beside;
  $("kpis").innerHTML = [[b.sharpe, `Sharpe ratio, 2025 to 2026 (t ${b.t})`], [gbp(b.drawdown), "largest fall, 2025 to 2026"], [o.lines.both.sharpe, "Sharpe ratio, 2017 to 2020"], ["£3/MWh", "worse fills would remove the profit"]].map(x => `<div><b>${x[0]}</b>${x[1]}</div>`).join("");
  const M = [["2025 to 2026: profit in both years, t of 2 or more, profit at double cost and without the best five days", `${gbp(b.by_year[2025])} and ${gbp(b.by_year[2026])}, t ${b.t}, ${gbp(b.double_cost)} at double cost, ${gbp(b.no_best5)} without the best five`, 1],
    ["Higher Sharpe ratio than the auction alone, 2025 to 2026", `${b.sharpe} against ${a.sharpe}. Profit was ${gbp(-S.score.two_over_one.gain)} lower`, 1],
    ["Unseen years 2017 to 2020: gain from the revision with t of 2 or more", `${gbp(o.two_over_one.gain)}, t ${o.two_over_one.t}`, 1],
    ["Higher Sharpe ratio than the present five-model book, July 2025 to November 2026", `${K.combined} against ${K.present}. The weights of the present book were chosen on these same months`, 0]];
  $("marks").tBodies[0].innerHTML = M.map(m => `<tr><td>${m[0]}</td><td>${m[1]}</td><td class="${m[2] ? "pos" : "neg"}">${m[2] ? "Met" : "Not met"}</td></tr>`).join("");
  const t = S.checks["test 2025-26"], u = S.checks["older 2017-20"];
  const N = [["combined", "As scored"], ["revision 4 h earlier", "Revision decided 4 hours earlier"], ["revision 8 h earlier", "Revision decided 8 hours earlier"], ["revision from another week", "Revision copied from the week before"], ["revision may only reduce", "Revision may only close a position"], ["always flat at settlement", "Every position closed before settlement"], ["index fill GBP 1 worse", "Within-day fill £1/MWh worse"], ["index fill GBP 2 worse", "Within-day fill £2/MWh worse"], ["index fill GBP 3 worse", "Within-day fill £3/MWh worse"]];
  $("chk").tBodies[0].innerHTML = N.map(([i, n]) => `<tr><td>${n}</td><td>${t[i].sharpe.toFixed(2)}</td><td>${u[i].sharpe.toFixed(2)}</td><td>${gbp(t[i].net)}</td></tr>`).join("");
  const c = S.choices.t_of_gain, r = S.round2, A = [["Within-day revision", c["two stages over one"], 1], ["Training on all years since 2016", r["both on all years"].t_gain, 2], ["Several lengths of history", c["memory mix"], 1], ["Weather engine, auction", c["stage 1 weather"]], ["Weather engine, revision", c["stage 2 weather"]], ["Supply stack price", c["stage 1 stack"]], ["Outage notices", c["stage 2 outages"]], ["Auction view in the revision", c["stage 2 gain from stage 1"]], ["Scaling by recent skill, 180 days", c["adapt 180"]], ["Scaling by recent skill, 365 days", c["adapt 365"]]];
  $("adds").innerHTML = A.map(([n, v, kept]) => { const w = Math.abs(v) / 4 * 36; return `<div class="row"><div>${n}${kept === 2 ? " (second version)" : kept ? " (kept)" : ""}</div><div class="tr"><i style="${v > 0 ? "left:50%" : `right:50%`};width:${w}%;background:${css(kept ? "pos" : v > 0 ? "c" : "neg")}"></i><span style="${v > 0 ? `left:calc(${50 + w}% + 6px)` : `right:calc(${50 + w}% + 6px)`}">${v.toFixed(1)}</span></div></div>`; }).join("");
  const z = (n, p, x) => `<tr><td>${n}</td><td>${p}</td><td>${gbp(x.net)}</td><td>${x.sharpe}</td><td>${gbp(x.drawdown)}</td></tr>`, p1 = "Jul 2025 to Nov 2026", p2 = "2026";
  $("bes").tBodies[0].innerHTML = z("Combined strategy, 10 MW", p1, B.combined) + z("Present five-model book", p1, B.book) + z("Both together", p1, B.sum) + z("Combined strategy, 10 MW", p2, B.trading_2026) + z("Battery, 10 MW and 20 MWh", p2, B.battery);
  $("besn").innerHTML = `<li>The two trading books have a correlation of ${B.corr_book}, so running both raises the Sharpe ratio to ${B.sum.sharpe}.</li><li>A battery earns about ${Math.round(B.battery.per_year / B.trading_2026.per_year)} times as much from the same 10 MW, before the cost of buying it. It also has physical output, so a ban on open positions by traders without assets would not apply to it in the same way. Its figure assumes that its bids do not move the ancillary markets.</li>
  <li>Second version, trained on all years since 2016: ${gbp(r["both on all years"].seen.net)} and Sharpe ${r["both on all years"].seen.sharpe} in 2025 to 2026, against ${gbp(b.net)} and ${b.sharpe}. It was better in 2022 to 2024 and no better since.</li>`;
}

Promise.all(["summary", "daily", "days"].map(n => fetch(`data/${n}.json`).then(r => r.json()))).then(([s, d, y]) => {
  S = s; D = d; DAYS = y; di = Math.max(0, y.findLastIndex(v => v.why === "among the best eight"));
  if (location.hostname.endsWith("github.io")) $("home").hidden = false; else if (!/localhost|127/.test(location.hostname)) $("home").hidden = true;
  $("day").innerHTML = y.map((v, i) => `<option value="${i}">${new Date(v.d + "T12:00Z").toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}, ${v.why}, ${gbp(v.net.reduce((a, b) => a + b, 0))}</option>`).reverse().join("");
  $("day").value = di;
  $("day").onchange = e => { di = +e.target.value; dayView(); };
  $("mw").oninput = size;
  seg("per", v => { per = v; equity(); }); seg("stage", v => { stage = +v; dayView(); });
  fixed();
  const draw = () => { equity(); dayView(); live(); size(); };
  fetch("data/live.json").then(r => r.ok ? r.json() : null).then(v => { LV = v; live(); }).catch(() => {});
  draw(); let w = innerWidth; addEventListener("resize", () => { if (innerWidth !== w) { w = innerWidth; draw(); } });
}).catch(e => { $("eqsub").textContent = "The data could not be loaded: " + e.message; });
}
