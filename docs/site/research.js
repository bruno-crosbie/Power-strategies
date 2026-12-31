// Charts and tables of the short research pages.
const R = (() => {
  const $ = i => document.getElementById(i), esc = s => String(s).replace(/[&<>"']/g, c => "&#" + c.charCodeAt(0) + ";");
  const sg = (v, d = 1) => (v < 0 ? "−" : "+") + Math.abs(v).toFixed(d);
  const tip = document.createElement("div"); tip.id = "tip"; document.body.append(tip);
  const show = (e, h) => { tip.innerHTML = h; tip.style.display = "block"; tip.style.left = Math.max(6, Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8)) + "px"; tip.style.top = (e.clientY + 16 + tip.offsetHeight > innerHeight ? e.clientY - tip.offsetHeight - 10 : e.clientY + 16) + "px"; };
  const hide = () => { tip.style.display = "none"; };
  const redraw = []; let w0 = innerWidth;
  const draw = f => { f(); redraw.push(f); };
  addEventListener("resize", () => { if (innerWidth !== w0) { w0 = innerWidth; hide(); redraw.forEach(f => f()); } });
  const svg = (id, h, body) => { const s = $(id); s.setAttribute("height", h); s.innerHTML = body; return s; };
  function hover(s) { s.onpointermove = e => { const t = e.target.closest("[data-t]"); t ? show(e, t.dataset.t) : hide(); }; s.onpointerleave = hide; }

  // one row per rule, one mark per trade
  const dots = (id, rows, unit = "%") => draw(() => {
    const W = $(id).clientWidth, nar = W < 620, L = nar ? 8 : 250, H = nar ? 62 : 46, top = 6;
    const all = rows.flatMap(r => r.dots.map(d => d.v)), step = [5, 10, 20, 50, 100].find(q => (Math.max(...all) - Math.min(...all)) / q <= (nar ? 5 : 9)) || 100;
    const a = Math.floor(Math.min(0, ...all) / step) * step, b = Math.ceil(Math.max(...all) / step) * step, x = v => L + 8 + (v - a) / (b - a) * (W - L - 20);
    let h = ""; for (let v = a; v <= b; v += step) h += `<path d="M${x(v)} ${top}V${top + rows.length * H}" stroke="var(${v ? "--grid" : "--axis"})"/><text x="${x(v)}" y="${top + rows.length * H + 16}" text-anchor="middle">${v}${unit}</text>`;
    rows.forEach((r, i) => { const y = top + i * H + (nar ? 40 : H / 2);
      h += `<text class="n" x="${nar ? 0 : 0}" y="${nar ? y - 22 : y + 4}">${esc(r.name)}</text>`;
      h += r.dots.map(d => `<circle cx="${x(d.v).toFixed(1)}" cy="${y}" r="5.5" stroke-width="2" stroke="${d.u ? "var(--panel)" : "var(--s1)"}" fill="${d.u ? "var(--s2)" : "var(--panel)"}" data-t="${esc(`<b>${sg(d.v)}${unit}</b><br>${esc(d.l)}`)}"/>`).join(""); });
    hover(svg(id, top + rows.length * H + 24, h));
  });

  // horizontal bars around zero
  const bars = (id, rows, o = {}) => draw(() => {
    const W = $(id).clientWidth, nar = W < 560, L = nar ? 0 : o.left || 230, H = nar ? 46 : 32, v = rows.map(r => r.v), a = Math.min(0, ...v, o.mark ?? 0), b = Math.max(0, ...v, o.mark ?? 0), pad = 46;
    const x = q => L + (a < 0 ? pad : 4) + (q - a) / (b - a) * (W - L - pad - (a < 0 ? pad : 4));
    let h = o.mark ? `<path d="M${x(o.mark)} 0V${rows.length * H}" stroke="var(--muted)" stroke-dasharray="4 4"/><text x="${x(o.mark)}" y="${rows.length * H + 15}" text-anchor="middle">${esc(o.markLabel)}</text>` : "";
    rows.forEach((r, i) => { const y = i * H + (nar ? 20 : 7), p = x(Math.min(0, r.v)), w = Math.max(2, Math.abs(x(r.v) - x(0)));
      h += `<text class="n" x="0" y="${nar ? y - 6 : y + 14}">${esc(r.name)}</text><rect x="${p}" y="${y}" width="${w}" height="17" rx="4" fill="${r.on ? "var(--s2)" : "var(--s1)"}" data-t="${esc(r.tip || `<b>${esc(r.name)}</b><br>${r.l}`)}"/><text x="${r.v < 0 ? p - 6 : p + w + 6}" y="${y + 13}" text-anchor="${r.v < 0 ? "end" : "start"}">${esc(r.l)}</text>`; });
    h += `<path d="M${x(0)} 0V${rows.length * H}" stroke="var(--axis)"/>`;
    hover(svg(id, rows.length * H + (o.mark ? 20 : 2), h));
  });

  // cumulative lines with a crosshair
  const lines = (id, dates, series, unit = "%") => draw(() => {
    const s = $(id), W = s.clientWidth, H = 300, L = 40, B = 24, T = dates.map(d => +new Date(d)), all = series.flatMap(q => q.v), step = [10, 20, 50].find(q => (Math.max(...all) - Math.min(...all)) / q <= 7);
    const a = Math.floor(Math.min(0, ...all) / step) * step, b = Math.ceil(Math.max(...all) / step) * step, x = t => L + (t - T[0]) / (T.at(-1) - T[0]) * (W - L - 12), y = v => 8 + (b - v) / (b - a) * (H - B - 8);
    let h = ""; for (let v = a; v <= b; v += step) h += `<path d="M${L} ${y(v)}H${W - 12}" stroke="var(${v ? "--grid" : "--axis"})"/><text x="${L - 8}" y="${y(v) + 4}" text-anchor="end">${v}${unit}</text>`;
    const y0 = +dates[0].slice(0, 4), y1 = +dates.at(-1).slice(0, 4), k = W < 560 ? 3 : 1;
    for (let q = y0 + 1; q <= y1; q += k) h += `<text x="${x(+new Date(q + "-01-01"))}" y="${H - 6}" text-anchor="middle">${q}</text>`;
    h += series.map(q => `<path fill="none" stroke="var(${q.c})" stroke-width="2" stroke-linejoin="round" d="M${q.v.map((v, i) => x(T[i]).toFixed(1) + " " + y(v).toFixed(1)).join("L")}"/>`).join("") + `<path class="x" stroke="var(--axis)"/>`;
    svg(id, H, h); const c = s.querySelector(".x");
    s.onpointermove = e => { const px = e.clientX - s.getBoundingClientRect().left, t = T[0] + (px - L) / (W - L - 12) * (T.at(-1) - T[0]); let i = T.findIndex(q => q >= t); if (i < 0) i = T.length - 1;
      c.setAttribute("d", `M${x(T[i])} 8V${H - B}`); show(e, `<b>${dates[i]}</b><br>` + series.map(q => `${esc(q.name)}: ${sg(q.v[i])}${unit}`).join("<br>")); };
    s.onpointerleave = () => { hide(); c.removeAttribute("d"); };
  });

  const table = (id, head, rows) => { $(id).innerHTML = `<thead><tr>${head.map(h => `<th>${esc(h)}</th>`).join("")}</tr></thead><tbody>${rows.map(r => `<tr>${r.map(c => typeof c === "object" ? `<td class="txt">${c.h}</td>` : `<td>${esc(c)}</td>`).join("")}</tr>`).join("")}</tbody>`; };
  const events = (id, ev, kind) => table(id, ["Date", "Place", "Event", "Type", "Date checked"], ev.map(e => [e.d, e.r, { h: /^https:\/\//.test(e.s || "") ? `<a href="${esc(e.s)}">${esc(e.e)}</a>` : esc(e.e) }, { h: esc(kind[e.k] || e.k) }, e.c]));
  const load = async (f, go) => { try { const r = await fetch(f); if (!r.ok) throw 0; go(await r.json()); } catch (e) { console.error(e); const p = document.createElement("p"); p.className = "callout warn"; p.textContent = "The results file could not be loaded. Reload the page to try again."; document.querySelector("main").prepend(p); } };
  $("theme")?.addEventListener("click", () => { const r = document.documentElement, t = r.dataset.theme === "light" ? "dark" : "light"; r.dataset.theme = t; try { localStorage.setItem("lab-theme", t); } catch (e) {} });
  return { $, esc, sg, dots, bars, lines, table, events, load };
})();
