// Screen of the GB power terminal. The referee, market maker and trader run in engine.js; this file replays their events.
(function () {
  const $ = (id) => document.getElementById(id), C = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const COL = Object.fromEntries(["amber", "text", "dim", "up", "dn", "cy", "mg", "yl", "line", "panel"].map((k) => [k, C("--" + k)]));
  const DAY = 864e5, WARM = 45;                                     // days played before the chosen date, so charts start full
  const PROD = { DAB: "DA", DAP: "DAP", WEB: "WE", W1B: "W1", W1P: "W1P", W2B: "W2", M1B: "M1" }, KEEP = "gb-power-terminal-orders";
  let X, GAS, CT, SEA = null, acct = 0, demo = null, note = null, raw, LV, files = {}, live = false, PAY, B, CV, NW, T0, S, V, sel = "W1B", view = "chart", tf = 1, models = false, playing = true, speed = 1, lots = 1, start, bars = 110, pan = 0, hover = null, queue = [], acc = 0, last = 0, dirty = true, ended = false;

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
    S = new Desk.Sim(B, B.rules, new Desk.Maker(B.makerP), Desk.trader(B.traderP), 1, i0); S.log = [];
    V = { bar: {}, book: {}, last: {}, tape: [], pnl: [], clock: from, news: 0, msgs: [], orders: live ? orders() : [], journal: [], ex: { 1: new Tools.Explain(B, 1), 2: new Tools.Explain(B, 2) } }; for (const p of B.keys) V.bar[p] = []; queue = []; ended = false; pan = 0;
    while (S.i < S.N && B.clock[S.i] < start * 11) hour(true);
    S.done[1] += B.rules.pot - S.account(1)[0];                     // the trader keeps its positions and starts with a full pot, like the person at the screen
    S.trades = 0; note = null; dirty = true; if (!live) $("date").value = date(start).toISOString().slice(0, 10); say("");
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
    if (e.end != null) { const a = S.account(2)[0] - B.rules.pot, t = S.account(1)[0] - B.rules.pot; let m = S.total.maker; for (const c of S.live) m += S.cm[c] + S.inv[c] * S.mark[c] * B.hours[c]; for (const p in V.book) if (!S.book[V.book[p].c]) delete V.book[p]; V.pnl.push({ x: e.end, maker: m, trader: t, you: a }); for (const w of [1, 2]) V.ex[w].hourEnd(S.now, e.end); return; }
    for (const w of [1, 2]) V.ex[w].event(e, e.clock);
    if (e.kind === "drop") { V.msgs.unshift({ t: e.clock * 60, h: `<b class="cy">Your order</b> ${code(B.key[e.c], e.c)} ${e.mw} MW at ${px(e.px)} ended: ${e.why}` }); return; }
    if (e.kind === "trade" && (e.who === 2 || e.maker === 2)) { V.journal.push({ clock: e.clock, c: e.c, side: e.who === 2 ? e.side : -e.side, mw: e.mw, price: e.price, hours: B.hours[e.c], why: e.why || "" }); if (e.maker === 2) say(`Your order filled: ${e.side < 0 ? "bought" : "sold"} ${e.mw} MW at ${px(e.price)}`); }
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
  function replayOrders(clock, ev) { for (const o of V.orders) if (o.clock === clock) { const c = B.ids[o.id]; if (o.t === "x") S.cancel(o.rid); else if (c != null) { S.log = []; if (o.t === "rest") S.place(c, o.side, o.mw, o.px, o.why); else { S.order(c, o.side, o.mw); if (S.log[0]) S.log[0].why = o.why; } ev.push(...S.log); S.log = []; } } }
  function order(side, mw, at = null, why = $("why").value.trim(), key = sel) {
    flush(); const b = V.book[key]; if (!b) return say("Not quoted now"); $("why").value = "";
    if (at != null) return rest(b.c, side, mw, at, why);
    S.log = []; const r = S.order(b.c, side, mw), ev = S.log; S.log = []; if (ev[0]) ev[0].why = why;
    if (live && r.mw) saveOrders([...orders(), { clock: S.clock, id: ident(b.c), side, mw: r.mw, why }]);
    ev.forEach((e) => { e.clock = S.clock; e.m = 59; show(e); }); say(r.mw ? `${side > 0 ? "Bought" : "Sold"} ${r.mw} MW at ${px(r.price)}${r.why ? ", " + r.why : ""}` : `No trade: ${r.why}`); dirty = true;
  }

  // an order at the person's own price: trades what it can at once and waits for the market maker, the trader or a customer
  function rest(c, side, mw, at, why) {
    S.log = []; const r = S.place(c, side, mw, at, why), ev = S.log; S.log = []; if (!r.mw && !r.id) { say(`No order: ${r.why || "not enough free capital"}`); return; }
    if (live) saveOrders([...orders(), { t: "rest", clock: S.clock, id: ident(c), side, mw, px: at, why }]); ev.forEach((e) => { e.clock = S.clock; e.m = 59; show(e); });
    say((r.mw ? `${side > 0 ? "Bought" : "Sold"} ${r.mw} MW at ${px(r.price)}. ` : "") + (r.id ? `Waiting to ${side > 0 ? "buy" : "sell"} at ${px(at)}` : "")); dirty = true;
  }
  function drop(id) { flush(); if (S.cancel(id)) { if (live) saveOrders([...orders(), { t: "x", clock: S.clock, rid: id }]); say("Order cancelled"); } dirty = true; }
  const limit = () => { const s = $("lim").value.trim().replace("−", "-").replace(/[£,]/g, ""); if (!s) return null; const v = Number(s); return isFinite(v) ? v : NaN; };
  function ticket(side) { const at = limit(); if (at !== at) return say("Your price is not a number"); order(side, lots * rule(sel).lot, at); }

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
    $("book-s").textContent = q ? `${code(sel)} · ${label(q.c)}` : "closed"; const own = S.rest.filter((o) => q && o.c === q.c), mix = (L, s) => { const Z = L.slice(0, n).map((x) => row(x, s === 1 ? "b" : "a")).concat(L.length < n ? pad([]).slice(L.length).map(() => row(null)) : []).map((h, i) => [L[i] ? L[i][0] : s * -1e9, h]); for (const o of own) if (o.side === s) Z.push([o.px, `<tr class="own"><td>YOU ${o.mw} MW</td><td>${px(o.px)}</td></tr>`]); return Z.sort((a, b) => b[0] - a[0]).map((z) => z[1]); };
    $("mine").innerHTML = S.rest.map((o) => `<button data-x="${o.id}" title="Cancel this order">✕ ${o.side > 0 ? "BUY" : "SELL"} ${o.mw} ${code(B.key[o.c], o.c)} @ ${px(o.px)}</button>`).join(""); $("book").innerHTML = mix(q ? q.offers : [], -1).join("") + `<tr class="mid"><td colspan="2">${q ? px(q.mid) : "NOT QUOTED"}</td></tr>` + mix(q ? q.bids : [], 1).join("");
    const b = best(q, "bids"), o = best(q, "offers"); const at = limit(), own1 = at != null && at === at; $("buy").innerHTML = `BUY ${lots * P.lot} MW<br>${own1 ? "AT " + px(at) : o ? px(o[0]) : "–"}`; $("sell").innerHTML = `SELL ${lots * P.lot} MW<br>${own1 ? "AT " + px(at) : b ? px(b[0]) : "–"}`; $("buy").disabled = !q || (!o && !own1) || P.display; $("sell").disabled = !q || (!b && !own1) || P.display; if (P.display && q) say("Shown for information, not traded");
    $("sizes").innerHTML = [1, 2, 3, 6].map((x) => `<button data-l="${x}" class="${x === lots ? "on" : ""}">${x * P.lot}</button>`).join("");
    const acct = (w) => { const [e, d] = S.account(w); return { e, d, f: e - d }; }, y = acct(2), t = acct(1), open = [...S.live].filter((c) => S.pos[2][c]);
    const meter = (v, l) => { const w = Math.min(50, (Math.abs(v) / l) * 50); return `<span class="meter"><i style="${v >= 0 ? "left:50%" : `right:50%`};width:${w}%;background:${v >= 0 ? COL.up : COL.dn}"></i></span>`; };
    $("cap").innerHTML = `<tr><th></th><th class="cy">You</th><th class="am">Trader</th></tr>` + [["Equity", "e"], ["Deposits", "d"], ["Free", "f"]].map(([n, z]) => `<tr><td>${n}</td><td>${gbp(y[z])}</td><td>${gbp(t[z])}</td></tr>`).join("") +
      (open.length ? `<tr class="g"><td>Your positions</td><td>MW</td><td>If closed</td></tr>` + open.map((c) => { const q = V.book[B.key[c]], n = S.pos[2][c], s = q && q.c === c ? (n > 0 ? q.bids : q.offers)[0] : null, v = S.cash[2][c] + n * (s ? s[0] : V.last[c]) * B.hours[c]; return `<tr><td>${code(B.key[c], c)} ${label(c)}</td><td>${sg(S.pos[2][c], 0)}</td><td class="${cls(v)}">${gbp(v)}</td></tr>`; }).join("") : "") +
      `<tr class="g"><td>Market maker</td><td>MW</td><td>Limit</td></tr>` + Object.keys(B.names).filter((p) => !B.rules.products[p].display).map((p) => { const z = V.book[p], v = z ? S.inv[z.c] : 0, l = B.rules.products[p].limit; return `<tr><td>${PROD[p]} ${z ? label(z.c) : ""}</td><td>${sg(v, 0) || 0} ${meter(v, l)}</td><td class="dim">±${l}</td></tr>`; }).join("") + optRow();
    $("tape").innerHTML = `<tr><th>Time</th><th>Side</th><th>MW</th><th>Price</th></tr>` + V.tape.filter((e) => e.p === sel).slice(0, 22).map((e) => `<tr><td class="dim">${fmtD(Math.floor(e.clock / 11))} ${hh(7 + (e.clock % 11))}:${hh(e.m)}</td><td style="color:${COL[WC[e.who]]}">${WHO[e.who]}${e.maker === 2 ? ' <span class="cy">with you</span>' : ""} ${e.side > 0 ? "▲" : "▼"}</td><td>${e.mw}</td><td class="${e.side > 0 ? "up" : "dn"}">${px(e.price)}</td></tr>`).join(""); $("tape-s").textContent = isO(sel) ? code(sel) : PROD[sel];
    $("news").innerHTML = V.msgs.slice(0, 24).map((m) => { const c = m.t != null ? m.t / 60 : null, d = c != null ? Math.floor(c / 11) : Math.floor(m.m / 1440), z = c != null ? hh(7 + (c % 11)) + ":00" : hh(Math.floor((m.m % 1440) / 60)) + ":" + hh(m.m % 60); return `<div><time>${fmtD(d)} ${z}</time><span>${m.h}</span></div>`; }).join("");
  }
  function head() {
    const d = Math.floor(V.clock / 11), over = ended && !queue.length; $("live").classList.toggle("on", live); $("replay").classList.toggle("on", !live); $("rp").hidden = live; $("clock").textContent = `${fmtD(d, { weekday: "short", day: "2-digit", month: "short", year: "numeric" })} ${hh(7 + (V.clock % 11))}:${hh(live ? 0 : V.min || 0)}`; $("state").textContent = live ? "QUOTES OF" : over ? "LATEST" : playing ? "REPLAY" : "PAUSED"; $("play").textContent = playing && !over ? "❚❚" : "▶";
    const q = V.book[sel]; $("main-t").textContent = { chart: `${code(sel)}  ${long(sel)}${q ? "  " + label(q.c) : ""}`, opt: "OPT  Options on week ahead", crv: "CRV  Forward curve", pnl: "PNL  Profit since the start", why: "WHY  Where the profit came from", risk: "RISK  What could go wrong", gas: "GAS  Power against gas", log: "LOG  Trade journal", match: "MATCH  Market maker against trader", demo: "DEMO  Replays with notes", help: "HELP" }[view]; $("main-s").textContent = view === "chart" ? "simulated quotes, real settlement" : view === "crv" ? "market maker's forecast" : view === "opt" ? "simulated quotes, real settlement" : ""; $("tools").style.display = view === "chart" ? "" : "none"; $("help").hidden = view !== "help"; $("opt").hidden = view !== "opt"; $("pane").hidden = !SCREEN[view]; $("main").style.visibility = view === "help" || view === "opt" || SCREEN[view] ? "hidden" : ""; $("note").hidden = !note; if (note) { const h = `<span><b>${fmtD(ord(note[0].slice(0, 10)))}</b> ${note[1]}${note[2] ? ` <a href="${note[3]}" target="_blank" rel="noopener">${note[2]}</a>` : ""}</span><button class="go" id="cont">${demo && demo.i < demo.notes.length ? "CONTINUE" : "END"}</button>`; if ($("note").dataset.k !== note[0]) { $("note").innerHTML = h; $("note").dataset.k = note[0]; } }
    $("key").innerHTML = view === "chart" ? `<span><b class="am">▲▼</b> trader buys, sells</span><span><b style="color:#fff">▲▼</b> you</span><span><b style="color:${COL.yl}">◆</b> real settlement price</span><span><b style="color:#a98645">┆</b> next contract</span>${models ? `<span class="cy">— maker's forecast</span><span class="mg">— trader's forecast</span>` : ""}` : "";
    document.querySelectorAll("#tabs button").forEach((b) => b.classList.toggle("on", b.dataset.v === (view === "chart" ? (isO(sel) ? "opt" : sel) : view))); document.querySelectorAll("[data-tf]").forEach((b) => b.classList.toggle("on", +b.dataset.tf === tf)); $("views").classList.toggle("on", models);
  }
  function paint() { head(); if (view === "chart") chart(); if (view === "crv") curve("main"); if (view === "pnl") pnl("main"); if (view === "opt") { chain(); payout(); } if (SCREEN[view]) SCREEN[view](); curve("curve"); pnl("pnl"); tables(); }

  // ------------------------------------------------------------------ input
  const pick = (p) => { $("lim").value = ""; if (rule(sel).display) say(""); sel = p; view = "chart"; pan = 0; dirty = true; };
  function command(s) {
    s = s.trim().toUpperCase().replace(/\s*GO$/, ""); const [a, b] = s.split(/\s+/), prod = Object.keys(PROD).find((p) => PROD[p] === a || p === a), o = s.replace(/\s/g, "").match(/^([CP])(-?\d+)$/);
    if (!s) return; if (prod) return pick(prod); if (o) { const k = B.keys.find((x) => isO(x) && code(x) === `${o[1]} ${num(+o[2])}`); return k ? pick(k) : say("No such strike this week. Type OPT."); }
    if (a === "TODAY") return goLive(); if (a === "REPLAY") return goReplay(); if (a === "RESET") { saveOrders([]); if (live) goLive(); return say("Your orders on today's quotes were cleared"); }
    if (a === "HEDGE") return hedge(); if ({ CRV: 1, PNL: 1, HELP: 1, OPT: 1, WHY: 1, RISK: 1, GAS: 1, LOG: 1, DEMO: 1, MATCH: 1 }[a]) { view = a.toLowerCase(); dirty = true; return; }
    if (a === "BUY" || a === "SELL") { const mw = parseFloat(b || lots * rule(sel).lot), m = s.match(/@\s*(-?[\d.]+)$/); return mw > 0 ? order(a === "BUY" ? 1 : -1, mw, m ? +m[1] : null) : say("Size in MW, for example BUY 5"); }
    if (a === "PLAY" || a === "PAUSE") { playing = a === "PLAY"; dirty = true; return; } if (a === "1H" || a === "1D") { tf = a === "1H" ? 1 : 11; pan = 0; dirty = true; return; }
    if (/^\d{4}-\d\d-\d\d$/.test(a)) return goReplay(ord(a)); say(`Unknown command: ${a}. Type HELP.`);
  }
  function wire() {
    $("tabs").innerHTML = Object.keys(B.names).map((p) => `<button data-v="${p}">${PROD[p]}</button>`).join("") + ["opt", "risk", "why", "log", "gas", "crv", "pnl", "match", "demo", "help"].map((v) => `<button data-v="${v}">${v.toUpperCase()}</button>`).join("");
    $("tabs").onclick = (e) => { const v = e.target.dataset.v; if (v) { B.names[v] ? pick(v) : (view = v); dirty = true; } }; $("watch").onclick = (e) => { const r = e.target.closest("[data-p]"); if (r) pick(r.dataset.p); };
    $("cmd-form").onsubmit = (e) => { e.preventDefault(); command($("cmd").value); $("cmd").value = ""; }; $("play").onclick = () => { if (ended && !queue.length) reset(start); else playing = !playing; dirty = true; }; $("speed").onchange = (e) => (speed = +e.target.value);
    $("next").onclick = () => { flush(); const d = Math.floor(V.clock / 11) + 1; while (!ended && S.i < S.N && B.clock[S.i] <= d * 11) { hour(true); if (noteDue()) break; } dirty = true; }; $("date").min = date(WARM).toISOString().slice(0, 10); $("date").max = date(B.days - 3).toISOString().slice(0, 10); $("date").onchange = (e) => { if (e.target.value) goReplay(ord(e.target.value)); };
    $("tools").onclick = (e) => { if (e.target.dataset.tf) { tf = +e.target.dataset.tf; pan = 0; } if (e.target.id === "views") models = !models; dirty = true; }; $("sizes").onclick = (e) => { if (e.target.dataset.l) { lots = +e.target.dataset.l; dirty = true; } };
    $("buy").onclick = () => ticket(1); $("sell").onclick = () => ticket(-1); $("lim").oninput = () => (dirty = true); $("mine").onclick = (e) => { const b = e.target.closest("[data-x]"); if (b) drop(+b.dataset.x); };
    $("note").onclick = (e) => { if (e.target.id !== "cont") return; const more = demo && demo.i < demo.notes.length; note = null; if (more) playing = true; else demo = null; dirty = true; };
    $("pane-h").onclick = (e) => { const d = e.target.dataset; if (d.w) { acct = +d.w; dirty = true; } if (d.demo != null) startDemo(+d.demo); if (d.hedge != null) hedge(); if (d.csv != null) saveCsv(); }; $("live").onclick = goLive; $("replay").onclick = () => goReplay();
    $("chain").onclick = (e) => { const t = e.target.closest("[data-c]"); if (t) { $("lim").value = ""; if (rule(sel).display) say(""); sel = t.dataset.c; dirty = true; } }; $("chain").ondblclick = (e) => { const t = e.target.closest("[data-c]"); if (t) pick(t.dataset.c); };
    const m = $("main"); let drag = null; m.onpointermove = (e) => { const r = m.getBoundingClientRect(); hover = { x: e.clientX - r.left, y: e.clientY - r.top }; if (drag) { pan = Math.max(0, Math.min(Math.max(0, group(V.bar[sel]).length - 30), drag.pan + Math.round((e.clientX - drag.x) / (r.width / (bars + 3))))); } dirty = true; }; m.onpointerleave = () => { hover = null; drag = null; dirty = true; }; m.onpointerdown = (e) => (drag = { x: e.clientX, pan }); m.onpointerup = () => (drag = null);
    m.addEventListener("wheel", (e) => { if (view !== "chart") return; e.preventDefault(); bars = Math.max(30, Math.min(400, Math.round(bars * (e.deltaY > 0 ? 1.12 : 0.89)))); dirty = true; }, { passive: false });
    addEventListener("resize", () => (dirty = true)); addEventListener("keydown", (e) => { if (e.target.matches("input,select,button")) return; if (e.key === " ") { e.preventDefault(); playing = !playing; dirty = true; } else if (e.key.length === 1 && !e.ctrlKey && !e.metaKey) $("cmd").focus(); });
    const R = B.rules; $("help").innerHTML = `<h3>What this is</h3><p>A market maker quotes GB power for tomorrow and next week. It re-estimates every price hourly from 07:00 to 17:00 UK time, using only data that had been published by then, and moves its quote after each trade. A trader with its own forecast, simulated customers and the person at the screen trade against it. Quotes are simulated. Each contract settles at the real N2EX auction price.</p>
      <h3>Commands</h3><table>${[["DA, DAP", "Day-ahead base and peak. No quote at 10:00, when the auction is held."], ["W1, W1P", "Week ahead base and peak, quoted Monday to Friday of the week before."], ["WE", "Weekend base, quoted Monday to Friday 09:00."], ["W2, M1", "Two weeks and month ahead. Shown for information. The two-week forecast does not beat a recent average, and there are too few months to judge."], ["OPT", "Options on week ahead. Click one to trade it, double-click for its chart."], ["C 100, P 100", "Chart of the call or put with that strike."], ["CRV, PNL", "Forward curve and profit."], ["BUY 5, SELL 5", "Trade 5 MW of the product shown."], ["BUY 5 @ 80", "Wait to buy 5 MW at £80 or better."], ["RISK, HEDGE", "Possible losses, and a week-ahead trade that offsets the price risk of your options."], ["WHY", "Splits the profit into price, volatility, time and spread."], ["LOG", "Your trades with your reasons, and how often you were right."], ["GAS", "Power price against the gas cost of a gas-fired plant."], ["DEMO", "Four replays with notes."], ["MATCH", "Score of the contest between the market maker and the trader."], ["1H, 1D", "Hourly or daily candles. The mouse wheel zooms and dragging moves the chart."], ["2022-08-24", "Start a new replay from this date with a new pot."], ["TODAY, REPLAY", "Quotes of the current day, or past days."], ["RESET", "Clear your orders on today's quotes."], ["Space", "Pause or play."]].map((r) => `<tr><td>${r[0]}</td><td>${r[1]}</td></tr>`).join("")}</table>
      <h3>Today</h3><p>New quotes are added hourly from 07:00 to 17:00. They depend on a free GitHub timer and can arrive late, so the clock shows the hour of the last quote. Hours from 11:00 wait for the auction result, usually published by 12:00. Each hour uses only data published by then and is never changed afterwards. Both sides and you have an account that started on ${date(ord(LV.from)).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" })}. Your orders are kept in this browser only.</p>
      <h3>Options</h3><p>A call pays the amount by which the week's average N2EX price ends above the strike, and a put the amount below it. Five strikes are fixed on Monday morning around the public forecast, so a large move can leave them all far from the price. The last quote is on Friday at 17:00. Prices use the Bachelier model, which allows negative prices, with the market maker's week-ahead forecast. The standard deviation comes from its own forecast errors over the last 26 weeks, relative to the price level. It is not a market volatility. Delta is the change in value per £1 on the week, gamma the change in delta, vega the change per £1 of standard deviation, and theta the change by the next quoting day. A bought option ties up its value as deposit. A sold option ties up the same deposit as the week itself.</p>
      <h3>Your own price</h3><p>With a price in the box, the order waits. It trades when the market maker's quote reaches it, or when the trader or a customer finds it better than the market maker's price. That makes you a market maker as well. Capital is checked when it trades. The order ends when the contract stops being quoted. These orders are only for the person at the screen and are not part of the contest.</p>
      <h3>Capital</h3><p>The trader and the person at the screen each start with ${gbp(R.pot)}. Every open MWh ties up a deposit of ${R.deposit} times the recent forecast error of the product. An order is cut when the free capital does not cover the deposit. A position can be closed early while its contract is still quoted; otherwise it settles at the auction price. Equity and the profit chart value open positions at a public forecast that neither side controls. "If closed" uses the current bid or offer.</p>
      <h3>Market maker</h3><p>It shows ${R.levels} prices on each side with a size at each. Larger orders take the best price first and then the next. Its position in each contract is limited, and it stops quoting the side that would take it over the limit.</p>
      <h3>Candles</h3><p>Open, high, low and close of the market maker's mid-price, including the prices of trades. A new week-ahead contract starts every Monday and a new day-ahead contract at 11:00 every day.</p><h3>Status</h3><p>The contest rules are locked since 23 December 2026. The market maker and the trader are the two sealed entries. The season counts from 1 January 2027. MATCH shows the score.</p>`;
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

  // ------------------------------------------------------------------ risk, breakdown, journal, gas, demos
  const who = () => acct || (V.journal.length ? 2 : 1), pane = (h, chart = true) => { const p = $("pane-h"); if (p.innerHTML !== h) p.innerHTML = h; $("pane-v").hidden = !chart; };
  const whoBar = () => `<div class="wh"><button data-w="2" class="${who() === 2 ? "on" : ""}">YOU</button><button data-w="1" class="${who() === 1 ? "on" : ""}">TRADER</button></div>`, money = (v) => `<td class="${cls(Math.round(v))}">${gbp(v)}</td>`;
  // open positions with the price and standard deviation the market maker uses now; after the last quote, its forecast
  function held(w) {
    const now = Math.floor(V.clock / 11) + (V.clock % 11 >= 4 ? 1 : 0), L = []; for (const c of S.live) { const n = S.pos[w][c], a = V.ex[w].at[c]; if (!n || !a) continue; const s = ord(B.start[c]), z = ord(B.end[c]), left = Math.max(0, Math.min(1, (z - Math.max(now, s - 1)) / (z - s + 1))); L.push({ c, n, F: a.F, sd: a.sd, left }); } return L;
  }
  const spark = (v) => (v > 0 ? "up" : "dn");
  function why() {
    const w = who(), E = V.ex[w], d = Math.floor(V.clock / 11), dow = (date(d).getUTCDay() + 6) % 7, T = E.sum(start), cols = [["Today", E.sum(d)], ["This week", E.sum(Math.max(start, d - dow))], ["Since start", T]], N = { price: "Price moves", vol: "Volatility", time: "Time passing", spread: "Bid-offer spread" };
    if (w === 2 && !V.journal.length) return pane(whoBar() + `<p>No trades yet. Buy or sell something, or look at the trader.</p>`, false);
    const parts = Object.keys(N).map((k) => [k, T[k]]).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1])), best = parts[0], other = parts.find((p) => p[1] * best[1] < 0 && Math.abs(p[1]) >= 0.5), nm = { price: "price moves", vol: "volatility", time: "time passing", spread: "the bid-offer spread" }, verb = (p) => `${nm[p[0]]} ${p[1] > 0 ? "made" : "cost"} ${gbp(Math.abs(p[1]))}`;
    const line = Math.abs(best[1]) < 0.5 ? "Nothing has moved yet." : `${verb(best)[0].toUpperCase() + verb(best).slice(1)}${other ? `, but ${verb(other)}` : ""}.`, pub = w === 2 ? S.account(2)[0] - B.rules.pot - T.total : null;
    pane(whoBar() + `<p class="big">${line}</p><table><tr><th class="l"></th>${cols.map((c) => `<th>${c[0]}</th>`).join("")}</tr>${Object.keys(N).map((k) => `<tr><td class="l">${N[k]}</td>${cols.map((c) => money(c[1][k])).join("")}</tr>`).join("")}<tr class="tot"><td class="l">Result at the market maker's prices</td>${cols.map((c) => money(c[1].total)).join("")}</tr>${pub != null && Math.abs(pub) >= 0.5 ? `<tr><td class="l dim">Difference to the public forecast</td><td></td><td></td>${money(pub)}</tr><tr><td class="l dim">Profit shown under Capital</td><td></td><td></td>${money(T.total + pub)}</tr>` : ""}</table><p>Price includes the market maker's reaction to trades. Time is the normal daily loss of value of options. Volatility is any other change of the standard deviation. Spread is the trade price against the mid-price just before.</p>`);
    const q = canvas("pane-c"); if (!q) return; const { g, W, H } = q, D = []; for (let i = Math.max(start, d - Math.max(6, Math.min(59, Math.floor((W - 60) / 14)))); i <= d; i++) D.push([i, E.days[i] || { price: 0, vol: 0, time: 0, spread: 0 }]); const Z = [["price", COL.amber, "PRICE"], ["vol", COL.mg, "VOLATILITY"], ["time", COL.cy, "TIME"], ["spread", COL.dn, "SPREAD"]];
    let hi = 1, lo = -1; for (const [, x] of D) { hi = Math.max(hi, Z.reduce((a, z) => a + Math.max(0, x[z[0]]), 0)); lo = Math.min(lo, Z.reduce((a, z) => a + Math.min(0, x[z[0]]), 0)); } const L = 56, R = W - 8, top = 22, bot = H - 20, Y = (v) => top + ((hi - v) / (hi - lo)) * (bot - top), bw = Math.min(46, (R - L) / D.length);
    for (const t of ticks(lo, hi, 4)) { g.strokeStyle = t ? "#15181c" : "#3a3f46"; g.beginPath(); g.moveTo(L, Y(t)); g.lineTo(R, Y(t)); g.stroke(); text(g, k(t), L - 5, Y(t), COL.dim, "right"); } let lx = L; for (const [, col, n] of Z) { text(g, "■ " + n, lx, 9, col); lx += g.measureText("■ " + n).width + 14; }
    const every = Math.ceil(52 / bw); D.forEach(([i, x], j) => { let u = 0, v = 0; const X0 = L + j * bw + 1; for (const [z, col] of Z) { g.fillStyle = col; const a = x[z]; if (a > 0) { g.fillRect(X0, Y(u + a), Math.max(1, bw - 2), Y(u) - Y(u + a)); u += a; } else if (a < 0) { g.fillRect(X0, Y(v), Math.max(1, bw - 2), Y(v + a) - Y(v)); v += a; } } if (j % every === 0) text(g, fmtD(i), Math.max(L + 16, X0 + bw / 2), bot + 11, COL.dim, "center"); });
  }
  // MW of week ahead that would make the price risk of the quoted week and its options zero
  function weekDelta() { const w = V.book.W1B; if (!w) return null; return held(2).filter((p) => B.under[p.c] === w.c).reduce((a, p) => a + Tools.delta(B, p), 0); }
  function hedge() { flush(); const x = weekDelta(), n = x == null ? 0 : Math.round(Math.abs(x)); if (!n) return say(x == null ? "The week ahead is not quoted now" : "No price risk to offset in the week ahead"); order(x > 0 ? -1 : 1, n, null, "Hedge", "W1B"); }
  function risk() {
    const w = who(), P = held(w), day = Math.floor(V.clock / 11), DR = Tools.dayRisk(B, P, X, day); if (!P.length) return pane(whoBar() + `<p>${w === 2 ? "You have" : "The trader has"} no open positions.</p>`, false);
    const wk = weekDelta(), n = wk == null ? 0 : Math.round(Math.abs(wk)), pc = (x) => `${x > 0 ? "+" : "−"}${Math.round(Math.abs(x) * 100)}%`, opt = P.some((p) => B.kind[p.c]);
    const rows = [[`Prices ${pc(X.up.rel)}, as in the week of ${label(X.up.c)} ${B.start[X.up.c].slice(0, 4)}`, Tools.change(B, P, X.up.rel)], [`Prices ${pc(X.down.rel)}, as in the week of ${label(X.down.c)} ${B.start[X.down.c].slice(0, 4)}`, Tools.change(B, P, X.down.rel)]]; if (opt) rows.push(["Volatility up by half, same price", Tools.change(B, P, 0, 1.5)], ["One day passes, nothing else changes", Tools.change(B, P, 0, 0.923)]);
    pane(whoBar() + `<table>${DR ? `<tr><td class="l big">Bad day (1 in 20)</td>${money(Math.min(0, DR.bad))}<td class="l dim wrap">&nbsp;or worse, from the last ${DR.n} weekdays of price moves</td></tr><tr><td class="l">Worst of those days</td>${money(DR.worst.v)}<td class="l dim">&nbsp;a day like ${fmtD(DR.worst.day, { day: "numeric", month: "short", year: "numeric" })}</td></tr>` : `<tr><td class="l dim">Fewer than 60 past days, so no daily loss estimate yet</td></tr>`}${rows.map(([t, v]) => `<tr><td class="l wrap">${t}</td>${money(v)}</tr>`).join("")}</table>` +
      (w === 2 && wk != null && P.some((p) => B.under[p.c] === V.book.W1B.c) ? `<p>Your week ${label(V.book.W1B.c)} moves like <b class="am">${sg(wk, 1)} MW</b> of week ahead, options included. ${n ? `<button class="go" data-hedge="1">HEDGE: ${wk > 0 ? "SELL" : "BUY"} ${n} MW</button>` : "Less than 1 MW is left to hedge."}</p>` : "") + `<p>The two large moves are the biggest between a last week-ahead quote and its settlement since 2022, so an early replay sees later events here. All open positions move together by the same percentage.</p>`);
    const q = canvas("pane-c"); if (!q) return; const { g, W, H } = q, N = 81, xs = Array.from({ length: N }, (_, i) => -0.6 + (1.2 * i) / (N - 1)), A = xs.map((x) => Tools.change(B, P, x)), Z = xs.map((x) => Tools.change(B, P, x, 1, true)); let lo = Math.min(0, ...A, ...Z), hi = Math.max(0, ...A, ...Z); const pd = Math.max(100, (hi - lo) * 0.08); lo -= pd; hi += pd;
    const L = 56, R = W - 10, top = 24, bot = H - 20, XX = (i) => L + (i / (N - 1)) * (R - L), Y = (v) => top + ((hi - v) / (hi - lo)) * (bot - top); for (const t of ticks(lo, hi, 4)) { g.strokeStyle = t ? "#15181c" : "#3a3f46"; g.beginPath(); g.moveTo(L, Y(t)); g.lineTo(R, Y(t)); g.stroke(); text(g, k(t), L - 5, Y(t), COL.dim, "right"); }
    g.strokeStyle = "#3a3f46"; g.beginPath(); g.moveTo(XX(40), top); g.lineTo(XX(40), bot); g.stroke(); for (const p of [-50, -25, 0, 25, 50]) text(g, (p > 0 ? "+" : p < 0 ? "−" : "") + Math.abs(p) + "%", XX(((p / 100 + 0.6) / 1.2) * (N - 1)), bot + 11, COL.dim, "center");
    for (const [V1, col] of opt ? [[Z, COL.cy], [A, COL.amber]] : [[A, COL.amber]]) { g.strokeStyle = col; g.lineWidth = 1.8; g.beginPath(); V1.forEach((v, i) => (i ? g.lineTo(XX(i), Y(v)) : g.moveTo(XX(i), Y(v)))); g.stroke(); } g.lineWidth = 1; text(g, "PROFIT IF PRICES MOVE:", L, 9, COL.dim); const x1 = L + g.measureText("PROFIT IF PRICES MOVE:").width + 10; text(g, "━ NOW", x1, 9, COL.amber); if (opt) text(g, "━ AT SETTLEMENT", x1 + 56, 9, COL.cy);
  }
  const valueOf = (c) => (S.settled[c] != null ? [S.settled[c], true] : [V.last[c], false]);
  function log() {
    const Q = Tools.score(V.journal, valueOf), y = S.account(2)[0] - B.rules.pot, t = S.account(1)[0] - B.rules.pot, cell = (n, v, c = "") => `<tr><td class="l">${n}</td><td class="${c}">${v}</td></tr>`, esc = (s) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
    pane(`<table>${cell("Your profit since the start", gbp(y), cls(Math.round(y)))}${cell("The trader's profit", gbp(t), cls(Math.round(t)))}${cell("You against the trader", (y >= t ? "ahead by " : "behind by ") + gbp(Math.abs(y - t)), cls(Math.round(y - t)))}${cell("Settled trades that made money", Q.hit == null ? "none settled yet" : `${Math.round(Q.hit * 100)}% of ${Q.settled}`)}${Q.win != null ? cell("Average win", gbp(Q.win), "up") : ""}${Q.lose != null ? cell("Average loss", gbp(Q.lose), "dn") : ""}</table>` +
      (Q.trades ? `<div class="wh" style="margin:10px 0 6px"><button data-csv="1">SAVE AS CSV</button></div><div style="overflow-x:auto"><table><tr><th class="l">Time</th><th class="l">Trade</th><th>Price</th><th>Now</th><th>Result</th><th class="l">Why</th></tr>${[...Q.rows].reverse().slice(0, 80).map((r) => `<tr><td class="l dim">${fmtD(Math.floor(r.clock / 11))} ${hh(7 + (r.clock % 11))}:00</td><td class="l">${r.side > 0 ? "Buy" : "Sell"} ${r.mw} ${code(B.key[r.c], r.c)} <span class="dim">${label(r.c)}</span></td><td>${px(r.price)}</td><td>${px(r.now)}${r.settled ? ' <span style="color:var(--yl)">◆</span>' : ""}</td>${money(r.result)}<td class="l wrap">${r.why ? esc(r.why) : '<span class="dim">no reason given</span>'}</td></tr>`).join("")}</table></div><p>◆ settled. Open trades are valued at the current mid-price. Each trade is judged by itself, so a hedge can lose while doing its job.</p>` : `<p>No trades yet. Type a reason under the order book before you trade, and it appears here.</p>`), false);
  }
  function saveCsv() {
    const q = (s) => { s = String(s); if (/^[=+@\t]/.test(s) || /^-\D/.test(s)) s = "'" + s; return `"${s.replace(/"/g, '""')}"`; }, R = Tools.score(V.journal, valueOf).rows.map((r) => [`${date(Math.floor(r.clock / 11)).toISOString().slice(0, 10)} ${hh(7 + (r.clock % 11))}:00`, r.side > 0 ? "buy" : "sell", r.mw, code(B.key[r.c], r.c).replace("−", "-"), B.start[r.c], B.end[r.c], r.price.toFixed(2), r.now.toFixed(2), r.settled ? "yes" : "no", r.result.toFixed(0), r.why].map(q).join(","));
    const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([["time,side,mw,product,from,to,price,value,settled,result,why", ...R].join("\n")], { type: "text/csv" })); a.download = "trades.csv"; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
  const EFF = 0.49;                                                // share of the gas energy that a modern gas plant turns into power
  function gas() {
    const d = Math.floor(V.clock / 11), P = []; for (let i = d - 119; i <= d; i++) if (i >= 0) P.push({ d: i, p: CV.base[i], g: i < d && GAS.sap[i] === GAS.sap[i] && i < GAS.sap.length ? GAS.sap[i] / EFF : NaN }); let last = null; for (const x of P) if (x.g === x.g) last = x; if (!last) return pane("<p>No gas price for these days.</p>", false);
    const w = V.book.W1B, both = P.filter((x) => x.g === x.g && x.p === x.p), m = both.slice(-30).reduce((a, x) => a + x.p - x.g, 0) / Math.max(1, Math.min(30, both.length)), t = w ? w.mid - last.g : null;
    pane(`<table><tr><td class="l">Gas price, ${fmtD(last.d)}</td><td>£${(last.g * EFF).toFixed(2)}</td><td class="l dim">&nbsp;per MWh of gas</td></tr><tr><td class="l">Gas needed for 1 MWh of power</td><td>£${last.g.toFixed(2)}</td><td class="l dim">&nbsp;at 49% efficiency</td></tr><tr><td class="l">Spark spread, last ${Math.min(30, both.length)} days</td><td class="${spark(m)}">${gbp(m)}</td><td class="l dim">&nbsp;day-ahead power minus gas cost</td></tr>${t != null ? `<tr><td class="l">Spark spread, week ahead</td><td class="${spark(t)}">${gbp(t)}</td><td class="l dim">&nbsp;at the latest gas price</td></tr>` : ""}</table><p>For viewing, not for trading. The gas price is the daily System Average Price, published weekly by the ONS, so the latest days can be missing. Carbon costs are not included, so a real plant earns less than shown.</p>`);
    const q = canvas("pane-c"); if (!q) return; const { g, W, H } = q, v = P.flatMap((x) => [x.p, x.g]).filter((x) => x === x); let lo = Math.min(0, ...v), hi = Math.max(...v) * 1.06; const L = 44, R = W - 8, top = 22, bot = H - 20, XX = (i) => L + ((i + 0.5) * (R - L)) / P.length, Y = (z) => top + ((hi - z) / (hi - lo)) * (bot - top);
    for (const t of ticks(lo, hi, 5)) { g.strokeStyle = "#15181c"; g.beginPath(); g.moveTo(L, Y(t)); g.lineTo(R, Y(t)); g.stroke(); text(g, t.toFixed(0), L - 5, Y(t), COL.dim, "right"); } const bw = (R - L) / P.length; P.forEach((x, i) => { if (x.p === x.p && x.g === x.g) { g.fillStyle = x.p > x.g ? "rgba(31,217,123,.28)" : "rgba(255,82,82,.4)"; g.fillRect(XX(i) - bw / 2, Math.min(Y(x.p), Y(x.g)), bw, Math.abs(Y(x.p) - Y(x.g))); } if ((P.length - 1 - i) % Math.ceil(60 / bw) === 0) text(g, fmtD(x.d), Math.min(XX(i), R - 18), bot + 11, COL.dim, "center"); });
    for (const [z, col] of [["g", COL.cy], ["p", COL.amber]]) { g.strokeStyle = col; g.lineWidth = 1.6; g.beginPath(); let on = false; P.forEach((x, i) => { if (x[z] !== x[z]) { on = false; return; } on ? g.lineTo(XX(i), Y(x[z])) : g.moveTo(XX(i), Y(x[z])); on = true; }); g.stroke(); } g.lineWidth = 1; text(g, "━ DAY-AHEAD POWER", L, 9, COL.amber); text(g, "━ GAS COST OF THAT POWER", L + 130, 9, COL.cy);
  }
  function match() {
    const cols = [["2022–23", CT.backtest], ["2024–26", CT.warmup], ["Season 2027", SEA && SEA.score]], w = CT.warmup, row = (n, k, col) => `<tr><td class="l" style="color:${col}">${n}</td>${cols.map(([, s]) => (s ? money(s[k]) : '<td class="dim">from 1 Jan</td>')).join("")}</tr>`;
    const now = SEA ? SEA.score : w; pane(`<p class="big">The ${now.leader} ${SEA ? "leads the season" : "won the 2024–26 warm-up"} by ${gbp(now.lead)}.</p><table><tr><th class="l"></th>${cols.map((c) => `<th>${c[0]}</th>`).join("")}</tr>${row("Market maker", "maker", COL.up)}${row("Trader", "trader", COL.amber)}${row("Customers", "customers", COL.dim)}</table>
      <p>Two programs, written separately and sealed before either was revealed, trade under locked rules. Both were tuned on 2022–23 only. 2024–26 was played once as a warm-up. Only the season counts. Figures are the mean of 20 random sets of customers. The rest of this terminal shows one set, and the trader starts there with a fresh £500,000, so its profit differs.</p>`);
    const q = canvas("pane-c"); if (!q) return; const { g, W, H } = q, n0 = ord(CT.first), A = {}; let lo = 0, hi = 0; for (const s of ["maker", "trader"]) { let a = 0; const D = SEA ? [...CT[s], ...new Array(Math.max(0, ord("2027-01-01") - n0 - CT[s].length)).fill(0), ...SEA[s]] : CT[s]; A[s] = Array.from(D, (v) => (a += v)); lo = Math.min(lo, ...A[s]); hi = Math.max(hi, ...A[s]); } const pd = (hi - lo) * 0.05; lo -= pd; hi += pd;
    const mil = (v) => (v < 0 ? "−" : "") + "£" + Math.abs(v / 1e6).toFixed(0) + "m", n = A.maker.length, L = 56, R = W - 10, top = 24, bot = H - 20, XX = (i) => L + (i / (n - 1)) * (R - L), Y = (v) => top + ((hi - v) / (hi - lo)) * (bot - top); for (const t of ticks(lo, hi, 5)) { g.strokeStyle = t ? "#15181c" : "#3a3f46"; g.beginPath(); g.moveTo(L, Y(t)); g.lineTo(R, Y(t)); g.stroke(); text(g, mil(t), L - 5, Y(t), COL.dim, "right"); }
    for (let i = 0; i < n; i++) { const d = date(n0 + i); if (d.getUTCMonth() === 0 && d.getUTCDate() === 1) text(g, String(d.getUTCFullYear()), Math.min(XX(i) + 2, R - 26), bot + 11, COL.dim); }
    for (const [d, s] of [[CT.cut, "WARM-UP"], ["2027-01-01", "SEASON"]]) { const i = ord(d) - n0; if (i <= 0 || i >= n) continue; g.strokeStyle = "#3a3f46"; g.beginPath(); g.moveTo(XX(i), top); g.lineTo(XX(i), bot); g.stroke(); text(g, s, XX(i) + 4, top + 6, COL.dim); }
    for (const [s, col] of [["maker", COL.up], ["trader", COL.amber]]) { g.strokeStyle = col; g.lineWidth = 1.6; g.beginPath(); A[s].forEach((v, i) => (i ? g.lineTo(XX(i), Y(v)) : g.moveTo(XX(i), Y(v)))); g.stroke(); } g.lineWidth = 1; text(g, "━ MARKET MAKER", L, 9, COL.up); text(g, "━ TRADER", L + 112, 9, COL.amber); text(g, "TOTAL PROFIT", R, 9, COL.dim, "right");
  }
  function demos() { pane(`<p>Each replay stops at every note. Trade along with your own £500,000, or watch the market maker and the trader.</p><div class="cards">${window.Demos.map((d, i) => `<div class="card"><h3>${d.title}</h3><p>${d.about}</p><button class="go" data-demo="${i}">▶ START</button></div>`).join("")}</div>`, false); }
  function startDemo(i) { const d = window.Demos[i]; goReplay(ord(d.from)); demo = { ...d, i: 0 }; pick(d.sel); models = false; tf = 1; speed = 4; $("speed").value = "4"; playing = true; dirty = true; }
  // stops the replay when the next note of a demo is reached
  function noteDue() { if (!demo || demo.i >= demo.notes.length) return false; const n = demo.notes[demo.i], at = ord(n[0].slice(0, 10)) * 11 + +n[0].slice(11) - 7; if (V.clock < at) return false; demo.i++; note = n; playing = false; dirty = true; return true; }
  const SCREEN = { match, why, risk, log, gas, demo: demos };

  // ------------------------------------------------------------------ today and replay
  function goReplay(day) { live = false; demo = null; playing = !matchMedia("(prefers-reduced-motion: reduce)").matches; reset(day == null ? B.days - 40 : day); }
  function goLive() { live = true; demo = null; reset(ord(LV.from)); while (hour(true)); ended = true; dirty = true; }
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
    B = Desk.expand(B); B.opts = {}; B.ids = {}; B.key = B.prod.map((p, c) => { if (p !== "OPT") return p; const L = (B.opts[B.under[c]] = B.opts[B.under[c]] || []); L.push(c); return "O" + (L.length - 1); }); B.keys = [...Object.keys(B.names), ...Array.from({ length: 10 }, (_, i) => "O" + i)]; B.prod.forEach((_, c) => (B.ids[ident(c)] = c)); X = Tools.shocks(B); if (window.desk) window.desk.B = B;
  }
  const get = (f, o) => fetch(`data/${f}`, o).then((r) => { if (!r.ok) throw new Error(`${f}: ${r.status}`); return r.json(); });
  // loads day files that are new or have grown; true when something was added
  async function update() {
    const L = await get("live.json", { cache: "no-cache" }); if (LV && L.last === LV.last) return false; const want = L.days.filter((d) => !files[d] || d >= LV.last.slice(0, 10)); LV = L;
    for (const X of await Promise.all(want.map((d) => get(`live/${d}.json`, { cache: "no-cache" })))) { files[X.day] = 1; join(X); } return true;
  }

  function loop(ts) {
    requestAnimationFrame(loop); const dt = Math.min(0.1, (ts - last) / 1000 || 0); last = ts;
    if (playing && !(ended && !queue.length)) { acc += dt * speed; if (speed >= 4) { while (acc >= 1) { acc -= 1; if (!hour(true) || noteDue()) break; } } else { if (!queue.length) { hour(false); acc = 0; loop.n = queue.length; } const done = loop.n - Math.floor(Math.min(1, acc) * loop.n); while (queue.length > done) show(queue.shift()); if (acc >= 1) { flush(); noteDue(); } } }
    if (dirty) { dirty = false; paint(); }
  }
  Promise.all(["book", "curve", "news", "gas", "contest"].map((f) => get(f + ".json", { cache: "no-cache" }))).then(async ([b, c, n, g, t]) => {
    CT = { ...t, maker: dec(t.maker), trader: dec(t.trader) }; get("season.json", { cache: "no-cache" }).then((s) => { SEA = s; dirty = true; }).catch(() => {});
    GAS = { last: g.last, sap: dec(g.sap) };
    raw = b; for (const x of ["settle", "clock", "c", "left", "flag", "maker", "trader", "public", "unc", "sdm", "sdt", "sdp"]) raw[x] = Array.from(dec(raw[x])); T0 = Date.parse(b.first + "T00:00Z"); CV = { curve: Array.from(dec(c.curve)), base: Array.from(dec(c.base)), peak: Array.from(dec(c.peak)) }; NW = n;
    await update(); prepare(); window.desk = { get S() { return S; }, get V() { return V; }, B, command }; wire(); goLive(); requestAnimationFrame(loop);
    setInterval(async () => { try { if (!document.hidden && (await update())) { prepare(); if (live) goLive(); else goReplay(start); } } catch (e) {} }, 120000);
  }).catch((e) => { document.querySelector("main").innerHTML = `<p style="padding:20px">The data could not be loaded. ${e.message}</p>`; });
})();
