// Overview tab: strategy portfolio cards with animated pipelines, variant leaderboards and the hero background.
(function () {
  const { Plot, gbp, gbpShort } = LabPlot;
  const $ = Lab.$;
  // Strategy cards: data -> model -> trade -> settlement, with the settings each tab lets the reader change.
  const CARDS = [
    { key: "weather", name: "Weather fade", tab: "weather", col: "--s3", status: "Live paper trading from 15 Dec 2026",
      steps: ["Wind + demand forecasts", "09:00 D-1 cut-off", "Ridge, monthly refit", "Fair price + limits", "DA auction → MID"],
      data: "Elexon WINDFOR wind and NDF demand forecasts (latest vintage before 09:00 UK on D-1), ONS gas SAP, N2EX day-ahead and Elexon MID prices. Oct 2021 on.",
      model: "Two ridge regressions on residual demand, implied heat rate and recent spreads. One predicts MID − DA per hour; the other sets a fair day-ahead price and places limit orders around it.",
      trade: "10 MW per hour, bought or sold in the 09:50 D-1 auction and closed at MID on the day. £3/MWh round-trip cost.",
      result: "Published hold-out, Jul to early Dec 2026: +£32.0k (spread model, Sharpe 3.84) and +£41.2k (limit model). Validation Sharpe was below the luck bar, and five days produced 71% and 99% of the hold-out P&L.",
      vary: ["entry threshold", "cost", "buy / sell side", "hours", "fixed or signal-scaled size"] },
    { key: "imbalance", name: "Imbalance", tab: "imbalance", col: "--s1", status: "Paper traded, in the combined book",
      steps: ["System prices + NIV", "Inputs 90 min ahead", "Logistic P(SIP > MID)", "Trade at MID", "Settle at SIP"],
      data: "Elexon system imbalance prices, net imbalance volume (NIV) and market index (MID), NESO indicated imbalance, wind and demand forecast errors and revisions, all public 90 minutes before the settlement period.",
      model: "Logistic regression of P(SIP > MID), refitted monthly walk-forward. Boosted trees were tested and cut.",
      trade: "Up to 50 MW at MID per half-hour when the probability clears the entry threshold, settled at the imbalance price. £1/MWh cost.",
      result: "Locked test Jan–Nov 2026: +£19.7k, 68% hit rate, Sharpe 1.7.",
      vary: ["learning rate", "regularisation", "feature set", "confidence threshold", "position limit", "retraining"] },
    { key: "remit", name: "REMIT outages", tab: "remit", col: "--s2", status: "Live paper trading from Dec 2026",
      steps: ["REMIT messages", "Unit size + margin", "Rule E / outage ML I", "Buy at MID", "Exit after N hours"],
      data: "Elexon REMIT unplanned outage messages with all revisions, NESO day-ahead margin and demand forecasts, Elexon MID prices. 2021 on.",
      model: "Variant E: fixed rule, buy when a large unit trips and the system is forecast tight. Variant I: outage-only ML classifier.",
      trade: "25 MW per outage at MID, held a fixed number of hours, 50 MW open-position cap and £10k daily loss limit. £2/MWh cost.",
      result: "Ranking year 2024: +£24k (E). Test 2025–Nov 2026: −£10k before slippage. The margin is £1–4/MWh, close to realistic slippage.",
      vary: ["minimum MW lost", "margin filter", "demand filter", "hours held", "time window", "size", "slippage", "fuels"] },
    { key: "rolling", name: "Rolling ML", tab: "rolling", col: "--s7", status: "Live paper trading from 16 Dec 2026",
      steps: ["13 inputs, 90 min ahead", "Trailing window", "Ridge refit", "Adaptive layer", "Trade at MID"],
      data: "The imbalance data set (SIP, MID, NIV, wind and demand forecasts), Jul 2021 – Dec 2026.",
      model: "Ridge regression of SIP − MID, refitted on a trailing window. An adaptive layer runs every window and retrain setting as a shadow strategy and trades the leader on trailing results.",
      trade: "Up to 50 MW at MID per half-hour, settled at the imbalance price. £1/MWh cost.",
      result: "Hold-out Sharpe 1.57 (£53k) for a fixed 365-day window and 1.89 (£121k) for the adaptive layer. Only 15% of adaptive settings beat the fixed window on the hold-out.",
      vary: ["window length", "decay", "penalty", "retrain interval", "validation design", "input clipping", "model family", "adaptive rule"] },
  ];
  const BOOK = { name: "Combined book", tab: "portfolio", col: "--pos",
    text: "The six live models are run as one book. Daily P&L correlations between strategies lie between −0.20 and 0.18 in the fit window, so combining them reduces risk. Live weights (multiples of standard size): imbalance 3×, REMIT I 1×, weather spread 3×, weather limit 0.5×. A weight search over the whole history returns £177k with a Sharpe ratio of 2.20, but that figure is in-sample; the check window Jul–Nov 2026 showed that weights fitted on one year can lose money on the next.",
    vary: ["weights", "drawdown limit", "objective (P&L or Sharpe)", "fit window", "extra cost"] };

  // small animated pipeline: nodes across the strip, points flowing left to right, one node lit at a time
  function strip(canvas, steps, col) {
    const g = canvas.getContext("2d");
    const parts = [...Array(9)].map((_, i) => ({ u: i / 9, sp: 0.06 + Math.random() * 0.03 }));
    let last = 0;
    const draw = (ts) => {
      requestAnimationFrame(draw);
      if (!canvas.isConnected || canvas.offsetParent === null) { last = ts; return; }
      const dt = Math.min(0.1, (ts - last) / 1000 || 0); last = ts;
      const r = canvas.parentElement.getBoundingClientRect(), dpr = devicePixelRatio || 1, W = r.width, H = 78;
      if (canvas.width !== Math.round(W * dpr)) { canvas.width = W * dpr; canvas.height = H * dpr; canvas.style.width = W + "px"; canvas.style.height = H + "px"; }
      g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H);
      const n = steps.length, gap = 10, bw = (W - gap * (n - 1)) / n, y = 16, bh = 46;
      const lit = Math.floor((ts / 1300) % n);
      g.strokeStyle = Lab.alpha(Lab.c(col), 0.35); g.lineWidth = 1.5; g.beginPath(); g.moveTo(bw / 2, y + bh / 2); g.lineTo(W - bw / 2, y + bh / 2); g.stroke();
      steps.forEach((s, i) => {
        const x = i * (bw + gap);
        g.beginPath(); g.roundRect ? g.roundRect(x, y, bw, bh, 8) : g.rect(x, y, bw, bh);
        g.fillStyle = Lab.c("--panel-2"); g.fill();
        g.lineWidth = i === lit ? 1.8 : 1; g.strokeStyle = i === lit ? Lab.c(col) : Lab.c("--border-2"); g.stroke();
        g.fillStyle = i === lit ? Lab.c("--text") : Lab.c("--muted"); g.font = (i === lit ? "600 " : "") + "11px " + Lab.c("--sans");
        g.textAlign = "center"; g.textBaseline = "middle";
        const words = s.split(" "), lines = [];
        let lineTxt = "";
        for (const w of words) { const tst = lineTxt ? lineTxt + " " + w : w; if (g.measureText(tst).width > bw - 10 && lineTxt) { lines.push(lineTxt); lineTxt = w; } else lineTxt = tst; }
        lines.push(lineTxt);
        lines.slice(0, 3).forEach((l, k) => g.fillText(l, x + bw / 2, y + bh / 2 + (k - (Math.min(3, lines.length) - 1) / 2) * 13));
        g.fillStyle = Lab.c("--faint"); g.font = "10px " + Lab.c("--mono"); g.fillText(String(i + 1), x + bw / 2, y - 8);
      });
      for (const p of parts) {
        p.u = (p.u + dt * p.sp) % 1;
        const x = bw / 2 + p.u * (W - bw), yy = y + bh + 8;
        g.beginPath(); g.arc(x, yy, 2.6, 0, 7); g.fillStyle = Lab.c(col); g.globalAlpha = 0.85; g.fill(); g.globalAlpha = 1;
      }
    };
    requestAnimationFrame(draw);
  }

  function renderCards(ov) {
    const kept = (k) => ov.rows.filter((r) => r.strategy === k);
    const card = (c) => {
      const rows = kept(c.key), nk = rows.filter((r) => r.status === "kept").length;
      return `<div class="card pcard" style="--acc:var(${c.col})">
        <div class="pcard-h"><div><div class="name">${c.name}</div><div class="status"><span class="dot"></span>${c.status}</div></div>
          <button class="btn small" data-goto="${c.tab}">Open →</button></div>
        <div class="strip"><canvas id="strip-${c.key}"></canvas></div>
        <dl class="pdl"><dt>Data</dt><dd>${c.data}</dd><dt>Model</dt><dd>${c.model}</dd><dt>Trade</dt><dd>${c.trade}</dd><dt>Result</dt><dd>${c.result}</dd>
        <dt>Varied in the tab</dt><dd><div class="chips">${c.vary.map((v) => `<span class="chip static">${v}</span>`).join("")}</div></dd></dl>
        ${rows.length ? `<div class="pill-row" style="margin-top:8px"><span class="tag kept">${nk} kept</span><span class="tag cut">${rows.length - nk} cut</span><span class="faint" style="font-size:12px">in variant selection</span></div>` : ""}
      </div>`;
    };
    $("strat-cards").innerHTML = CARDS.map(card).join("") +
      `<div class="card pcard wide" style="--acc:var(${BOOK.col})"><div class="pcard-h"><div><div class="name">${BOOK.name}</div><div class="status"><span class="dot"></span>Live from 15 Dec 2026, rebuilt every 3 hours</div></div><button class="btn small" data-goto="portfolio">Open →</button></div>
        <div class="strip"><canvas id="strip-book"></canvas></div><p class="muted" style="margin:6px 0 8px">${BOOK.text}</p>
        <div class="chips">${BOOK.vary.map((v) => `<span class="chip static">${v}</span>`).join("")}</div></div>`;
    CARDS.forEach((c) => strip($("strip-" + c.key), c.steps, c.col));
    strip($("strip-book"), ["Imbalance ledger", "REMIT ledgers", "Weather fade ledgers", "Rolling ML ledger", "Weights × size", "Drawdown limit", "Book P&L"], BOOK.col);
  }

  function heroBg() {
    const c = $("hero-bg"), g = c.getContext("2d");
    let t = 0;
    const lines = [...Array(5)].map((_, k) => ({ ph: Math.random() * 10, amp: 14 + k * 6, sp: 0.4 + k * 0.15, y: 0.25 + k * 0.14, col: ["--s1", "--s2", "--s3", "--s1", "--s7"][k] }));
    const draw = () => {
      if (!c.isConnected || c.offsetParent === null) { requestAnimationFrame(draw); return; }
      const r = c.getBoundingClientRect(), dpr = devicePixelRatio || 1;
      if (c.width !== Math.round(r.width * dpr)) { c.width = r.width * dpr; c.height = r.height * dpr; }
      g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, r.width, r.height);
      for (const L of lines) {
        g.beginPath(); g.strokeStyle = Lab.alpha(Lab.c(L.col), 0.35); g.lineWidth = 1.2;
        for (let x = 0; x <= r.width; x += 6) {
          const u = x / 90 + t * L.sp + L.ph;
          const yv = r.height * L.y + Math.sin(u) * L.amp + Math.sin(u * 2.7 + L.ph) * L.amp * 0.4 + Math.sin(u * 7.3) * 3;
          x ? g.lineTo(x, yv) : g.moveTo(x, yv);
        }
        g.stroke();
      }
      t += 0.006; requestAnimationFrame(draw);
    };
    draw();
  }

  Lab.hooks.overview = async () => {
    heroBg();
    const ov = await Lab.load("overview");
    renderCards(ov);
    const META = { imbalance: { name: "Imbalance", period: "ranked Jul–Dec 2025" }, remit: { name: "REMIT outages", period: "ranked on 2024" }, weather: { name: "Weather fade", period: "ranked Jan–Jun 2026" } };
    $("swarm-boards").innerHTML = Object.entries(META).map(([k, m]) => `<div class="card"><div class="card-h"><span class="t">${m.name}</span><span class="s">${m.period}</span></div><div class="chart" style="height:300px"><canvas id="sw-${k}"></canvas></div><div class="note">${ov.rules[k] || ""}</div></div>`).join("");
    for (const k of Object.keys(META)) {
      const rows = ov.rows.filter((r) => r.strategy === k).sort((a, b) => b.rank_pnl - a.rank_pnl);
      const P = new Plot("sw-" + k, { pad: { l: 78, r: 10, t: 12, b: 100 }, xRotate: true });
      const xs = rows.map((_, i) => i), full = rows.map((r) => r.rank_pnl);
      const lo = Math.min(0, ...full) * 1.08, hi = Math.max(0, ...full) * 1.08 || 1;
      const t0 = performance.now();
      const step = () => {
        const f = Math.min(1, (performance.now() - t0) / 1100), e = 1 - Math.pow(1 - f, 3);
        P.set([{ type: "bar", x: xs, y: full.map((v, i) => v * Math.min(1, Math.max(0, e * 1.6 - i * 0.07))), color: (v, i) => (rows[i].status === "kept" ? Lab.c("--pos") : Lab.alpha(Lab.c("--neg"), 0.75)),
          tip: (i) => { const r = rows[i]; return `<div class="tt-h">${r.name} <span class="tag ${r.status}">${r.status}</span></div><div style="white-space:normal;max-width:280px;margin:3px 0">${r.idea}</div><div class="tt-r">Ranking P&L<b>${gbp(r.rank_pnl)}</b></div>${r.rank_pnl_stress != null ? `<div class="tt-r">With extra slippage<b>${gbp(r.rank_pnl_stress)}</b></div>` : ""}<div class="tt-r">Sharpe<b>${(+r.rank_sharpe).toFixed(2)}</b></div>${r.test_pnl != null ? `<div class="tt-r">Test<b>${gbp(r.test_pnl)}</b></div>` : ""}<div style="white-space:normal;max-width:280px;color:var(--muted);margin-top:4px">${r.why || ""}</div>`; } }],
          { xTickVals: xs, xFmt: (i) => (rows[i].name.length > 22 ? rows[i].name.slice(0, 21) + "…" : rows[i].name), yFmt: gbpShort, barPad: 0.6, yDomain: [lo, hi] });
        if (f < 1) requestAnimationFrame(step);
      };
      step();
    }
  };
  Lab.hooks["overview:show"] = () => {};
})();
