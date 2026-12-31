// One menu for every page. Add <script src="[path to]/site/nav.js"></script> straight after <body>. To add a page, edit MENU.
(() => {
  const me = document.currentScript, base = new URL("../", me.src);
  const MENU = [
    ["GB strategies", [
      ["mega/", "Combined GB strategy"], ["battery/", "Battery optimiser"], ["imbalance.html", "Imbalance model"], ["remit.html", "Power station outages (REMIT)"],
      ["month-ahead.html", "Month-ahead weather fade"], ["weather-fade-day-ahead.html", "Day-ahead weather fade"], ["weather-fade-forward.html", "Forward weather fade"], ["lab/#portfolio", "Five-model paper book"]]],
    ["GB tools", [
      ["market-model/", "Market model"], ["weather/", "Weather engine"], ["plants/", "Power station profiles"], ["lab/", "Trading lab"], ["market-making/", "Market-making simulator"], ["terminal/", "Power terminal"]]],
    ["Europe", [["hydro-nuclear/", "Hydro and nuclear"]]],
    ["US", [["us/", "US power and gas"], ["us-gas.html", "US gas storage forecast log"]]],
    ["Europe", [["eu-gas/", "European gas storage and LNG"]]],
    ["Research", [
      ["power-desk/", "Power desk search, GB and US"], ["strategy-adaptation/", "How strategies adapt"], ["political-shocks/", "Political responses to price shocks"], ["bill-support/", "UK and EU bill support"],
      ["spreads/", "Crack and spark spreads"], ["weather-fade.html", "Weather fade research"], ["failed-research/", "Failed research"], ["tracker.html", "First 10-day tracker"]]],
  ];
  const norm = u => { const x = new URL(u, base); return x.pathname.replace(/index\.html$/, "") + x.hash; };
  const here = location.pathname.replace(/index\.html$/, "");
  const host = document.createElement("site-menu");
  host.style.cssText = "display:block;position:relative;z-index:60;grid-column:1/-1";
  const root = host.attachShadow({ mode: "open" });
  const link = ([u, t]) => `<a href="${new URL(u, base).href}"${norm(u) === here ? ' aria-current="page"' : ""}>${t}</a>`;
  root.innerHTML = `<style>
    nav{display:flex;align-items:center;gap:2px;background:#07090c;color:#e8ebf0;font:500 13px/1.3 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;padding:0 14px;border-bottom:1px solid #232934}
    a{color:inherit;text-decoration:none}.home{font-weight:650;padding:11px 12px 11px 4px;white-space:nowrap}
    details{position:relative}summary{list-style:none;cursor:pointer;padding:11px 12px;color:#aab3c0;white-space:nowrap}summary::-webkit-details-marker{display:none}
    summary::after{content:"";display:inline-block;margin-left:7px;border:4px solid transparent;border-top-color:currentColor;transform:translateY(2px)}
    summary:hover,details[open] summary,.on summary{color:#fff}.on summary{box-shadow:inset 0 -2px #338ced}
    .m{position:absolute;left:0;top:100%;min-width:250px;background:#12151b;border:1px solid #2e3542;border-radius:0 0 10px 10px;padding:6px;box-shadow:0 14px 34px rgba(0,0,0,.45)}
    .m a{display:block;padding:9px 11px;border-radius:7px}.m a:hover{background:#1f2530}.m a[aria-current]{background:#1b3350}
    :focus-visible{outline:2px solid #5ea5f5;outline-offset:-2px}
    @media(max-width:640px){nav{flex-wrap:wrap;padding:0 6px}.home{width:100%;padding:10px 8px 2px}details{position:static}summary{padding:9px 8px}.m{left:0;right:0}.m a{padding:12px}}
  </style><nav aria-label="Site"><a class="home" href="${base.href}">Power Strategies</a>${MENU.map(([n, l]) =>
    `<details${l.some(p => norm(p[0]) === here) ? ' class="on"' : ""}><summary>${n}</summary><div class="m">${l.map(link).join("")}</div></details>`).join("")}</nav>`;
  const all = [...root.querySelectorAll("details")], shut = x => all.forEach(d => { if (d !== x) d.open = false; });
  all.forEach(d => d.addEventListener("toggle", () => { if (d.open) shut(d); }));
  root.addEventListener("click", e => { if (e.target.closest(".m a")) shut(); });
  document.addEventListener("click", e => { if (e.target !== host) shut(); });
  document.addEventListener("keydown", e => { if (e.key === "Escape") shut(); });
  me.after(host);
})();
