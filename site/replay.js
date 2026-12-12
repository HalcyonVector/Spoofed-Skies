"use strict";
/* Opening replay: real tracks from one evening over Delhi, drawn on a canvas. */
const ICON = {
  play: '<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M4 2l10 6-10 6z"/></svg>',
  pause: '<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 2h4v12H3zM9 2h4v12H9z"/></svg>',
};

fetch("replay.json").then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); }).then((R) => {
  const $ = (s) => document.querySelector(s);
  const sky = $("#sky"), ctx = sky.getContext("2d"), hero = $("#hero"), seek = $("#seek"), play = $("#play");
  const [S, N, W, E] = R.box, K = Math.cos(R.point[0] * Math.PI / 180);
  const CYAN = "126,190,226", PINK = "240,79,196";
  const TRAIL = 900, LINK = 2700, PULL = 420, SPEED = 420; // seconds of trail, longest joined gap, length of the pull, speed-up
  const tracks = R.tracks.map(([dt, dy, dx, f]) => {
    let t = 0, y = 0, x = 0;
    const p = dt.map((_, i) => { t += dt[i]; y += dy[i]; x += dx[i]; return { t: t * 10, lat: S + y / 2000, lon: W + x / 2000, f: f[i] === "1" }; });
    // a step no aircraft could fly is not drawn as a flight path
    p.forEach((q, i) => { q.ok = i > 0 && q.t - p[i - 1].t <= R.max_link && Math.hypot(q.lat - p[i - 1].lat, (q.lon - p[i - 1].lon) * K) * 111.2 < (q.t - p[i - 1].t + 10) * .36; });
    const pulls = [];
    p.forEach((q, i) => { if (i && q.f && !p[i - 1].f && q.t - p[i - 1].t < LINK) pulls.push({ t: q.t, a: p[i - 1], b: q }); });
    return { p, pulls, first: (p.find((q) => q.f) || { t: Infinity }).t };
  });
  const firsts = tracks.map((t) => t.first).filter(isFinite).sort((a, b) => a - b);
  // how many aircraft are on the false point, in two-minute bins
  const BIN = 120, bins = new Array(Math.ceil(R.seconds / BIN)).fill(0);
  for (const { p } of tracks) for (const b of new Set(p.filter((q) => q.f).map((q) => Math.floor(q.t / BIN)))) bins[b]++;

  let w, h, k, ox, oy, phone, base, lens, loops, loopT;
  const X = (lon) => ox + (lon - R.point[1]) * K * k, Y = (lat) => oy - (lat - R.point[0]) * k;
  const LX = (lon) => lens.x + (lon - R.point[1]) * K * lens.k, LY = (lat) => lens.y - (lat - R.point[0]) * lens.k;

  function size() {
    const d = Math.min(2, devicePixelRatio || 1);
    w = hero.clientWidth; h = hero.clientHeight; phone = w <= 760;
    sky.width = w * d; sky.height = h * d;
    ctx.setTransform(d, 0, 0, d, 0, 0);
    if (phone) { ox = w * .36; oy = h * .16; k = Math.max(w / 2.7, h / 5); } else { ox = w * .63; oy = h * .27; k = Math.max(h / 2.05, w / 3.6); }
    const r = phone ? Math.min(74, w * .19) : Math.min(150, h * .17, w * .12);
    lens = { r, x: w - r - (phone ? 16 : Math.max(18, Math.min(56, w * .04))), y: phone ? h * .22 : h * .34, k: r / .062 };
    base = document.createElement("canvas");
    base.width = sky.width; base.height = sky.height;
    const c = base.getContext("2d");
    c.setTransform(d, 0, 0, d, 0, 0);
    c.strokeStyle = `rgba(${CYAN},.2)`; c.lineWidth = .8;
    for (const { p } of tracks) {
      c.beginPath();
      for (let i = 1; i < p.length; i++) if (!p[i].f && !p[i - 1].f && p[i].ok) { c.moveTo(X(p[i - 1].lon), Y(p[i - 1].lat)); c.lineTo(X(p[i].lon), Y(p[i].lat)); }
      c.stroke();
    }
    // false loops collect in the lens as the evening goes on
    loops = document.createElement("canvas");
    loops.width = loops.height = lens.r * 2 * d;
    loops.getContext("2d").setTransform(d, 0, 0, d, d * (lens.r - lens.x), d * (lens.r - lens.y));
    loopT = -1;
    const s = $("#spark"), g = s.getContext("2d"), sw = s.clientWidth, sh = s.clientHeight, m = Math.max(...bins), bw = sw / bins.length;
    s.width = sw * d; s.height = sh * d; g.scale(d, d);
    g.fillStyle = `rgba(${PINK},.75)`;
    bins.forEach((v, i) => { const q = v / m * (sh - 2); g.fillRect(i * bw, sh - q, Math.max(1, bw - .6), q); });
  }
  function drawLoops(to) {
    const c = loops.getContext("2d");
    if (to < loopT) { c.save(); c.setTransform(1, 0, 0, 1, 0, 0); c.clearRect(0, 0, loops.width, loops.height); c.restore(); loopT = -1; }
    c.strokeStyle = `rgba(${PINK},.5)`; c.lineWidth = 1.2;
    c.beginPath();
    for (const { p, first } of tracks) if (first <= to) for (let i = 1; i < p.length; i++) {
      const a = p[i - 1], b = p[i];
      if (b.f && a.f && b.t > loopT && b.t <= to && b.t - a.t <= 90) { c.moveTo(LX(a.lon), LY(a.lat)); c.lineTo(LX(b.lon), LY(b.lat)); }
    }
    c.stroke();
    loopT = to;
  }
  const dot = (x, y, r, c) => { ctx.beginPath(); ctx.arc(x, y, r, 0, 7); ctx.fillStyle = c; ctx.fill(); };
  const label = (s, x, y, c = "#9db2c1", a = "left") => {
    ctx.textAlign = a; ctx.font = `${phone ? 11 : 13}px B612, sans-serif`; ctx.lineWidth = 4; ctx.strokeStyle = "#07111c"; ctx.lineJoin = "round";
    ctx.strokeText(s, x, y); ctx.fillStyle = c; ctx.fillText(s, x, y);
  };

  function frame(T) {
    ctx.fillStyle = "#07111c"; ctx.fillRect(0, 0, w, h);
    ctx.save(); ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.drawImage(base, 0, 0); ctx.restore();
    drawLoops(T);
    const px = X(R.point[1]), py = Y(R.point[0]), heads = [];
    let on = 0;
    for (const { p, pulls } of tracks) {
      if (p[0].t > T) break;
      if (p[p.length - 1].t < T - TRAIL) { if (!pulls.length || pulls[pulls.length - 1].t < T - 2 * PULL) continue; }
      let i = p.length - 1;
      while (p[i].t > T) i--;
      let hx = p[i];
      const nx = p[i + 1];
      const live = nx ? nx.ok || (nx.f && p[i].f && nx.t - p[i].t <= R.max_link) : T - p[i].t < 60;
      if (nx && live && nx.f === p[i].f) {
        const q = (T - p[i].t) / (nx.t - p[i].t);
        hx = { t: T, lat: p[i].lat + (nx.lat - p[i].lat) * q, lon: p[i].lon + (nx.lon - p[i].lon) * q, f: p[i].f };
      }
      // trail, brightest at the head
      let b = hx, ok = true;
      for (let j = i; j >= 0 && p[j].t > T - TRAIL; j--) {
        const a = p[j];
        if (!a.f && !b.f && ok) {
          ctx.strokeStyle = `rgba(${CYAN},${(.85 * (1 - (T - b.t) / TRAIL)).toFixed(2)})`; ctx.lineWidth = 1.5;
          ctx.beginPath(); ctx.moveTo(X(a.lon), Y(a.lat)); ctx.lineTo(X(b.lon), Y(b.lat)); ctx.stroke();
        }
        b = a; ok = a.ok;
      }
      for (const q of pulls) {
        const age = T - q.t;
        if (age < 0 || age > 2 * PULL) continue;
        const e = 1 - Math.pow(1 - Math.min(1, age / (PULL * .4)), 3), fade = age < PULL ? 1 : 2 - age / PULL;
        const ax = X(q.a.lon), ay = Y(q.a.lat), bx = X(q.b.lon), by = Y(q.b.lat);
        ctx.strokeStyle = `rgba(${PINK},${(.8 * fade).toFixed(2)})`; ctx.lineWidth = 1.3;
        ctx.beginPath(); ctx.moveTo(ax, ay); ctx.lineTo(ax + (bx - ax) * e, ay + (by - ay) * e); ctx.stroke();
        dot(ax, ay, 2.5, `rgba(${CYAN},${fade.toFixed(2)})`);
      }
      if (live) {
        if (hx.f) { on++; heads.push(hx); } else dot(X(hx.lon), Y(hx.lat), 2.4, "#d9effb");
      }
    }
    // the false point
    ctx.strokeStyle = `rgba(${PINK},.35)`; ctx.lineWidth = 1;
    const a = Math.atan2(lens.y - py, lens.x - px), dist = Math.hypot(lens.x - px, lens.y - py), sr = Math.max(7, .062 * k), off = Math.asin((lens.r - sr) / dist);
    for (const s of [-1, 1]) {
      const n = a + s * (Math.PI / 2 + off);
      ctx.beginPath(); ctx.moveTo(px + Math.cos(n) * sr, py + Math.sin(n) * sr); ctx.lineTo(lens.x + Math.cos(n) * lens.r, lens.y + Math.sin(n) * lens.r); ctx.stroke();
    }
    ctx.beginPath(); ctx.arc(px, py, sr, 0, 7); ctx.strokeStyle = `rgba(${PINK},.9)`; ctx.stroke();
    dot(px, py, 2 + Math.min(4, on), `rgba(${PINK},${on ? .95 : .4})`);
    // places
    for (const [n, la, lo] of [["Delhi", 28.614, 77.209], ["Chandigarh", 30.733, 76.779], ["Jaipur", 26.912, 75.787], ["Dehradun", 30.316, 78.032], ["Agra", 27.177, 78.008]]) {
      const x = X(lo), y = Y(la);
      if (x < 0 || x > w - 60 || y < 60 || (phone && y > h * .4)) continue;
      ctx.strokeStyle = "#9db2c1"; ctx.lineWidth = 1; ctx.strokeRect(x - 2.5, y - 2.5, 5, 5);
      label(n, x - 9, y + 16, "#c9d8e2", "right");
    }
    // the lens
    ctx.save();
    ctx.beginPath(); ctx.arc(lens.x, lens.y, lens.r, 0, 7); ctx.fillStyle = "rgba(7,17,28,.93)"; ctx.fill(); ctx.clip();
    ctx.drawImage(loops, lens.x - lens.r, lens.y - lens.r, lens.r * 2, lens.r * 2);
    for (const q of heads) { dot(LX(q.lon), LY(q.lat), phone ? 3 : 4.5, "#fff"); dot(LX(q.lon), LY(q.lat), phone ? 2 : 3, `rgb(${PINK})`); }
    ctx.restore();
    ctx.beginPath(); ctx.arc(lens.x, lens.y, lens.r, 0, 7); ctx.strokeStyle = `rgba(${PINK},.9)`; ctx.lineWidth = 1.5; ctx.stroke();
    const km = 5 / 111.2 * lens.k;
    if (!phone) {
      label("The false paths, enlarged", lens.x, lens.y + lens.r + 24, "#e8f1f6", "center");
      ctx.strokeStyle = "#9db2c1"; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(lens.x - km / 2, lens.y + lens.r + 40); ctx.lineTo(lens.x + km / 2, lens.y + lens.r + 40); ctx.stroke();
      label("5 km", lens.x, lens.y + lens.r + 58, "#9db2c1", "center");
    } else label("False paths, enlarged", lens.x, lens.y + lens.r + 17, "#e8f1f6", "center");

    const m = (Number(R.start_utc.slice(0, 2)) * 60 + 330 + Math.floor(T / 60)) % 1440;
    $("#clock").textContent = `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")} India time`;
    let n = 0;
    while (n < firsts.length && firsts[n] <= T) n++;
    $("#got").textContent = n;
  }

  let T = 0, running = false, seen = true, last = 0, raf = 0;
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const show = () => { frame(T); seek.value = T; seek.setAttribute("aria-valuetext", $("#clock").textContent); };
  function tick(now) {
    raf = 0;
    if (!running || !seen) return;
    T += Math.min(60, now - last) / 1000 * SPEED; last = now;
    if (T >= R.seconds) { T = R.seconds; set(false); } else raf = requestAnimationFrame(tick);
    show();
  }
  const go = () => { if (running && seen && !raf) { last = performance.now(); raf = requestAnimationFrame(tick); } };
  function set(v) {
    running = v;
    play.innerHTML = v ? ICON.pause : ICON.play;
    play.setAttribute("aria-label", v ? "Pause the replay" : "Play the replay");
    go();
  }
  play.onclick = () => { if (!running && T >= R.seconds) T = 0; set(!running); };
  seek.max = R.seconds;
  seek.oninput = () => { T = +seek.value; show(); };
  new IntersectionObserver(([e]) => { seen = e.isIntersecting; go(); }).observe(hero);
  let lw = 0;
  new ResizeObserver(() => { if (hero.clientWidth === lw && Math.abs(hero.clientHeight - h) < 90) return; lw = hero.clientWidth; size(); show(); }).observe(hero);
  T = still ? R.seconds : firsts[0] - 420;
  size(); show(); set(!still);
  if (document.fonts) document.fonts.ready.then(show);
}).catch((e) => { console.error(e); document.querySelector(".deck").hidden = true; });
