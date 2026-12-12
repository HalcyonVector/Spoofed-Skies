"use strict";
const NS = "http://www.w3.org/2000/svg";
const $ = (s) => document.querySelector(s);
const el = (tag, at = {}, text) => {
  const e = document.createElementNS(NS, tag);
  for (const k in at) e.setAttribute(k, at[k]);
  if (text !== undefined) e.textContent = text;
  return e;
};
const html = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
};
const num = (n) => Number(n).toLocaleString("en-IN");
const pct = (x) => Math.round(x * 100) + "%";
const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const nice = (iso) => { const [y, m, d] = iso.split("-").map(Number); return `${d} ${MON[m - 1]} ${y}`; };
const monthName = (ym) => `${MON[+ym.slice(5) - 1]} ${ym.slice(0, 4)}`;
const SIDES = {
  border: ["Within 10 km of India's airspace boundary", "var(--border)", "Boundary"],
  india: ["Inside Indian airspace", "var(--india)", "India"],
  outside: ["Outside Indian airspace", "var(--outside)", "Outside"],
};
const STATE = {
  3: ["False position found", "var(--hit)"],
  2: ["Well covered, none found", "var(--clear)"],
  1: ["Too little coverage to say", "var(--unsure)"],
  0: ["No data that day", "none"],
};

const tip = $("#tip");
function showTip(text, x, y) {
  tip.textContent = text;
  tip.hidden = false;
  const r = tip.getBoundingClientRect();
  tip.style.left = Math.max(6, Math.min(x + 14, innerWidth - r.width - 6)) + "px";
  tip.style.top = (y + r.height + 24 > innerHeight ? y - r.height - 10 : y + 16) + "px";
}
const hideTip = () => { tip.hidden = true; };
addEventListener("scroll", hideTip, { passive: true });
function hover(node, text) {
  node.addEventListener("pointermove", (e) => showTip(typeof text === "function" ? text(e) : text, e.clientX, e.clientY));
  node.addEventListener("pointerleave", hideTip);
}

function legend(node, items, dot) {
  for (const [label, colour] of items) {
    const li = html("li"), s = html("span", "sw" + (dot ? " dot" : "") + (colour === "none" ? " none" : ""));
    if (colour !== "none") s.style.background = colour;
    li.append(s, label);
    node.append(li);
  }
}
function table(head, rows) {
  const t = html("table"), tr = html("tr"), thead = html("thead"), b = html("tbody");
  head.forEach((h, i) => tr.append(html("th", i ? "n" : "", h)));
  thead.append(tr);
  for (const r of rows) {
    const x = html("tr");
    r.forEach((c, i) => x.append(html("td", i ? "n" : "", c)));
    b.append(x);
  }
  t.append(thead, b);
  return t;
}

fetch("data.json")
  .then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
  .then(draw)
  .catch((e) => {
    console.error(e);
    $(".lede").textContent = "The atlas data could not be loaded. Serve this folder over HTTP and reload the page.";
  });

