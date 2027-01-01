// Fills the live table on the front page from the files that the scheduled jobs save.
(() => {
  const get = async f => { const r = await fetch(f, { cache: "no-cache" }); if (!r.ok) throw new Error(f); return r.json(); };
  const day = s => new Date(s + "T12:00Z").toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
  const cash = (v, c) => `<span class="${v < 0 ? "neg" : "pos"}">${v < 0 ? "−" : "+"}${c}${Math.abs(Math.round(v)).toLocaleString("en-GB")}</span>`;
  const sum = a => a.reduce((x, y) => x + (y || 0), 0);
  const rows = [
    ["lab/#portfolio", "Five-model GB book", async () => { const d = await get("lab/data/portfolio.json"), L = d.live; return [day(L.start), L.days.length, cash(sum(Object.keys(L.pnl).map(k => d.weights[k] * sum(L.pnl[k]))), "£"), "Imbalance, outage and weather models at the published weights"]; }],
    ["us/", "California day-ahead selling", async () => { const d = await get("us/data/live.json"), s = d.days.filter(x => x.s === "scored"), m = d.days.filter(x => x.s === "missed").length; return [day(d.days[0].d), s.length, cash(sum(s.map(x => x.p)), "$"), `Selling every hour made ${cash(sum(s.map(x => x.e)), "$")}${m ? `. ${m} days missed because the job ran late` : ""}`]; }],
    ["battery/", "Battery daily run, 1 MW", async () => { const d = await get("battery/data/live.json"), n = d.ledger.filter(x => x.status === "late").length; return [day(d.start), d.ledger.length, cash(sum(d.ledger.map(x => x.total)), "£"), n ? `${n} of ${d.ledger.length} plans were made after the auction closed, so they do not count as evidence` : "Plans made before the auction closed"]; }],
    ["mega/", "Combined GB strategy, 10 MW", async () => { const r = await fetch("mega/data/live.json", { cache: "no-cache" }), d = r.ok ? await r.json() : null; if (!d || !d.first) return ["", 0, "Not started yet", "Auction orders will be recorded before each day's auction closes"]; return [day(d.first), d.days, d.days ? cash(d.books.both.net, "£") : "Not scored yet", `Orders recorded up to ${day(d.latest_orders)}${d.missed.length ? `. ${d.missed.length} missed days count as zero` : ""}`]; }],
    ["gb-swarm/", "Long-memory GB model, 10 MW", async () => { const r = await fetch("gb-swarm/data/live.json", { cache: "no-cache" }), d = r.ok ? await r.json() : null; if (!d || !d.first) return ["", 0, "Not started yet", "Auction orders will be recorded before each day's auction closes"]; return [day(d.first), d.days, d.days ? cash(d.books.block.net, "£") : "Not scored yet", `Orders recorded up to ${day(d.latest_orders)}${d.missed.length ? `. ${d.missed.length} missed days count as zero` : ""}`]; }],
    ["power-desk/", "GB auction trade, 1 MW", async () => { const d = await get("power-desk/data/live.json"), b = d.books.frozen; return [day(d.first), d.days, d.days ? cash(b.net, "£") : "Not scored yet", `${d.orders} ${d.orders === 1 ? "day" : "days"} of orders recorded. A day without orders counts as zero`]; }],
  ];
  Promise.all(rows.map(async ([u, n, f]) => { let c; try { c = await f(); } catch (e) { console.error(e); c = ["", "", "Not available", "The record could not be loaded"]; }
    return `<tr><td><a href="${u}">${n}</a></td><td>${c[0]}</td><td>${c[1]}</td><td>${c[2]}</td><td class="txt">${c[3]}</td></tr>`; }))
    .then(r => { document.querySelector("#livet tbody").innerHTML = r.join(""); });
})();
