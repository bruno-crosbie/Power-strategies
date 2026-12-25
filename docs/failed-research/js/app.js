// Failed research page: results board, reasons, idea cards, cut versions and the detail dialog.
(function () {
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const LO = -4, HI = 5, X = (t) => (100 * (Math.max(LO, Math.min(HI, t)) - LO)) / (HI - LO);
  const T = (v) => (v == null ? "–" : (v <= -0.05 ? "−" : "") + Math.abs(v).toFixed(1));
  const MARKETS = ["GB", "US", "Europe", "Commodities"];
  const LONG = { GB: "Great Britain", US: "United States", Europe: "Europe", Commodities: "Commodities" };
  const STATUS = { failed: ["Failed", "cut"], near: ["Near miss", "lock"], open: ["Unproven", "lock"] };
  const MARK = { ok: "✓", fail: "✕", open: "?" }, SAY = { ok: "measured and held", fail: "failed", open: "not settled", na: "not measured on its own" };
  let R, F, U, by = {}, fM = "all", fR = "all", shown = [];

  $("theme").addEventListener("click", () => {
    const t = document.documentElement.dataset.theme === "light" ? "dark" : "light";
    document.documentElement.dataset.theme = t;
    try { localStorage.setItem("lab-theme", t); } catch (e) {}
  });

  const icon = (n) => `<svg viewBox="0 0 24 24" aria-hidden="true">${ICONS[n] || ""}</svg>`;
  const link = (s) => `<div class="lk ${s}" role="img" aria-label="${SAY[s]}">${MARK[s] ? `<i>${MARK[s]}</i>` : ""}</div>`;
  const chain = (i, big) => `<div class="chain m-${i.market} ${big ? "big" : ""}">` + i.chain.map((n, k) => (k ? link(i.links[k - 1]) : "") + `<div class="nd"><div class="ic">${icon(n[0])}</div>${esc(n[1])}</div>`).join("") + "</div>";
  const track = (i) => {
    const s = i.sel, u = i.uns;
    return `<div class="trk"><div class="z" style="left:${X(2)}%"></div><div class="base"></div><div class="g" style="left:${X(0)}%"></div>` +
      (s != null && u != null ? `<div class="ln" style="left:${Math.min(X(s), X(u))}%;width:${Math.abs(X(s) - X(u))}%"></div>` : "") +
      (s != null ? `<div class="dot sel" style="left:${X(s)}%"></div>` : "") + (u != null ? `<div class="dot ${i.status === "failed" ? "" : "open"}" style="left:${X(u)}%"></div>` : "") + "</div>";
  };
  const axis = () => `<div class="axis">${[-4, -2, 0, 2, 4].map((v) => `<span style="left:${X(v)}%">${T(v).replace(".0", "")}</span>`).join("")}</div>`;
  const tag = (i) => `<span class="tag ${STATUS[i.status][1]}">${STATUS[i.status][0]}</span>`;

  const REASONS = () => R.reasons.filter((r) => r.id !== "open"); // the two unsettled ideas have their own section

  function board() {
    $("board").innerHTML = [...MARKETS, "open"].map((m) => {
      const L = R.ideas.filter((i) => (m === "open" ? i.status !== "failed" : i.market === m && i.status === "failed") && i.uns != null).sort((a, b) => b.uns - a.uns);
      return L.length ? `<div class="b-h">${m === "open" ? "Not settled" : LONG[m]}</div>` + L.map((i) => `<button class="row" data-id="${i.id}" aria-label="${esc(i.name)}: t ${T(i.sel)} in selection, ${T(i.uns)} on unseen data"><span class="nm">${esc(i.name)}</span>${track(i)}<span class="vals">${T(i.sel)} → <b>${T(i.uns)}</b></span></button>`).join("") : "";
    }).join("") + `<div class="ax"><span></span>${axis()}<span>t-statistic</span></div>`;
  }

  function why() {
    $("mk-legend").innerHTML = MARKETS.map((m) => `<span class="m-${m}"><i style="background:var(--mk)"></i>${LONG[m]}</span>`).join("");
    $("why").innerHTML = REASONS().map((r) => {
      const L = R.ideas.filter((i) => i.reason === r.id).sort((a, b) => MARKETS.indexOf(a.market) - MARKETS.indexOf(b.market));
      return `<div class="why"><div><button class="linkbtn n" data-reason="${r.id}">${r.name}</button><div class="x">${r.text}</div></div><div class="sqs">${L.map((i) => `<button class="sq m-${i.market}" data-id="${i.id}" data-tip="${esc(i.name)}" aria-label="${esc(i.name)}"></button>`).join("")}</div><div class="c">${L.length}</div></div>`;
    }).join("");
  }

  function filters() {
    const chip = (k, v, name, n) => `<button class="chip ${(k === "m" ? fM : fR) === v ? "on" : ""}" aria-pressed="${(k === "m" ? fM : fR) === v}" data-${k}="${v}">${name}<b>${n}</b></button>`;
    const nM = (m) => F.filter((i) => (m === "all" || i.market === m) && (fR === "all" || i.reason === fR)).length;
    const nR = (r) => F.filter((i) => (r === "all" || i.reason === r) && (fM === "all" || i.market === fM)).length;
    $("f-market").innerHTML = chip("m", "all", "All markets", nM("all")) + MARKETS.map((m) => chip("m", m, LONG[m], nM(m))).join("");
    $("f-reason").innerHTML = chip("r", "all", "All reasons", nR("all")) + REASONS().map((r) => chip("r", r.id, r.name, nR(r.id))).join("");
    shown = F.filter((i) => (fM === "all" || i.market === fM) && (fR === "all" || i.reason === fR));
    $("cards").innerHTML = shown.map(card).join("") || `<p class="muted">No idea matches both filters.</p>`;
  }
  const card = (i) => `<button class="idea m-${i.market}" data-id="${i.id}"><span class="h"><span><span class="name">${esc(i.name)}</span><span class="mkt">${LONG[i.market]}</span></span>${tag(i)}</span>${chain(i)}<span class="res">${esc(i.result)}</span><span class="foot"><span class="cap"><span>Selection to unseen, t</span><b>${T(i.sel)} → ${T(i.uns)}</b></span>${track(i)}</span></button>`;

  // ------------------------------------------------------------ cut versions
  const gbp = (v) => (v < 0 ? "−£" : "£") + (Math.abs(v) >= 1e6 ? (Math.abs(v) / 1e6).toFixed(1) + "m" : Math.abs(v) >= 1000 ? Math.round(Math.abs(v) / 1000) + "k" : Math.round(Math.abs(v)));
  function bar(v, lo, hi) {
    const pad = 24, w = 100 - 2 * pad, x = (q) => pad + (w * (q - lo)) / (hi - lo || 1), z = x(0), e = x(v);
    return `<div class="dv"><div class="zero" style="left:${z}%"></div>${v ? `<div class="br ${v < 0 ? "n" : "p"}" style="left:${Math.min(z, e)}%;width:${Math.abs(e - z)}%"></div>` : ""}<span class="v" style="${v < 0 || (!v && z > 70) ? `right:calc(${100 - e}% + 6px)` : `left:calc(${e}% + 6px)`}">${v ? gbp(v) : "no trades"}</span></div>`;
  }
  function fams() {
    $("fams").innerHTML = R.families.map((f) => {
      const rng = (k) => [Math.min(0, ...f.rows.map((r) => r[k])), Math.max(0, ...f.rows.map((r) => r[k]))];
      const [a0, a1] = rng("a"), [b0, b1] = rng("b");
      return `<div class="card fam"><div class="card-h"><span class="t">${f.name}</span><a class="s" href="${f.link}">Strategy page →</a></div><p>${esc(f.text)}</p><div class="hd"><span>Version</span><span>${f.cols[0]}</span><span>${f.cols[1]}</span></div>` +
        [...f.rows].sort((x, y) => y.b - x.b).map((r) => `<details><summary><span>${esc(r.name)}</span>${bar(r.a, a0, a1)}${bar(r.b, b0, b1)}</summary><p>${esc(r.idea)}${/\.$/.test(r.idea) ? "" : "."} <b>${esc(r.why)}${/\.$/.test(r.why) ? "" : "."}</b></p></details>`).join("") + "</div>";
    }).join("");
  }

  // ------------------------------------------------------------ charts in the detail dialog
  const nice = (lo, hi) => { const raw = (hi - lo) / 4 || 1, m = 10 ** Math.floor(Math.log10(raw)), n = raw / m, s = (n < 1.5 ? 1 : n < 3 ? 2 : n < 7 ? 5 : 10) * m, o = []; for (let v = Math.ceil(lo / s - 1e-9) * s; v <= hi + 1e-9; v += s) o.push(Math.abs(v) < s / 1e6 ? 0 : v); return o; };
  const num = (v, u) => { const a = Math.abs(v), s = a >= 1000 ? (a / 1000).toFixed(a >= 1e4 || a % 1000 === 0 ? 0 : 1) + "k" : +a.toFixed(a < 10 ? 2 : 1) + ""; return (v < 0 ? "−" : "") + (/^[£$€]/.test(u) ? u[0] : "") + s + (u === "%" ? "%" : ""); };
  let W = 760; // chart width in SVG units, narrower on phones so that labels stay readable
  function pathChart(p) {
    const H = 230, L = 58, B = 26, pt = p.points.map(([d, v]) => [Date.parse(d), v]);
    let lo = Math.min(0, ...pt.map((q) => q[1])), hi = Math.max(0, ...pt.map((q) => q[1])); const m = (hi - lo) * 0.08; lo -= m; hi += m;
    const t0 = pt[0][0], t1 = pt[pt.length - 1][0], x = (t) => L + ((W - L - 12) * (t - t0)) / (t1 - t0), y = (v) => 8 + ((H - B - 8) * (hi - v)) / (hi - lo);
    const yrs = []; for (let yy = new Date(t0).getUTCFullYear(); yy <= 2027; yy++) for (const mo of [0, 6]) { const t = Date.UTC(yy, mo, 1); if (t >= t0 && t <= t1) yrs.push([t, (mo ? "Jul " : "Jan ") + yy]); }
    const step = Math.ceil(yrs.length / (W < 500 ? 4 : 6));
    return `<h3>${p.label}</h3><svg class="ch" viewBox="0 0 ${W} ${H}" role="img" aria-label="${p.label}, final value ${num(pt[pt.length - 1][1], p.unit)}" data-path>` +
      nice(lo, hi).map((v) => `<line x1="${L}" x2="${W - 12}" y1="${y(v)}" y2="${y(v)}" stroke="var(${v ? "--grid" : "--axis"})"/><text x="${L - 8}" y="${y(v) + 4}" text-anchor="end">${num(v, p.unit)}</text>`).join("") +
      yrs.filter((_, k) => k % step === 0).map(([t, s]) => `<text x="${Math.max(L + 24, Math.min(W - 40, x(t)))}" y="${H - 6}" text-anchor="middle">${s}</text>`).join("") +
      `<polyline fill="none" stroke="var(--s1)" stroke-width="2" stroke-linejoin="round" points="${pt.map((q) => x(q[0]).toFixed(1) + "," + y(q[1]).toFixed(1)).join(" ")}"/><line class="cx" y1="8" y2="${H - B}" stroke="var(--axis)" visibility="hidden"/><circle class="cd" r="4" fill="var(--s1)" stroke="var(--panel)" stroke-width="2" visibility="hidden"/></svg>`;
  }
  function barsChart(b) {
    const k = Object.keys(b.values), v = Object.values(b.values), H = 200, L = 58; let lo = Math.min(0, ...v), hi = Math.max(0, ...v); const m = (hi - lo) * 0.13; if (lo < 0) lo -= m; if (hi > 0) hi += m;
    const s = (W - L - 12) / k.length, every = Math.ceil(34 / s), w = Math.min(54, s * 0.62), y = (q) => 6 + ((H - 32) * (hi - q)) / (hi - lo);
    return `<h3>${b.label || "Profit by year, after costs"}</h3><svg class="ch" viewBox="0 0 ${W} ${H}" role="img" aria-label="${k.map((q, i) => q + " " + num(v[i], b.unit)).join(", ")}">` +
      `<line x1="${L}" x2="${W - 12}" y1="${y(0)}" y2="${y(0)}" stroke="var(--axis)"/>` +
      k.map((q, i) => { const cx = L + s * (i + 0.5), sel = b.split && q < b.split, h = Math.max(2, Math.abs(y(v[i]) - y(0))), top = v[i] >= 0 ? y(0) - h : y(0);
        return `<rect x="${cx - w / 2}" y="${top}" width="${w}" height="${h}" rx="3" fill="var(${sel ? "--faint" : "--s1"})"/>${every > 1 ? "" : `<text class="v" x="${cx}" y="${v[i] >= 0 ? top - 5 : top + h + 13}" text-anchor="middle">${num(v[i], b.unit)}</text>`}${i % every ? "" : `<text x="${cx}" y="${H - 4}" text-anchor="middle">${q}</text>`}`; }).join("") + "</svg>" +
      (b.split ? `<div class="legend"><span><i style="background:var(--faint)"></i>Selection period</span><span><i style="background:var(--s1)"></i>Unseen data</span></div>` : "");
  }
  function versionChart(i) {
    const n = i.versions.length, best = i.chosen, ord = i.versions.map((t, k) => [t, k]).sort((a, b) => a[0] - b[0]), cols = [];
    const H = 84, x = (t) => 14 + ((W - 28) * X(t)) / 100, dots = ord.map(([t, k]) => { let r = 0; while (cols[r] != null && x(t) - cols[r] < 14) r++; cols[r] = x(t); return [t, k, r]; });
    const hh = H + Math.max(0, cols.length - 3) * 13, y = (r) => hh - 32 - r * 13;
    return `<h3>${n} versions compared before the unseen test</h3><svg class="ch" viewBox="0 0 ${W} ${hh}" role="img" aria-label="t-statistics of ${n} versions">` +
      `<rect x="${x(2)}" y="0" width="${W - 14 - x(2)}" height="${hh - 20}" fill="var(--pos)" opacity=".11"/><line x1="14" x2="${W - 14}" y1="${hh - 20}" y2="${hh - 20}" stroke="var(--grid)"/><line x1="${x(0)}" x2="${x(0)}" y1="0" y2="${hh - 20}" stroke="var(--axis)"/>` +
      [-4, -2, 0, 2, 4].map((v) => `<text x="${x(v)}" y="${hh - 4}" text-anchor="middle">${T(v).replace(".0", "")}</text>`).join("") +
      dots.map(([t, k, r]) => `<circle cx="${x(t)}" cy="${y(r)}" r="5.5" fill="var(${k === best ? "--s2" : "--faint"})" data-tip="t ${T(t)}${k === best ? ", chosen version" : ""}"/>`).join("") + "</svg>" +
      (best != null ? `<div class="legend"><span><i class="d" style="background:var(--s2);border-color:var(--s2)"></i>Chosen for the unseen test</span><span><i class="d" style="background:var(--faint);border-color:var(--faint)"></i>Other versions</span><span>Scale: t-statistic in the selection period</span></div>` : `<div class="legend"><span>Scale: t-statistic of the forecast gain in 2025</span></div>`);
  }

  function open(id, push) {
    const i = by[id]; if (!i) return;
    W = innerWidth < 700 ? 340 : 760;
    const L = i.status !== "failed" ? U : shown.some((q) => q.id === id) ? shown : F, k = L.findIndex((q) => q.id === id), rs = R.reasons.find((r) => r.id === i.reason);
    $("dlg-in").innerHTML = `<div class="dh m-${i.market}"><div><h2 id="dlg-t">${esc(i.name)}</h2><div class="mkt">${LONG[i.market]} · ${rs.name}</div></div><div class="btns">${tag(i)}<button class="iconbtn" data-close aria-label="Close">✕</button></div></div><p class="claim">${esc(i.claim)}</p>${chain(i, true)}
      <h3>Result</h3><p>${esc(i.result)}</p><div class="scroll" style="margin-top:10px"><table class="cmp"><thead><tr><th></th><th>Selection period</th><th>Unseen data</th></tr></thead><tbody><tr><th>Period</th><td>${esc(i.periods[0])}</td><td>${esc(i.periods[1])}</td></tr><tr><th>Result</th><td class="num">${esc(i.profit[0] || "–")}</td><td class="num">${esc(i.profit[1] || "–")}</td></tr><tr><th>t-statistic</th><td class="num">${T(i.sel)}</td><td class="num"><b>${T(i.uns)}</b></td></tr><tr><th>Pass mark</th><td colspan="2">${esc(i.passmark)}</td></tr></tbody></table></div>
      ${i.path ? pathChart(i.path) : ""}${i.years ? barsChart(i.years) : ""}${i.versions && i.versions.length > 1 ? versionChart(i) : ""}<h3>Learnt</h3><p>${esc(i.learnt)}</p>
      <div class="dnav"><div class="btns"><button class="btn small" data-id="${L[(k + L.length - 1) % L.length].id}">‹ Previous</button><button class="btn small" data-id="${L[(k + 1) % L.length].id}">Next ›</button></div><a href="${i.link}">Rules and code on GitHub →</a></div>`;
    if (!$("dlg").open) $("dlg").showModal();
    $("dlg").scrollTop = 0; hide();
    history.replaceState(null, "", "#idea-" + id);
  }
  $("dlg").addEventListener("close", () => history.replaceState(null, "", "#ideas"));

  // ------------------------------------------------------------ tooltip
  const tip = Object.assign(document.createElement("div"), { className: "tip" });
  const hide = () => { tip.style.opacity = 0; };
  function say(html, e) {
    ($("dlg").open ? $("dlg") : document.body).appendChild(tip); tip.innerHTML = html; tip.style.opacity = 1;
    tip.style.left = Math.min(innerWidth - tip.offsetWidth - 8, e.clientX + 12) + "px"; tip.style.top = Math.max(8, e.clientY - tip.offsetHeight - 10) + "px";
  }
  document.addEventListener("pointermove", (e) => {
    const t = e.target.closest("[data-tip]"); if (t) return say(esc(t.dataset.tip), e);
    const s = e.target.closest("svg[data-path]"), mk = document.querySelector("svg[data-path]");
    if (!s) { hide(); if (mk) mk.querySelectorAll(".cx,.cd").forEach((q) => q.setAttribute("visibility", "hidden")); return; }
    const p = by[location.hash.slice(6)].path, r = s.getBoundingClientRect(), px = ((e.clientX - r.left) / r.width) * W, c = s.querySelector("polyline").points;
    let b = 0; for (let k = 1; k < c.length; k++) if (Math.abs(c[k].x - px) < Math.abs(c[b].x - px)) b = k;
    const cx = s.querySelector(".cx"), cd = s.querySelector(".cd");
    cx.setAttribute("x1", c[b].x); cx.setAttribute("x2", c[b].x); cd.setAttribute("cx", c[b].x); cd.setAttribute("cy", c[b].y); [cx, cd].forEach((q) => q.setAttribute("visibility", "visible"));
    say(`${new Date(p.points[b][0]).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" })}<br><b>${num(p.points[b][1], p.unit)}</b>`, e);
  });

  document.addEventListener("click", (e) => {
    if (e.target === $("dlg") || e.target.closest("[data-close]")) return $("dlg").close();
    const t = e.target.closest("[data-id],[data-m],[data-r],[data-reason]"); if (!t) return;
    if (t.dataset.id) return open(t.dataset.id);
    if (t.dataset.reason) { fR = t.dataset.reason; fM = "all"; filters(); return $("ideas").scrollIntoView(); }
    if (t.dataset.m) fM = t.dataset.m; else fR = t.dataset.r;
    filters();
  });

  fetch("data/research.json").then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); }).then((d) => {
    R = d; F = d.ideas.filter((i) => i.status === "failed"); U = d.ideas.filter((i) => i.status !== "failed"); d.ideas.forEach((i) => (by[i.id] = i));
    const s = d.stats;
    $("lede").textContent = `${s.ideas - s.unsettled} trading ideas that failed, with the reason for each. Another ${s.unsettled} are not settled and are shown separately. A further ${s.cut} versions were cut while the main strategies were being built.`;
    $("kpis").innerHTML = [["Ideas tested", s.ideas, "four market groups"], ["Failed", s.ideas - s.unsettled, "rejected"], ["Not settled", s.unsettled, "need new prices"], ["Strong in selection", s.strong, "t of 1.5 or more"], ["Still above 2", `${s.strong_held} of ${s.strong}`, "on unseen data"]].map(([l, v, x]) => `<div class="kpi"><div class="l">${l}</div><div class="v">${v}</div><div class="d">${x}</div></div>`).join("");
    $("key").innerHTML = [["ok", "Measured and held"], ["fail", "Step that failed"], ["open", "Not settled"], ["na", "Not measured on its own"]].map(([k, t]) => `<span>${link(k)}${t}</span>`).join("");
    $("less").innerHTML = d.lessons.map(([a, b]) => `<div class="card"><b>${esc(a)}</b><p>${esc(b)}</p></div>`).join("");
    $("upd").textContent = d.updated;
    board(); why(); filters(); fams(); $("open-cards").innerHTML = U.map(card).join("");
    if (location.hash.startsWith("#idea-")) open(location.hash.slice(6));
    else if (location.hash.length > 1) document.getElementById(location.hash.slice(1))?.scrollIntoView();
  }).catch((e) => { $("lede").textContent = "The results file could not be loaded."; console.error(e); });
})();
