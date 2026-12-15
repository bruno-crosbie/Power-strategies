// Rolling ML tab: walk-forward replay, monthly window map, parameter surface, search, adaptive layer,
// model families and validation design. Engine in rolling-engine.js, 3D drawing in rolling-3d.js.
(function () {
  const $ = Lab.$, P = LabPlot, E = RollEngine, gbp = P.gbp, gbpS = P.gbpShort;
  const fmtD = (v) => (v ? v + " d" : "all");
  const PARAMS = {
    window: { label: "Training window", vals: [7, 14, 21, 30, 45, 60, 90, 120, 180, 270, 365, 540, 730, 1095, 0], fmt: fmtD, def: 10, hint: "Days of history in each fit. 'all' is an expanding window." },
    halflife: { label: "Decay half-life", vals: [0, 7, 14, 30, 60, 90, 180, 365, 730], fmt: (v) => (v ? v + " d" : "none"), def: 0, hint: "Weight on a day halves every half-life. Applies inside the window." },
    alpha: { label: "Ridge penalty α", vals: [0.001, 0.003, 0.01, 0.03, 0.1, 0.3, 1, 3, 10, 30, 100], fmt: (v) => String(v), def: 4, hint: "Penalty on standardised coefficients. Larger values shrink all of them towards zero." },
    every: { label: "Retrain interval", vals: [1, 2, 3, 7, 14, 30, 60, 90, 180], fmt: (v) => v + " d", def: 3, hint: "Days between refits." },
    gap: { label: "Gap before trading", vals: [0, 1, 2, 3, 7, 14, 30], fmt: (v) => v + " d", def: 1, hint: "Days between the end of the training window and the first traded day." },
    clip: { label: "Target clip", vals: [10, 20, 30, 50, 75, 100, 150, 200, 300, 500, 1000, 0], fmt: (v) => (v ? "±£" + v : "none"), def: 5, hint: "Training targets are clipped so that rare price spikes do not dominate the fit." },
    xclip: { label: "Input clip", vals: [0, 1, 1.5, 2, 2.5, 3, 4, 5, 6], fmt: (v) => (v ? "±" + v + "σ" : "off"), def: 5, hint: "Inputs are clipped to the training mean ± this many std. devs before prediction, which limits extrapolation on unseen extremes." },
    theta: { label: "Entry threshold", vals: [0, 1, 2, 3, 5, 7.5, 10, 15, 20, 30], fmt: (v) => "£" + v + "/MWh", def: 4, hint: "Trade only when |predicted SIP − MID| is at least this." },
    full: { label: "Full size at", vals: [5, 10, 15, 20, 30, 50, 100], fmt: (v) => "£" + v + "/MWh", def: 3, hint: "Predicted spread at which the full 50 MW is traded." },
    cost: { label: "Trading cost", vals: [0, 0.5, 1, 1.5, 2, 3, 4, 5], fmt: (v) => "£" + v + "/MWh", def: 2, hint: "Fees and bid-offer on every MWh traded." },
  };
  const KEYS = Object.keys(PARAMS);
  const SHORT = ["NIV last", "NIV 2h", "NIV 24h", "Spread last", "Spread 2h", "Spread 24h", "Shape 28d", "Wind fc", "Wind rev", "Demand fc", "MID mom", "ToD sin", "ToD cos"];
  const COLS = ["--s1", "--s2", "--s3", "--s4", "--s7"];
  const LB = [7, 14, 30, 60, 90, 180, 365, 730], MG = [0, 0.25, 0.5, 1, 1.5, 2, 3, 5], ETA = [0, 0.5, 1, 2, 4, 8, 16, 32];
  const SPEED = [2, 4, 8, 15, 30, 60, 120, 240];
  const MODEL_NAMES = { ridge: "Ridge", logistic: "Logistic", lgbm: "LightGBM", extratrees: "Extra trees", knn: "kNN", mlp: "MLP" };

  const st = {
    idx: Object.fromEntries(KEYS.map((k) => [k, PARAMS[k].def])), feats: null,
    rep: { k: 0, playing: false, raf: 0 },
    s: { x: "window", y: "alpha", metric: "sharpe", period: "sel", cont: true, cells: null, key: "", queue: [], raf: 0, done: false },
    ad: { rule: "leader", score: "sharpe", lb: 5, margin: 1, eta: 3, every: 30, set: "grid", t: 1, playing: false, raf: 0 },
    view: "all",
    zoo: { period: "sel", model: 0 },
  };
  const M = {}; let Z = null, ready = false, sliders = {}, trialsMain, trialsAd;
  const cfg = (over = {}) => { const c = {}; KEYS.forEach((k) => (c[k] = PARAMS[k].vals[st.idx[k]])); c.feats = st.feats.slice(); return Object.assign(c, over); };
  const vEnd = () => (Lab.testOpen ? E.D : E.selEnd);
  const ms = (d) => E.dayMs(d);
  const c = (n) => Lab.c(n);
  const fmtSh = (v) => (isFinite(v) ? v.toFixed(2) : "–");

  // ================================================================ init
  Lab.hooks.rolling = async () => {
    const J = await Lab.load("rolling");
    E.init(J); M.J = J;
    st.feats = [...Array(E.k).keys()];
    Lab.load("rolling_live").then((L) => { M.live = L; renderLive(); }).catch(() => { $("ro-live-card").style.display = "none"; });
    Lab.load("rolling_zoo").then((z) => { Z = z; if (ready) { renderZoo(); summary(); if (st.ad.set === "zoo") renderAdaptive(); } }).catch(() => {});
    buildControls();
    ready = true;
    Lab.roll = { cfg, adOpts, SHORT, LB, MG, st };   // shared with the pipeline animation (roll-flow.js)
    runMain();
    setTimeout(() => { monthly(); validation(); buildSurface(true); }, 30);
  };
  Lab.onLock.push(() => { if (!ready) return; renderLive(); drawMain(); drawExtras(); monthly(); validation(); drawSurface(); renderAdaptive(); renderZoo(); renderOverfit(); drawBO(); summary(); });

  function buildControls() {
    $("ro-sliders").innerHTML = KEYS.map((k) => `<div class="ctl"><label>${PARAMS[k].label} <b id="ro-p-${k}-v"></b></label><input type="range" id="ro-p-${k}" min="0" max="${PARAMS[k].vals.length - 1}" step="1" value="${st.idx[k]}"><div class="hint">${PARAMS[k].hint}</div></div>`).join("");
    KEYS.forEach((k) => { sliders[k] = Lab.slider("ro-p-" + k, (i) => PARAMS[k].fmt(PARAMS[k].vals[i]), (i) => { st.idx[k] = i; changed(); }); });
    Lab.slider("ro-speed", (i) => SPEED[i] + " refits/s", () => {});
    const chips = $("ro-feats");
    chips.innerHTML = SHORT.map((s, i) => `<button class="chip on" data-f="${i}" title="${M.J.feats[i].label} (${M.J.feats[i].unit || "unitless"})">${s}</button>`).join("");
    chips.addEventListener("click", (e) => {
      const b = e.target.closest(".chip"); if (!b) return; const f = +b.dataset.f;
      if (st.feats.includes(f)) { if (st.feats.length <= 1) return; st.feats = st.feats.filter((x) => x !== f); } else st.feats = [...st.feats, f].sort((a, b2) => a - b2);
      b.classList.toggle("on", st.feats.includes(f)); changed();
    });
    document.querySelectorAll("#tab-rolling [data-preset]").forEach((b) => (b.onclick = () => {
      KEYS.forEach((k) => (st.idx[k] = PARAMS[k].def));
      const p = b.dataset.preset;
      if (p === "short") st.idx.window = 3;
      if (p === "noclip") st.idx.xclip = 0;
      if (p === "decay") { st.idx.window = 14; st.idx.halflife = 5; }
      KEYS.forEach((k) => sliders[k].set(st.idx[k])); changed();
    }));
    $("ro-play").onclick = togglePlay; $("ro-step").onclick = () => { stopReplay(); st.rep.k = Math.min(maxK(), Math.floor(st.rep.k) + 1); drawMain(); };
    $("ro-end").onclick = () => { stopReplay(); st.rep.k = maxK(); drawMain(); };
    trialsMain = Lab.trials("ro-trials", E.selEnd - E.first, "selection period");

    // surface controls
    const opts = KEYS.map((k) => `<option value="${k}">${PARAMS[k].label}</option>`).join("");
    $("ro-sx").innerHTML = opts; $("ro-sy").innerHTML = opts; $("ro-sx").value = st.s.x; $("ro-sy").value = st.s.y;
    $("ro-sx").onchange = (e) => { if (e.target.value === st.s.y) { st.s.y = st.s.x; $("ro-sy").value = st.s.y; } st.s.x = e.target.value; buildSurface(true); };
    $("ro-sy").onchange = (e) => { if (e.target.value === st.s.x) { st.s.x = st.s.y; $("ro-sx").value = st.s.x; } st.s.y = e.target.value; buildSurface(true); };
    Lab.seg("ro-sm", (v) => { st.s.metric = v; drawSurface(); });
    Lab.seg("ro-sp", (v) => { st.s.period = v; drawSurface(); });
    $("ro-sbuild").onclick = () => buildSurface(true);
    $("ro-sspin").onclick = () => { M.s3d.spin = !M.s3d.spin; };
    $("ro-scont").onclick = () => { st.s.cont = !st.s.cont; drawSurface(); };
    M.s3d = new Lab3D.Surf3D("ro-s3d", { onClick: pickCell, spin: true });
    M.s2d = new Lab3D.Contour2D("ro-s2d", { onClick: pickCell });

    // search
    Lab.slider("ro-bo-n", (v) => v + " backtests", () => resetBO());
    Lab.slider("ro-bo-seed", (v) => String(v), () => resetBO());
    $("ro-bo-run").onclick = runBO; $("ro-bo-step").onclick = () => { stopBO(); stepBO(); };
    $("ro-bo-reset").onclick = resetBO;
    M.bo3d = new Lab3D.Surf3D("ro-bo3d", { yaw: -0.9, pitch: 0.55 });
    M.boEI = new Lab3D.Contour2D("ro-bo-ei");

    // adaptive
    Lab.seg("ro-ad-rule", (v) => { st.ad.rule = v; $("ro-ad-margin-c").style.display = v === "leader" ? "" : "none"; $("ro-ad-eta-c").style.display = v === "hedge" ? "" : "none"; renderAdaptive(); });
    Lab.seg("ro-ad-score", (v) => { st.ad.score = v; renderAdaptive(); });
    Lab.seg("ro-ad-every", (v) => { st.ad.every = +v; renderAdaptive(); });
    Lab.seg("ro-ad-set", (v) => { st.ad.set = v; renderAdaptive(); });
    M.adLb = Lab.slider("ro-ad-lb", (i) => LB[i] + " days", (i) => { st.ad.lb = i; renderAdaptive(); });
    M.adMg = Lab.slider("ro-ad-margin", (i) => MG[i] + " sd", (i) => { st.ad.margin = i; renderAdaptive(); });
    M.adEta = Lab.slider("ro-ad-eta", (i) => String(ETA[i]), (i) => { st.ad.eta = i; renderAdaptive(); });
    M.adT = Lab.slider("ro-ad-t", (v) => (M.ad ? Lab.dateOf(ms(tDay())) : ""), (v) => { st.ad.t = v / 100; stopAd(); drawAdTime(); });
    $("ro-ad-play").onclick = playAd; $("ro-ad-end").onclick = () => { stopAd(); st.ad.t = 1; M.adT.set(100); drawAdTime(); };
    trialsAd = Lab.trials("ro-ad-trials", E.selEnd - E.first, "selection period (adaptive settings)");
    M.ad3d = new Lab3D.Surf3D("ro-ad3d", { yaw: -0.8, pitch: 0.6 });
    M.ad2d = new Lab3D.Contour2D("ro-ad2d");
    M.adMeta = new Lab3D.Contour2D("ro-ad-meta", { onClick: (i, j) => { st.ad.lb = i; M.adLb.set(i); if (st.ad.rule === "leader") { st.ad.margin = j; M.adMg.set(j); } else { st.ad.eta = j; M.adEta.set(j); } renderAdaptive(); } });

    document.querySelectorAll("#tab-rolling .ro-view").forEach((el) => el.addEventListener("click", (e) => { const b = e.target.closest("button"); if (!b) return; st.view = b.dataset.v; document.querySelectorAll("#tab-rolling .ro-view button").forEach((x) => x.classList.toggle("on", x.dataset.v === st.view)); drawMain(); renderAdaptive(); renderZoo(); }));
    // zoo
    Lab.seg("ro-zoo-p", (v) => { st.zoo.period = v; renderZoo(); });
    M.zoo3d = new Lab3D.Bars3D("ro-zoo3d", { yaw: -0.6, pitch: 0.55, scale: 0.5, cy: 0.56, onClick: (i) => { st.zoo.model = i; renderZoo(); } });

    // plots
    M.p = {
      tl: new P.Plot("ro-tl", { xType: "time", yFmt: (v) => "£" + P.fmtNum(v), yDomain: [0, 120] }),
      eq: new P.Plot("ro-eq", { xType: "time", yFmt: gbpS }),
      coef: new P.Plot("ro-coef", { barPad: 0.6, xRotate: true, pad: { l: 52, r: 10, t: 12, b: 62 }, xTickVals: SHORT.map((_, i) => i), xFmt: (v) => SHORT[v] || "", yFmt: (v) => P.fmtNum(v) }),
      paths: new P.Plot("ro-paths", { xType: "time", yFmt: (v) => P.fmtNum(v) }),
      dd: new P.Plot("ro-dd", { xType: "time", yFmt: gbpS }),
      hour: new P.Plot("ro-hour", { barPad: 0.6, xTickVals: [0, 8, 16, 24, 32, 40, 47], xFmt: (v) => String(Math.floor(v / 2)).padStart(2, "0") + ":" + (v % 2 ? "30" : "00"), yFmt: gbpS }),
      calib: new P.Plot("ro-calib", { yFmt: (v) => P.fmtNum(v) }),
      rs: new P.Plot("ro-rs", { xType: "time", yFmt: (v) => v.toFixed(1) }),
      regime: new P.Plot("ro-regime", { xType: "time", yFmt: (v) => "£" + P.fmtNum(v) }),
      slice: new P.Plot("ro-slice", { yFmt: (v) => P.fmtNum(v) }),
      boConv: new P.Plot("ro-bo-conv", { yFmt: (v) => v.toFixed(2), xFmt: (v) => String(Math.round(v)) }),
      adEq: new P.Plot("ro-ad-eq", { xType: "time", yFmt: gbpS }),
      adCx: new P.Plot("ro-ad-cx", { xType: "time", yFmt: (v) => "" }),
      adCy: new P.Plot("ro-ad-cy", { xType: "time", yFmt: (v) => "" }),
      zooEq: new P.Plot("ro-zoo-eq", { xType: "time", yFmt: gbpS }),
      val: new P.Plot("ro-val", { barPad: 0.6, xRotate: true, pad: { l: 44, r: 10, t: 12, b: 84 }, yFmt: (v) => v.toFixed(1) }),
      pbo: new P.Plot("ro-pbo", { barPad: 0.3, yFmt: (v) => P.fmtNum(v) }),
      sh: new P.Plot("ro-sh", { yFmt: (v) => v.toFixed(1) }),
    };
    M.mw = new Lab3D.Contour2D("ro-mw");
  }

  let chT = 0, chT2 = 0;
  function changed() {
    cancelAnimationFrame(chT); chT = requestAnimationFrame(runMain);
    clearTimeout(chT2); chT2 = setTimeout(() => { monthly(); validation(); buildSurface(false); }, 450);
  }

  // ================================================================ live paper trading panel
  function renderLive() {
    const L = M.live; if (!L || !M.p) return;
    const led = L.ledger || [], tot = led.reduce((a, r) => a + r.pnl, 0), bt = led.reduce((a, r) => a + r.backtest_pnl, 0);
    const h = L.held, wl = (w) => (w ? w + " d" : "all");
    Lab.kpis($("ro-live-kpis"), [
      { l: "Started", v: L.started, d: `last run ${L.updated.replace("T", " ")}` },
      { l: "Days settled", v: String(led.length), d: `last complete day ${L.last_complete}` },
      { l: "Live P&L", v: gbp(tot), cls: Lab.cls(tot), d: `backtest of the same days ${gbp(bt)}` },
      { l: "Held for " + h.for_day, v: `${wl(h.window)}, α ${h.alpha}`, d: `model refit ${h.refit}` },
      { l: "Next adaptive decision", v: h.next_decision, d: "monthly, 180-day Sharpe score" },
    ]);
    $("ro-live-s").textContent = `trades only when |predicted SIP − MID| ≥ £5/MWh, so many days have no trades`;
    const layers = [];
    if (Lab.testOpen && L.backtest) { let s = 0; const x = L.backtest.days.map((d) => Date.parse(d)), y = L.backtest.pnl.map((v) => (s += v)); layers.push({ type: "line", x, y, color: c("--muted"), width: 1.5, name: "Backtest" }); }
    if (led.length) { let s = 0, b0 = 0; if (Lab.testOpen && L.backtest) { const i = L.backtest.days.indexOf(led[0].date); b0 = i > 0 ? L.backtest.pnl.slice(0, i).reduce((a, v) => a + v, 0) : 0; } layers.push({ type: "line", x: led.map((r) => Date.parse(r.date)), y: led.map((r) => b0 + (s += r.pnl)), color: c("--s1"), width: 2.5, dots: 3, name: "Live" }); }
    if (!layers.length) layers.push({ type: "custom", draw: (g, p) => { g.fillStyle = c("--muted"); g.font = "13px " + c("--sans"); g.textAlign = "center"; g.fillText(`First live day ${L.started}; it settles on the next evening run`, p.W / 2, p.H / 2); } });
    if (!M.p.live) M.p.live = new P.Plot("ro-live-eq", { xType: "time", yFmt: gbpS });
    M.p.live.set(layers, layers[0].type === "custom" ? { xDomain: [0, 1], yDomain: [0, 1], xType: "num", yFmt: () => "", xFmt: () => "" } : { xDomain: null, yDomain: null, xType: "time", yFmt: gbpS, xFmt: null });
    $("ro-live-t").innerHTML = `<tr><th>Day</th><th>Window</th><th>Penalty</th><th>P&amp;L</th><th>MWh</th><th>Trades</th><th>Backtest</th></tr>` +
      (led.length ? led.slice().reverse().map((r) => `<tr><td>${r.date}${r.switched ? " ⇄" : ""}</td><td>${wl(r.window)}</td><td>${r.alpha}</td><td class="${Lab.cls(r.pnl)}">${gbp(r.pnl)}</td><td>${r.mwh}</td><td>${r.trades}</td><td>${gbp(r.backtest_pnl)}</td></tr>`).join("") : `<tr><td class="txt" colspan="7" style="color:var(--muted)">No settled days yet. ${h.for_day}: ${wl(h.window)} window, α ${h.alpha}, frozen ${L.updated.replace("T", " ")}.</td></tr>`);
  }

  // ================================================================ step 1: main run and replay
  function runMain() {
    stopReplay();
    const cf = cfg();
    M.res = E.run(cf, { detail: true });
    M.ref = E.run(Object.assign({}, cf, { window: 0, halflife: 0 }));
    M.sel = E.summary(M.res, E.first, E.selEnd); M.hold = E.summary(M.res, E.selEnd, E.D);
    trialsMain(JSON.stringify(cf), M.sel.sharpe);
    st.rep.k = maxK();
    drawMain(); drawExtras(); summary();
  }
  function maxK() { const f = M.res.fits, e = vEnd(); let k = f.length - 1; while (k > 0 && f[k].d >= e) k--; return k; }
  function togglePlay() {
    if (st.rep.playing) { stopReplay(); return; }
    if (st.rep.k >= maxK()) st.rep.k = 0;
    st.rep.playing = true; $("ro-play").textContent = "❚❚ Pause";
    let last = performance.now();
    const tick = (now) => {
      if (!st.rep.playing) return;
      const dt = Math.min(0.1, (now - last) / 1000); last = now;
      const k0 = Math.floor(st.rep.k);
      st.rep.k = Math.min(maxK(), st.rep.k + dt * SPEED[+$("ro-speed").value]);
      if (Math.floor(st.rep.k) !== k0) drawMain();
      if (st.rep.k >= maxK()) { stopReplay(); drawMain(); return; }
      st.rep.raf = requestAnimationFrame(tick);
    };
    st.rep.raf = requestAnimationFrame(tick);
  }
  function stopReplay() { st.rep.playing = false; cancelAnimationFrame(st.rep.raf); const b = $("ro-play"); if (b) b.textContent = "▶ Replay"; }

  const viewStart = () => (st.view === "hold" && Lab.testOpen ? E.selEnd : E.first);
  function cumul(p, a, e) { const x = [], y = []; let s = 0; for (let d = a; d < e; d++) { s += p[d]; x.push(ms(d)); y.push(s); } return { x, y }; }

  function drawMain() {
    const R = M.res, cf = R.cfg, fits = R.fits, k = Math.max(0, Math.min(Math.floor(st.rep.k), fits.length - 1)), F = fits[k];
    const atEnd = k >= maxK() && !st.rep.playing, e = vEnd();
    const dCur = atEnd ? e : Math.min(e, F.d + cf.every);
    const W = cf.window > 0 ? cf.window : 1e9, tr1 = F.d - cf.gap, tr0 = Math.max(0, tr1 - W);
    // KPIs to the replay date
    const s = E.summary(R, E.first, dCur);
    Lab.kpis($("ro-kpis"), [
      { l: atEnd ? "P&L, all shown" : "P&L to " + Lab.dateOf(ms(dCur - 1)), v: gbp(s.pnl), cls: Lab.cls(s.pnl), d: `${Math.round(s.mwh).toLocaleString()} MWh traded` },
      { l: "Sharpe ratio", v: fmtSh(s.sharpe), cls: Lab.cls(s.sharpe), d: "daily, annualised" },
      { l: "Max drawdown", v: gbp(s.dd), cls: s.dd < 0 ? "neg" : "", d: `hit rate ${(s.hit * 100).toFixed(1)}%` },
      { l: "Selection Sharpe", v: fmtSh(M.sel.sharpe), cls: Lab.cls(M.sel.sharpe), d: gbp(M.sel.pnl) + " Sep 21 – Dec 23" },
      { l: "Hold-out Sharpe", v: Lab.testOpen ? fmtSh(M.hold.sharpe) : "locked", cls: Lab.testOpen ? Lab.cls(M.hold.sharpe) : "", d: Lab.testOpen ? gbp(M.hold.pnl) + ` · DD ${gbpS(M.hold.dd)}` : "unlock in header" },
      { l: "Refit", v: `${k + 1} / ${maxK() + 1}`, d: `${Lab.dateOf(ms(F.d))} · ${Math.round(F.n).toLocaleString()} rows` },
    ]);
    $("ro-tl-s").textContent = `fit ${k + 1}: trained on ${Lab.dateOf(ms(tr0))} – ${Lab.dateOf(ms(tr1 - 1))}, trades ${Lab.dateOf(ms(F.d))}${cf.every > 1 ? " – " + Lab.dateOf(ms(Math.min(e, F.d + cf.every) - 1)) : ""}`;
    // timeline
    const xs = [], ys = []; for (let d = 0; d < e; d++) { xs.push(ms(d)); ys.push(M.J.daily.abs_spread[d]); }
    const bands = [];
    if (Lab.testOpen) bands.push({ type: "band", from: ms(E.selEnd), to: ms(E.D), color: Lab.bandColor("test"), label: "Hold-out" });
    bands.push({ type: "band", from: ms(tr0), to: ms(tr1), color: Lab.alpha(c("--s1"), 0.28) });
    if (cf.gap) bands.push({ type: "band", from: ms(tr1), to: ms(F.d), color: Lab.alpha(c("--muted"), 0.35) });
    bands.push({ type: "band", from: ms(F.d), to: ms(Math.max(F.d + 1, Math.min(e, F.d + cf.every))), color: Lab.alpha(c("--s2"), 0.75) });
    M.p.tl.set([...bands, { type: "line", x: xs, y: ys, color: c("--muted"), width: 1.2, name: "mean |SIP − MID|" }], { xDomain: [ms(0), ms(e)] });
    // equity
    const v0 = Math.min(viewStart(), dCur - 1), q = cumul(R.pnl, v0, dCur), r = cumul(M.ref.pnl, v0, dCur);
    const L = [];
    if (Lab.testOpen) L.push({ type: "band", from: ms(E.selEnd), to: ms(E.D), color: Lab.bandColor("test"), label: "Hold-out" });
    L.push({ type: "line", x: r.x, y: r.y, color: c("--muted"), width: 1.5, name: "All history" });
    L.push({ type: "line", x: q.x, y: q.y, color: c("--s1"), width: 2, name: "Selected" });
    M.p.eq.set(L, { xDomain: [ms(v0), ms(e)] });
    $("ro-eq-s").textContent = `${PARAMS.window.fmt(cf.window)} window, refit every ${cf.every} d`;
    // coefficients
    const bs = new Array(E.k).fill(null); st.feats.forEach((f, i) => (bs[f] = F.bs[i]));
    M.p.coef.set([{ type: "bar", x: SHORT.map((_, i) => i), y: bs, color: (v) => (v >= 0 ? c("--long") : c("--short")), tip: (i) => `<b>${M.J.feats[i].label}</b><br>${bs[i] == null ? "not used" : (bs[i] >= 0 ? "+" : "") + bs[i].toFixed(2) + " £/MWh per std. dev."}` }]);
    $("ro-coef-s").textContent = `fit of ${Lab.dateOf(ms(F.d))}, intercept ${F.b0.toFixed(1)}`;
    // coefficient paths
    const fx = fits.slice(0, k + 1).map((f) => ms(f.d));
    const mag = st.feats.map((f, i) => [f, i, fits.reduce((s2, ft) => s2 + Math.abs(ft.bs[i]), 0)]).sort((a, b) => b[2] - a[2]);
    const top = mag.slice(0, 5), rest = mag.slice(5);
    const lines = rest.map(([f, i]) => ({ type: "line", x: fx, y: fits.slice(0, k + 1).map((ft) => ft.bs[i]), color: c("--faint"), width: 1, alpha: 0.6 }));
    top.forEach(([f, i], n) => lines.push({ type: "line", x: fx, y: fits.slice(0, k + 1).map((ft) => ft.bs[i]), color: c(COLS[n]), width: 1.8, name: SHORT[f] }));
    const pb = Lab.testOpen ? [{ type: "band", from: ms(E.selEnd), to: ms(E.D), color: Lab.bandColor("test") }] : [];
    M.p.paths.set([...pb, { type: "hline", y0: 0, color: c("--axis"), dash: [] }, ...lines], { xDomain: [ms(E.first), ms(e)] });
    $("ro-paths-lg").innerHTML = top.map(([f], n) => `<span><i class="ln" style="background:var(${COLS[n]})"></i>${SHORT[f]}</span>`).join("") + `<span><i class="ln" style="background:var(--faint)"></i>Other inputs</span>`;
  }

  function drawExtras() {
    const R = M.res, e = vEnd();
    // drawdown
    const x = [], y = []; let s = 0, pk = 0; for (let d = E.first; d < e; d++) { s += R.pnl[d]; pk = Math.max(pk, s); x.push(ms(d)); y.push(s - pk); }
    M.p.dd.set([...(Lab.testOpen ? [{ type: "band", from: ms(E.selEnd), to: ms(E.D), color: Lab.bandColor("test") }] : []), { type: "area", x, y, color: c("--neg"), alpha: 0.25 }, { type: "line", x, y, color: c("--neg"), width: 1.5, name: "Drawdown" }]);
    // hour of day
    const hx = [...Array(48).keys()], L = [{ type: "bar", x: hx, y: Array.from(R.det.hour[0]), color: c("--s1"), frac: Lab.testOpen ? 0.5 : 1, offset: Lab.testOpen ? -0.25 : 0, tip: (i) => `${hx[i] >> 1}:${i % 2 ? "30" : "00"} UK · selection <b>${gbp(R.det.hour[0][i])}</b>` }];
    if (Lab.testOpen) L.push({ type: "bar", x: hx, y: Array.from(R.det.hour[1]), color: c("--s2"), frac: 0.5, offset: 0.25, tip: (i) => `hold-out <b>${gbp(R.det.hour[1][i])}</b>` });
    M.p.hour.set(L); $("ro-hour-s").textContent = Lab.testOpen ? "blue selection, orange hold-out" : "selection period";
    // calibration
    const B = R.det.bins.filter((b) => b.n > 30), mx = Math.max(...B.map((b) => b.n));
    const px = B.map((b) => b.p / b.n), py = B.map((b) => b.s / b.n);
    M.p.calib.set([{ type: "line", x: [-50, 50], y: [-50, 50], color: c("--axis"), width: 1, dash: [4, 4], skipDomain: true }, { type: "points", x: px, y: py, color: c("--s1"), r: (i) => 3 + 9 * Math.sqrt(B[i].n / mx), alpha: 0.8, tip: (i) => `predicted ${px[i].toFixed(1)}, realised <b>${py[i].toFixed(1)}</b> £/MWh<br>${B[i].n.toLocaleString()} half-hours` }], { xDomain: [-55, 55] });
  }

  // ================================================================ step 2: best window by month
  function monthly() {
    const W = PARAMS.window.vals, e = vEnd(), cf = cfg();
    const runs = W.map((w) => E.run(Object.assign({}, cf, { window: w })).pnl);
    M.win = W.map((w, j) => ({ w, sel: E.summary(runs[j], E.first, E.selEnd), hold: E.summary(runs[j], E.selEnd, E.D) }));
    const months = []; for (let d = E.first; d < e; d++) { const dt = new Date(ms(d)); const key = dt.getUTCFullYear() * 12 + dt.getUTCMonth(); if (!months.length || months[months.length - 1].key !== key) months.push({ key, a: d, b: d + 1, t: ms(d) }); else months[months.length - 1].b = d + 1; }
    const nx = months.length, ny = W.length, Zm = new Float64Array(nx * ny), best = [];
    months.forEach((m, i) => { let bj = 0; W.forEach((w, j) => { let s = 0; for (let d = m.a; d < m.b; d++) s += runs[j][d]; Zm[i * ny + j] = s; if (s > Zm[i * ny + bj]) bj = j; }); best.push(bj); });
    const lab = (m) => { const dt = new Date(m.t); return ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][dt.getUTCMonth()] + " " + String(dt.getUTCFullYear()).slice(2); };
    const Zn = new Float64Array(nx * ny); months.forEach((m, i) => { let mx = 1; for (let j = 0; j < ny; j++) mx = Math.max(mx, Math.abs(Zm[i * ny + j])); for (let j = 0; j < ny; j++) Zn[i * ny + j] = Zm[i * ny + j] / mx; });
    summary();
    M.mw.set({ nx, ny, Z: Zn, xl: months.map(lab), yl: W.map(fmtD), xName: "month", yName: "training window", zFmt: (v) => v.toFixed(2), levels: 1, zmin: -1, zmax: 1,
      points: best.map((j, i) => ({ i, j, color: c("--text"), r: 3 })), tip: (i, j) => `${lab(months[i])} · ${fmtD(W[j])} window<br><b>${gbp(Zm[i * ny + j])}</b>${best[i] === j ? " (best this month)" : ""}` });
    const counts = {}; best.forEach((j) => (counts[j] = (counts[j] || 0) + 1));
    const top = Object.entries(counts).sort((a, b) => b[1] - a[1])[0];
    $("ro-mw-s").textContent = `colour scaled within each month; ${fmtD(W[top[0]])} was best in ${top[1]} of ${nx} months`;
    // rolling 90-day Sharpe for four windows
    const pick = [1, 5, 10, 14], L = [];
    pick.forEach((j, n) => { const x = [], y = []; const p = runs[j]; let s1 = 0, s2 = 0; for (let d = E.first; d < e; d++) { s1 += p[d]; s2 += p[d] * p[d]; if (d - E.first >= 90) { const o = p[d - 90]; s1 -= o; s2 -= o * o; const m = s1 / 90, v = (s2 - 90 * m * m) / 89; x.push(ms(d)); y.push(v > 0 ? (m / Math.sqrt(v)) * Math.sqrt(365) : 0); } } L.push({ type: "line", x, y, color: c(COLS[n]), width: 1.5, name: fmtD(W[j]) }); });
    M.p.rs.set([...(Lab.testOpen ? [{ type: "band", from: ms(E.selEnd), to: ms(E.D), color: Lab.bandColor("test") }] : []), { type: "hline", y0: 0, color: c("--axis"), dash: [] }, ...L]);
    $("ro-rs-lg").innerHTML = pick.map((j, n) => `<span><i class="ln" style="background:var(${COLS[n]})"></i>${fmtD(W[j])} window</span>`).join("");
    // regime
    const rx = [], ry = []; months.forEach((m) => { let s = 0, n = 0; for (let d = m.a; d < m.b; d++) { const v = M.J.daily.abs_spread[d]; if (v != null) { s += v; n++; } } rx.push(m.t + 15 * 864e5); ry.push(n ? s / n : null); });
    $("ro-regime-n").textContent = Lab.testOpen ? "2022: gas crisis. Mean |SIP − MID| was about £56/MWh in 2022 and £20/MWh in 2024–2026, so a model sized on 2022 trades a market that no longer exists." : "2022: gas crisis. Hold-out months are hidden until the test period is unlocked.";
    M.p.regime.set([{ type: "bar", x: rx, y: ry, color: c("--s4"), width: 26 * 864e5, tip: (i) => `${lab(months[i])}<br><b>£${ry[i].toFixed(1)}/MWh</b>` }]);
  }

  // ================================================================ step 3: surface
  function cellCfg(i, j) { return cfg({ [st.s.x]: PARAMS[st.s.x].vals[i], [st.s.y]: PARAMS[st.s.y].vals[j] }); }
  function surfKey() { const c0 = cfg(); delete c0[st.s.x]; delete c0[st.s.y]; return st.s.x + "|" + st.s.y + "|" + JSON.stringify(c0); }
  function buildSurface(force) {
    const key = surfKey();
    if (!force && key === st.s.key && st.s.done) { drawSurface(); return; }
    cancelAnimationFrame(st.s.raf);
    const nx = PARAMS[st.s.x].vals.length, ny = PARAMS[st.s.y].vals.length;
    st.s.key = key; st.s.nx = nx; st.s.ny = ny; st.s.cells = new Array(nx * ny).fill(null); st.s.done = false;
    // order cells so that runs sharing the same cached statistics (clip, half-life) are adjacent
    const order = []; for (let i = 0; i < nx; i++) for (let j = 0; j < ny; j++) { const cc = cellCfg(i, j); order.push({ i, j, k: cc.clip + "|" + cc.halflife }); }
    order.sort((a, b) => (a.k < b.k ? -1 : a.k > b.k ? 1 : 0));
    st.s.queue = order; resetBO(true);
    const t0 = performance.now();
    const work = () => {
      const t = performance.now();
      while (st.s.queue.length && performance.now() - t < 14) {
        const { i, j } = st.s.queue.shift(), r = E.run(cellCfg(i, j));
        st.s.cells[i * ny + j] = { sel: E.summary(r, E.first, E.selEnd), hold: E.summary(r, E.selEnd, E.D), pnl: r.pnl };
      }
      const n = nx * ny - st.s.queue.length;
      $("ro-s-note").textContent = `${n} / ${nx * ny} backtests` + (st.s.queue.length ? "" : ` in ${((performance.now() - t0) / 1000).toFixed(1)} s`);
      drawSurface();
      if (st.s.queue.length) st.s.raf = requestAnimationFrame(work);
      else { st.s.done = true; drawSurface(); renderAdaptive(); renderOverfit(); resetBO(); summary(); }
    };
    st.s.raf = requestAnimationFrame(work);
  }
  function metricOf(cell, metric, period) { if (!cell) return NaN; const p = period === "hold" && Lab.testOpen ? cell.hold : cell.sel; return p[metric]; }
  function curCell() { const i = st.idx[st.s.x], j = st.idx[st.s.y]; return [i, j]; }
  function drawSurface() {
    if (!st.s.cells) return;
    const { nx, ny, x, y, metric } = st.s, period = st.s.period === "hold" && Lab.testOpen ? "hold" : "sel";
    const Zs = new Float64Array(nx * ny); st.s.cells.forEach((cl, k) => (Zs[k] = metricOf(cl, metric, period)));
    const zf = metric === "sharpe" ? (v) => v.toFixed(2) : metric === "perMwh" ? (v) => "£" + v.toFixed(1) : gbpS;
    const xl = PARAMS[x].vals.map(PARAMS[x].fmt), yl = PARAMS[y].vals.map(PARAMS[y].fmt);
    let bi = -1; Zs.forEach((v, k) => { if (isFinite(v) && (bi < 0 || v > Zs[bi])) bi = k; });
    const tip = (i, j) => { const cl = st.s.cells[i * ny + j]; if (!cl) return `${PARAMS[x].label} ${xl[i]} · ${PARAMS[y].label} ${yl[j]}<br>not computed`; return `${PARAMS[x].label} <b>${xl[i]}</b> · ${PARAMS[y].label} <b>${yl[j]}</b><br>Selection: Sharpe ${fmtSh(cl.sel.sharpe)}, ${gbp(cl.sel.pnl)}, DD ${gbpS(cl.sel.dd)}` + (Lab.testOpen ? `<br>Hold-out: Sharpe ${fmtSh(cl.hold.sharpe)}, ${gbp(cl.hold.pnl)}` : ""); };
    const name = { sharpe: "Sharpe ratio", pnl: "P&L", dd: "max drawdown", perMwh: "P&L per MWh" }[metric];
    const cc = curCell();
    const common = { nx, ny, Z: Zs, xl, yl, xName: PARAMS[x].label, yName: PARAMS[y].label, zFmt: zf, tip, levels: 10, contours: st.s.cont, floor: st.s.cont };
    M.s3d.set(Object.assign({}, common, { marker: cc, markerLabel: "step 1", title: [`height = ${period === "hold" ? "hold-out" : "selection"} ${name}`, bi >= 0 ? `max ${zf(Zs[bi])} at ${xl[Math.floor(bi / ny)]}, ${yl[bi % ny]} (green dot)` : ""], points: bi >= 0 ? [{ i: Math.floor(bi / ny), j: bi % ny, color: c("--pos"), r: 6, stem: true }] : [] }));
    M.s2d.set(Object.assign({}, common, { levels: 8, marker: cc, points: bi >= 0 ? [{ i: Math.floor(bi / ny), j: bi % ny, color: c("--pos"), r: 5 }] : [] }));
    $("ro-s3d-s").textContent = st.s.period === "hold" && !Lab.testOpen ? "hold-out locked: showing selection period" : `${nx} × ${ny} = ${nx * ny} walk-forward backtests`;
    // slices
    const picks = [...new Set([0, Math.round((ny - 1) / 4), Math.round((ny - 1) / 2), Math.round((3 * (ny - 1)) / 4), ny - 1])].slice(0, 5);
    const L = picks.map((j, n) => ({ type: "line", x: [...Array(nx).keys()], y: [...Array(nx).keys()].map((i) => (isFinite(Zs[i * ny + j]) ? Zs[i * ny + j] : null)), color: c(COLS[n]), width: 2, dots: 2.5, name: yl[j] }));
    M.p.slice.set(L, { xTickVals: [...Array(nx).keys()].filter((i) => i % Math.ceil(nx / 8) === 0), xFmt: (v) => xl[v] || "", yFmt: zf, tipHead: (v) => PARAMS[x].label + " " + xl[v] });
    $("ro-slice-s").textContent = `${name} against ${PARAMS[x].label.toLowerCase()}`;
    $("ro-slice-lg").innerHTML = picks.map((j, n) => `<span><i class="ln" style="background:var(${COLS[n]})"></i>${PARAMS[y].label} ${yl[j]}</span>`).join("");
  }
  function pickCell(i, j) {
    st.idx[st.s.x] = i; st.idx[st.s.y] = j; sliders[st.s.x].set(i); sliders[st.s.y].set(j);
    runMain(); clearTimeout(chT2); chT2 = setTimeout(() => { monthly(); validation(); }, 300);
    drawSurface();
  }

  // ================================================================ step 4: search
  const bo = { run: null, playing: false, timer: 0 };
  function trueZ() { const { nx, ny } = st.s; const z = new Float64Array(nx * ny); st.s.cells.forEach((cl, k) => (z[k] = cl ? cl.sel.sharpe : NaN)); return z; }
  function resetBO(quiet) {
    stopBO(); bo.run = null; bo.curves = null;
    if (quiet || !st.s.done) { $("ro-bo-s").textContent = "Waiting for the step 3 surface."; return; }
    const z = trueZ(), N = z.length, budget = Math.min(+$("ro-bo-n").value, N), seed = +$("ro-bo-seed").value;
    bo.run = new E.BO(st.s.nx, st.s.ny, (id) => z[id], seed, 4);
    // comparison curves: random search and hill climbing (mean of 30 seeds), grid search in raster order
    const gmax = Math.max(...z), mean = (fn) => { const acc = new Float64Array(budget); for (let s = 1; s <= 30; s++) { const c1 = fn(s); for (let n = 0; n < budget; n++) acc[n] += c1[n] / 30; } return Array.from(acc); };
    const bestSoFar = (ids) => { const out = []; let b = -Infinity; for (let n = 0; n < budget; n++) { if (n < ids.length) b = Math.max(b, z[ids[n]]); out.push(b); } return out; };
    const rnd = (s) => { const r = E.rand(s * 97), ids = [...Array(N).keys()]; for (let i = N - 1; i > 0; i--) { const j = Math.floor(r() * (i + 1)); [ids[i], ids[j]] = [ids[j], ids[i]]; } return bestSoFar(ids); };
    const hill = (s) => {
      const r = E.rand(s * 131), seen = new Set(), ids = [], ev = (id) => { if (!seen.has(id)) { seen.add(id); ids.push(id); } };
      const { nx, ny } = st.s;
      while (ids.length < budget && seen.size < N) {
        let cur; do cur = Math.floor(r() * N); while (seen.has(cur) && seen.size < N); ev(cur);
        for (;;) { const ci = Math.floor(cur / ny), cj = cur % ny; let best = cur; for (let di = -1; di <= 1; di++) for (let dj = -1; dj <= 1; dj++) { const a = ci + di, b = cj + dj; if (a < 0 || b < 0 || a >= nx || b >= ny) continue; const id = a * ny + b; ev(id); if (z[id] > z[best]) best = id; } if (best === cur || ids.length >= budget) break; cur = best; }
      }
      return bestSoFar(ids);
    };
    bo.curves = { random: mean(rnd), hill: mean(hill), grid: bestSoFar([...Array(N).keys()]), gmax, budget };
    drawBO();
  }
  function stepBO() {
    if (!bo.run) resetBO(); if (!bo.run) return false;
    if (bo.run.y.length >= bo.curves.budget || bo.run.done) return false;
    bo.run.step(); drawBO(); return true;
  }
  function runBO() {
    if (!st.s.done) return;
    if (bo.playing) { stopBO(); return; }
    if (!bo.run || bo.run.y.length >= bo.curves.budget) resetBO();
    bo.playing = true; $("ro-bo-run").textContent = "❚❚ Pause";
    const go = () => { if (!bo.playing) return; if (!stepBO()) { stopBO(); return; } bo.timer = setTimeout(go, 420); };
    go();
  }
  function stopBO() { bo.playing = false; clearTimeout(bo.timer); const b = $("ro-bo-run"); if (b) b.textContent = "▶ Run Bayesian search"; }
  function drawBO() {
    if (!bo.run || !bo.curves) return;
    const { nx, ny, x, y } = st.s, z = trueZ(), R = bo.run, xl = PARAMS[x].vals.map(PARAMS[x].fmt), yl = PARAMS[y].vals.map(PARAMS[y].fmt);
    const gi = z.indexOf(bo.curves.gmax);
    const pts = R.ids.map((id, n) => ({ i: Math.floor(id / ny), j: id % ny, z: R.y[n], color: n === R.ids.length - 1 ? c("--text") : c("--warn"), r: n === R.ids.length - 1 ? 6 : 4 }));
    pts.push({ i: Math.floor(gi / ny), j: gi % ny, z: z[gi], color: c("--pos"), r: 5, stem: true });
    const mu = R.mu || new Float64Array(nx * ny).fill(NaN);
    M.bo3d.set({ nx, ny, Z: mu, wire: z, xl, yl, xName: PARAMS[x].label, yName: PARAMS[y].label, zFmt: (v) => v.toFixed(1), levels: 8, points: pts, alpha: 0.85,
      title: [`after ${R.y.length} backtests` + (R.ell ? `, length scale ${R.ell}` : ""), "orange: backtests run · white: latest · green: true optimum"] });
    const ei = R.ei || new Float64Array(nx * ny);
    M.boEI.set({ nx, ny, Z: ei, xl, yl, xName: PARAMS[x].label, yName: PARAMS[y].label, zFmt: (v) => v.toFixed(3), levels: 1, marker: R.next != null ? [Math.floor(R.next / ny), R.next % ny] : null, points: R.ids.map((id) => ({ i: Math.floor(id / ny), j: id % ny, color: c("--warn"), r: 3 })) });
    // convergence
    const C = bo.curves, xs = [...Array(C.budget).keys()].map((n) => n + 1), boCurve = []; let b = -Infinity; R.y.forEach((v) => { b = Math.max(b, v); boCurve.push(b); });
    const lo = Math.min(C.grid[0], C.random[0], C.hill[0], boCurve[0] ?? Infinity);
    M.p.boConv.set([
      { type: "hline", y0: C.gmax, color: c("--pos"), label: "grid maximum " + C.gmax.toFixed(2) },
      { type: "line", x: xs, y: C.grid, color: c("--s4"), width: 1.5, name: "Grid, raster order" },
      { type: "line", x: xs, y: C.random, color: c("--s3"), width: 1.5, name: "Random (mean)" },
      { type: "line", x: xs, y: C.hill, color: c("--s7"), width: 1.5, name: "Hill climb (mean)" },
      { type: "line", x: xs.slice(0, boCurve.length), y: boCurve, color: c("--s1"), width: 2.5, name: "Bayesian (this run)" },
    ], { yDomain: [lo - 0.05 * (C.gmax - lo), C.gmax + 0.18 * (C.gmax - lo)] });
    $("ro-bo-lg").innerHTML = [["--s1", "Bayesian"], ["--s3", "Random"], ["--s7", "Hill climb"], ["--s4", "Grid"]].map(([v, l]) => `<span><i class="ln" style="background:var(${v})"></i>${l}</span>`).join("");
    const bb = R.best(); if (bb.id == null) { $("ro-bo-s").textContent = `Ready: ${nx * ny} candidate settings. The first 4 backtests are random; after that each one goes where the expected improvement is largest.`; $("ro-bo3d-s").textContent = ""; return; }
    const bi = Math.floor(bb.id / ny), bj = bb.id % ny, cl = st.s.cells[bb.id];
    const nR = C.random.findIndex((v) => v >= bb.y - 1e-9);
    const luck = Lab.luckSharpe(R.y.length, E.selEnd - E.first);
    $("ro-bo3d-s").textContent = `best so far ${bb.y.toFixed(2)} at ${xl[bi]}, ${yl[bj]}`;
    $("ro-bo-s").innerHTML = `Best after <b>${R.y.length}</b> backtests: Sharpe <b>${bb.y.toFixed(2)}</b> at ${PARAMS[x].label.toLowerCase()} ${xl[bi]}, ${PARAMS[y].label.toLowerCase()} ${yl[bj]} (grid maximum ${C.gmax.toFixed(2)} needs ${nx * ny} backtests). ` +
      (nR >= 0 ? `Random search reaches the same value after ${nR + 1} backtests on average. ` : `Random search does not reach it within the budget on average. `) +
      `Luck bar for ${R.y.length} trials: ${luck.toFixed(2)}.` + (Lab.testOpen ? ` Hold-out Sharpe of this choice: <b class="${Lab.cls(cl.hold.sharpe)}">${fmtSh(cl.hold.sharpe)}</b> (${gbp(cl.hold.pnl)}).` : "");
  }

  // ================================================================ step 5: adaptive layer
  function candidates() {
    if (st.ad.set === "zoo") {
      if (!Z) return null;
      const keys = []; Z.models.forEach((m, i) => Z.windows.forEach((w, j) => keys.push({ i, j, key: m + "|" + w })));
      const P2 = keys.map(({ key }) => { const a = new Float64Array(E.D); Z.pnl[key].forEach((v, t) => (a[Z.first + t] = v)); return a; });
      return { P: P2, nx: Z.models.length, ny: Z.windows.length, xl: Z.models.map((m) => MODEL_NAMES[m] || m), yl: Z.windows.map(fmtD), xName: "model", yName: "training window" };
    }
    if (!st.s.done) return null;
    return { P: st.s.cells.map((cl) => cl.pnl), nx: st.s.nx, ny: st.s.ny, xl: PARAMS[st.s.x].vals.map(PARAMS[st.s.x].fmt), yl: PARAMS[st.s.y].vals.map(PARAMS[st.s.y].fmt), xName: PARAMS[st.s.x].label, yName: PARAMS[st.s.y].label };
  }
  const adOpts = (o = {}) => Object.assign({ lookback: LB[st.ad.lb], score: st.ad.score, rule: st.ad.rule, margin: MG[st.ad.margin], eta: ETA[st.ad.eta], every: st.ad.every, start: E.first }, o);
  function renderAdaptive() {
    if (!ready) return;
    const Cd = candidates();
    if (!Cd) { $("ro-ad-eq-s").textContent = st.ad.set === "zoo" ? "loading model results…" : "waiting for the step 3 surface…"; return; }
    stopAd();
    const e = vEnd(), o = adOpts(), A = E.adaptive(Cd.P, o);
    const shs = Cd.P.map((p) => E.sharpe(p, E.first, E.selEnd)), shAll = Cd.P.map((p) => E.sharpe(p, E.first, E.D));
    const iSel = shs.indexOf(Math.max(...shs)), iAll = shAll.indexOf(Math.max(...shAll));
    const eq = new Float64Array(E.D); Cd.P.forEach((p) => { for (let d = 0; d < E.D; d++) eq[d] += p[d] / Cd.P.length; });
    M.ad = { Cd, A, iSel, iAll, eq };
    const sa = E.summary(A.pnl, E.first, E.selEnd), ha = E.summary(A.pnl, E.selEnd, E.D), hs = E.summary(Cd.P[iSel], E.selEnd, E.D), he = E.summary(eq, E.selEnd, E.D);
    M.adS = { sa, ha, hs, he, ss: E.summary(Cd.P[iSel], E.first, E.selEnd), se: E.summary(eq, E.first, E.selEnd), n: Cd.P.length, set: st.ad.set };
    const sw = A.switches.filter((s) => s.d < e), hold = sw.length > 1 ? sw.slice(1).map((s, k) => s.d - sw[k].d).sort((a, b) => a - b) : [];
    trialsAd(JSON.stringify([o, st.ad.set, st.s.key]), sa.sharpe);
    Lab.kpis($("ro-ad-kpis"), [
      { l: "Adaptive, selection", v: fmtSh(sa.sharpe), cls: Lab.cls(sa.sharpe), d: gbp(sa.pnl) + ` · DD ${gbpS(sa.dd)}` },
      { l: "Adaptive, hold-out", v: Lab.testOpen ? fmtSh(ha.sharpe) : "locked", cls: Lab.testOpen ? Lab.cls(ha.sharpe) : "", d: Lab.testOpen ? gbp(ha.pnl) + ` · DD ${gbpS(ha.dd)}` : "unlock in header" },
      { l: "Best fixed on selection, hold-out", v: Lab.testOpen ? fmtSh(hs.sharpe) : "locked", cls: Lab.testOpen ? Lab.cls(hs.sharpe) : "", d: `${Cd.xl[Math.floor(iSel / Cd.ny)]}, ${Cd.yl[iSel % Cd.ny]}` },
      { l: "Equal weight, hold-out", v: Lab.testOpen ? fmtSh(he.sharpe) : "locked", cls: Lab.testOpen ? Lab.cls(he.sharpe) : "", d: `${Cd.P.length} candidates` },
      { l: "Switches", v: String(sw.length), d: hold.length ? `median hold ${hold[hold.length >> 1]} d` : st.ad.rule === "hedge" ? "leader changes (hedge)" : "" },
    ]);
    // equity
    const L = []; if (Lab.testOpen) L.push({ type: "band", from: ms(E.selEnd), to: ms(E.D), color: Lab.bandColor("test"), label: "Hold-out" });
    const v0 = viewStart(), add = (p, color, name, o2 = {}) => { const q = cumul(p, v0, e); L.push(Object.assign({ type: "line", x: q.x, y: q.y, color, width: 1.6, name }, o2)); };
    if (Lab.testOpen) add(Cd.P[iAll], c("--muted"), "Best fixed in hindsight", { dash: [5, 4], width: 1.4 });
    add(eq, c("--s3"), "Equal weight");
    add(Cd.P[iSel], c("--s2"), "Best fixed on selection");
    if (st.ad.set === "grid") add(M.res.pnl, c("--s4"), "Step 1 settings", { width: 1.3 });
    add(A.pnl, c("--s1"), "Adaptive", { width: 2.6 });
    M.adEqLayers = L;
    M.p.adEq.set(L, { xDomain: [ms(v0), ms(e)] }); M.adX = [ms(v0), ms(e)];
    $("ro-ad-lg").innerHTML = [["--s1", "Adaptive"], ["--s2", "Best fixed on selection period"], ["--s3", "Equal weight across candidates"]].concat(st.ad.set === "grid" ? [["--s4", "Step 1 settings"]] : []).concat(Lab.testOpen ? [["--muted", "Best fixed in hindsight (not achievable)"]] : []).map(([v, l]) => `<span><i class="ln" style="background:var(${v})"></i>${l}</span>`).join("");
    $("ro-ad-eq-s").textContent = `${Cd.P.length} candidates · ${st.ad.rule === "leader" ? "leader, margin " + MG[st.ad.margin] + " sd" : "hedge, η " + ETA[st.ad.eta]} · lookback ${LB[st.ad.lb]} d`;
    // held settings over time
    const ch = A.choice, cx = [], ci = [], cj = []; for (let d = E.first; d < e; d++) { if (ch[d] < 0) continue; cx.push(ms(d)); ci.push(Math.floor(ch[d] / Cd.ny)); cj.push(ch[d] % Cd.ny); }
    const band = Lab.testOpen ? [{ type: "band", from: ms(E.selEnd), to: ms(E.D), color: Lab.bandColor("test") }] : [];
    $("ro-ad-cx-t").textContent = "Held " + Cd.xName.toLowerCase(); $("ro-ad-cy-t").textContent = "Held " + Cd.yName.toLowerCase();
    M.p.adCx.set([...band, { type: "line", x: cx, y: ci, color: c("--s1"), width: 1.8, stepped: true, name: Cd.xName, tipFmt: (v) => Cd.xl[v] }], { yDomain: [-0.5, Cd.nx - 0.5], yFmt: (v) => Cd.xl[Math.round(v)] ?? "", yTicks: Math.min(6, Cd.nx), pad: { l: 74, r: 10, t: 8, b: 26 } });
    M.p.adCy.set([...band, { type: "line", x: cx, y: cj, color: c("--s2"), width: 1.8, stepped: true, name: Cd.yName, tipFmt: (v) => Cd.yl[v] }], { yDomain: [-0.5, Cd.ny - 0.5], yFmt: (v) => Cd.yl[Math.round(v)] ?? "", yTicks: Math.min(6, Cd.ny), pad: { l: 74, r: 10, t: 8, b: 26 } });
    metaMap(Cd);
    drawAdTime(); summary();
  }
  function metaMap(Cd) {
    const nx = LB.length, ny = 8, Zm = new Float64Array(nx * ny), vals = st.ad.rule === "leader" ? MG : ETA;
    for (let i = 0; i < nx; i++) for (let j = 0; j < ny; j++) { const A = E.adaptive(Cd.P, adOpts({ lookback: LB[i], margin: MG[j], eta: ETA[j] })); Zm[i * ny + j] = E.sharpe(A.pnl, E.first, E.selEnd); }
    M.adMeta.set({ nx, ny, Z: Zm, xl: LB.map((v) => v + "d"), yl: vals.map(String), xName: "lookback", yName: st.ad.rule === "leader" ? "margin" : "η", zFmt: (v) => v.toFixed(2), levels: 6, marker: [st.ad.lb, st.ad.rule === "leader" ? st.ad.margin : st.ad.eta],
      tip: (i, j) => `lookback ${LB[i]} d · ${st.ad.rule === "leader" ? "margin " + MG[j] : "η " + ETA[j]}<br>selection Sharpe <b>${Zm[i * ny + j].toFixed(2)}</b>` });
    let b = 0; Zm.forEach((v, k) => { if (v > Zm[b]) b = k; });
    $("ro-ad-meta-s").textContent = `selection Sharpe; best ${Zm[b].toFixed(2)} (${nx * ny} trials)`;
  }
  const tDay = () => { const L0 = E.first + LB[st.ad.lb] + 1, e = vEnd() - 1; return Math.round(L0 + (e - L0) * st.ad.t); };
  function drawAdTime() {
    if (!M.ad) return;
    const { Cd, A } = M.ad, d = tDay(), L = LB[st.ad.lb];
    const sc = E.trailing(Cd.P, d, L, st.ad.score === "sharpe" ? "sharpe" : "pnl");
    const Zs = Float64Array.from(sc), cur = A.choice[d];
    const zf = st.ad.score === "sharpe" ? (v) => v.toFixed(1) : gbpS;
    const decs = A.wts.filter((w) => w.d <= d).slice(-26).map((w) => { let b = 0; w.w.forEach((v, k) => { if (v > w.w[b]) b = k; }); return [Math.floor(b / Cd.ny), b % Cd.ny]; });
    const pts = st.ad.rule === "hedge" ? (() => { const w = A.wts.filter((x) => x.d <= d).slice(-1)[0]; return w ? Array.from(w.w).map((v, k) => ({ i: Math.floor(k / Cd.ny), j: k % Cd.ny, color: c("--warn"), r: 2 + 10 * Math.sqrt(v) })).filter((p) => p.r > 2.6) : []; })() : [];
    M.ad3d.set({ nx: Cd.nx, ny: Cd.ny, Z: Zs, xl: Cd.xl, yl: Cd.yl, xName: Cd.xName, yName: Cd.yName, zFmt: zf, levels: 8, marker: cur >= 0 ? [Math.floor(cur / Cd.ny), cur % Cd.ny] : null, markerLabel: "held", points: pts,
      title: [`${Lab.dateOf(ms(d))}: trailing ${L}-day ${st.ad.score === "sharpe" ? "Sharpe" : "P&L"} of every candidate`, cur >= 0 ? `held: ${Cd.xl[Math.floor(cur / Cd.ny)]}, ${Cd.yl[cur % Cd.ny]}` : "warm-up"] });
    M.ad2d.set({ nx: Cd.nx, ny: Cd.ny, Z: Zs, xl: Cd.xl, yl: Cd.yl, xName: Cd.xName, yName: Cd.yName, zFmt: zf, levels: 6, path: decs, marker: cur >= 0 ? [Math.floor(cur / Cd.ny), cur % Cd.ny] : null });
    $("ro-ad3d-s").textContent = d >= E.selEnd ? "hold-out" : "selection period";
    $("ro-ad-t-v").textContent = Lab.dateOf(ms(d));
    // switch log
    const sw = A.switches.filter((s) => s.d <= d && s.from >= 0).slice(-14).reverse();
    const nm = (k) => `${Cd.xl[Math.floor(k / Cd.ny)]}, ${Cd.yl[k % Cd.ny]}`;
    $("ro-ad-log").innerHTML = `<tr><th>Date</th><th>From</th><th>To</th><th>Lead (sd)</th></tr>` + sw.map((s) => `<tr><td>${Lab.dateOf(ms(s.d))}</td><td class="txt">${nm(s.from)}</td><td class="txt">${nm(s.to)}</td><td>${s.z == null ? "–" : s.z.toFixed(2)}</td></tr>`).join("");
    $("ro-ad-log-s").textContent = `${A.switches.filter((s) => s.d <= d && s.from >= 0).length} to this date`;
    if (M.adEqLayers) M.p.adEq.set([...M.adEqLayers, { type: "vline", x0: ms(d), color: c("--text"), dash: [2, 3] }], { xDomain: M.adX });
  }
  function playAd() {
    if (st.ad.playing) { stopAd(); return; }
    if (!M.ad) return;
    if (st.ad.t >= 0.999) st.ad.t = 0;
    st.ad.playing = true; $("ro-ad-play").textContent = "❚❚ Pause";
    let last = performance.now();
    const span = vEnd() - E.first;
    const tick = (now) => {
      if (!st.ad.playing) return;
      if (now - last > 70) { last = now; st.ad.t = Math.min(1, st.ad.t + 7 / span); M.adT.set(Math.round(st.ad.t * 100)); drawAdTime(); if (st.ad.t >= 1) { stopAd(); return; } }
      st.ad.raf = requestAnimationFrame(tick);
    };
    st.ad.raf = requestAnimationFrame(tick);
  }
  function stopAd() { st.ad.playing = false; cancelAnimationFrame(st.ad.raf); const b = $("ro-ad-play"); if (b) b.textContent = "▶ Play landscape"; }

  // ================================================================ step 6: model families
  function renderZoo() {
    if (!Z || !ready) return;
    const per = st.zoo.period === "hold" && Lab.testOpen ? "hold" : "sel", nx = Z.models.length, ny = Z.windows.length;
    const Zs = new Float64Array(nx * ny); Z.models.forEach((m, i) => Z.windows.forEach((w, j) => (Zs[i * ny + j] = Z.summary[m + "|" + w][per].sharpe)));
    const xl = Z.models.map((m) => MODEL_NAMES[m] || m), yl = Z.windows.map(fmtD);
    M.zoo3d.set({ nx, ny, Z: Zs, xl, yl, xName: "model", yName: "window", zFmt: (v) => v.toFixed(2), title: [`bar height = ${per === "hold" ? "hold-out" : "selection"} Sharpe ratio` + (st.zoo.period === "hold" && !Lab.testOpen ? " (hold-out locked)" : ""), "click a bar for its P&L"],
      tip: (i, j) => { const s = Z.summary[Z.models[i] + "|" + Z.windows[j]]; return `<b>${xl[i]}</b>, ${yl[j]} window<br>selection Sharpe ${fmtSh(s.sel.sharpe)}, ${gbp(s.sel.pnl)}` + (Lab.testOpen ? `<br>hold-out Sharpe ${fmtSh(s.hold.sharpe)}, ${gbp(s.hold.pnl)}` : "") + `<br>fit time ${Z.seconds[Z.models[i] + "|" + Z.windows[j]]} s`; } });
    $("ro-zoo-t").innerHTML = `<tr><th>Sharpe</th>${yl.map((w) => `<th>${w}</th>`).join("")}</tr>` + Z.models.map((m, i) => `<tr${i === st.zoo.model ? ' style="background:var(--panel-2)"' : ""}><td class="txt" style="cursor:pointer" data-m="${i}">${xl[i]}</td>${Z.windows.map((w) => { const s = Z.summary[m + "|" + w]; return `<td>${fmtSh(s.sel.sharpe)}<span style="color:var(--faint)"> / ${Lab.testOpen ? fmtSh(s.hold.sharpe) : "▒"}</span></td>`; }).join("")}</tr>`).join("") + `<tr><td class="txt" colspan="${ny + 1}" style="color:var(--muted)">selection / hold-out${Lab.testOpen ? "" : " (locked)"}</td></tr>`;
    $("ro-zoo-t").querySelectorAll("[data-m]").forEach((td) => (td.onclick = () => { st.zoo.model = +td.dataset.m; renderZoo(); }));
    const m = Z.models[st.zoo.model], e = vEnd(), cols = ["--s1", "--s2", "--s3", "--s4", "--s7", "--muted"];
    const L = Lab.testOpen ? [{ type: "band", from: ms(E.selEnd), to: ms(E.D), color: Lab.bandColor("test") }] : [];
    const v0 = viewStart(); Z.windows.forEach((w, j) => { const p = Z.pnl[m + "|" + w], x = [], y = []; let s = 0; for (let t = v0 - Z.first; Z.first + t < e; t++) { s += p[t]; x.push(ms(Z.first + t)); y.push(s); } L.push({ type: "line", x, y, color: c(cols[j]), width: 1.6, name: fmtD(w) }); });
    M.p.zooEq.set(L);
    $("ro-zoo-eq-t").textContent = `Cumulative P&L: ${xl[st.zoo.model]} by training window`;
    $("ro-zoo-lg").innerHTML = Z.windows.map((w, j) => `<span><i class="ln" style="background:var(${cols[j]})"></i>${fmtD(w)}</span>`).join("");
  }

  // ================================================================ step 7: validation design and overfitting
  function validation() {
    const V = E.validation(cfg(), 5, 7);
    const names = { insample: "In-sample", kfold: "Shuffled k-fold", blocked: "Blocked k-fold", purged: "Purged k-fold", wf_expanding: "WF expanding", wf_rolling: "WF " + fmtD(cfg().window) };
    const future = { insample: 1, kfold: 1, blocked: 1, purged: 1 };
    const L = [{ type: "bar", x: V.map((_, i) => i), y: V.map((v) => v.sharpe), color: (v, i) => (future[V[i].id] ? c("--s2") : c("--s1")), tip: (i) => `<b>${names[V[i].id]}</b><br>Sharpe ${V[i].sharpe.toFixed(2)}, ${gbp(V[i].pnl)}<br>${future[V[i].id] ? "trains on data after the scored day" : "trains on earlier data only"}` }];
    if (Lab.testOpen) L.push({ type: "hline", y0: M.hold.sharpe, color: c("--warn"), label: "hold-out walk-forward " + M.hold.sharpe.toFixed(2), dash: [4, 4] });
    M.p.val.set(L, { xTickVals: V.map((_, i) => i), xFmt: (v) => names[V[v]?.id] || "" });
    const wf = V.find((v) => v.id === "wf_rolling").sharpe, ins = V[0].sharpe, kf = V[1].sharpe; M.val = { wf, ins, kf, pur: V[3].sharpe };
    summary();
    const we = V.find((v) => v.id === "wf_expanding").sharpe, lk = V.slice(0, 4).map((v) => v.sharpe), d0 = Math.min(...lk) - we, d1 = Math.max(...lk) - we;
    M.val.we = we; M.val.d0 = d0; M.val.d1 = d1;
    $("ro-val-n").innerHTML = `Orange designs train on data from after the scored day (blocked and purged k-fold included: the purge only removes the 7 days next to each test block). Blue designs train on earlier data only. Against walk-forward with all history (${we.toFixed(2)}), the four orange designs score ${d0 >= 0 ? "+" : ""}${d0.toFixed(2)} to ${d1 >= 0 ? "+" : ""}${d1.toFixed(2)}. Part of the gap is training-set size: the orange designs fit on 2021–2023 at once, including the 2022 crisis, for every scored day.` + (Lab.testOpen ? ` Realised hold-out (step 1 settings): ${M.hold.sharpe.toFixed(2)}.` : "");
  }
  function renderOverfit() {
    if (!st.s.done) return;
    const Pm = st.s.cells.map((cl) => cl.pnl), R = E.pbo(Pm, E.first, E.selEnd, 10);
    const bins = {}; R.logits.forEach((l) => { const b = Math.round(l * 2) / 2; bins[b] = (bins[b] || 0) + 1; });
    const bx = Object.keys(bins).map(Number).sort((a, b) => a - b);
    M.p.pbo.set([{ type: "bar", x: bx, y: bx.map((b) => bins[b]), width: 0.5, color: (v, i) => (bx[i] <= 0 ? c("--neg") : c("--s1")), tip: (i) => `logit ${bx[i]}: <b>${bins[bx[i]]}</b> of ${R.combos} splits` }, { type: "vline", x0: 0, color: c("--axis") }]);
    $("ro-pbo-s").textContent = `PBO ${(R.pbo * 100).toFixed(0)}% · ${Pm.length} candidates`;
    const mIs = R.pairs.reduce((s, p) => s + p.is, 0) / R.pairs.length, mOs = R.pairs.reduce((s, p) => s + p.oos, 0) / R.pairs.length;
    $("ro-pbo-n").innerHTML = `Red bars: splits where the in-sample best ranks below the median out of sample. PBO = <b>${(R.pbo * 100).toFixed(0)}%</b>. Mean Sharpe of the in-sample best: ${mIs.toFixed(2)} in sample, ${mOs.toFixed(2)} out of sample, a loss of ${(mIs - mOs).toFixed(2)} from selection.`;
    M.pboRes = R;
    // selection vs hold-out
    if (!Lab.testOpen) { M.p.sh.set([{ type: "custom", draw: (g, p) => { g.fillStyle = c("--muted"); g.font = "13px " + c("--sans"); g.textAlign = "center"; g.fillText("Hold-out locked", p.W / 2, p.H / 2); } }], { xDomain: [0, 1], yDomain: [0, 1] }); $("ro-sh-s").textContent = "locked"; $("ro-sh-n").textContent = "Unlock the test period in the header to compare every candidate on the hold-out."; return; }
    const xs = st.s.cells.map((cl) => cl.sel.sharpe), ys = st.s.cells.map((cl) => cl.hold.sharpe), rho = spearman(xs, ys);
    const ny = st.s.ny, xl = PARAMS[st.s.x].vals.map(PARAMS[st.s.x].fmt), yl = PARAMS[st.s.y].vals.map(PARAMS[st.s.y].fmt);
    M.p.sh.set([{ type: "hline", y0: 0, color: c("--axis"), dash: [] }, { type: "points", x: xs, y: ys, color: (i) => (ys[i] >= 0 ? c("--s1") : c("--neg")), r: 3.5, tip: (i) => `${xl[Math.floor(i / ny)]}, ${yl[i % ny]}<br>selection ${xs[i].toFixed(2)} · hold-out <b>${ys[i].toFixed(2)}</b>` }], { xDomain: null, yDomain: null });
    $("ro-sh-s").textContent = `rank correlation ${rho.toFixed(2)}`;
    const top = xs.map((v, i) => [v, i]).sort((a, b) => b[0] - a[0]).slice(0, 10).map(([, i]) => ys[i]);
    $("ro-sh-n").innerHTML = `Spearman rank correlation between selection and hold-out Sharpe: <b>${rho.toFixed(2)}</b>. The ten best candidates on the selection period average ${(top.reduce((a, b) => a + b, 0) / top.length).toFixed(2)} on the hold-out; all ${xs.length} average ${(ys.reduce((a, b) => a + b, 0) / ys.length).toFixed(2)}.`;
  }
  function spearman(a, b) { const rk = (v) => { const o = v.map((x, i) => [x, i]).sort((p, q) => p[0] - q[0]), r = new Array(v.length); o.forEach(([, i], k) => (r[i] = k)); return r; }; const ra = rk(a), rb = rk(b), n = a.length, ma = (n - 1) / 2; let s = 0, sa = 0, sb = 0; for (let i = 0; i < n; i++) { s += (ra[i] - ma) * (rb[i] - ma); sa += (ra[i] - ma) ** 2; sb += (rb[i] - ma) ** 2; } return s / Math.sqrt(sa * sb); }

  // ================================================================ summary (numbers computed live; hold-out lines only when unlocked)
  function summary() {
    if (!M.res) return;
    const cf = M.res.cfg, s = M.sel, h = M.hold, open = Lab.testOpen, f2 = (v) => v.toFixed(2), out = [];
    out.push(`<p><b>Step 1 settings</b> (${PARAMS.window.fmt(cf.window)} window, refit every ${cf.every} d, α ${cf.alpha}, input clip ${PARAMS.xclip.fmt(cf.xclip)}): selection-period Sharpe ratio ${f2(s.sharpe)}, P&amp;L ${gbp(s.pnl)}, maximum drawdown ${gbp(s.dd)}, hit rate ${(s.hit * 100).toFixed(1)}%. ` +
      (open ? `Hold-out: Sharpe ${f2(h.sharpe)}, P&amp;L ${gbp(h.pnl)}, drawdown ${gbp(h.dd)}.` : `Hold-out results are locked; the findings below that use the hold-out appear when it is unlocked.`) + `</p>`);
    if (M.win) {
      const g = (w) => M.win.find((x) => x.w === w);
      const sh = [7, 30, 90, 365, 0].map((w) => `${fmtD(w)} ${f2(g(w).sel.sharpe)}` + (open ? ` / ${f2(g(w).hold.sharpe)}` : "")).join(", ");
      out.push(`<p><b>Training window.</b> Sharpe ratio by window, selection${open ? " / hold-out" : ""}: ${sh}. ` + (open ? `Windows of 90 days or less fit noise: they track the selection period but give little or nothing on the hold-out, where spreads are about a third of 2022 levels. Windows of a year or more stay profitable.` : `Short windows react faster but each fit has fewer half-hours to learn from.`) + `</p>`);
    }
    if (cf.xclip > 0) {
      const r0 = E.run(Object.assign({}, cf, { xclip: 0 })), a = E.summary(r0, E.first, E.selEnd), b = E.summary(r0, E.selEnd, E.D);
      out.push(`<p><b>Input clip.</b> Without the ${PARAMS.xclip.fmt(cf.xclip)} input clip the selection Sharpe ratio is ${f2(a.sharpe)} instead of ${f2(s.sharpe)}` + (open ? ` and the hold-out ${f2(b.sharpe)} instead of ${f2(h.sharpe)}` : "") + `. A linear model otherwise extrapolates on inputs outside anything in its training window` + (open ? `; for example, with a 90-day window and weekly refits, the unclipped model lost £155k on 8 Jan 2025, when SIP reached about £2,900/MWh.` : `.`) + `</p>`);
    }
    if (M.val && M.val.we != null) out.push(`<p><b>Validation design.</b> On the selection period the same model scores a Sharpe ratio of ${f2(M.val.ins)} in-sample and ${f2(M.val.kf)} with shuffled k-fold, against ${f2(M.val.we)} walk-forward with all history and ${f2(M.val.wf)} walk-forward with the step 1 window. The four designs that train on later data differ from expanding walk-forward by ${M.val.d0 >= 0 ? "+" : ""}${f2(M.val.d0)} to ${M.val.d1 >= 0 ? "+" : ""}${f2(M.val.d1)}; only walk-forward reproduces what a desk could have traded.</p>`);
    if (M.adS && M.adS.set === "grid") {
      const A = M.adS;
      out.push(`<p><b>Adaptive layer</b> (${A.n} candidates). Selection-period Sharpe ratio: adaptive ${f2(A.sa.sharpe)}, best fixed candidate ${f2(A.ss.sharpe)}, equal weight ${f2(A.se.sharpe)}. ` +
        (open ? `Hold-out: adaptive ${f2(A.ha.sharpe)} (${gbp(A.ha.pnl)}), the fixed candidate chosen on the selection period ${f2(A.hs.sharpe)} (${gbp(A.hs.pnl)}), equal weight ${f2(A.he.sharpe)}. ` + (A.ha.sharpe > A.hs.sharpe && A.ha.sharpe > A.he.sharpe ? `With these settings the adaptive layer beats both. ` : `With these settings the adaptive layer does not beat both fixed choices. `) + `The page defaults are the best of 768 adaptive settings (rule, score, interval, lookback, margin), ranked on the selection period only. As a robustness check made after the hold-out was opened, all 768 were also run on it with the default step 1 and step 3 settings: mean hold-out Sharpe ratio 0.76, and 15% beat the fixed choice. The gain therefore depends on the adaptive layer's own settings.` : `Hold-out comparison locked.`) + `</p>`);
    }
    if (Z) {
      const best = (per) => { let b = null; for (const k in Z.summary) if (!b || Z.summary[k][per].sharpe > Z.summary[b][per].sharpe) b = k; return b; };
      const bs = best("sel"), nm = (k) => `${MODEL_NAMES[k.split("|")[0]]} ${fmtD(+k.split("|")[1])}`;
      out.push(`<p><b>Model families.</b> Highest selection Sharpe ratio: ${nm(bs)} (${f2(Z.summary[bs].sel.sharpe)})` + (open ? `, which returns ${f2(Z.summary[bs].hold.sharpe)} on the hold-out. Highest hold-out Sharpe ratio: ${nm(best("hold"))} (${f2(Z.summary[best("hold")].hold.sharpe)}). Flexible models (LightGBM, MLP, extra trees) lose money on the hold-out with windows of a year or less and need two years or more of data; logistic regression and kNN are the most stable across windows.` : ".") + `</p>`);
    }
    if (st.s.done && M.pboRes) out.push(`<p><b>Overfitting.</b> Over the ${st.s.cells.length} candidates of the step 3 surface, the probability of backtest overfitting (CSCV, 10 blocks) is ${(M.pboRes.pbo * 100).toFixed(0)}%` + (M.pboRes.pbo < 0.2 ? `: the candidate that ranks first on half of the selection period usually ranks in the top half on the other half.` : M.pboRes.pbo < 0.5 ? `: the in-sample best often ranks below the median out of sample.` : `: the in-sample best ranks below the median out of sample more often than not.`) + ` Neighbouring candidates differ by one grid step and are highly correlated, so this PBO is biased low; it measures the stability of the ranking more than the number of independent trials.</p>`);
    $("ro-summary").innerHTML = out.join("");
  }
})();
