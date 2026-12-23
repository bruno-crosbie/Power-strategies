// Screen of the GB power terminal. The referee, market maker and trader run in engine.js; this file replays their events.
(function () {
  const $ = (id) => document.getElementById(id), C = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const COL = Object.fromEntries(["amber", "text", "dim", "up", "dn", "cy", "mg", "yl", "line", "panel"].map((k) => [k, C("--" + k)]));
  const DAY = 864e5, WARM = 45;                                     // days played before the chosen date, so charts start full
  const PROD = { DAB: "DA", DAP: "DAP", WEB: "WE", W1B: "W1", W1P: "W1P", W2B: "W2", M1B: "M1" }, KEEP = "gb-power-terminal-orders";
  let raw, LV, files = {}, live = false, PAY, B, CV, NW, T0, S, V, sel = "W1B", view = "chart", tf = 1, models = false, playing = true, speed = 1, lots = 1, start, bars = 110, pan = 0, hover = null, queue = [], acc = 0, last = 0, dirty = true, ended = false;

  // ------------------------------------------------------------------ helpers
  function dec(p) { const s = atob(p.data), b = new Uint8Array(s.length); for (let i = 0; i < s.length; i++) b[i] = s.charCodeAt(i); const q = p.type === "i4" ? new Int32Array(b.buffer) : new Int16Array(b.buffer), miss = p.type === "i4" ? -2147483648 : -32768, inv = Math.round(1 / p.scale); return Float64Array.from(q, (v) => (v === miss ? NaN : v / inv)); }
  const date = (d) => new Date(T0 + d * DAY), fmtD = (d, o = { day: "numeric", month: "short" }) => date(d).toLocaleDateString("en-GB", { ...o, timeZone: "UTC" });
  const ord = (s) => Math.round((Date.parse(s + "T00:00Z") - T0) / DAY), hh = (h) => String(h).padStart(2, "0");
  const px = (v) => (v < 0 ? "−" : "") + Math.abs(v).toFixed(2), sg = (v, n = 2) => (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v).toFixed(n), cls = (v) => (v > 0 ? "up" : v < 0 ? "dn" : "dim");
  const gbp = (v) => (v < 0 ? "−£" : "£") + Math.round(Math.abs(v)).toLocaleString("en-GB"), k = (v) => (v < 0 ? "−£" : "£") + (Math.abs(v) >= 1e6 ? (Math.abs(v) / 1e6).toFixed(2) + "m" : Math.abs(v) >= 1e3 ? Math.round(Math.abs(v) / 1e3) + "k" : Math.round(Math.abs(v)));
  // options are filed under ten fixed slots: "O0" to "O4" calls, "O5" to "O9" puts, lowest strike first
  const isO = (k) => k[0] === "O", rule = (k) => B.rules.products[isO(k) ? "OPT" : k], num = (v) => (v < 0 ? "−" : "") + Math.abs(v), contract = (k) => { if (V.book[k]) return V.book[k].c; const L = V.bar[k]; return L && L.length ? L[L.length - 1].k : null; };
  const code = (k, c = contract(k)) => (!isO(k) ? PROD[k] : c == null ? "OPT" : `${B.kind[c] > 0 ? "C" : "P"} ${num(B.strike[c])}`), long = (k) => (isO(k) ? (+k[1] < 5 ? "Call on week ahead" : "Put on week ahead") : B.names[k]);
  const label = (c) => { const a = ord(B.start[c]), b = ord(B.end[c]); return a === b ? fmtD(a, { weekday: "short", day: "numeric", month: "short" }) : date(a).getUTCMonth() === date(b).getUTCMonth() ? `${date(a).getUTCDate()}–${fmtD(b)}` : `${fmtD(a)} – ${fmtD(b)}`; };
  const WHO = ["Customer", "Trader", "You"], WC = ["dim", "amber", "cy"];

  // ------------------------------------------------------------------ session
  function reset(day) {
    start = Math.max(WARM, Math.min(B.days - 3, day)); const from = (start - WARM) * 11; let i0 = 0; while (B.clock[i0] < from) i0++;
    S = new Desk.Sim(B, B.rules, new Desk.Maker(B.makerP), new Desk.Trader(B.traderP), 1, i0); S.log = [];
    V = { bar: {}, book: {}, last: {}, tape: [], pnl: [], clock: from, news: 0, msgs: [], orders: live ? orders() : [] }; for (const p of B.keys) V.bar[p] = []; queue = []; ended = false; pan = 0;
    while (S.i < S.N && B.clock[S.i] < start * 11) hour(true);
    S.done[1] += B.rules.pot - S.account(1)[0];                     // the trader keeps its positions and starts with a full pot, like the person at the screen
    S.trades = 0; dirty = true; if (!live) $("date").value = date(start).toISOString().slice(0, 10); say("");
  }
  // plays one hour; events are shown at once or spread over the hour
  function hour(now) {
    if (!S.step()) { ended = true; return false; }
    const ev = S.log; S.log = []; const c = S.clock; if (live) replayOrders(c, ev);
    ev.forEach((e, n) => { e.clock = c; e.m = Math.floor((n / Math.max(1, ev.length)) * 58); });
    queue.push({ tick: c }, ...ev, { end: c }); if (now) flush(); return true;
  }
  function flush() { while (queue.length) show(queue.shift()); }
  function show(e) {
    dirty = true;
    if (e.tick != null) { V.clock = e.tick; V.min = 0; return news(); }
    if (e.end != null) { const a = S.account(2)[0] - B.rules.pot, t = S.account(1)[0] - B.rules.pot; let m = S.total.maker; for (const c of S.live) m += S.cm[c] + S.inv[c] * S.mark[c] * B.hours[c]; for (const p in V.book) if (!S.book[V.book[p].c]) delete V.book[p]; V.pnl.push({ x: e.end, maker: m, trader: t, you: a }); return; }
    const p = B.key[e.c], L = V.bar[p]; V.min = e.m;
    if (e.kind === "settle") { for (let i = L.length - 1; i >= 0; i--) if (L[i].k === e.c) { L[i].settle = e.price; break; } if (e.had[2]) say(`${code(p, e.c)} ${label(e.c)} settled at ${px(e.price)}: ${gbp(e.you)}`); if (!isO(p) || e.had[2]) V.msgs.unshift({ t: e.clock * 60, h: `<b class="am">${code(p, e.c)}</b> ${label(e.c).replace(/^[A-Z][a-z]{2} /, "")} settled <b class="am">${px(e.price)}</b>` }); return; }
    let b = L[L.length - 1];
    if (!b || b.x !== e.clock || b.k !== e.c) { const o = b && b.k === e.c ? b.c : e.mid; b = { x: e.clock, k: e.c, o, h: Math.max(o, e.mid), l: Math.min(o, e.mid), c: e.mid, v: 0, tr: [] }; L.push(b); }
    if (e.kind === "quote") { b.fair = e.fair; b.view = e.view; }
    V.last[e.c] = e.mid; b.c = e.mid; b.h = Math.max(b.h, e.mid); b.l = Math.min(b.l, e.mid); V.book[p] = { c: e.c, bids: e.bids, offers: e.offers, mid: e.mid, hot: performance.now() };
    if (e.kind === "trade") { b.v += e.mw; b.h = Math.max(b.h, e.price); b.l = Math.min(b.l, e.price); b.tr.push(e); V.tape.unshift({ ...e, p }); if (V.tape.length > 400) V.tape.pop(); }
  }
  function news() {
    const now = V.clock * 60, clockMin = (Math.floor(V.clock / 11) * 24 + 7 + (V.clock % 11)) * 60;
    if (!V.news) { let a = 0; while (a < NW.t.length && NW.t[a] < clockMin - 1440) a++; V.news = a; }
    for (; V.news < NW.t.length && NW.t[V.news] <= clockMin; V.news++) { const i = V.news, h = NW.h[i]; V.msgs.unshift({ m: NW.t[i], h: `<b>${NW.unit[i].replace(/[<&]/g, "")}</b> ${NW.fuel[i].replace("Fossil ", "").toLowerCase()} <b class="dn">−${NW.mw[i].toLocaleString("en-GB")} MW</b>${h ? ", " + (h < 72 ? h + " h" : Math.round(h / 24) + " days") : ""}` }); }
    V.msgs.length = Math.min(V.msgs.length, 40);
  }

  // change on the day of the contract quoted now: against its last price on an earlier day, or its first price if it is new
  function change(p) {
    const q = V.book[p], L = V.bar[p]; if (!q) return null; const d = Math.floor(V.clock / 11); let ref = null;
    for (let i = L.length - 1; i >= 0 && L[i].k === q.c; i--) { ref = L[i].o; if (Math.floor(L[i].x / 11) < d) { ref = L[i].c; break; } } return ref == null ? null : q.mid - ref;
  }

  // ------------------------------------------------------------------ orders
  const say = (t) => ($("msg").textContent = t);
  // orders on today's quotes are kept in this browser and played again, at their hour, on the next visit
  const ident = (c) => [B.prod[c], B.start[c], B.kind[c], B.strike[c]].join("|"), orders = () => { try { return JSON.parse(localStorage.getItem(KEEP)) || []; } catch (e) { return []; } }, saveOrders = (L) => { try { localStorage.setItem(KEEP, JSON.stringify(L)); } catch (e) {} };
  function replayOrders(clock, ev) { for (const o of V.orders) if (o.clock === clock) { const c = B.ids[o.id]; if (c != null) { S.log = []; S.order(c, o.side, o.mw); ev.push(...S.log); S.log = []; } } }
  function order(side, mw) {
    flush(); const b = V.book[sel]; if (!b) return say("Not quoted now");
    S.log = []; const r = S.order(b.c, side, mw), ev = S.log; S.log = [];
    if (live && r.mw) saveOrders([...orders(), { clock: S.clock, id: ident(b.c), side, mw: r.mw }]);
    ev.forEach((e) => { e.clock = S.clock; e.m = 59; show(e); }); say(r.mw ? `${side > 0 ? "Bought" : "Sold"} ${r.mw} MW at ${px(r.price)}${r.why ? ", " + r.why : ""}` : `No trade: ${r.why}`); dirty = true;
  }

  // ------------------------------------------------------------------ drawing
  function canvas(id) { const cv = $(id), r = cv.parentElement.getBoundingClientRect(), d = devicePixelRatio || 1; if (!r.width || !r.height) return null; const w = Math.round(r.width * d), h = Math.round(r.height * d); if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; } const g = cv.getContext("2d"); g.setTransform(d, 0, 0, d, 0, 0); g.clearRect(0, 0, r.width, r.height); g.font = "11px " + C("--mono"); return { g, W: r.width, H: r.height }; }
  function ticks(lo, hi, n) { const r = (hi - lo) / n, p = 10 ** Math.floor(Math.log10(r)), s = [1, 2, 5, 10].map((q) => q * p).find((q) => q >= r), o = []; for (let v = Math.ceil(lo / s) * s; v <= hi; v += s) o.push(+v.toFixed(6)); return o; }
  const text = (g, s, x, y, col, al = "left", bl = "middle") => { g.fillStyle = col; g.textAlign = al; g.textBaseline = bl; g.fillText(s, x, y); };
  const tag = (g, s, x, y, bg, fg = "#000") => { g.fillStyle = bg; g.fillRect(x, y - 8, 58, 16); text(g, s, x + 4, y, fg); };
  function group(L) {                                               // hourly bars -> daily bars
    if (tf === 1) return L; const o = [];
    for (const b of L) { const d = Math.floor(b.x / 11), z = o[o.length - 1]; if (z && z.d === d && z.k === b.k) { z.h = Math.max(z.h, b.h); z.l = Math.min(z.l, b.l); z.c = b.c; z.v += b.v; z.tr = z.tr.concat(b.tr); z.fair = b.fair; z.view = b.view; if (b.settle != null) z.settle = b.settle; } else o.push({ ...b, d, x: b.x }); }
    return o;
  }
  const weekly = () => !/^DA/.test(sel);
  function chart() {
    const q = canvas("main"); if (!q) return; const { g, W, H } = q, R = W - 60, top = 10, volH = Math.min(46, H * 0.12), bot = H - 20, pb = bot - volH - 6;
    const all = group(V.bar[sel]), n = Math.min(bars, Math.max(30, Math.floor(R / 4))), end = Math.max(Math.min(n, all.length), all.length - pan), L = all.slice(Math.max(0, end - n), end); if (!L.length) return text(g, "Not quoted yet", W / 2, H / 2, COL.dim, "center");
    const cw = R / (n + 3), X = (i) => (i + 0.5) * cw; let lo = Math.min(...L.map((b) => b.l)), hi = Math.max(...L.map((b) => b.h)); const bk = V.book[sel];
    if (models) for (const b of L) { lo = Math.min(lo, b.fair, b.view); hi = Math.max(hi, b.fair, b.view); }
    const pad = Math.max((hi - lo) * 0.09, 0.5); lo -= pad; hi += pad; const Y = (v) => top + ((hi - v) / (hi - lo)) * (pb - top), cl = (v) => Math.max(top + 5, Math.min(pb - 5, Y(v)));
    g.lineWidth = 1; for (const v of ticks(lo, hi, 7)) { g.strokeStyle = "#15181c"; g.beginPath(); g.moveTo(0, Y(v)); g.lineTo(R, Y(v)); g.stroke(); text(g, v.toFixed(v % 1 ? 1 : 0), R + 6, Y(v), COL.dim); }
    let lx = -99, vm = Math.max(1, ...L.map((b) => b.v));
    L.forEach((b, i) => {
      const x = X(i), up = b.c >= b.o, col = up ? COL.up : COL.dn, w = Math.max(1, cw * 0.66), pr = L[i - 1];
      if (pr && pr.k !== b.k && (weekly() || cw > 26)) { g.strokeStyle = "#4a3a1c"; g.setLineDash([2, 3]); g.beginPath(); g.moveTo(x - cw / 2, top); g.lineTo(x - cw / 2, bot); g.stroke(); g.setLineDash([]); if (cw * 8 > 40) { const rt = x + 118 > R; text(g, label(b.k), x - cw / 2 + (rt ? -4 : 4), top + 4, "#a98645", rt ? "right" : "left"); }; }
      const day = Math.floor(b.x / 11); if ((!pr || Math.floor(pr.x / 11) !== day) && x - lx > 58 && x > 22) { text(g, fmtD(day), x, bot + 11, COL.dim, "center"); g.strokeStyle = "#101316"; g.beginPath(); g.moveTo(x, top); g.lineTo(x, bot); g.stroke(); lx = x; }
      g.fillStyle = up ? "#0f5c36" : "#6e2424"; const vh = (b.v / vm) * volH; g.fillRect(x - w / 2, bot - vh, w, vh);
      g.strokeStyle = g.fillStyle = col; g.beginPath(); g.moveTo(Math.round(x) + 0.5, Y(b.h)); g.lineTo(Math.round(x) + 0.5, Y(b.l)); g.stroke(); const y0 = Y(Math.max(b.o, b.c)), h = Math.max(1.2, Math.abs(Y(b.o) - Y(b.c))); g.fillRect(x - w / 2, y0, w, h);
    });
    if (models) for (const [key, col] of [["fair", COL.cy], ["view", COL.mg]]) { g.strokeStyle = col; g.lineWidth = 1.4; g.beginPath(); L.forEach((b, i) => { const y = Y(b[key]), x = X(i); i && L[i - 1].k === b.k ? g.lineTo(x, y) : g.moveTo(x, y); }); g.stroke(); g.lineWidth = 1; }
    L.forEach((b, i) => {
      const x = X(i); if (cw > 3.4) for (const e of b.tr) if (e.who) { const s = e.side, y = Y(e.price) + s * 9, r = e.who === 2 ? 6 : 4; g.fillStyle = e.who === 2 ? "#fff" : COL.amber; g.beginPath(); g.moveTo(x, y - s * r); g.lineTo(x - r, y + s * r * 0.8); g.lineTo(x + r, y + s * r * 0.8); g.fill(); }
      if (b.settle != null) { const y = cl(b.settle), off = Math.abs(y - Y(b.settle)) > 1; g.fillStyle = COL.yl; g.beginPath(); g.moveTo(x, y - 5); g.lineTo(x + 5, y); g.lineTo(x, y + 5); g.lineTo(x - 5, y); g.fill(); if (weekly() || cw * 11 > 60) text(g, (off ? (b.settle > hi ? "↑" : "↓") : "") + b.settle.toFixed(1), x - 8, y, COL.yl, "right"); }
    });
    if (bk && !pan) { const y = Y(bk.mid); g.fillStyle = "rgba(255,159,28,.13)"; const x0 = X(L.length - 1) - cw / 2; if (bk.offers.length && bk.bids.length) g.fillRect(x0, Y(bk.offers[0][0]), R - x0, Math.max(1, Y(bk.bids[0][0]) - Y(bk.offers[0][0]))); g.strokeStyle = COL.amber; g.setLineDash([3, 3]); g.beginPath(); g.moveTo(0, y); g.lineTo(R, y); g.stroke(); g.setLineDash([]); tag(g, px(bk.mid), R + 2, y, COL.amber); }
    let b = L[L.length - 1];
    if (hover && hover.x < R && hover.y < bot) { const i = Math.max(0, Math.min(L.length - 1, Math.floor(hover.x / cw))); b = L[i]; g.strokeStyle = "#5b626b"; g.beginPath(); g.moveTo(X(i), top); g.lineTo(X(i), bot); g.moveTo(0, hover.y); g.lineTo(R, hover.y); g.stroke(); if (hover.y < pb) tag(g, px(hi - ((hover.y - top) / (pb - top)) * (hi - lo)), R + 2, hover.y, "#5b626b", "#fff"); }
    $("ohlc").innerHTML = `${fmtD(Math.floor(b.x / 11))}${tf === 1 ? " " + hh(7 + (b.x % 11)) + ":00" : ""}  O <span class="am">${px(b.o)}</span> H <span class="am">${px(b.h)}</span> L <span class="am">${px(b.l)}</span> C <span class="am">${px(b.c)}</span> VOL ${b.v} MW`;
  }
  function curve(id) {
    const q = canvas(id); if (!q) return; const { g, W, H } = q, d0 = Math.floor(V.clock / 11), h = V.clock % 11, i0 = (d0 * 2 + (h >= 6 ? 1 : h >= 1 ? 0 : -1)) * 28; if (i0 < 0) return;
    const pts = [], big = id === "main"; for (let a = 1; a <= 14; a++) { const d = d0 + a, known = a === 1 && h >= 4; pts.push({ d, a, base: known ? CV.base[d] : CV.curve[i0 + (a - 1) * 2], peak: known ? CV.peak[d] : CV.curve[i0 + (a - 1) * 2 + 1], known, real: big && d < B.days && CV.base[d] === CV.base[d] ? CV.base[d] : null }); }
    const past = []; for (let a = 6; a >= 0; a--) past.push({ d: d0 - a, base: CV.base[d0 - a], peak: CV.peak[d0 - a], known: true }); const P = past.concat(pts), v = P.flatMap((p) => [p.base, p.peak]).filter((x) => x === x); let lo = Math.min(...v), hi = Math.max(...v); const pd = Math.max(1, (hi - lo) * 0.12); lo -= pd; hi += pd;
    const L = 40, R = W - 8, top = 16, bot = H - 20, X = (i) => L + (i + 0.5) * ((R - L) / P.length), Y = (z) => top + ((hi - z) / (hi - lo)) * (bot - top); for (const t of ticks(lo, hi, 4)) { g.strokeStyle = "#15181c"; g.beginPath(); g.moveTo(L, Y(t)); g.lineTo(R, Y(t)); g.stroke(); text(g, t.toFixed(0), L - 5, Y(t), COL.dim, "right"); }
    const xs = (X(6) + X(7)) / 2; g.fillStyle = "#0d1013"; g.fillRect(L, top, xs - L, bot - top); text(g, "settled", xs - 5, top + 7, COL.dim, "right"); text(g, "forecast", xs + 5, top + 7, COL.dim);
    for (const [key, col] of [["peak", COL.cy], ["base", COL.amber]]) { g.strokeStyle = g.fillStyle = col; g.lineWidth = 1.6; g.beginPath(); let on = false; P.forEach((p, i) => { if (p[key] !== p[key]) return; on ? g.lineTo(X(i), Y(p[key])) : g.moveTo(X(i), Y(p[key])); on = true; }); g.stroke(); P.forEach((p, i) => { if (p[key] === p[key]) { g.beginPath(); g.arc(X(i), Y(p[key]), p.known ? 2.6 : 1.8, 0, 7); g.fill(); } }); }
    const every = Math.ceil(46 / ((R - L) / P.length)); P.forEach((p, i) => { if ((i - 7) % every === 0) text(g, fmtD(p.d), X(i), bot + 11, COL.dim, "center"); }); text(g, "BASE", R - 70, 8, COL.amber); text(g, "PEAK", R - 34, 8, COL.cy);
  }
  function pnl(id) {
    const q = canvas(id); if (!q) return; const { g, W, H } = q, from = start * 11, Q = V.pnl.filter((p) => p.x >= from); if (Q.length < 2) return text(g, "Starts with the first hour of the replay", W / 2, H / 2, COL.dim, "center");
    const o = Q[0], ser = [["maker", COL.up, "MAKER"], ["trader", COL.amber, "TRADER"], ["you", "#fff", "YOU"]], v = ser.flatMap(([s]) => Q.map((p) => p[s] - o[s])); let lo = Math.min(0, ...v), hi = Math.max(0, ...v); const pd = Math.max(500, (hi - lo) * 0.1); lo -= pd; hi += pd;
    const L = 52, R = W - 8, top = 18, bot = H - 20, X = (x) => L + ((x - from) / Math.max(22, Q[Q.length - 1].x - from)) * (R - L), Y = (z) => top + ((hi - z) / (hi - lo)) * (bot - top); for (const t of ticks(lo, hi, 4)) { g.strokeStyle = t ? "#15181c" : "#3a3f46"; g.beginPath(); g.moveTo(L, Y(t)); g.lineTo(R, Y(t)); g.stroke(); text(g, k(t), L - 5, Y(t), COL.dim, "right"); }
    let x = L; for (const [s, col, n] of ser) { g.strokeStyle = col; g.lineWidth = 1.6; g.beginPath(); Q.forEach((p, i) => (i ? g.lineTo(X(p.x), Y(p[s] - o[s])) : g.moveTo(X(p.x), Y(p[s] - o[s])))); g.stroke(); const t = `${n} ${k(Q[Q.length - 1][s] - o[s])}`; text(g, t, x, 8, col); x += g.measureText(t).width + 14; }
    text(g, fmtD(start), L, bot + 11, COL.dim); text(g, fmtD(Math.floor(V.clock / 11)), R, bot + 11, COL.dim, "right");
  }

  // ------------------------------------------------------------------ tables
  function tables() {
    const now = performance.now(), best = (b, s) => (b && b[s][0] ? b[s][0] : null);
    $("watch").innerHTML = `<tr><th>Product</th><th>Bid</th><th>Offer</th><th>Day chg</th></tr>` + Object.keys(B.names).map((p) => { const only = B.rules.products[p].display, q = V.book[p], b = best(q, "bids"), o = best(q, "offers"), ch = change(p), f = q && now - q.hot < 500 && speed < 5 ? " fl" : ""; return `<tr data-p="${p}" class="${p === sel ? "on" : ""}"><td><b>${PROD[p]}</b> ${B.names[p]}<small>${q ? label(q.c) : "closed"}${only ? " · info only" : ""}</small></td><td class="up${f}">${b ? px(b[0]) : "–"}<small>${b && !only ? b[1] + " MW" : ""}</small></td><td class="dn${f}">${o ? px(o[0]) : "–"}<small>${o && !only ? o[1] + " MW" : ""}</small></td><td class="${ch == null ? "dim" : cls(ch)}">${ch == null ? "–" : sg(ch)}</td></tr>`; }).join("");
    const q = V.book[sel], P = rule(sel), n = B.rules.levels, mx = q ? Math.max(1, ...q.bids.concat(q.offers).map((x) => x[1])) : 1; const row = (x, s) => (x ? `<tr><td><i class="bar ${s}" style="width:${(x[1] / mx) * 100}%"></i><span>${x[1]} MW</span></td><td><span class="${s === "b" ? "up" : "dn"}">${px(x[0])}</span></td></tr>` : `<tr><td class="dim">–</td><td></td></tr>`), pad = (L) => Array.from({ length: n }, (_, i) => L[i]);
    $("book-s").textContent = q ? `${code(sel)} · ${label(q.c)}` : "closed"; $("book").innerHTML = pad(q ? q.offers : []).reverse().map((x) => row(x, "a")).join("") + `<tr class="mid"><td colspan="2">${q ? px(q.mid) : "NOT QUOTED"}</td></tr>` + pad(q ? q.bids : []).map((x) => row(x, "b")).join("");
    const b = best(q, "bids"), o = best(q, "offers"); $("buy").innerHTML = `BUY ${lots * P.lot} MW<br>${o ? px(o[0]) : "–"}`; $("sell").innerHTML = `SELL ${lots * P.lot} MW<br>${b ? px(b[0]) : "–"}`; $("buy").disabled = !o || P.display; $("sell").disabled = !b || P.display; if (P.display && q) say("Shown for information, not traded");
    $("sizes").innerHTML = [1, 2, 3, 6].map((x) => `<button data-l="${x}" class="${x === lots ? "on" : ""}">${x * P.lot}</button>`).join("");
    const acct = (w) => { const [e, d] = S.account(w); return { e, d, f: e - d }; }, y = acct(2), t = acct(1), open = [...S.live].filter((c) => S.pos[2][c]);
    const meter = (v, l) => { const w = Math.min(50, (Math.abs(v) / l) * 50); return `<span class="meter"><i style="${v >= 0 ? "left:50%" : `right:50%`};width:${w}%;background:${v >= 0 ? COL.up : COL.dn}"></i></span>`; };
    $("cap").innerHTML = `<tr><th></th><th class="cy">You</th><th class="am">Trader</th></tr>` + [["Equity", "e"], ["Deposits", "d"], ["Free", "f"]].map(([n, z]) => `<tr><td>${n}</td><td>${gbp(y[z])}</td><td>${gbp(t[z])}</td></tr>`).join("") +
      (open.length ? `<tr class="g"><td>Your positions</td><td>MW</td><td>If closed</td></tr>` + open.map((c) => { const q = V.book[B.key[c]], n = S.pos[2][c], s = q && q.c === c ? (n > 0 ? q.bids : q.offers)[0] : null, v = S.cash[2][c] + n * (s ? s[0] : V.last[c]) * B.hours[c]; return `<tr><td>${code(B.key[c], c)} ${label(c)}</td><td>${sg(S.pos[2][c], 0)}</td><td class="${cls(v)}">${gbp(v)}</td></tr>`; }).join("") : "") +
      `<tr class="g"><td>Market maker</td><td>MW</td><td>Limit</td></tr>` + Object.keys(B.names).filter((p) => !B.rules.products[p].display).map((p) => { const z = V.book[p], v = z ? S.inv[z.c] : 0, l = B.rules.products[p].limit; return `<tr><td>${PROD[p]} ${z ? label(z.c) : ""}</td><td>${sg(v, 0) || 0} ${meter(v, l)}</td><td class="dim">±${l}</td></tr>`; }).join("") + optRow();
    $("tape").innerHTML = `<tr><th>Time</th><th>Side</th><th>MW</th><th>Price</th></tr>` + V.tape.filter((e) => e.p === sel).slice(0, 22).map((e) => `<tr><td class="dim">${fmtD(Math.floor(e.clock / 11))} ${hh(7 + (e.clock % 11))}:${hh(e.m)}</td><td style="color:${COL[WC[e.who]]}">${WHO[e.who]} ${e.side > 0 ? "▲" : "▼"}</td><td>${e.mw}</td><td class="${e.side > 0 ? "up" : "dn"}">${px(e.price)}</td></tr>`).join(""); $("tape-s").textContent = isO(sel) ? code(sel) : PROD[sel];
    $("news").innerHTML = V.msgs.slice(0, 24).map((m) => { const c = m.t != null ? m.t / 60 : null, d = c != null ? Math.floor(c / 11) : Math.floor(m.m / 1440), z = c != null ? hh(7 + (c % 11)) + ":00" : hh(Math.floor((m.m % 1440) / 60)) + ":" + hh(m.m % 60); return `<div><time>${fmtD(d)} ${z}</time><span>${m.h}</span></div>`; }).join("");
  }
  function head() {
    const d = Math.floor(V.clock / 11), over = ended && !queue.length; $("live").classList.toggle("on", live); $("replay").classList.toggle("on", !live); $("rp").hidden = live; $("clock").textContent = `${fmtD(d, { weekday: "short", day: "2-digit", month: "short", year: "numeric" })} ${hh(7 + (V.clock % 11))}:${hh(live ? 0 : V.min || 0)}`; $("state").textContent = live ? "QUOTES OF" : over ? "LATEST" : playing ? "REPLAY" : "PAUSED"; $("play").textContent = playing && !over ? "❚❚" : "▶";
    const q = V.book[sel]; $("main-t").textContent = { chart: `${code(sel)}  ${long(sel)}${q ? "  " + label(q.c) : ""}`, opt: "OPT  Options on week ahead", crv: "CRV  Forward curve", pnl: "PNL  Profit since the start of the replay", help: "HELP" }[view]; $("main-s").textContent = view === "chart" ? "simulated quotes, real settlement" : view === "crv" ? "market maker's forecast" : view === "opt" ? "simulated quotes, real settlement" : ""; $("tools").style.display = view === "chart" ? "" : "none"; $("help").hidden = view !== "help"; $("opt").hidden = view !== "opt"; $("main").style.visibility = view === "help" || view === "opt" ? "hidden" : "";
    $("key").innerHTML = view === "chart" ? `<span><b class="am">▲▼</b> trader buys, sells</span><span><b style="color:#fff">▲▼</b> you</span><span><b style="color:${COL.yl}">◆</b> real settlement price</span><span><b style="color:#a98645">┆</b> next contract</span>${models ? `<span class="cy">— maker's forecast</span><span class="mg">— trader's forecast</span>` : ""}` : "";
    document.querySelectorAll("#tabs button").forEach((b) => b.classList.toggle("on", b.dataset.v === (view === "chart" ? (isO(sel) ? "opt" : sel) : view))); document.querySelectorAll("[data-tf]").forEach((b) => b.classList.toggle("on", +b.dataset.tf === tf)); $("views").classList.toggle("on", models);
  }
  function paint() { head(); if (view === "chart") chart(); if (view === "crv") curve("main"); if (view === "pnl") pnl("main"); if (view === "opt") { chain(); payout(); } curve("curve"); pnl("pnl"); tables(); }

  // ------------------------------------------------------------------ input
  const pick = (p) => { if (rule(sel).display) say(""); sel = p; view = "chart"; pan = 0; dirty = true; };
  function command(s) {
    s = s.trim().toUpperCase().replace(/\s*GO$/, ""); const [a, b] = s.split(/\s+/), prod = Object.keys(PROD).find((p) => PROD[p] === a || p === a), o = s.replace(/\s/g, "").match(/^([CP])(-?\d+)$/);
    if (!s) return; if (prod) return pick(prod); if (o) { const k = B.keys.find((x) => isO(x) && code(x) === `${o[1]} ${num(+o[2])}`); return k ? pick(k) : say("No such strike this week. Type OPT."); }
    if (a === "TODAY") return goLive(); if (a === "REPLAY") return goReplay(); if (a === "RESET") { saveOrders([]); if (live) goLive(); return say("Your orders on today's quotes were cleared"); }
    if ({ CRV: 1, PNL: 1, HELP: 1, OPT: 1 }[a]) { view = a.toLowerCase(); dirty = true; return; }
    if (a === "BUY" || a === "SELL") { const mw = parseFloat(b || lots * rule(sel).lot); return mw > 0 ? order(a === "BUY" ? 1 : -1, mw) : say("Size in MW, for example BUY 5"); }
    if (a === "PLAY" || a === "PAUSE") { playing = a === "PLAY"; dirty = true; return; } if (a === "1H" || a === "1D") { tf = a === "1H" ? 1 : 11; pan = 0; dirty = true; return; }
    if (/^\d{4}-\d\d-\d\d$/.test(a)) return goReplay(ord(a)); say(`Unknown command: ${a}. Type HELP.`);
  }
  function wire() {
    $("tabs").innerHTML = Object.keys(B.names).map((p) => `<button data-v="${p}">${PROD[p]}</button>`).join("") + ["opt", "crv", "pnl", "help"].map((v) => `<button data-v="${v}">${v.toUpperCase()}</button>`).join("");
    $("tabs").onclick = (e) => { const v = e.target.dataset.v; if (v) { B.names[v] ? pick(v) : (view = v); dirty = true; } }; $("watch").onclick = (e) => { const r = e.target.closest("[data-p]"); if (r) pick(r.dataset.p); };
    $("cmd-form").onsubmit = (e) => { e.preventDefault(); command($("cmd").value); $("cmd").value = ""; }; $("play").onclick = () => { if (ended && !queue.length) reset(start); else playing = !playing; dirty = true; }; $("speed").onchange = (e) => (speed = +e.target.value);
    $("next").onclick = () => { flush(); const d = Math.floor(V.clock / 11) + 1; while (!ended && S.i < S.N && B.clock[S.i] <= d * 11) hour(true); dirty = true; }; $("date").min = date(WARM).toISOString().slice(0, 10); $("date").max = date(B.days - 3).toISOString().slice(0, 10); $("date").onchange = (e) => { if (e.target.value) goReplay(ord(e.target.value)); };
    $("tools").onclick = (e) => { if (e.target.dataset.tf) { tf = +e.target.dataset.tf; pan = 0; } if (e.target.id === "views") models = !models; dirty = true; }; $("sizes").onclick = (e) => { if (e.target.dataset.l) { lots = +e.target.dataset.l; dirty = true; } };
    $("buy").onclick = () => order(1, lots * rule(sel).lot); $("sell").onclick = () => order(-1, lots * rule(sel).lot); $("live").onclick = goLive; $("replay").onclick = () => goReplay();
    $("chain").onclick = (e) => { const t = e.target.closest("[data-c]"); if (t) { if (rule(sel).display) say(""); sel = t.dataset.c; dirty = true; } }; $("chain").ondblclick = (e) => { const t = e.target.closest("[data-c]"); if (t) pick(t.dataset.c); };
    const m = $("main"); let drag = null; m.onpointermove = (e) => { const r = m.getBoundingClientRect(); hover = { x: e.clientX - r.left, y: e.clientY - r.top }; if (drag) { pan = Math.max(0, Math.min(Math.max(0, group(V.bar[sel]).length - 30), drag.pan + Math.round((e.clientX - drag.x) / (r.width / (bars + 3))))); } dirty = true; }; m.onpointerleave = () => { hover = null; drag = null; dirty = true; }; m.onpointerdown = (e) => (drag = { x: e.clientX, pan }); m.onpointerup = () => (drag = null);
    m.addEventListener("wheel", (e) => { if (view !== "chart") return; e.preventDefault(); bars = Math.max(30, Math.min(400, Math.round(bars * (e.deltaY > 0 ? 1.12 : 0.89)))); dirty = true; }, { passive: false });
    addEventListener("resize", () => (dirty = true)); addEventListener("keydown", (e) => { if (e.target.matches("input,select,button")) return; if (e.key === " ") { e.preventDefault(); playing = !playing; dirty = true; } else if (e.key.length === 1 && !e.ctrlKey && !e.metaKey) $("cmd").focus(); });
    const R = B.rules; $("help").innerHTML = `<h3>What this is</h3><p>A market maker quotes GB power for tomorrow and next week. It re-estimates every price hourly from 07:00 to 17:00 UK time, using only data that had been published by then, and moves its quote after each trade. A trader with its own forecast, simulated customers and the person at the screen trade against it. Quotes are simulated. Each contract settles at the real N2EX auction price.</p>
      <h3>Commands</h3><table>${[["DA, DAP", "Day-ahead base and peak. No quote at 10:00, when the auction is held."], ["W1, W1P", "Week ahead base and peak, quoted Monday to Friday of the week before."], ["WE", "Weekend base, quoted Monday to Friday 09:00."], ["W2, M1", "Two weeks and month ahead. Shown for information. The two-week forecast does not beat a recent average, and there are too few months to judge."], ["OPT", "Options on week ahead. Click one to trade it, double-click for its chart."], ["C 100, P 100", "Chart of the call or put with that strike."], ["CRV, PNL", "Forward curve and profit."], ["BUY 5, SELL 5", "Trade 5 MW of the product shown."], ["1H, 1D", "Hourly or daily candles. The mouse wheel zooms and dragging moves the chart."], ["2022-08-24", "Start a new replay from this date with a new pot."], ["TODAY, REPLAY", "Quotes of the current day, or past days."], ["RESET", "Clear your orders on today's quotes."], ["Space", "Pause or play."]].map((r) => `<tr><td>${r[0]}</td><td>${r[1]}</td></tr>`).join("")}</table>
      <h3>Today</h3><p>New quotes are added hourly from 07:00 to 17:00. They depend on a free GitHub timer and can arrive late, so the clock shows the hour of the last quote. Hours from 11:00 wait for the auction result, usually published by 12:00. Each hour uses only data published by then and is never changed afterwards. Both sides and you have an account that started on ${date(ord(LV.from)).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" })}. Your orders are kept in this browser only.</p>
      <h3>Options</h3><p>A call pays the amount by which the week's average N2EX price ends above the strike, and a put the amount below it. Five strikes are fixed on Monday morning around the public forecast, so a large move can leave them all far from the price. The last quote is on Friday at 17:00. Prices use the Bachelier model, which allows negative prices, with the market maker's week-ahead forecast. The standard deviation comes from its own forecast errors over the last 26 weeks, relative to the price level. It is not a market volatility. Delta is the change in value per £1 on the week, gamma the change in delta, vega the change per £1 of standard deviation, and theta the change by the next quoting day. A bought option ties up its value as deposit. A sold option ties up the same deposit as the week itself.</p>
      <h3>Capital</h3><p>The trader and the person at the screen each start with ${gbp(R.pot)}. Every open MWh ties up a deposit of ${R.deposit} times the recent forecast error of the product. An order is cut when the free capital does not cover the deposit. A position can be closed early while its contract is still quoted; otherwise it settles at the auction price. Equity and the profit chart value open positions at a public forecast that neither side controls. "If closed" uses the current bid or offer.</p>
      <h3>Market maker</h3><p>It shows ${R.levels} prices on each side with a size at each. Larger orders take the best price first and then the next. Its position in each contract is limited, and it stops quoting the side that would take it over the limit.</p>
      <h3>Candles</h3><p>Open, high, low and close of the market maker's mid-price, including the prices of trades. A new week-ahead contract starts every Monday and a new day-ahead contract at 11:00 every day.</p><h3>Status</h3><p>The rules are provisional. They will be locked before the contest starts.</p>`;
  }
  // ------------------------------------------------------------------ options
  function chain() {
    const w = V.book.W1B, el = $("chain"); if (!w || !B.opts[w.c]) { el.innerHTML = `<tr><td class="dim" style="text-align:left">${w ? "No options yet: too few past forecast errors for a volatility." : "Options are quoted Monday to Friday, 07:00 to 17:00."}</td></tr>`; $("ohead").innerHTML = ""; return; }
    const O = B.opts[w.c], k = S.now[w.c], fwd = w.mid, sd = B.sdm[k] * Math.max(0.5, 1 + (S.M.vol[w.c] || 0)), f2 = (v) => (v == null ? "–" : px(v));
    const cells = (c) => { const key = B.key[c], q = V.book[key], g = Desk.greeks(fwd, B.strike[c], sd, B.kind[c]), itm = B.kind[c] * (fwd - B.strike[c]) > 0, a = `data-c="${key}" class="${key === sel ? "sel " : ""}${itm ? "itm " : ""}`, b = q && q.bids[0], o = q && q.offers[0], y = S.pos[2][c], t = S.pos[1][c];
      return [`<td ${a}up">${b ? f2(b[0]) : "–"}</td>`, `<td ${a}dn">${o ? f2(o[0]) : "–"}</td>`, `<td ${a}">${sg(g.delta)}</td>`, `<td ${a}gx dim">${g.gamma.toFixed(3)}</td>`, `<td ${a}gx dim">${g.vega.toFixed(2)}</td>`, `<td ${a}gx dim">${sg(g.theta)}</td>`, `<td ${a}">${y ? `<span class="cy">${sg(y, 0)}</span>` : ""}${y && t ? " " : ""}${t ? `<span class="am">${sg(t, 0)}</span>` : y ? "" : '<span class="dim">0</span>'}</td>`]; };
    const H = ["BID", "OFFER", "DELTA", "GAMMA", "VEGA", "THETA", "POS"], th = (L) => L.map((x) => `<th class="${/GAMMA|VEGA|THETA/.test(x) ? "gx" : ""}">${x}</th>`).join("");
    const n = matchMedia("(max-width:720px)").matches ? 4 : 7; el.innerHTML = `<tr><th class="grp" colspan="${n}" style="text-align:center">CALLS</th><th class="k">${label(w.c)}</th><th class="grp" colspan="${n}" style="text-align:center">PUTS</th></tr><tr>${th([...H].reverse())}<th class="k">STRIKE</th>${th(H)}</tr>` + [4, 3, 2, 1, 0].map((j) => `<tr>${cells(O[j]).reverse().join("")}<td class="k">${num(B.strike[O[j]])}</td>${cells(O[j + 5]).join("")}</tr>`).join("");
    const d = B.start[w.c]; $("ohead").innerHTML = `Week ahead <b>${px(fwd)}</b> · standard deviation <b>£${sd.toFixed(1)}</b> (${Math.round((100 * sd) / Math.max(1, Math.abs(fwd)))}% of the price) · last quote <b>${fmtD(ord(d) - 3, { weekday: "short", day: "numeric", month: "short" })} 17:00</b> · POS: <span class="cy">you</span>, <span class="am">trader</span>`;
  }
  // what the middle call plus put cost on the Wednesday before, against what they paid
  function payout() {
    const q = canvas("pay"); if (!q) return; const { g, W, H } = q, now = Math.floor(V.clock / 11), P = PAY.filter((p) => p.end <= now).slice(-Math.max(8, Math.min(52, Math.floor((W - 60) / 11)))); if (P.length < 2 || H < 60) return;
    const L = 44, R = W - 8, top = 34, bot = H - 20, hi = Math.max(...P.map((p) => Math.max(p.paid, p.price))) * 1.08, X = (i) => L + ((i + 0.5) * (R - L)) / P.length, Y = (v) => bot - (v / hi) * (bot - top), mean = (k) => P.reduce((a, p) => a + p[k], 0) / P.length;
    text(g, "CALL + PUT AT THE MIDDLE STRIKE, PER SETTLED WEEK", L, 9, COL.amber); text(g, "■", L, 24, "#2f7f9b"); text(g, `paid out, mean £${mean("paid").toFixed(1)}`, L + 12, 24, COL.dim); const x2 = L + 12 + g.measureText(`paid out, mean £${mean("paid").toFixed(1)}`).width + 14; text(g, "━", x2, 24, COL.amber); text(g, `price on Wed before, mean £${mean("price").toFixed(1)}`, x2 + 12, 24, COL.dim);
    for (const t of ticks(0, hi, 4)) { g.strokeStyle = "#15181c"; g.beginPath(); g.moveTo(L, Y(t)); g.lineTo(R, Y(t)); g.stroke(); text(g, t.toFixed(0), L - 5, Y(t), COL.dim, "right"); }
    const w = Math.max(2, ((R - L) / P.length) * 0.6), every = Math.ceil(58 / ((R - L) / P.length)); P.forEach((p, i) => { g.fillStyle = "#2f7f9b"; g.fillRect(X(i) - w / 2, Y(p.paid), w, bot - Y(p.paid)); g.fillStyle = COL.amber; g.fillRect(X(i) - w * 0.75, Y(p.price) - 1, w * 1.5, 2); if ((P.length - 1 - i) % every === 0) text(g, fmtD(p.start), Math.min(X(i), R - 18), bot + 11, COL.dim, "center"); });
  }
  function optRow() { const w = V.book.W1B, H = w && B.opts[w.c] ? S.M.held[w.c] : null, v = H ? B.opts[w.c].reduce((a, c) => a + (H[c] || 0), 0) : 0; return `<tr><td>Options, as MW of week</td><td>${sg(v, 1)}</td><td class="dim">±${B.rules.products.OPT.limit} each</td></tr>`; }

  // ------------------------------------------------------------------ today and replay
  function goReplay(day) { live = false; playing = !matchMedia("(prefers-reduced-motion: reduce)").matches; reset(day == null ? B.days - 40 : day); }
  function goLive() { live = true; reset(ord(LV.from)); while (hour(true)); ended = true; dirty = true; }
  // adds one day's file to the raw arrays, as `add` in market-making/v2/live.py does
  function join(X) {
    if (raw.at == null) { raw.at = {}; raw.prod.forEach((p, i) => (raw.at[p + raw.start[i]] = i)); } const nan = (x) => (x == null ? NaN : x);
    for (const [p, s, e, h, k0, ks] of X.contracts) if (!(p + s in raw.at)) { raw.at[p + s] = raw.prod.length; raw.prod.push(p); raw.start.push(s); raw.end.push(e); raw.hours.push(h); raw.k0.push(k0); raw.kstep.push(ks); raw.settle.push(NaN); }
    for (const [p, s, x] of X.settled) raw.settle[raw.at[p + s]] = x; const from = raw.clock[raw.clock.length - 1];
    for (const [p, s, clock, left, flag, ...z] of X.rows) if (clock > from) { raw.clock.push(clock); raw.c.push(raw.at[p + s]); raw.left.push(left); raw.flag.push(flag); ["maker", "trader", "public", "unc", "sdm", "sdt", "sdp"].forEach((k, i) => raw[k].push(nan(z[i]))); }
    raw.days = Math.max(raw.days, X.i + 1); for (const h in X.curve) X.curve[h].flat().forEach((x, j) => (CV.curve[X.i * 56 + (h === "13" ? 28 : 0) + j] = nan(x))); for (const d in X.prices) { CV.base[ord(d)] = X.prices[d][0]; CV.peak[ord(d)] = nan(X.prices[d][1]); }
    const last = NW.t.length ? NW.t[NW.t.length - 1] : -1; X.news.t.forEach((t, i) => { if (t > last) for (const k in NW) NW[k].push(X.news[k][i]); });
  }
  function prepare() {
    B = { ...raw, open: raw.flag.map((f) => f & 1), final: raw.flag.map((f) => f & 2) }; PAY = []; const seen = {};
    B.clock.forEach((t, k) => { const c = B.c[k], K = B.k0[c], s = B.settle[c]; if (B.prod[c] !== "W1B" || !B.open[k] || t % 11 !== 6 || K == null || s !== s || seen[c] || B.sdm[k] !== B.sdm[k] || (date(Math.floor(t / 11)).getUTCDay() !== 3)) return; seen[c] = 1; PAY.push({ start: ord(B.start[c]), end: ord(B.end[c]), price: Desk.price(B.maker[k], K, B.sdm[k], 1)[0] + Desk.price(B.maker[k], K, B.sdm[k], -1)[0], paid: Math.abs(s - K) }); });
    B = Desk.expand(B); B.opts = {}; B.ids = {}; B.key = B.prod.map((p, c) => { if (p !== "OPT") return p; const L = (B.opts[B.under[c]] = B.opts[B.under[c]] || []); L.push(c); return "O" + (L.length - 1); }); B.keys = [...Object.keys(B.names), ...Array.from({ length: 10 }, (_, i) => "O" + i)]; B.prod.forEach((_, c) => (B.ids[ident(c)] = c)); if (window.desk) window.desk.B = B;
  }
  const get = (f, o) => fetch(`data/${f}`, o).then((r) => { if (!r.ok) throw new Error(`${f}: ${r.status}`); return r.json(); });
  // loads day files that are new or have grown; true when something was added
  async function update() {
    const L = await get("live.json", { cache: "no-cache" }); if (LV && L.last === LV.last) return false; const want = L.days.filter((d) => !files[d] || d >= LV.last.slice(0, 10)); LV = L;
    for (const X of await Promise.all(want.map((d) => get(`live/${d}.json`, { cache: "no-cache" })))) { files[X.day] = 1; join(X); } return true;
  }

  function loop(ts) {
    requestAnimationFrame(loop); const dt = Math.min(0.1, (ts - last) / 1000 || 0); last = ts;
    if (playing && !(ended && !queue.length)) { acc += dt * speed; if (speed >= 4) { while (acc >= 1) { acc -= 1; if (!hour(true)) break; } } else { if (!queue.length) { hour(false); acc = 0; loop.n = queue.length; } const done = loop.n - Math.floor(Math.min(1, acc) * loop.n); while (queue.length > done) show(queue.shift()); if (acc >= 1) flush(); } }
    if (dirty) { dirty = false; paint(); }
  }
  Promise.all(["book", "curve", "news"].map((f) => get(f + ".json", { cache: "no-cache" }))).then(async ([b, c, n]) => {
    raw = b; for (const x of ["settle", "clock", "c", "left", "flag", "maker", "trader", "public", "unc", "sdm", "sdt", "sdp"]) raw[x] = Array.from(dec(raw[x])); T0 = Date.parse(b.first + "T00:00Z"); CV = { curve: Array.from(dec(c.curve)), base: Array.from(dec(c.base)), peak: Array.from(dec(c.peak)) }; NW = n;
    await update(); prepare(); window.desk = { get S() { return S; }, get V() { return V; }, B, command }; wire(); goLive(); requestAnimationFrame(loop);
    setInterval(async () => { try { if (!document.hidden && (await update())) { prepare(); if (live) goLive(); else goReplay(start); } } catch (e) {} }, 120000);
  }).catch((e) => { document.querySelector("main").innerHTML = `<p style="padding:20px">The data could not be loaded. ${e.message}</p>`; });
})();
