// Shared code for all pages: the nav bar, loading the two data files, CSV parsing,
// number formats, and the move rule. Every number on the site is computed here in the
// browser from data/history.csv and data/status.json.

const DT = (() => {
  const PAGES = [["index.html", "Today"], ["browse.html", "Browse"], ["trends.html", "Trends"]];

  // The numeric columns of history.csv, with how to show each one.
  const NUMERIC = [
    { key: "price_usd", label: "Price", fmt: "usd" },
    { key: "change_24h_pct", label: "24h change", fmt: "pct" },
    { key: "high_24h_usd", label: "24h high", fmt: "usd" },
    { key: "low_24h_usd", label: "24h low", fmt: "usd" },
    { key: "volume_24h_usd", label: "24h volume", fmt: "big" },
    { key: "market_cap_usd", label: "Market cap", fmt: "big" },
    { key: "market_cap_rank", label: "Market cap rank", fmt: "int" },
    { key: "trades_24h", label: "24h trades", fmt: "int" },
  ];
  const TOP_N = 10; // the same top-N as the daily issue (tracker/moves.py)

  function nav(active) {
    const links = PAGES.map(([href, label]) =>
      `<a href="${href}" class="${href === active ? "active" : ""}">${label}</a>`).join("");
    document.body.insertAdjacentHTML("afterbegin",
      `<header class="nav"><div class="nav-inner">
        <a class="brand" href="index.html">Crypto <span>Tracker</span></a>
        <nav class="nav-links">${links}</nav>
        <div class="nav-meta" id="nav-meta">Daily crypto prices · Aidan Dingler</div>
      </div></header>`);
    if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});
    const showOffline = () => {
      const meta = document.getElementById("nav-meta");
      if (!navigator.onLine && meta && !meta.querySelector(".offline-badge")) {
        meta.insertAdjacentHTML("beforeend", '<span class="offline-badge">offline: last saved data</span>');
      }
    };
    window.addEventListener("offline", showOffline);
    showOffline();
  }

  // CSV parser that handles quoted fields with commas, quotes, and line breaks.
  function parseCSV(text) {
    const rows = [];
    let row = [], field = "", inQuotes = false;
    for (let i = 0; i < text.length; i++) {
      const c = text[i];
      if (inQuotes) {
        if (c === '"') { if (text[i + 1] === '"') { field += '"'; i++; } else inQuotes = false; }
        else field += c;
      } else if (c === '"') inQuotes = true;
      else if (c === ",") { row.push(field); field = ""; }
      else if (c === "\n" || c === "\r") {
        if (c === "\r" && text[i + 1] === "\n") i++;
        row.push(field); rows.push(row); row = []; field = "";
      } else field += c;
    }
    if (field !== "" || row.length) { row.push(field); rows.push(row); }
    const header = rows.shift() || [];
    return rows.filter(r => r.length === header.length).map(r => {
      const o = {};
      header.forEach((h, k) => { o[h] = r[k]; });
      for (const n of NUMERIC) o[n.key] = o[n.key] === "" || o[n.key] == null ? null : Number(o[n.key]);
      return o;
    });
  }

  async function load() {
    const [statusRes, histRes] = await Promise.all([
      fetch("data/status.json", { cache: "no-cache" }),
      fetch("data/history.csv", { cache: "no-cache" }),
    ]);
    const status = await statusRes.json();
    const history = parseCSV(await histRes.text());
    return { status, history };
  }

  const dates = history => [...new Set(history.map(r => r.date))].sort();

  // The move rule, the same as tracker/moves.py: compare a date with the previous date that has rows.
  function compare(history, date) {
    const earlier = dates(history).filter(d => d < date);
    const prev = earlier.length ? earlier[earlier.length - 1] : null;
    const today = new Map(history.filter(r => r.date === date).map(r => [r.item_id, r]));
    const before = new Map(prev ? history.filter(r => r.date === prev).map(r => [r.item_id, r]) : []);
    const moves = [];
    for (const [id, r] of today) {
      const o = before.get(id);
      if (!o || o.price_usd == null || r.price_usd == null || o.price_usd === 0) continue;
      moves.push({ item_id: id, item: r.item, source: r.source, old_price: o.price_usd, new_price: r.price_usd,
                   move_pct: (r.price_usd - o.price_usd) / o.price_usd * 100 });
    }
    moves.sort((a, b) => Math.abs(b.move_pct) - Math.abs(a.move_pct) || a.item_id.localeCompare(b.item_id));
    return {
      date, prev, today, before, moves, top: moves.slice(0, TOP_N),
      appeared: prev ? [...today.keys()].filter(id => !before.has(id)).sort().map(id => today.get(id)) : [],
      disappeared: [...before.keys()].filter(id => !today.has(id)).sort().map(id => before.get(id)),
    };
  }

  // Each item's most recent row (so an item from a source that failed today still shows its last values).
  function latestPerItem(history) {
    const m = new Map();
    for (const r of history) { const o = m.get(r.item_id); if (!o || r.date > o.date) m.set(r.item_id, r); }
    return [...m.values()];
  }
  // The row of the same item on the history date just before `row.date`, if it has one.
  function previousRow(history, row) {
    const earlier = dates(history).filter(d => d < row.date);
    const prev = earlier[earlier.length - 1];
    return prev ? history.find(r => r.date === prev && r.item_id === row.item_id) || null : null;
  }

  // Median: the middle value, or the mean of the two middle values when the count is even.
  function median(values) {
    if (!values.length) return null;
    const v = [...values].sort((a, b) => a - b);
    const m = Math.floor(v.length / 2);
    return v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2;
  }

  function fmtUsd(x) {
    if (x == null) return "–";
    const a = Math.abs(x);
    const d = a >= 100 ? 2 : a >= 1 ? 4 : 6;
    return "$" + x.toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
  }
  function fmtBig(x) {
    if (x == null) return "–";
    const a = Math.abs(x);
    if (a >= 1e12) return "$" + (x / 1e12).toFixed(2) + "T";
    if (a >= 1e9) return "$" + (x / 1e9).toFixed(2) + "B";
    if (a >= 1e6) return "$" + (x / 1e6).toFixed(2) + "M";
    return "$" + x.toLocaleString("en-US", { maximumFractionDigits: 0 });
  }
  const fmtPct = x => x == null ? "–" : (x > 0 ? "+" : "") + x.toFixed(2) + "%";
  const fmtInt = x => x == null ? "–" : Math.round(x).toLocaleString("en-US");
  function fmt(x, kind) {
    return kind === "usd" ? fmtUsd(x) : kind === "big" ? fmtBig(x) : kind === "pct" ? fmtPct(x) : fmtInt(x);
  }
  const cls = x => x == null || x === 0 ? "flat" : x > 0 ? "up" : "down";

  // Change of one numeric column between two rows: percent for amounts, points/places otherwise.
  function change(col, now, old) {
    if (!old || now[col.key] == null || old[col.key] == null) return null;
    const a = now[col.key], b = old[col.key];
    if (col.fmt === "pct") return { text: (a - b >= 0 ? "+" : "") + (a - b).toFixed(2) + " pts", dir: cls(a - b) };
    if (col.key === "market_cap_rank") {
      const d = b - a; // a lower rank number is better
      return { text: d === 0 ? "no change" : (d > 0 ? "▲" : "▼") + Math.abs(d), dir: cls(d) };
    }
    if (b === 0) return null;
    const p = (a - b) / b * 100;
    return { text: fmtPct(p), dir: cls(p) };
  }

  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmtRunTime = iso => new Date(iso).toLocaleString("en-US", { dateStyle: "medium", timeStyle: "short", timeZone: "UTC" }) + " UTC";

  const COLORS = ["#f0b429", "#4f8cff", "#2fbf71", "#f2545b", "#b07cff", "#2ec4c4", "#ff8a3d", "#e6edf3",
                  "#9ccc65", "#ff6fb5", "#7aa2f7", "#d4a373"];
  function chartDefaults() {
    if (!window.Chart) return;
    Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
    Chart.defaults.color = "#9aa7b6";
    Chart.defaults.borderColor = "#2a3240";
    Chart.defaults.maintainAspectRatio = false;
  }

  function showError(err) {
    document.querySelector("main").insertAdjacentHTML("afterbegin",
      `<div class="card fail">Could not load the data files: ${esc(err.message || err)}</div>`);
  }

  return { nav, load, parseCSV, dates, compare, latestPerItem, previousRow, median, NUMERIC, TOP_N, fmt, fmtUsd, fmtBig, fmtPct, fmtInt, cls,
           change, esc, fmtRunTime, COLORS, chartDefaults, showError };
})();
