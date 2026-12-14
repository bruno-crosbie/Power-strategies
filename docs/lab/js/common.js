// Shared helpers: tabs, test-period lock, theme, data loading, controls, stats.
(function () {
  const $ = (id) => document.getElementById(id);
  const Lab = (window.Lab = { $, testOpen: false, hooks: {}, onLock: [], data: {} });

  // ---------------------------------------------------------------- data
  Lab.load = (name) => (Lab.data[name] ||= fetch(`data/${name}.json`).then((r) => { if (!r.ok) throw new Error(name); return r.json(); }));

  // ---------------------------------------------------------------- tabs (hash routing)
  const inited = {};
  Lab.show = (tab) => {
    if (!document.getElementById("tab-" + tab)) tab = "overview";
    document.querySelectorAll("section.tab").forEach((s) => s.classList.toggle("on", s.id === "tab-" + tab));
    document.querySelectorAll("#tabs button").forEach((b) => b.classList.toggle("on", b.dataset.tab === tab));
    if (location.hash.slice(1) !== tab) history.replaceState(null, "", "#" + tab);
    if (!inited[tab] && Lab.hooks[tab]) { inited[tab] = true; Lab.hooks[tab](); }
    else if (Lab.hooks[tab + ":show"]) Lab.hooks[tab + ":show"]();
    window.scrollTo({ top: 0 });
    requestAnimationFrame(() => window.dispatchEvent(new Event("resize")));
  };
  document.addEventListener("click", (e) => {
    const t = e.target.closest("[data-tab],[data-goto]");
    if (t) Lab.show(t.dataset.tab || t.dataset.goto);
  });
  window.addEventListener("hashchange", () => Lab.show(location.hash.slice(1)));

  // ---------------------------------------------------------------- test-period lock
  function paintLock() {
    $("lock").classList.toggle("open", Lab.testOpen);
    $("lock-txt").textContent = Lab.testOpen ? "Test period revealed" : "Test period locked";
  }
  $("lock").addEventListener("click", () => {
    Lab.testOpen = !Lab.testOpen;
    paintLock();
    Lab.onLock.forEach((f) => f());
  });

  // ---------------------------------------------------------------- theme
  $("theme").addEventListener("click", () => {
    const cur = document.documentElement.dataset.theme === "light" ? "dark" : "light";
    document.documentElement.dataset.theme = cur;
    try { localStorage.setItem("lab-theme", cur); } catch (e) {}
    Lab.onLock.forEach((f) => f());
  });

  // ---------------------------------------------------------------- controls
  Lab.slider = (id, fmt, onChange) => {
    const el = $(id), out = $(id + "-v");
    const paint = () => {
      const p = ((el.value - el.min) / (el.max - el.min)) * 100;
      el.style.setProperty("--p", p + "%");
      if (out) out.textContent = fmt(+el.value);
    };
    let raf = 0;
    el.addEventListener("input", () => { paint(); cancelAnimationFrame(raf); raf = requestAnimationFrame(() => onChange(+el.value)); });
    paint();
    return { get: () => +el.value, set: (v) => { el.value = v; paint(); }, el };
  };
  Lab.seg = (id, onChange) => {
    const el = $(id);
    el.addEventListener("click", (e) => {
      const b = e.target.closest("button"); if (!b) return;
      el.querySelectorAll("button").forEach((x) => x.classList.toggle("on", x === b));
      onChange(b.dataset.v);
    });
    return { get: () => el.querySelector("button.on").dataset.v };
  };

  // ---------------------------------------------------------------- stats
  Lab.dailyStats = (days) => {
    // days: array of daily P&L (including zero days)
    const n = days.length; if (!n) return { sharpe: 0, dd: 0 };
    let s = 0, s2 = 0, cum = 0, peak = 0, dd = 0;
    for (const v of days) { s += v; s2 += v * v; cum += v; if (cum > peak) peak = cum; if (cum - peak < dd) dd = cum - peak; }
    const m = s / n, sd = Math.sqrt(Math.max(0, s2 / n - m * m) * n / Math.max(1, n - 1));
    return { sharpe: sd > 0 ? (m / sd) * Math.sqrt(365) : 0, dd, total: s };
  };
  // inverse standard normal (Acklam)
  function invNorm(p) {
    const a = [-39.69683028665376, 220.9460984245205, -275.9285104469687, 138.357751867269, -30.66479806614716, 2.506628277459239];
    const b = [-54.47609879822406, 161.5858368580409, -155.6989798598866, 66.80131188771972, -13.28068155288572];
    const c = [-0.007784894002430293, -0.3223964580411365, -2.400758277161838, -2.549732539343734, 4.374664141464968, 2.938163982698783];
    const d = [0.007784695709041462, 0.3224671290700398, 2.445134137142996, 3.754408661907416];
    const q = Math.min(Math.max(p, 1e-12), 1 - 1e-12);
    if (q < 0.02425) { const r = Math.sqrt(-2 * Math.log(q)); return (((((c[0] * r + c[1]) * r + c[2]) * r + c[3]) * r + c[4]) * r + c[5]) / ((((d[0] * r + d[1]) * r + d[2]) * r + d[3]) * r + 1); }
    if (q > 1 - 0.02425) return -invNorm(1 - q);
    const r = q - 0.5, t = r * r;
    return (((((a[0] * t + a[1]) * t + a[2]) * t + a[3]) * t + a[4]) * t + a[5]) * r / (((((b[0] * t + b[1]) * t + b[2]) * t + b[3]) * t + b[4]) * t + 1);
  }
  Lab.luckSharpe = (trials, days) => {
    if (trials < 2) return 0;
    const g = 0.5772156649;
    const z = (1 - g) * invNorm(1 - 1 / trials) + g * invNorm(1 - 1 / (trials * Math.E));
    return z * Math.sqrt(365 / Math.max(1, days));
  };
  // Trial counter: counts distinct settings evaluated
  Lab.trials = (elId, days, label) => {
    const seen = new Set();
    return (key, sharpe) => {
      seen.add(key);
      const n = seen.size, luck = Lab.luckSharpe(n, days);
      const el = $(elId);
      el.innerHTML = n < 2
        ? `Each new setting you try is a hypothesis tested on the ${label}. This box counts them.`
        : `You've tried <b>${n}</b> settings on the ${label}. With no edge at all, the best of ${n} would still show a Sharpe of about <b>${luck.toFixed(2)}</b> by luck. Yours: <b class="${sharpe > luck ? "pos" : "neg"}">${sharpe.toFixed(2)}</b>.`;
    };
  };

  Lab.kpis = (el, items) => {
    el.innerHTML = items.map((k) => `<div class="kpi"><div class="l">${k.l}</div><div class="v ${k.cls || ""}">${k.v}</div><div class="d">${k.d || "&nbsp;"}</div></div>`).join("");
  };
  Lab.cls = (v) => (v > 0 ? "pos" : v < 0 ? "neg" : "");
  Lab.dateOf = (ms) => new Date(ms).toISOString().slice(0, 10);
  Lab.ukTime = (ms) => new Date(ms).toLocaleString("en-GB", { timeZone: "Europe/London", weekday: "short", day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
  Lab.ukHM = (ms) => new Date(ms).toLocaleTimeString("en-GB", { timeZone: "Europe/London", hour: "2-digit", minute: "2-digit" });
  Lab.ukDay = (ms) => new Date(ms).toLocaleDateString("en-CA", { timeZone: "Europe/London" });
  Lab.c = (name) => LabPlot.css(name);
  Lab.alpha = (hex, a) => { const h = hex.replace("#", ""); const n = parseInt(h.length === 3 ? h.split("").map((x) => x + x).join("") : h, 16); return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${a})`; };
  Lab.bandColor = (kind) => ({ train: "rgba(127,127,127,0.0)", val: Lab.alpha(Lab.c("--s1"), 0.07), test: Lab.alpha(Lab.c("--warn"), Lab.testOpen ? 0.08 : 0.14), live: Lab.alpha(Lab.c("--pos"), 0.1) }[kind]);

  document.addEventListener("DOMContentLoaded", () => {});
  window.addEventListener("load", () => Lab.show(location.hash.slice(1) || "overview"));
})();
