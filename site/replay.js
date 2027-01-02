"use strict";
/* Opening replays: real tracks around one false position, drawn on a canvas. The newest case loads first. */
const ICON = {
  play: '<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M4 2l10 6-10 6z"/></svg>',
  pause:
    '<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 2h4v12H3zM9 2h4v12H9z"/></svg>',
};

const get = (f) =>
  fetch(f).then((r) => {
    if (!r.ok) throw new Error(r.status);
    return r.json();
  });
Promise.all([get("replay-latest.json").catch(() => null), get("replay.json")])
  .then((all) => {
    const cases = all.filter(Boolean);
    const $ = (s) => document.querySelector(s);
    const sky = $("#sky"),
      ctx = sky.getContext("2d"),
      hero = $("#hero"),
      seek = $("#seek"),
      play = $("#play");
    const TRACK = "66,52,140",
      FALSE_FIX = "152,10,78",
      DEG = 111.2;
    const TRAIL = 900,
      LINK = 2700,
      PULL = 420,
      BIN = 120; // seconds of trail, longest joined gap, length of the pull, bar width
    const MONTHS = [
      "January",
      "February",
      "March",
      "April",
      "May",
      "June",
      "July",
      "August",
      "September",
      "October",
      "November",
      "December",
    ];
    const date = (iso, n = 9) => {
      const [y, m, d] = iso.split("-").map(Number);
      return `${d} ${MONTHS[m - 1].slice(0, n)} ${y}`;
    };
    const part = (h) =>
      h < 5 || h >= 20 ? "night" : h < 12 ? "morning" : h < 17 ? "afternoon" : "evening";
    let R, K, SPEED, tracks, firsts, bins;

    function prepare() {
      const [S, , W] = R.box;
      K = Math.cos((R.point[0] * Math.PI) / 180);
      SPEED = Math.max(170, R.seconds / 73); // about a minute, whatever the length
      tracks = R.tracks.map(([dt, dy, dx, f]) => {
        let t = 0,
          y = 0,
          x = 0;
        const p = dt.map((_, i) => {
          t += dt[i];
          y += dy[i];
          x += dx[i];
          return { t: t * 10, lat: S + y / R.scale, lon: W + x / R.scale, f: f[i] === "1" };
        });
        // a step no aircraft could fly is not drawn as a flight path
        p.forEach((q, i) => {
          q.ok =
            i > 0 &&
            q.t - p[i - 1].t <= R.max_link &&
            Math.hypot(q.lat - p[i - 1].lat, (q.lon - p[i - 1].lon) * K) * DEG <
              (q.t - p[i - 1].t + 10) * 0.36;
        });
        const pulls = [];
        p.forEach((q, i) => {
          if (i && q.f && !p[i - 1].f && q.t - p[i - 1].t < LINK)
            pulls.push({ t: q.t, a: p[i - 1], b: q });
        });
        return { p, pulls, first: (p.find((q) => q.f) || { t: Infinity }).t };
      });
      firsts = tracks
        .map((t) => t.first)
        .filter(isFinite)
        .sort((a, b) => a - b);
      // how many aircraft are on the false point, in two-minute bins
      bins = new Array(Math.ceil(R.seconds / BIN)).fill(0);
      for (const { p } of tracks)
        for (const b of new Set(p.filter((q) => q.f).map((q) => Math.floor(q.t / BIN)))) bins[b]++;

      const b = document.createElement("b"),
        long = R.seconds > 10 * 3600,
        when = long ? "day" : part(R.hour);
      b.textContent = `${R.drawn} aircraft`;
      const place = `${R.where}, ${R.side === "india" ? "inside Indian airspace" : "at the edge of Indian airspace"}`;
      const past = R.days_before
        ? `A false position had been found at this place on ${R.days_before} earlier ${R.days_before === 1 ? "day" : "days"}.`
        : "No false position had been found at this place before.";
      $("#case").replaceChildren(
        `On ${long ? "" : `the ${when} of `}${date(R.day)}, `,
        b,
        ` were shown at the same false spot ${place}. They were not there: a faked GPS signal had moved them. ${past}`,
      );
      $("#total").textContent = R.drawn;
      sky.setAttribute(
        "aria-label",
        `Replay of aircraft tracks on ${date(R.day)}. One after another, ${R.drawn} aircraft are shown at the same false spot ${place}.`,
      );
    }

    let w, h, k, ox, oy, phone, base, lens, loops, loopT;
    const X = (lon) => ox + (lon - R.point[1]) * K * k,
      Y = (lat) => oy - (lat - R.point[0]) * k;
    const LX = (lon) => lens.x + (lon - R.point[1]) * K * lens.k,
      LY = (lat) => lens.y - (lat - R.point[0]) * lens.k;

    function size() {
      const d = Math.min(2, devicePixelRatio || 1);
      w = hero.clientWidth;
      h = hero.clientHeight;
      phone = w <= 760;
      sky.width = w * d;
      sky.height = h * d;
      ctx.setTransform(d, 0, 0, d, 0, 0);
      if (phone) {
        ox = w * 0.36;
        oy = h * 0.16;
        k = Math.max(w / 2.7, h / 5);
      } else {
        ox = w * 0.63;
        oy = h * 0.27;
        k = Math.max(h / 2.05, w / 3.6);
      }
      const r = phone ? Math.min(74, w * 0.19) : Math.min(150, h * 0.17, w * 0.12);
      lens = {
        r,
        x: w - r - (phone ? 16 : Math.max(18, Math.min(56, w * 0.04))),
        y: phone ? h * 0.22 : h * 0.34,
        k: r / (R.radius_km / DEG),
      };
      base = document.createElement("canvas");
      base.width = sky.width;
      base.height = sky.height;
      const c = base.getContext("2d");
      c.setTransform(d, 0, 0, d, 0, 0);
      c.strokeStyle = "rgba(74,61,97,.42)";
      c.lineWidth = 1;
      c.setLineDash([7, 5]);
      c.beginPath();
      for (const l of R.boundary) l.forEach(([a, o], i) => c[i ? "lineTo" : "moveTo"](X(o), Y(a)));
      c.stroke();
      c.setLineDash([]);
      c.strokeStyle = `rgba(${TRACK},${tracks.length > 250 ? 0.2 : 0.3})`;
      c.lineWidth = 0.8;
      for (const { p } of tracks) {
        c.beginPath();
        for (let i = 1; i < p.length; i++)
          if (!p[i].f && !p[i - 1].f && p[i].ok) {
            c.moveTo(X(p[i - 1].lon), Y(p[i - 1].lat));
            c.lineTo(X(p[i].lon), Y(p[i].lat));
          }
        c.stroke();
      }
      // false loops collect in the lens as the evening goes on
      loops = document.createElement("canvas");
      loops.width = loops.height = lens.r * 2 * d;
      loops.getContext("2d").setTransform(d, 0, 0, d, d * (lens.r - lens.x), d * (lens.r - lens.y));
      loopT = -1;
      const s = $("#spark"),
        g = s.getContext("2d"),
        sw = s.clientWidth,
        sh = s.clientHeight,
        m = Math.max(...bins),
        bw = sw / bins.length;
      s.width = sw * d;
      s.height = sh * d;
      g.scale(d, d);
      g.fillStyle = `rgba(${FALSE_FIX},.75)`;
      bins.forEach((v, i) => {
        const q = (v / m) * (sh - 2);
        g.fillRect(i * bw, sh - q, Math.max(1, bw - 0.6), q);
      });
    }
    function drawLoops(to) {
      const c = loops.getContext("2d");
      if (to < loopT) {
        c.save();
        c.setTransform(1, 0, 0, 1, 0, 0);
        c.clearRect(0, 0, loops.width, loops.height);
        c.restore();
        loopT = -1;
      }
      c.strokeStyle = `rgba(${FALSE_FIX},.5)`;
      c.lineWidth = 1.2;
      c.beginPath();
      for (const { p, first } of tracks)
        if (first <= to)
          for (let i = 1; i < p.length; i++) {
            const a = p[i - 1],
              b = p[i];
            if (
              b.f &&
              a.f &&
              b.t > loopT &&
              b.t <= to &&
              b.t - a.t <= (R.radius_km < 1 ? 10 : 90)
            ) {
              c.moveTo(LX(a.lon), LY(a.lat));
              c.lineTo(LX(b.lon), LY(b.lat));
            }
          }
      c.stroke();
      loopT = to;
    }
    const dot = (x, y, r, c) => {
      ctx.beginPath();
      ctx.arc(x, y, r, 0, 7);
      ctx.fillStyle = c;
      ctx.fill();
    };
    const label = (s, x, y, c = "#4a3d61", a = "left") => {
      ctx.textAlign = a;
      ctx.font = `${phone ? 11 : 13}px B612, sans-serif`;
      ctx.lineWidth = 4;
      ctx.strokeStyle = "#f3a98c";
      ctx.lineJoin = "round";
      ctx.strokeText(s, x, y);
      ctx.fillStyle = c;
      ctx.fillText(s, x, y);
    };

    function frame(T) {
      ctx.fillStyle = "#f3a98c";
      ctx.fillRect(0, 0, w, h);
      ctx.save();
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.drawImage(base, 0, 0);
      ctx.restore();
      drawLoops(T);
      const px = X(R.point[1]),
        py = Y(R.point[0]),
        heads = [];
      let on = 0;
      for (const { p, pulls } of tracks) {
        if (p[0].t > T) break;
        if (p[p.length - 1].t < T - TRAIL) {
          if (!pulls.length || pulls[pulls.length - 1].t < T - 2 * PULL) continue;
        }
        let i = p.length - 1;
        while (p[i].t > T) i--;
        let hx = p[i];
        const nx = p[i + 1];
        const live = nx
          ? nx.ok || (nx.f && p[i].f && nx.t - p[i].t <= R.max_link)
          : T - p[i].t < 60;
        if (nx && live && nx.f === p[i].f) {
          const q = (T - p[i].t) / (nx.t - p[i].t);
          hx = {
            t: T,
            lat: p[i].lat + (nx.lat - p[i].lat) * q,
            lon: p[i].lon + (nx.lon - p[i].lon) * q,
            f: p[i].f,
          };
        }
        // trail, brightest at the head
        let b = hx,
          ok = true;
        for (let j = i; j >= 0 && p[j].t > T - TRAIL; j--) {
          const a = p[j];
          if (!a.f && !b.f && ok) {
            ctx.strokeStyle = `rgba(${TRACK},${(0.85 * (1 - (T - b.t) / TRAIL)).toFixed(2)})`;
            ctx.lineWidth = 1.5;
            ctx.beginPath();
            ctx.moveTo(X(a.lon), Y(a.lat));
            ctx.lineTo(X(b.lon), Y(b.lat));
            ctx.stroke();
          }
          b = a;
          ok = a.ok;
        }
        for (const q of pulls) {
          const age = T - q.t;
          if (age < 0 || age > 2 * PULL) continue;
          const e = 1 - Math.pow(1 - Math.min(1, age / (PULL * 0.4)), 3),
            fade = age < PULL ? 1 : 2 - age / PULL;
          const ax = X(q.a.lon),
            ay = Y(q.a.lat),
            bx = X(q.b.lon),
            by = Y(q.b.lat);
          ctx.strokeStyle = `rgba(${FALSE_FIX},${(0.8 * fade).toFixed(2)})`;
          ctx.lineWidth = 1.3;
          ctx.beginPath();
          ctx.moveTo(ax, ay);
          ctx.lineTo(ax + (bx - ax) * e, ay + (by - ay) * e);
          ctx.stroke();
          dot(ax, ay, 2.5, `rgba(${TRACK},${fade.toFixed(2)})`);
        }
        if (live) {
          if (hx.f) {
            on++;
            heads.push(hx);
          } else dot(X(hx.lon), Y(hx.lat), 2.4, "#231a3d");
        }
      }
      // the false point
      ctx.strokeStyle = `rgba(${FALSE_FIX},.35)`;
      ctx.lineWidth = 1;
      const a = Math.atan2(lens.y - py, lens.x - px),
        dist = Math.hypot(lens.x - px, lens.y - py),
        sr = Math.max(7, (R.radius_km / DEG) * k),
        off = Math.asin((lens.r - sr) / dist);
      for (const s of [-1, 1]) {
        const n = a + s * (Math.PI / 2 + off);
        ctx.beginPath();
        ctx.moveTo(px + Math.cos(n) * sr, py + Math.sin(n) * sr);
        ctx.lineTo(lens.x + Math.cos(n) * lens.r, lens.y + Math.sin(n) * lens.r);
        ctx.stroke();
      }
      ctx.beginPath();
      ctx.arc(px, py, sr, 0, 7);
      ctx.strokeStyle = `rgba(${FALSE_FIX},.9)`;
      ctx.stroke();
      dot(px, py, 2 + Math.min(4, on), `rgba(${FALSE_FIX},${on ? 0.95 : 0.4})`);
      // places
      const taken = [],
        near = ([n]) => (R.where.endsWith(n) ? 2 : n === "Delhi" ? 1 : 0);
      for (const [n, [la, lo]] of Object.entries(R.places).sort((p, q) => near(q) - near(p))) {
        const x = X(lo),
          y = Y(la);
        if (x < (phone ? 70 : w * 0.4) || x > w - 20 || y < 70 || y > (phone ? h * 0.4 : h - 120))
          continue;
        if (Math.hypot(x - lens.x, y - lens.y) < lens.r + 70 && y < lens.y + lens.r + 70) continue;
        if (taken.some(([a, b]) => Math.abs(a - x) < (phone ? 62 : 95) && Math.abs(b - y) < 30))
          continue;
        taken.push([x, y]);
        ctx.strokeStyle = "#4a3d61";
        ctx.lineWidth = 1;
        ctx.strokeRect(x - 2.5, y - 2.5, 5, 5);
        label(n, x + (x > px ? 9 : -9), y + 16, "#3a2e55", x > px ? "left" : "right");
      }
      // the lens
      ctx.save();
      ctx.beginPath();
      ctx.arc(lens.x, lens.y, lens.r, 0, 7);
      ctx.fillStyle = "rgba(243,169,140,.93)";
      ctx.fill();
      ctx.clip();
      ctx.drawImage(loops, lens.x - lens.r, lens.y - lens.r, lens.r * 2, lens.r * 2);
      for (const q of heads) {
        dot(LX(q.lon), LY(q.lat), phone ? 3 : 4.5, "#231a3d");
        dot(LX(q.lon), LY(q.lat), phone ? 2 : 3, `rgb(${FALSE_FIX})`);
      }
      ctx.restore();
      ctx.beginPath();
      ctx.arc(lens.x, lens.y, lens.r, 0, 7);
      ctx.strokeStyle = `rgba(${FALSE_FIX},.9)`;
      ctx.lineWidth = 1.5;
      ctx.stroke();
      const unit = [5, 2, 1, 0.5, 0.2, 0.1].find((v) => v <= R.radius_km * 0.8) || 0.1,
        km = (unit / DEG) * lens.k;
      if (!phone) {
        label("The false paths, enlarged", lens.x, lens.y + lens.r + 24, "#231a3d", "center");
        ctx.strokeStyle = "#4a3d61";
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(lens.x - km / 2, lens.y + lens.r + 40);
        ctx.lineTo(lens.x + km / 2, lens.y + lens.r + 40);
        ctx.stroke();
        label(
          unit < 1 ? `${unit * 1000} m` : `${unit} km`,
          lens.x,
          lens.y + lens.r + 58,
          "#4a3d61",
          "center",
        );
      } else label("False paths, enlarged", lens.x, lens.y + lens.r + 17, "#231a3d", "center");

      const m =
        (Number(R.start_utc.slice(0, 2)) * 60 +
          Number(R.start_utc.slice(3)) +
          330 +
          Math.floor(T / 60)) %
        1440;
      $("#clock").textContent =
        `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")} India time`;
      let n = 0;
      while (n < firsts.length && firsts[n] <= T) n++;
      $("#got").textContent = n;
    }

    let T = 0,
      running = false,
      seen = true,
      last = 0,
      raf = 0;
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const show = () => {
      frame(T);
      seek.value = T;
      seek.setAttribute("aria-valuetext", $("#clock").textContent);
    };
    function tick(now) {
      raf = 0;
      if (!running || !seen) return;
      T += (Math.min(60, now - last) / 1000) * SPEED;
      last = now;
      if (T >= R.seconds) {
        T = R.seconds;
        set(false);
      } else raf = requestAnimationFrame(tick);
      show();
    }
    const go = () => {
      if (running && seen && !raf) {
        last = performance.now();
        raf = requestAnimationFrame(tick);
      }
    };
    function set(v) {
      running = v;
      play.innerHTML = v ? ICON.pause : ICON.play;
      play.setAttribute("aria-label", v ? "Pause the replay" : "Play the replay");
      go();
    }
    play.onclick = () => {
      if (!running && T >= R.seconds) T = 0;
      set(!running);
    };
    seek.oninput = () => {
      T = +seek.value;
      show();
    };
    new IntersectionObserver(([e]) => {
      seen = e.isIntersecting;
      go();
    }).observe(hero);
    let lw = 0;
    new ResizeObserver(() => {
      if (hero.clientWidth === lw && Math.abs(hero.clientHeight - h) < 90) return;
      lw = hero.clientWidth;
      size();
      show();
    }).observe(hero);
    function choose(i) {
      R = cases[i];
      prepare();
      seek.max = R.seconds;
      T = still ? R.seconds : Math.max(0, firsts[0] - 300);
      size();
      show();
      set(!still);
      [...$("#cases").children].forEach((c, j) => c.setAttribute("aria-pressed", i === j));
    }
    cases.forEach((c, i) => {
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = c === all[1] ? "Delhi, " + date(c.day, 3) : "Latest, " + date(c.day, 3);
      b.onclick = () => choose(i);
      $("#cases").append(b);
    });
    choose(0);
    if (document.fonts) document.fonts.ready.then(show);
  })
  .catch((e) => {
    console.error(e);
    document.querySelector(".deck").hidden = true;
  });