function draw(D) {
  const t0 = Date.parse(D.start + "T00:00Z"), nDays = D.lanes.west.length, T = D.trend;
  const iso = (i) => new Date(t0 + i * 864e5).toISOString().slice(0, 10);
  const at = (d) => Math.round((Date.parse(d + "T00:00Z") - t0) / 864e5);
  const count = (s, c, from = 0, to = s.length) => {
    let n = 0;
    for (let i = from; i < to; i++) if (s[i] === c) n++;
    return n;
  };
  const points = (ci) => `${Math.round(ci[0] * 100)} to ${Math.round(ci[1] * 100)} points`;

  const fill = { days: num(D.days), range: `${nice(D.start)} to ${nice(D.end)}`, flight_hours: (D.flight_hours / 1e6).toFixed(1) + " million" };
  document.querySelectorAll("[data-f]").forEach((n) => { n.textContent = fill[n.dataset.f]; });
  document.querySelectorAll("a[href^=http]").forEach((a) => { a.target = "_blank"; a.rel = "noopener"; });

  for (const [v, l] of [
    [num(D.points), "false positions found, each place counted once a day"],
    [num(D.point_days), `days with at least one, out of ${num(D.days)}`],
    [`${pct(T.rise.uniform.share[0])} to ${pct(T.rise.uniform.share[1])}`, "of western border days affected, before April 2024 and after, at equal traffic"],
    [num(D.events.jamming), "jamming events, where GPS quality collapsed but no false position was found"],
  ]) {
    const d = html("div");
    d.append(html("dt", "", l), html("dd", "", v));
    $("#figures").append(d);
  }

  /* Western border calendar: one row per month, one square per day */
  legend($("#laneLegend"), [3, 2, 1, 0].map((k) => STATE[k]));
  function drawCalendar() {
    const box = $("#calendar"), L = 66, R = 60, top = 18, h = 15, row = h + 2;
    const step = Math.max(17, Math.floor((box.clientWidth - L - R - 8) / 31)), end = L + 31 * step + 8;
    const cal = el("svg", { width: end + R, height: top + D.months.length * row + 2, role: "img", "aria-label": "Western border, one square per day" });
    [1, 5, 10, 15, 20, 25, 30].forEach((d) => cal.append(el("text", { x: L + (d - 1) * step + (step - 2) / 2, y: 11, "text-anchor": "middle" }, d)));
    cal.append(el("text", { x: end, y: 11 }, "Found on"));
    D.months.forEach((m, r) => {
      const y = top + r * row + 12, a = Math.max(0, at(m + "-01")), b = r + 1 < D.months.length ? at(D.months[r + 1] + "-01") : nDays;
      const n = count(D.lanes.west, "3", a, b);
      cal.append(el("text", { x: 0, y, class: m.endsWith("-01") || !r ? "strong" : "" }, monthName(m)), el("text", { x: end, y }, n === 1 ? "1 day" : `${n} days`));
    });
    for (let i = 0; i < nDays; i++) {
      const d = iso(i), s = D.lanes.west[i];
      const c = el("rect", { x: L + (+d.slice(8) - 1) * step, y: top + D.months.indexOf(d.slice(0, 7)) * row, width: step - 2, height: h, rx: 2, fill: s === "0" ? "transparent" : STATE[s][1] });
      if (s === "0") c.setAttribute("stroke", "var(--axis)");
      hover(c, `${nice(d)}\n${STATE[s][0]}`);
      cal.append(c);
    }
    box.replaceChildren(cal);
  }

  /* Before and after, under three levels of data */
  const tests = [["as_recorded", "As recorded"], ["uniform", "Same amount of traffic"], ["footprint", "Same traffic in every area, height and hour"]];
  function drawTrend() {
    const box = $("#trend");
    box.textContent = "";
    const W = Math.max(280, box.clientWidth), narrow = W < 620, left = narrow ? 10 : 300, right = W - 22;
    const rowH = narrow ? 70 : 50, H = tests.length * rowH + 34, X = (v) => left + v * (right - left);
    const s = el("svg", { width: W, height: H, role: "img", "aria-label": "Share of days with a false position, before and after April 2024" });
    for (const v of [0, .25, .5, .75, 1]) {
      s.append(el("line", { x1: X(v), x2: X(v), y1: 4, y2: H - 24, stroke: "var(--line)" }));
      s.append(el("text", { x: X(v), y: H - 8, "text-anchor": "middle" }, pct(v)));
    }
    tests.forEach(([k, label], i) => {
      const r = T.rise[k], y = i * rowH + (narrow ? 52 : 32);
      s.append(el("text", { x: narrow ? left - 6 : 0, y: narrow ? y - 30 : y + 4, class: "strong" }, label));
      s.append(el("line", { x1: X(r.share[0]), x2: X(r.share[1]), y1: y, y2: y, stroke: "var(--axis)", "stroke-width": 2 }));
      r.share.forEach((v, j) => {
        s.append(el("circle", { cx: X(v), cy: y, r: 6, fill: j ? "var(--hit)" : "var(--clear)", stroke: "var(--surface)", "stroke-width": 2 }));
        s.append(el("text", { x: X(v), y: y - 11, "text-anchor": "middle" }, pct(v)));
      });
      const hit = el("rect", { x: 0, y: y - rowH / 2, width: W, height: rowH, fill: "transparent" });
      hover(hit, `${label}\nNov 2023 to Mar 2024: ${pct(r.share[0])} of ${r.days[0]} days\nApr 2024 onward: ${pct(r.share[1])} of ${r.days[1]} days\nRise: ${points(r.diff_ci)} (95% interval)`);
      s.append(hit);
    });
    const ul = html("ul", "legend");
    legend(ul, [["November 2023 to March 2024", "var(--clear)"], ["April 2024 onward", "var(--hit)"]], true);
    box.append(ul, s);
  }
  $("#trendTable").append(table(
    ["Days with a false position", "To Mar 2024", "From Apr 2024", "Rise, 95% interval", "Aircraft caught per day"],
    tests.map(([k, l]) => {
      const r = T.rise[k];
      return [l, pct(r.share[0]), pct(r.share[1]), points(r.diff_ci), `${r.victims[0].toFixed(1)}, then ${r.victims[1].toFixed(1)}`];
    })));
  $("#lull").textContent = D.lull_text;

  /* Map */
  const K = Math.cos(22 * Math.PI / 180), px = (lon) => lon * K * 100, py = (lat) => -lat * 100;
  const VIEWS = [["All", [6, 36.5, 66.5, 101.5]], ["Western border", [28.6, 33.6, 71.2, 77.4]], ["Delhi", [27.6, 30, 75.6, 79.2]], ["Myanmar", [13.2, 23.2, 92, 101.5]]];
  const path = (pts) => "M" + pts.map(([a, o]) => px(o).toFixed(1) + "," + py(a).toFixed(1)).join("L");
  let view = 0, picked = D.sites.find((s) => s.region === "west").id;
  VIEWS.forEach(([n], i) => {
    const b = html("button", "", n);
    b.type = "button";
    b.setAttribute("aria-pressed", i === view);
    b.onclick = () => {
      view = i;
      [...$("#views").children].forEach((c, j) => c.setAttribute("aria-pressed", j === i));
      drawMap();
    };
    $("#views").append(b);
  });
  legend($("#mapLegend"), Object.values(SIDES).map((s) => [s[0], s[1]]), true);

  function drawMap() {
    const m = $("#map"), W = m.parentNode.clientWidth, [s, n, w, e] = VIEWS[view][1];
    const H = Math.round(Math.min(640, W * (n - s) / ((e - w) * K)));
    const u = Math.max((px(e) - px(w)) / W, (py(s) - py(n)) / H); // map units per screen pixel
    const cx = (px(w) + px(e)) / 2, cy = (py(s) + py(n)) / 2;
    m.textContent = "";
    m.setAttribute("viewBox", `${cx - W * u / 2} ${cy - H * u / 2} ${W * u} ${H * u}`);
    m.style.height = H + "px";
    for (const [a, o, v] of D.cover) {
      m.append(el("rect", { x: px(o), y: py(a + .5), width: .5 * K * 100, height: 50, fill: `rgba(var(--cover),${(v * .3).toFixed(3)})` }));
    }
    for (const c of D.coast) m.append(el("path", { d: path(c), fill: "none", stroke: "var(--ink2)", "stroke-width": u, "stroke-opacity": .7 }));
    for (const f of D.firs) for (const r of f.rings) {
      m.append(el("path", { d: path(r) + "Z", fill: "none", stroke: "var(--fir)", "stroke-width": (f.india ? 1.4 : .6) * u }));
    }
    for (const x of [...D.sites].sort((a, b) => b.days - a.days)) {
      const c = el("circle", {
        class: "site" + (x.id === picked ? " on" : ""), cx: px(x.lon), cy: py(x.lat), r: (4 + Math.sqrt(x.days) * .62) * u,
        fill: SIDES[x.side][1], tabindex: 0, role: "button", "aria-label": `${x.name}, ${x.days} days`, "vector-effect": "non-scaling-stroke",
      });
      const pick = () => {
        picked = x.id;
        m.querySelectorAll(".on").forEach((q) => q.classList.remove("on"));
        c.classList.add("on");
        drawDetail();
      };
      hover(c, `${x.name}\n${x.days} days`);
      c.onclick = pick;
      c.onkeydown = (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); pick(); } };
      m.append(c);
    }
    for (const [p, [a, o]] of Object.entries(D.places)) {
      if (a < s || a > n || o < w || o > e) continue;
      m.append(el("circle", { cx: px(o), cy: py(a), r: 2 * u, fill: "var(--ink)", "pointer-events": "none" }));
      const t = el("text", { class: "place", x: px(o) + 6 * u, y: py(a) + 4 * u, "pointer-events": "none" }, p);
      t.style.fontSize = 12 * u + "px";
      t.style.strokeWidth = 3 * u + "px";
      m.append(t);
    }
  }

  /* One thin strip of days with year ticks */
  function lane(states, width, words) {
    const s = el("svg", { width, height: 40, role: "img", "aria-label": "Timeline, one mark per day" }), w = width / nDays, d = {};
    const bw = Math.max(w, 1).toFixed(2);
    for (let i = 0; i < nDays; i++) (d[states[i]] ??= []).push(`M${(i * w).toFixed(2)} 0h${bw}v20h-${bw}z`);
    for (const k of ["1", "2", "3"]) if (d[k]) s.append(el("path", { d: d[k].join(""), fill: STATE[k][1] }));
    for (let y = 2024; y <= +D.end.slice(0, 4); y++) {
      const x = at(`${y}-01-01`) * w;
      s.append(el("line", { x1: x, x2: x, y1: 20, y2: 25, stroke: "var(--axis)" }), el("text", { x, y: 37, "text-anchor": "middle" }, y));
    }
    const hit = el("rect", { width, height: 24, fill: "transparent" });
    hover(hit, (e) => {
      const i = Math.max(0, Math.min(nDays - 1, Math.floor((e.clientX - hit.getBoundingClientRect().left) / w)));
      return `${nice(iso(i))}\n${(words || STATE)[states[i]][0]}`;
    });
    s.append(hit);
    return s;
  }
  function drawDetail() {
    const x = D.sites.find((s) => s.id === picked), box = $("#detail");
    const rate = x.rate === null ? "There were too few well-covered days to give a rate."
      : `It was active on ${pct(x.rate)} of the ${num(x.observed)} days with good coverage.`;
    const active = new Set(x.active), wrap = html("div", "scroll");
    box.textContent = "";
    box.append(html("h3", "", x.name), html("p", "", `Seen on ${num(x.days)} days between ${nice(x.first)} and ${nice(x.last)}. ${rate}`), wrap);
    wrap.append(lane(Array.from({ length: nDays }, (_, i) => (active.has(i) ? "3" : "1")), Math.max(300, box.clientWidth), { 1: ["Not seen"], 3: ["Active"] }));
    box.append(html("p", "cap", "Orange marks days it was active. Grey days may be quiet or simply not covered."));
  }

  /* Other regions */
  const reg = [["delhi", "Delhi and Meerut"], ["hyderabad", "Hyderabad"], ["myanmar", "Myanmar"]];
  const n3 = Object.fromEntries(reg.map(([k]) => [k, count(D.lanes[k], "3")]));
  $("#elseText").textContent = D.else_text;
  function drawLanes() {
    const box = $("#lanes"), ul = html("ul", "legend");
    box.textContent = "";
    legend(ul, [3, 2, 1].map((k) => STATE[k]));
    box.append(ul);
    for (const [k, n] of reg) {
      const h = html("h3", "", `${n}, ${n3[k]} days`);
      h.style.margin = "14px 0 8px";
      box.append(h, lane(D.lanes[k], Math.max(560, box.clientWidth - 42)));
    }
  }

  /* Monthly events */
  const kinds = [["jamming", "Jamming", "GPS quality collapsed for many aircraft at once."], ["mixed", "Mixed", "Jamming and a false position together."], ["spoofing", "Spoofing", "A false position without jamming nearby."]];
  function drawEvents() {
    $("#events").textContent = "";
    for (const [k, n, d] of kinds) {
      const box = html("div");
      box.append(html("h3", "", n), html("p", "", d));
      $("#events").append(box);
      const v = D.monthly[k], W = box.clientWidth, H = 150, Lx = 34, max = Math.max(...v);
      const step = [10, 20, 25, 50, 100, 200, 250, 500, 1000].find((q) => max / q <= 4), top = Math.ceil(max / step) * step;
      const s = el("svg", { width: W, height: H + 20, role: "img", "aria-label": `${n} events per month` }), bw = (W - Lx) / v.length;
      for (let y = 0; y <= top; y += step) {
        const Y = H - (y / top) * (H - 10);
        s.append(el("line", { x1: Lx, x2: W, y1: Y, y2: Y, stroke: y ? "var(--line)" : "var(--axis)" }), el("text", { x: Lx - 6, y: Y + 4, "text-anchor": "end" }, num(y)));
      }
      v.forEach((q, i) => {
        const h = (q / top) * (H - 10), x = Lx + i * bw, w = Math.max(1, bw - 2), r = Math.min(2, h, w / 2);
        if (h > 0) s.append(el("path", { d: `M${x} ${H}v${-(h - r)}q0 ${-r} ${r} ${-r}h${w - 2 * r}q${r} 0 ${r} ${r}v${h - r}z`, fill: "var(--bar)" }));
        const hit = el("rect", { x, y: 0, width: bw, height: H, fill: "transparent" });
        hover(hit, `${monthName(D.months[i])}\n${num(q)} events`);
        s.append(hit);
        if (D.months[i].endsWith("-01")) s.append(el("text", { x, y: H + 15 }, D.months[i].slice(0, 4)));
      });
      box.append(s);
    }
  }
  $("#eventTable").append(table(["Month", "Jamming", "Mixed", "Spoofing"],
    D.months.map((m, i) => [monthName(m), ...kinds.map(([k]) => num(D.monthly[k][i]))])));

  /* Site table */
  const cols = [["name", "False position"], ["side", "Airspace"], ["days", "Days active", 1], ["observed", "Well-covered days", 1], ["rate", "Rate", 1], ["captures", "Aircraft caught", 1], ["first", "First seen", 1], ["last", "Last seen", 1]];
  let key = "days", dir = -1;
  function drawSites(refocus) {
    const t = $("#sites"), tr = html("tr"), h = html("thead"), b = html("tbody");
    t.textContent = "";
    for (const [k, l, n] of cols) {
      const th = html("th", n ? "n" : ""), q = html("button", "", l + (k === key ? (dir < 0 ? " ↓" : " ↑") : ""));
      q.type = "button";
      if (k === key) th.setAttribute("aria-sort", dir < 0 ? "descending" : "ascending");
      q.onclick = () => {
        if (key === k) dir = -dir; else { key = k; dir = n ? -1 : 1; }
        drawSites(true);
      };
      th.append(q);
      tr.append(th);
    }
    h.append(tr);
    const rows = [...D.sites].sort((p, q) => {
      const a = p[key], c = q[key];
      if (a === null || c === null) return (a === null) - (c === null);
      return (typeof a === "string" ? a.localeCompare(c, "en", { numeric: true }) : a - c) * dir;
    });
    for (const x of rows) {
      const r = html("tr"), sw = html("span", "sw dot"), side = html("td");
      sw.style.background = SIDES[x.side][1];
      side.append(sw, SIDES[x.side][2]);
      const rate = x.rate === null ? "" : x.rate < .005 ? "<1%" : pct(x.rate);
      r.append(html("td", "", x.name), side, ...[num(x.days), num(x.observed), rate, num(x.captures), nice(x.first), nice(x.last)].map((c) => html("td", "n", c)));
      b.append(r);
    }
    t.append(h, b);
    if (refocus) t.querySelector("[aria-sort] button").focus();
  }

  $("#excluded").textContent = `${D.excluded} candidate positions were left out as data errors: normal landings whose previous broadcast position was wrong. `
    + `${D.missing.map(nice).join(" and ")} ${D.missing.length === 1 ? "has" : "have"} no archive, and 5 May 2026 has almost no data.`;

  const sized = () => { drawCalendar(); drawTrend(); drawMap(); drawDetail(); drawLanes(); drawEvents(); };
  sized();
  drawSites();
  let timer, last = innerWidth;
  addEventListener("resize", () => {
    if (innerWidth === last) return;
    last = innerWidth;
    clearTimeout(timer);
    timer = setTimeout(sized, 150);
  });
}
