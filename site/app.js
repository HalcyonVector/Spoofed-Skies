"use strict";
{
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
  const nice = (iso) => {
    const [y, m, d] = iso.split("-").map(Number);
    return `${d} ${MON[m - 1]} ${y}`;
  };
  const monthName = (ym) => `${MON[+ym.slice(5) - 1]} ${ym.slice(0, 4)}`;
  const SIDES = {
    border: ["Within 10 km of India's airspace boundary", "var(--hit)", "Boundary"],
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
  const hideTip = () => {
    tip.hidden = true;
  };
  addEventListener("scroll", hideTip, { passive: true });
  function hover(node, text) {
    node.addEventListener("pointermove", (e) =>
      showTip(typeof text === "function" ? text(e) : text, e.clientX, e.clientY),
    );
    node.addEventListener("pointerleave", hideTip);
  }

  function legend(node, items, dot) {
    for (const [label, colour] of items) {
      const li = html("li"),
        s = html("span", "sw" + (dot ? " dot" : "") + (colour === "none" ? " none" : ""));
      if (colour !== "none") s.style.background = colour;
      li.append(s, label);
      node.append(li);
    }
  }
  function table(head, rows) {
    const t = html("table"),
      tr = html("tr"),
      thead = html("thead"),
      b = html("tbody");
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
    .then((r) => {
      if (!r.ok) throw new Error(r.status);
      return r.json();
    })
    .then(draw)
    .catch((e) => {
      console.error(e);
      $("#figures").textContent =
        "The atlas data could not be loaded. Serve this folder over HTTP and reload the page.";
    });

  function draw(D) {
    const t0 = Date.parse(D.start + "T00:00Z"),
      nDays = D.lanes.west.length,
      T = D.trend;
    const iso = (i) => new Date(t0 + i * 864e5).toISOString().slice(0, 10);
    const at = (d) => Math.round((Date.parse(d + "T00:00Z") - t0) / 864e5);
    const count = (s, c, from = 0, to = s.length) => {
      let n = 0;
      for (let i = from; i < to; i++) if (s[i] === c) n++;
      return n;
    };
    const points = (ci) => `${Math.round(ci[0] * 100)} to ${Math.round(ci[1] * 100)} points`;

    const fill = {
      days: num(D.days),
      end: nice(D.end),
      range: `${nice(D.start)} to ${nice(D.end)}`,
      flight_hours: (D.flight_hours / 1e6).toFixed(1) + " million",
    };
    document.querySelectorAll("[data-f]").forEach((n) => {
      n.textContent = fill[n.dataset.f];
    });
    document.querySelectorAll("a[href^=http]").forEach((a) => {
      a.target = "_blank";
      a.rel = "noopener";
    });

    for (const [v, l] of [
      [
        `${pct(T.rise.uniform.share[0])} to ${pct(T.rise.uniform.share[1])}`,
        "of western border days had a false position: winter 2023-24 against March 2025 onward, at equal traffic",
      ],
      [num(D.points), "false positions found, each place counted once a day"],
      [num(D.point_days), `days with at least one, out of ${num(D.days)}`],
      [
        num(D.events.jamming),
        "jamming events, where GPS quality collapsed without a false position",
      ],
    ]) {
      const d = html("div");
      d.append(html("dt", "", l), html("dd", "", v));
      $("#figures").append(d);
    }

    /* Western border calendar: a column per month on wide screens, a row per month on phones */
    legend(
      $("#laneLegend"),
      [3, 2, 1, 0].map((k) => STATE[k]),
    );
    function drawCalendar() {
      const box = $("#calendar"),
        W = box.clientWidth,
        wide = W > 760,
        M = D.months.length;
      const L = wide ? 30 : 62,
        top = wide ? 30 : 18,
        g = wide ? 2 : 1.5;
      const cw = wide ? (W - L) / M : (W - L - 28) / 31,
        ch = wide ? 15 : 11;
      const H = wide ? top + 31 * ch + 44 : top + M * ch + 4;
      const cal = el("svg", {
        width: W,
        height: H,
        role: "img",
        "aria-label": "Western border, one block per day",
      });
      const found = D.months.map((m, r) =>
        count(
          D.lanes.west,
          "3",
          Math.max(0, at(m + "-01")),
          r + 1 < M ? at(D.months[r + 1] + "-01") : nDays,
        ),
      );
      const days = wide ? [1, 5, 10, 15, 20, 25, 30] : [1, 10, 20, 30];
      for (const d of days)
        cal.append(
          wide
            ? el("text", { x: L - 8, y: top + (d - 0.5) * ch + 4, "text-anchor": "end" }, d)
            : el("text", { x: L + (d - 0.5) * cw, y: 11, "text-anchor": "middle" }, d),
        );
      D.months.forEach((m, r) => {
        const jan = m.endsWith("-01") || !r;
        if (wide) {
          cal.append(
            el("text", { x: L + r * cw, y: 10, class: "strong" }, jan ? m.slice(0, 4) : ""),
            el(
              "text",
              { x: L + r * cw, y: 23, style: "font-size:10px" },
              MON[+m.slice(5) - 1].slice(0, cw < 25 ? 1 : 3),
            ),
          );
          cal.append(
            el(
              "text",
              {
                x: L + (r + 0.5) * cw - 1,
                y: top + 31 * ch + 16,
                "text-anchor": "middle",
                class: found[r] ? "strong" : "",
              },
              found[r],
            ),
          );
        } else {
          const y = top + (r + 1) * ch - 2;
          if (jan || +m.slice(5) % 3 === 1)
            cal.append(
              el(
                "text",
                { x: 0, y, class: jan ? "strong" : "", style: "font-size:11px" },
                jan ? monthName(m) : MON[+m.slice(5) - 1],
              ),
            );
          cal.append(
            el("text", { x: W, y, "text-anchor": "end", style: "font-size:10px" }, found[r] || ""),
          );
        }
      });
      if (wide)
        cal.append(
          el("text", { x: L, y: top + 31 * ch + 36 }, "Days each month with a false position"),
        );
      for (let i = 0; i < nDays; i++) {
        const d = iso(i),
          s = D.lanes.west[i],
          m = D.months.indexOf(d.slice(0, 7)),
          n = +d.slice(8) - 1;
        const c = el("rect", {
          x: L + (wide ? m : n) * cw,
          y: top + (wide ? n : m) * ch,
          width: cw - g,
          height: ch - g,
          rx: 1.5,
          fill: s === "0" ? "transparent" : STATE[s][1],
        });
        if (s === "0") c.setAttribute("stroke", "var(--axis)");
        hover(c, `${nice(d)}\n${STATE[s][0]}`);
        cal.append(c);
      }
      box.replaceChildren(cal);
    }

    /* Before and after, under three levels of data */
    const tests = [
      ["as_recorded", "As recorded"],
      ["uniform", "Same amount of traffic"],
      ["footprint", "Same traffic in every area, height and hour"],
    ];
    function drawTrend() {
      const box = $("#trend");
      box.textContent = "";
      const W = Math.max(280, box.clientWidth),
        left = 16,
        right = W - 24;
      const rowH = 92,
        H = tests.length * rowH + 30,
        X = (v) => left + v * (right - left);
      const s = el("svg", {
        width: W,
        height: H,
        role: "img",
        "aria-label": "Share of days with a false position, winter 2023-24 and March 2025 onward",
      });
      for (const v of [0, 0.25, 0.5, 0.75, 1]) {
        s.append(
          el("line", { x1: X(v), x2: X(v), y1: 0, y2: H - 24, stroke: "var(--line)" }),
          el("text", { x: X(v), y: H - 6, "text-anchor": "middle" }, pct(v)),
        );
      }
      tests.forEach(([k, label], i) => {
        const r = T.rise[k],
          y = i * rowH + 62,
          t = el("text", { x: 0, y: y - 38, class: "strong head" }, label);
        s.append(
          t,
          el("line", {
            x1: X(r.share[0]),
            x2: X(r.share[1]),
            y1: y,
            y2: y,
            stroke: "var(--hit)",
            "stroke-width": 3,
            "stroke-opacity": 0.45,
          }),
        );
        r.share.forEach((v, j) => {
          s.append(
            el("circle", {
              cx: X(v),
              cy: y,
              r: 9,
              fill: j ? "var(--hit)" : "var(--before)",
              stroke: "var(--page)",
              "stroke-width": 2,
            }),
          );
          s.append(
            el(
              "text",
              { x: X(v), y: y - 15, "text-anchor": "middle", class: "strong val" },
              pct(v),
            ),
          );
        });
        const hit = el("rect", { x: 0, y: y - 52, width: W, height: rowH, fill: "transparent" });
        hover(
          hit,
          `${label}\nDec 2023 to Feb 2024: ${pct(r.share[0])} of ${r.days[0]} days\nMar 2025 onward: ${pct(r.share[1])} of ${r.days[1]} days\nRise: ${points(r.diff_ci)} (95% interval)`,
        );
        s.append(hit);
      });
      const ul = html("ul", "legend");
      legend(
        ul,
        [
          ["December 2023 to February 2024", "var(--before)"],
          ["March 2025 onward", "var(--hit)"],
        ],
        true,
      );
      box.append(ul, s);
    }
    $("#trendTable").append(
      table(
        [
          "Days with a false position",
          "Dec 2023 to Feb 2024",
          "From Mar 2025",
          "Rise, 95% interval",
          "Aircraft caught per day",
        ],
        tests.map(([k, l]) => {
          const r = T.rise[k];
          return [
            l,
            pct(r.share[0]),
            pct(r.share[1]),
            points(r.diff_ci),
            `${r.victims[0].toFixed(1)}, then ${r.victims[1].toFixed(1)}`,
          ];
        }),
      ),
    );
    $("#lull").textContent = D.lull_text;

    /* Share of aircraft reporting good GPS while shown at a false position */
    const trust = [
      ["all", "All false positions"],
      ["delhi", "Delhi and Meerut"],
      ["west", "Western border"],
      ["hyderabad", "Hyderabad"],
      ["myanmar", "Myanmar"],
    ];
    function drawTrust() {
      const box = $("#trustChart"),
        W = Math.max(280, box.clientWidth),
        left = 8,
        right = W - 24,
        rowH = 66,
        H = trust.length * rowH + 28;
      const X = (v) => left + v * (right - left),
        s = el("svg", {
          width: W,
          height: H,
          role: "img",
          "aria-label":
            "Share of aircraft that mostly reported good GPS quality at a false position",
        });
      for (const v of [0, 0.25, 0.5, 0.75, 1])
        s.append(
          el("line", { x1: X(v), x2: X(v), y1: 0, y2: H - 24, stroke: "var(--line)" }),
          el("text", { x: X(v), y: H - 6, "text-anchor": v ? "middle" : "start" }, pct(v)),
        );
      trust.forEach(([k, n], i) => {
        const r = D.trust[k],
          y = i * rowH + 42;
        s.append(
          el(
            "text",
            {
              x: 0,
              y: y - 18,
              class: "strong head",
              style: "paint-order:stroke;stroke:var(--page);stroke-width:6px",
            },
            n,
          ),
        );
        s.append(
          el("line", {
            x1: X(r.lo),
            x2: X(r.hi),
            y1: y,
            y2: y,
            stroke: "var(--hit)",
            "stroke-width": 3,
            "stroke-opacity": 0.45,
          }),
          el("circle", {
            cx: X(r.mostly_good),
            cy: y,
            r: 8,
            fill: "var(--hit)",
            stroke: "var(--page)",
            "stroke-width": 2,
          }),
        );
        s.append(
          el("text", { x: X(r.hi) + 14, y: y + 5, class: "strong val" }, pct(r.mostly_good)),
        );
        const hit = el("rect", { x: 0, y: y - 36, width: W, height: rowH, fill: "transparent" });
        hover(
          hit,
          `${n}\n${pct(r.mostly_good)} of ${num(r.aircraft)} aircraft\n95% interval: ${pct(r.lo)} to ${pct(r.hi)}`,
        );
        s.append(hit);
      });
      box.replaceChildren(s);
    }
    $("#trustTable").append(
      table(
        ["Place", "Mostly good score", "95% interval", "Aircraft", "False positions"],
        trust.map(([k, n]) => {
          const r = D.trust[k];
          return [
            n,
            pct(r.mostly_good),
            `${pct(r.lo)} to ${pct(r.hi)}`,
            num(r.aircraft),
            num(r.positions),
          ];
        }),
      ),
    );

    /* Poor GPS scores near Delhi, day by day, with the week airlines reported marked */
    let checks = null;
    function drawChecks() {
      if (!checks) return;
      const C = checks,
        box = $("#checkChart"),
        W = Math.max(280, box.clientWidth),
        L = 42,
        H = 270,
        top = 34,
        max = 0.4,
        bw = (W - L) / C.days.length;
      const Y = (v) => H - (v / max) * (H - top),
        a = C.days.indexOf(C.week[0]),
        b = C.days.indexOf(C.week[1]);
      const s = el("svg", {
        width: W,
        height: H + 24,
        role: "img",
        "aria-label":
          "Share of aircraft near Delhi with a poor GPS score, each day of October and November 2025. It is far higher from 30 October to 5 November.",
      });
      for (const v of [0, 0.1, 0.2, 0.3, 0.4])
        s.append(
          el("line", {
            x1: L,
            x2: W,
            y1: Y(v),
            y2: Y(v),
            stroke: v ? "var(--line)" : "var(--axis)",
          }),
          el("text", { x: L - 8, y: Y(v) + 4, "text-anchor": "end" }, pct(v)),
        );
      C.days.forEach((d, i) => {
        const on = i >= a && i <= b,
          x = L + i * bw;
        s.append(
          el("rect", {
            x: x + 1,
            y: Y(C.share[i]),
            width: Math.max(1, bw - 2),
            height: H - Y(C.share[i]),
            rx: 1.5,
            fill: on ? "var(--hit)" : "var(--bar)",
          }),
        );
        const hit = el("rect", { x, y: 0, width: bw, height: H, fill: "transparent" });
        hover(hit, `${nice(d)}\n${pct(C.share[i])} of ${num(C.aircraft[i])} aircraft`);
        s.append(hit);
        if (d.endsWith("-01") || d.endsWith("-15"))
          s.append(el("text", { x, y: H + 17 }, nice(d).slice(0, -5)));
      });
      const ul = html("ul", "legend");
      legend(ul, [
        ["30 October to 5 November", "var(--hit)"],
        ["Other days", "var(--bar)"],
      ]);
      box.replaceChildren(html("h3", "", "Aircraft near Delhi with a poor GPS score"), ul, s);
    }
    fetch("checks.json")
      .then((r) => {
        if (!r.ok) throw new Error(r.status);
        return r.json();
      })
      .then((C) => {
        checks = C;
        drawChecks();
        $("#checkTable").append(
          table(
            ["Day", "Poor score", "Aircraft near Delhi"],
            C.days.map((d, i) => [nice(d), pct(C.share[i]), num(C.aircraft[i])]),
          ),
        );
      })
      .catch((e) => {
        console.error(e);
        $("#checkChart").textContent = "This chart could not be loaded.";
      });

    /* Map: real traffic as the backdrop, circles on top, with animated views and a month slider */
    const K = Math.cos((22 * Math.PI) / 180),
      px = (lon) => lon * K * 100,
      py = (lat) => -lat * 100;
    const VIEWS = [
      ["All", [6, 36.5, 66.5, 100.4]],
      ["Western border", [28.9, 33.4, 72, 77]],
      ["Delhi", [27.7, 30, 75.8, 79]],
      ["Myanmar", [13.4, 23, 93.5, 100.4]],
    ];
    const path = (pts) =>
      "M" + pts.map(([a, o]) => px(o).toFixed(1) + "," + py(a).toFixed(1)).join("L");
    const map = $("#map"),
      calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const monthly = D.months.map((m, i) => [
      Math.max(0, at(m + "-01")),
      i + 1 < D.months.length ? at(D.months[i + 1] + "-01") : nDays,
    ]);
    let view = 0,
      picked = D.sites.find((s) => s.region === "west").id,
      cam = null,
      fly = 0,
      month = D.months.length;
    for (const x of D.sites)
      x.by = monthly.map(([a, b]) => x.active.filter((i) => i >= a && i < b).length);
    VIEWS.forEach(([n], i) => {
      const b = html("button", "", n);
      b.type = "button";
      b.onclick = () => {
        view = i;
        press();
        flyTo(fit(i));
      };
      $("#views").append(b);
    });
    const press = () =>
      [...$("#views").children].forEach((c, j) => c.setAttribute("aria-pressed", j === view));
    press();
    legend(
      $("#mapLegend"),
      Object.values(SIDES).map((s) => [s[0], s[1]]),
      true,
    );

    const [vs, vn, vw, ve] = D.view;
    map.append(
      el("image", {
        href: "traffic.webp",
        x: px(vw),
        y: py(vn),
        width: px(ve) - px(vw),
        height: py(vs) - py(vn),
        preserveAspectRatio: "none",
      }),
    );
    const lines = [],
      circles = [],
      labels = [];
    const line = (d, colour, w, o) => {
      const p = el("path", {
        d,
        fill: "none",
        stroke: colour,
        "stroke-opacity": o,
        "vector-effect": "non-scaling-stroke",
        "stroke-width": w,
      });
      lines.push(p);
      map.append(p);
    };
    for (const c of D.coast) line(path(c), "#9db2c1", 1, 0.55);
    for (const f of D.firs)
      for (const r of f.rings)
        line(
          path(r) + "Z",
          f.india ? "#9db2c1" : "#3a5468",
          f.india ? 1 : 0.7,
          f.india ? 0.75 : 0.8,
        );
    for (const x of [...D.sites].sort((a, b) => b.days - a.days)) {
      const c = el("circle", {
        class: "site" + (x.id === picked ? " on" : ""),
        cx: px(x.lon),
        cy: py(x.lat),
        fill: SIDES[x.side][1],
        tabindex: 0,
        role: "button",
        "aria-label": `${x.name}, ${x.days} days`,
        "vector-effect": "non-scaling-stroke",
        "stroke-width": 1.5,
      });
      const pick = () => {
        picked = x.id;
        map.querySelectorAll(".on").forEach((q) => q.classList.remove("on"));
        c.classList.add("on");
        drawDetail();
      };
      hover(c, () =>
        month < D.months.length
          ? `${x.name}\n${x.by[month]} days in ${monthName(D.months[month])}`
          : `${x.name}\n${x.days} days`,
      );
      c.addEventListener("click", pick);
      c.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          pick();
        }
      });
      circles.push([c, x]);
      map.append(c);
    }
    for (const [p, [a, o]] of Object.entries(D.places)) {
      const c = el("circle", {
          cx: px(o),
          cy: py(a),
          fill: "var(--ink)",
          "pointer-events": "none",
        }),
        t = el("text", { class: "place", "pointer-events": "none" }, p);
      labels.push([c, t, px(o), py(a)]);
      map.append(c, t);
    }
    // keep the view clear of the side panel on wide screens
    const panel = () => (innerWidth > 760 ? $("#detail").offsetWidth + 30 : 0);
    function fit(i) {
      const [s, n, w, e] = VIEWS[i][1],
        W = map.clientWidth - panel(),
        foot = panel() ? 76 : 0,
        H = map.clientHeight - foot,
        u = Math.max((px(e) - px(w)) / W, (py(s) - py(n)) / H);
      return {
        x: (px(w) + px(e)) / 2 + (panel() * u) / 2,
        y: (py(s) + py(n)) / 2 + (foot * u) / 2,
        u,
      };
    }
    function place(c) {
      cam = c;
      map.classList.remove("months");
      const { x, y, u } = c,
        W = map.clientWidth,
        H = map.clientHeight;
      map.setAttribute("viewBox", `${x - (W * u) / 2} ${y - (H * u) / 2} ${W * u} ${H * u}`);
      sizeSites();
      for (const [d, t, a, b] of labels) {
        d.setAttribute("r", 2.2 * u);
        const flip = a + 80 * u > x + (W * u) / 2 && a < x + (W * u) / 2; // keep names inside the right edge
        t.setAttribute("text-anchor", flip ? "end" : "start");
        t.setAttribute("x", a + (flip ? -7 : 7) * u);
        t.setAttribute("y", b + (flip ? 15 : 4.5) * u);
        t.style.fontSize = 13 * u + "px";
        t.style.strokeWidth = 3.5 * u + "px";
      }
    }
    function sizeSites() {
      const all = month >= D.months.length;
      for (const [c, x] of circles) {
        const n = all ? x.days : x.by[month];
        c.setAttribute(
          "r",
          n ? (all ? 4 + Math.sqrt(n) * 0.75 : 4 + Math.sqrt(n) * 2.6) * cam.u : 0,
        );
        c.setAttribute("tabindex", n ? 0 : -1);
      }
    }
    function flyTo(to) {
      cancelAnimationFrame(fly);
      if (calm) return place(to);
      const from = cam,
        t0 = performance.now();
      map.classList.remove("months");
      const step = (now) => {
        const q = Math.min(1, (now - t0) / 900),
          e = q < 0.5 ? 4 * q ** 3 : 1 - (-2 * q + 2) ** 3 / 2,
          u = from.u * (to.u / from.u) ** e;
        const m = Math.abs(to.u - from.u) < 1e-6 ? e : (u - from.u) / (to.u - from.u);
        place({ u, x: from.x + (to.x - from.x) * m, y: from.y + (to.y - from.y) * m });
        if (q < 1) fly = requestAnimationFrame(step);
      };
      fly = requestAnimationFrame(step);
    }
    const zoom = (f) => flyTo({ ...cam, u: Math.max(0.12, Math.min(fit(0).u, cam.u * f)) });
    $("#zin").onclick = () => zoom(0.55);
    $("#zout").onclick = () => zoom(1.8);
    map.addEventListener("pointerdown", (e) => {
      if (e.pointerType === "touch" || e.target.classList.contains("site")) return;
      cancelAnimationFrame(fly);
      let { clientX: a, clientY: b } = e;
      map.setPointerCapture(e.pointerId);
      map.classList.add("drag");
      const move = (m) => {
        place({ u: cam.u, x: cam.x - (m.clientX - a) * cam.u, y: cam.y - (m.clientY - b) * cam.u });
        a = m.clientX;
        b = m.clientY;
      };
      const up = () => {
        map.removeEventListener("pointermove", move);
        map.classList.remove("drag");
      };
      map.addEventListener("pointermove", move);
      map.addEventListener("pointerup", up, { once: true });
      map.addEventListener("pointercancel", up, { once: true });
    });
    const drawMap = () => {
      cancelAnimationFrame(fly);
      place(fit(view));
    };

    const slider = $("#month"),
      mplay = $("#mplay");
    let timerM = 0;
    slider.max = D.months.length;
    function setMonth(i) {
      month = i;
      slider.value = i;
      $("#mlabel").textContent = i < D.months.length ? monthName(D.months[i]) : "All days";
      slider.setAttribute("aria-valuetext", $("#mlabel").textContent);
      map.classList.add("months");
      if (cam) sizeSites();
    }
    function stop() {
      clearInterval(timerM);
      timerM = 0;
      mplay.innerHTML = ICON.play;
      mplay.setAttribute("aria-label", "Play month by month");
    }
    slider.oninput = () => {
      stop();
      setMonth(+slider.value);
    };
    mplay.onclick = () => {
      if (timerM) return stop();
      if (month >= D.months.length) setMonth(0);
      mplay.innerHTML = ICON.pause;
      mplay.setAttribute("aria-label", "Pause");
      timerM = setInterval(() => {
        setMonth(month + 1);
        if (month >= D.months.length) stop();
      }, 550);
    };
    stop();
    setMonth(D.months.length);

    /* One thin strip of days with year ticks */
    function lane(states, width, words) {
      const s = el("svg", {
          width,
          height: 62,
          role: "img",
          "aria-label": "Timeline, one mark per day",
        }),
        w = width / nDays,
        d = {};
      const bw = Math.max(w, 1).toFixed(2);
      for (let i = 0; i < nDays; i++)
        (d[states[i]] ??= []).push(`M${(i * w).toFixed(2)} 0h${bw}v42h-${bw}z`);
      for (const k of ["1", "2", "3"])
        if (d[k]) s.append(el("path", { d: d[k].join(""), fill: STATE[k][1] }));
      for (let y = 2024; y <= +D.end.slice(0, 4); y++) {
        const x = at(`${y}-01-01`) * w;
        s.append(
          el("line", { x1: x, x2: x, y1: 42, y2: 47, stroke: "var(--axis)" }),
          el("text", { x, y: 59, "text-anchor": "middle" }, y),
        );
      }
      const hit = el("rect", { width, height: 46, fill: "transparent" });
      hover(hit, (e) => {
        const i = Math.max(
          0,
          Math.min(nDays - 1, Math.floor((e.clientX - hit.getBoundingClientRect().left) / w)),
        );
        return `${nice(iso(i))}\n${(words || STATE)[states[i]][0]}`;
      });
      s.append(hit);
      return s;
    }
    function drawDetail() {
      const x = D.sites.find((s) => s.id === picked),
        box = $("#detail"),
        dl = html("dl"),
        where = html("p", "where"),
        sw = html("span", "sw dot");
      sw.style.background = SIDES[x.side][1];
      where.append(sw, SIDES[x.side][0]);
      const facts = [
        [num(x.days), "days active"],
        [num(x.captures), "aircraft sightings there"],
      ];
      if (x.rate !== null)
        facts.push([
          x.rate < 0.005 ? "<1%" : pct(x.rate),
          `of the ${num(x.observed)} days with good coverage`,
        ]);
      for (const [v, l] of facts) {
        const d = html("div");
        d.append(html("dd", "", v), html("dt", "", l));
        dl.append(d);
      }
      box.replaceChildren(html("h3", "", x.name), where, dl);
      // one small calendar per year, weeks across
      const W = box.clientWidth - (innerWidth > 1000 ? 48 : 36),
        c = W / 54,
        active = new Set(x.active),
        years = [];
      for (let y = +D.start.slice(0, 4); y <= +D.end.slice(0, 4); y++) years.push(y);
      const s = el("svg", {
        width: W,
        height: years.length * (7 * c + 24),
        role: "img",
        "aria-label": "Days this place was active",
      });
      years.forEach((y, r) => s.append(el("text", { x: 0, y: r * (7 * c + 24) + 11 }, y)));
      const p = { off: [], on: [] };
      for (let i = 0; i < nDays; i++) {
        const d = new Date(t0 + i * 864e5),
          y = d.getUTCFullYear(),
          j = Date.UTC(y, 0, 1),
          n = Math.round((d - j) / 864e5) + new Date(j).getUTCDay();
        p[active.has(i) ? "on" : "off"].push(
          `M${(Math.floor(n / 7) * c).toFixed(2)} ${((y - years[0]) * (7 * c + 24) + 17 + (n % 7) * c).toFixed(2)}h${(c - 1).toFixed(2)}v${(c - 1).toFixed(2)}h-${(c - 1).toFixed(2)}z`,
        );
      }
      s.append(
        el("path", { d: p.off.join(""), fill: "#1b3043" }),
        el("path", { d: p.on.join(""), fill: SIDES[x.side][1] }),
      );
      box.append(
        s,
        html(
          "p",
          "cap",
          `First seen ${nice(x.first)}, last seen ${nice(x.last)}. Each block is a day and bright ones were active. The rest may be quiet or simply not covered.`,
        ),
      );
      if (x.rate === null)
        box.append(html("p", "cap", "Too few days had good coverage here to give a rate."));
    }

    /* Other regions */
    const reg = [
      ["delhi", "Delhi and Meerut"],
      ["hyderabad", "Hyderabad"],
      ["myanmar", "Myanmar"],
    ];
    const n3 = Object.fromEntries(reg.map(([k]) => [k, count(D.lanes[k], "3")]));
    $("#elseText").textContent = D.else_text;
    legend(
      $("#regLegend"),
      [3, 2, 1].map((k) => STATE[k]),
    );
    function drawLanes() {
      const box = $("#lanes");
      box.textContent = "";
      for (const [k, n] of reg) {
        const r = html("div", "region"),
          a = html("div"),
          b = html("div");
        a.append(html("h3", "", n), html("span", "", `${n3[k]} days`));
        r.append(a, b);
        box.append(r);
        b.append(lane(D.lanes[k], b.clientWidth));
      }
    }

    /* Monthly events */
    const kinds = [
      ["jamming", "Jamming", "GPS quality collapsed for many aircraft at once."],
      ["mixed", "Mixed", "Jamming and a false position together."],
      ["spoofing", "Spoofing", "A false position without jamming nearby."],
    ];
    function drawEvents() {
      $("#events").textContent = "";
      for (const [k, n, d] of kinds) {
        const box = html("div");
        box.append(html("h3", "", n), html("p", "", d));
        $("#events").append(box);
        const v = D.monthly[k],
          W = box.clientWidth,
          H = 190,
          Lx = 38,
          max = Math.max(...v);
        const step = [10, 20, 25, 50, 100, 200, 250, 500, 1000].find((q) => max / q <= 4),
          top = Math.ceil(max / step) * step;
        const s = el("svg", {
            width: W,
            height: H + 20,
            role: "img",
            "aria-label": `${n} events per month`,
          }),
          bw = (W - Lx) / v.length;
        for (let y = 0; y <= top; y += step) {
          const Y = H - (y / top) * (H - 10);
          s.append(
            el("line", { x1: Lx, x2: W, y1: Y, y2: Y, stroke: y ? "var(--line)" : "var(--axis)" }),
            el("text", { x: Lx - 6, y: Y + 4, "text-anchor": "end" }, num(y)),
          );
        }
        v.forEach((q, i) => {
          const h = (q / top) * (H - 10),
            x = Lx + i * bw,
            w = Math.max(1, bw - 2),
            r = Math.min(2, h, w / 2);
          if (h > 0)
            s.append(
              el("path", {
                d: `M${x} ${H}v${-(h - r)}q0 ${-r} ${r} ${-r}h${w - 2 * r}q${r} 0 ${r} ${r}v${h - r}z`,
                fill: "var(--bar)",
              }),
            );
          const hit = el("rect", { x, y: 0, width: bw, height: H, fill: "transparent" });
          hover(hit, `${monthName(D.months[i])}\n${num(q)} events`);
          s.append(hit);
          if (D.months[i].endsWith("-01"))
            s.append(el("text", { x, y: H + 15 }, D.months[i].slice(0, 4)));
        });
        box.append(s);
      }
    }
    $("#eventTable").append(
      table(
        ["Month", "Jamming", "Mixed", "Spoofing"],
        D.months.map((m, i) => [monthName(m), ...kinds.map(([k]) => num(D.monthly[k][i]))]),
      ),
    );

    /* Site table */
    const cols = [
      ["name", "False position"],
      ["side", "Airspace"],
      ["days", "Days active", 1],
      ["observed", "Well-covered days", 1],
      ["rate", "Rate", 1],
      ["captures", "Aircraft caught", 1],
      ["first", "First seen", 1],
      ["last", "Last seen", 1],
    ];
    let key = "days",
      dir = -1;
    function drawSites(refocus) {
      const t = $("#sites"),
        tr = html("tr"),
        h = html("thead"),
        b = html("tbody");
      t.textContent = "";
      for (const [k, l, n] of cols) {
        const th = html("th", n ? "n" : ""),
          q = html("button", "", l + (k === key ? (dir < 0 ? " ↓" : " ↑") : ""));
        q.type = "button";
        if (k === key) th.setAttribute("aria-sort", dir < 0 ? "descending" : "ascending");
        q.onclick = () => {
          if (key === k) dir = -dir;
          else {
            key = k;
            dir = n ? -1 : 1;
          }
          drawSites(true);
        };
        th.append(q);
        tr.append(th);
      }
      h.append(tr);
      const rows = [...D.sites].sort((p, q) => {
        const a = p[key],
          c = q[key];
        if (a === null || c === null) return (a === null) - (c === null);
        return (typeof a === "string" ? a.localeCompare(c, "en", { numeric: true }) : a - c) * dir;
      });
      for (const x of rows) {
        const r = html("tr"),
          sw = html("span", "sw dot"),
          side = html("td");
        sw.style.background = SIDES[x.side][1];
        side.append(sw, SIDES[x.side][2]);
        const rate = x.rate === null ? "" : x.rate < 0.005 ? "<1%" : pct(x.rate);
        r.append(
          html("td", "", x.name),
          side,
          ...[num(x.days), num(x.observed), rate, num(x.captures), nice(x.first), nice(x.last)].map(
            (c) => html("td", "n", c),
          ),
        );
        b.append(r);
      }
      t.append(h, b);
      if (refocus) t.querySelector("[aria-sort] button").focus();
    }

    $("#excluded").textContent =
      `${D.excluded} candidate positions were left out as data errors: normal landings whose previous broadcast position was wrong. ` +
      `${D.missing.map(nice).join(" and ")} ${D.missing.length === 1 ? "has" : "have"} no archive, and 5 May 2026 has almost no data.`;

    const sized = () => {
      drawCalendar();
      drawTrend();
      drawTrust();
      drawChecks();
      drawDetail();
      drawMap();
      drawLanes();
      drawEvents();
    };
    sized();
    drawSites();
    let timer,
      last = innerWidth;
    addEventListener("resize", () => {
      if (innerWidth === last) return;
      last = innerWidth;
      clearTimeout(timer);
      timer = setTimeout(sized, 150);
    });
  }
}
