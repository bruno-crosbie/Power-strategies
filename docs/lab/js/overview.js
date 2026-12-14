// Overview tab: strategy cards, swarm leaderboards (animated) and the hero background.
(function () {
  const { Plot, gbp, gbpShort } = LabPlot;
  const $ = Lab.$;
  const META = {
    imbalance: { name: "Imbalance", tab: "imbalance", period: "ranked Jul–Dec 2025", head: "+£19.7k", sub: "on the locked Jan–Nov 2026 test, 68% hit rate, Sharpe 1.7",
      verdict: "A plain logistic regression was retained. The boosted trees scored higher on validation but lost £33k on test." },
    remit: { name: "REMIT outages", tab: "remit", period: "ranked on 2024", head: "+£24k → −£10k", sub: "2024 rank → 2025–26 test, before slippage",
      verdict: "Two rules were retained on 2024, but one trade made most of the profit. The edge is £1–4/MWh, close to realistic slippage." },
    weather: { name: "Weather fade", tab: "weather", period: "ranked Jan–Jun 2026", head: "0 of 8", sub: "variants passed train and validation",
      verdict: "No variant was retained. The day-ahead auction already prices in the wind forecast, which is itself a result." },
  };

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
    $("strat-cards").innerHTML = Object.entries(META).map(([k, m]) => {
      const rows = ov.rows.filter((r) => r.strategy === k), kept = rows.filter((r) => r.status === "kept").length;
      return `<div class="card strat" data-goto="${m.tab}"><span class="go">open →</span><div class="name">${m.name}</div>
        <div class="verdict">${m.verdict}</div><div class="big">${m.head}</div><div class="muted" style="font-size:12.5px">${m.sub}</div>
        <div style="margin-top:10px" class="pill-row"><span class="tag kept">${kept} kept</span><span class="tag cut">${rows.length - kept} cut</span></div></div>`;
    }).join("");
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
