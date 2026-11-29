/* orbit.js — "Yulduz changidan galaktika": mehmonlar orbitasi (kontakt sahifasi).
   Markazda egasi (quyosh), atrofida saytga kirgan mehmonlar sayyoralardek aylanadi;
   rasmsiz mehmonlar — sayyoralarning yo'ldoshlari. Orbitalarning o'zi chiziq emas —
   minglab yulduz zarrasidan iborat belbog'lar (bosh sahifadagi yulduzli fon uslubida).

   Nimalar bor:
   • yig'ilish: seksiya ko'ringanda tarqoq zarralar uchib kelib orbitalarga teriladi,
     sayyoralar esa quyoshdan chiqib o'z yo'liga boradi;
   • chuqurlik: ikki canvas — quyosh ORTIDAGI va OLDIDAGI chang alohida chiziladi, shuning
     uchun zarralar ham, sayyoralar ham quyoshning orqasidan aylanib o'tadi;
   • har sayyora ortida kometa dumi; quyoshga spiral bo'lib tushayotgan chang;
   • sichqoncha: tizim sal egiladi (parallaks), kursor yaqinidagi chang chetga suriladi;
   • mehmon ustiga borilsa (yoki bosilsa) vaqt sekinlashadi, quyoshdan unga yulduzli
     chiziq tortiladi, ismi pastdagi izohda chiqadi;
   • uchar yulduzlar.

   Bosilganda hech qayerga o'tilmaydi (3-shaxs sahifasiga yo'naltirmaymiz).
   Unumdorlik: bitta rAF, sayyoralar faqat transform/opacity; seksiya ekrandan chiqsa
   IntersectionObserver to'xtatadi. prefers-reduced-motion: bitta statik kadr. */
(function () {
  var stage = document.getElementById("orbit-stage");
  if (!stage) return;

  var planets = [].slice.call(stage.querySelectorAll(".orbit-planet"));
  var moons = [].slice.call(stage.querySelectorAll(".orbit-moon"));
  if (!planets.length) return;

  var note = document.getElementById("orbit-note");
  var defaultNote = note
    ? note.getAttribute("data-default") || note.textContent
    : "";
  var rm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  var SQUASH = 0.42; // orbital tekislik qiyaligi (ellips); resize() tor ekranda dumaloqroq qiladi
  var GOLDEN = 2.39996; // boshlang'ich fazalarni tekis taqsimlash
  var RING_K = [0.2, 0.31, 0.42]; // ring radiuslari (sahna eniga nisbatan)
  var TAU = Math.PI * 2;

  function hash(i) {
    var x = Math.sin(i * 91.7 + 47.3) * 24634.5453;
    return x - Math.floor(x);
  }
  function clamp(v, a, b) {
    return v < a ? a : v > b ? b : v;
  }
  function ease(t) {
    return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
  }
  function ringSpeed(ring) {
    return (0.34 - ring * 0.09) * (ring === 1 ? -1 : 1); // o'rta ring teskari; tashqisi sekinroq
  }

  /* ── ikki osmon qatlami: quyosh ortida va oldida ── */
  function makeSky(cls) {
    var c = document.createElement("canvas");
    c.className = "orbit-sky " + cls;
    c.setAttribute("aria-hidden", "true");
    stage.insertBefore(c, stage.firstChild);
    return c;
  }
  var backC = makeSky("orbit-sky--back");
  var frontC = makeSky("orbit-sky--front");
  var back = backC.getContext("2d");
  var front = frontC.getContext("2d");

  // ranglar: krem (asosiy), feruza, terrakota — starfield.js bilan bir xil
  var COLS = ["rgb(255,250,236)", "rgb(150,236,222)", "rgb(255,186,140)"];

  function makeGlow(rgb) {
    var c = document.createElement("canvas");
    c.width = c.height = 32;
    var g = c.getContext("2d");
    var rg = g.createRadialGradient(16, 16, 0, 16, 16, 16);
    rg.addColorStop(0, "rgba(" + rgb + ",1)");
    rg.addColorStop(0.25, "rgba(" + rgb + ",0.5)");
    rg.addColorStop(1, "rgba(" + rgb + ",0)");
    g.fillStyle = rg;
    g.fillRect(0, 0, 32, 32);
    return c;
  }
  var GLOWS = [
    makeGlow("255,248,228"),
    makeGlow("140,235,220"),
    makeGlow("255,176,126"),
  ];

  /* ── sayyoralar va yo'ldoshlar (deterministik joylashuv) ── */
  var conf = planets.map(function (el, i) {
    var ring = i % 3;
    return {
      el: el,
      ring: ring,
      speed: ringSpeed(ring) * (0.8 + hash(i) * 0.5),
      phase: i * GOLDEN,
      moons: [],
      x: 0,
      y: 0,
      sn: 0,
    };
  });
  moons.forEach(function (el, i) {
    conf[i % conf.length].moons.push({
      el: el,
      speed: (1.6 + hash(i + 50) * 1.2) * (i % 2 ? -1 : 1),
      phase: hash(i + 99) * TAU,
    });
  });

  /* ── yulduz changi ── */
  var W = 0,
    H = 0,
    dpr = 1,
    dust = [],
    core = [];

  function buildDust() {
    var n = W < 560 ? 700 : 2400;
    dust = new Array(n);
    for (var i = 0; i < n; i++) {
      var h0 = hash(i * 3 + 1),
        h1 = hash(i * 3 + 2),
        h2 = hash(i * 3 + 3),
        h3 = hash(i * 7 + 5);
      var ring = h0 < 0.26 ? 0 : h0 < 0.6 ? 1 : 2;
      // belbog' ichida markazga yaqin zichroq (ikki hash yig'indisi ≈ qo'ng'iroqsimon)
      var spread = (h1 + h2 - 1) * 0.034;
      var loose = h3 > 0.88; // ozgina zarra belbog'lar orasida erkin suzadi
      var k = loose ? 0.13 + h1 * 0.36 : RING_K[ring] * (1 + spread * 1.6);
      dust[i] = {
        k: k,
        a0: h2 * TAU,
        spd:
          (loose ? 0.12 : Math.abs(ringSpeed(ring))) *
          (0.7 + h1 * 0.6) *
          (ringSpeed(ring) < 0 ? -1 : 1),
        yoff: (hash(i + 4000) - 0.5) * 0.022,
        size: 0.6 + Math.pow(h3, 3) * 2.1,
        c: h2 < 0.8 ? 0 : h2 < 0.91 ? 1 : 2,
        tw: 0.6 + h1 * 1.6,
        ph: h0 * TAU,
        sx: hash(i + 9000), // yig'ilishdan oldingi tarqoq joy
        sy: hash(i + 13000),
        delay: h3 * 0.45,
      };
    }
    // quyoshga spiral bo'lib tushayotgan chang
    var m = W < 560 ? 70 : 170;
    core = new Array(m);
    for (var j = 0; j < m; j++) {
      core[j] = {
        off: hash(j + 300),
        a0: hash(j + 700) * TAU,
        size: 0.7 + hash(j + 1100) * 1.3,
        c: hash(j + 1500) < 0.6 ? 2 : 0,
      };
    }
  }

  function resize() {
    W = stage.clientWidth;
    H = stage.clientHeight;
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    // keng ekranda yassi disk, telefonda (sahna deyarli kvadrat) dumaloqroq — joy bekor ketmasin
    SQUASH = clamp((H / Math.max(W, 1)) * 0.78, 0.42, 0.7);
    [backC, frontC].forEach(function (c) {
      c.width = Math.max(1, Math.round(W * dpr));
      c.height = Math.max(1, Math.round(H * dpr));
    });
    back.setTransform(dpr, 0, 0, dpr, 0, 0);
    front.setTransform(dpr, 0, 0, dpr, 0, 0);
    buildDust();
  }

  /* ── holat ── */
  var simT = 1.7, // simulyatsiya vaqti (sekinlashishi mumkin)
    slow = 1,
    assembleAt = 0, // yig'ilish boshlangan payt (0 = hali boshlanmagan)
    assemble = rm ? 1 : 0,
    tiltX = 0,
    tiltY = 0,
    tiltTX = 0,
    tiltTY = 0,
    px = -9999,
    py = -9999,
    focus = null, // ustida turilgan yoki ochilgan sayyora/yo'ldosh elementi
    focusConf = null,
    revealTimer = null,
    meteors = [],
    meteorAt = 0;

  function setFocus(el, sticky) {
    if (focus && focus !== el) focus.classList.remove("is-revealed");
    focus = el;
    focusConf = null;
    if (!el) {
      if (note) {
        note.textContent = defaultNote;
        note.classList.remove("orbit-note--revealed");
      }
      return;
    }
    el.classList.add("is-revealed");
    for (var i = 0; i < conf.length; i++) {
      if (conf[i].el === el) focusConf = conf[i];
      for (var m = 0; m < conf[i].moons.length; m++)
        if (conf[i].moons[m].el === el) focusConf = conf[i];
    }
    var name = el.getAttribute("title");
    if (name && note) {
      note.textContent = name;
      note.classList.add("orbit-note--revealed");
    }
    clearTimeout(revealTimer);
    if (sticky)
      revealTimer = setTimeout(function () {
        setFocus(null);
      }, 3200);
  }

  stage.addEventListener("click", function (e) {
    var el = e.target.closest(".orbit-planet, .orbit-moon");
    if (el) setFocus(el, true);
  });
  stage.addEventListener("pointerover", function (e) {
    var el = e.target.closest && e.target.closest(".orbit-planet, .orbit-moon");
    if (el && e.pointerType === "mouse") {
      clearTimeout(revealTimer);
      setFocus(el, false);
    }
  });
  stage.addEventListener("pointerout", function (e) {
    var el = e.target.closest && e.target.closest(".orbit-planet, .orbit-moon");
    if (el && el === focus && e.pointerType === "mouse") setFocus(null);
  });
  stage.addEventListener("pointermove", function (e) {
    var r = stage.getBoundingClientRect();
    px = e.clientX - r.left;
    py = e.clientY - r.top;
    tiltTX = clamp((px / r.width - 0.5) * 2, -1, 1);
    tiltTY = clamp((py / r.height - 0.5) * 2, -1, 1);
  });
  stage.addEventListener("pointerleave", function () {
    px = py = -9999;
    tiltTX = tiltTY = 0;
  });

  /* ── bitta kadr ── */
  function render(now, dt) {
    if (W < 50) {
      resize();
      if (W < 50) return;
    }
    back.clearRect(0, 0, W, H);
    front.clearRect(0, 0, W, H);
    back.globalCompositeOperation = front.globalCompositeOperation = "lighter";

    slow += ((focus ? 0.12 : 1) - slow) * 0.08;
    simT += dt * slow;
    tiltX += (tiltTX - tiltX) * 0.05;
    tiltY += (tiltTY - tiltY) * 0.05;
    if (assembleAt) assemble = clamp((now - assembleAt) / 2400, 0, 1);

    var cx = W / 2,
      cy = H / 2,
      squash = SQUASH + tiltY * 0.07,
      roll = tiltX * 0.09,
      rc = Math.cos(roll),
      rs = Math.sin(roll),
      t = simT,
      i,
      p,
      a,
      cs,
      sn,
      x,
      y,
      e;

    // ── quyosh atrofidagi yumshoq tuman va orbitalarning nozik izi ──
    var neb = back.createRadialGradient(cx, cy, 0, cx, cy, W * 0.3);
    neb.addColorStop(0, "rgba(255,176,126," + (0.13 * assemble).toFixed(3) + ")");
    neb.addColorStop(0.45, "rgba(140,235,220," + (0.035 * assemble).toFixed(3) + ")");
    neb.addColorStop(1, "rgba(0,0,0,0)");
    back.globalAlpha = 1;
    back.fillStyle = neb;
    back.fillRect(0, 0, W, H);
    back.strokeStyle = front.strokeStyle = "rgb(255,250,236)";
    back.lineWidth = front.lineWidth = 1;
    for (var rg = 0; rg < 3; rg++) {
      // ortdagi yarim — back, oldingi yarim — front (quyosh ustidan o'tmasin)
      back.globalAlpha = 0.05 * assemble;
      back.beginPath();
      back.ellipse(cx, cy, RING_K[rg] * W, RING_K[rg] * W * squash, roll, Math.PI, TAU);
      back.stroke();
      front.globalAlpha = 0.09 * assemble;
      front.beginPath();
      front.ellipse(cx, cy, RING_K[rg] * W, RING_K[rg] * W * squash, roll, 0, Math.PI);
      front.stroke();
    }

    // ── chang belbog'lari ──
    for (var col = 0; col < 3; col++) {
      back.fillStyle = front.fillStyle = COLS[col];
      for (i = 0; i < dust.length; i++) {
        p = dust[i];
        if (p.c !== col) continue;
        a = p.a0 + t * p.spd;
        cs = Math.cos(a);
        sn = Math.sin(a);
        var ox = cs * p.k * W,
          oy = sn * p.k * W * squash + p.yoff * W;
        x = cx + ox * rc - oy * rs;
        y = cy + ox * rs + oy * rc;
        if (assemble < 1) {
          e = ease(clamp((assemble - p.delay) / 0.55, 0, 1));
          x = p.sx * W + (x - p.sx * W) * e;
          y = p.sy * H + (y - p.sy * H) * e;
        }
        // kursor changni chetga suradi
        var dx = x - px,
          dy = y - py,
          d2 = dx * dx + dy * dy;
        if (d2 < 6400 && d2 > 0.01) {
          var d = Math.sqrt(d2),
            push = (1 - d / 80) * 26;
          x += (dx / d) * push;
          y += (dy / d) * push;
        }
        var depth = (sn + 1) / 2;
        var tw = rm ? 1 : 0.72 + 0.28 * Math.sin(now * 0.001 * p.tw + p.ph);
        var alpha = (0.3 + depth * 0.6) * tw * (0.35 + 0.65 * assemble);
        var size = p.size * (0.7 + depth * 0.55);
        var g = sn > 0 ? front : back;
        g.globalAlpha = alpha;
        if (size > 1.5)
          g.drawImage(
            GLOWS[col],
            x - size * 2.6,
            y - size * 2.6,
            size * 5.2,
            size * 5.2,
          );
        g.fillRect(x - size / 2, y - size / 2, size, size);
      }
    }

    // ── quyoshga tushayotgan spiral ──
    var sunR = W * 0.062;
    for (i = 0; i < core.length; i++) {
      p = core[i];
      var life = (p.off + t * 0.05) % 1; // 0 → tashqarida, 1 → quyoshda
      var rr = W * (0.165 - 0.115 * life);
      a = p.a0 + life * 7.5 + t * 0.2;
      sn = Math.sin(a);
      var cxo = Math.cos(a) * rr,
        cyo = sn * rr * squash;
      x = cx + cxo * rc - cyo * rs;
      y = cy + cxo * rs + cyo * rc;
      var hidden = sn < 0 && Math.abs(x - cx) < sunR && Math.abs(y - cy) < sunR; // quyosh ortida
      if (hidden) continue;
      var cg = sn > 0 ? front : back;
      cg.fillStyle = COLS[p.c];
      cg.globalAlpha = Math.sin(life * Math.PI) * 0.75 * assemble;
      cg.fillRect(x - p.size / 2, y - p.size / 2, p.size, p.size);
    }

    // ── sayyoralar, kometa dumlari, yo'ldoshlar ──
    var grow = ease(clamp((assemble - 0.25) / 0.75, 0, 1)); // quyoshdan chiqib o'z yo'liga boradi
    for (i = 0; i < conf.length; i++) {
      var c = conf[i];
      a = c.phase + t * c.speed;
      cs = Math.cos(a);
      sn = Math.sin(a);
      var R = RING_K[c.ring] * W * grow;
      var pxo = cs * R,
        pyo = sn * R * squash;
      x = pxo * rc - pyo * rs;
      y = pxo * rs + pyo * rc;
      c.x = cx + x;
      c.y = cy + y;
      c.sn = sn;
      var pd = (sn + 1) / 2;
      var sc = (0.78 + pd * 0.38) * (0.3 + 0.7 * grow);
      c.el.style.transform =
        "translate(-50%, -50%) translate3d(" +
        x.toFixed(1) +
        "px," +
        y.toFixed(1) +
        "px,0) scale(" +
        sc.toFixed(3) +
        ")";
      c.el.style.zIndex = sn > 0 ? 30 : 10;
      c.el.style.opacity = ((0.62 + pd * 0.38) * grow).toFixed(3);

      // kometa dumi: o'tgan yo'li bo'ylab so'nib boruvchi nuqtalar
      if (!rm && grow > 0.6) {
        var tg = sn > 0 ? front : back;
        tg.fillStyle = COLS[c.ring === 1 ? 1 : c.ring === 2 ? 2 : 0];
        var dir = c.speed < 0 ? -1 : 1;
        for (var k = 1; k <= 18; k++) {
          var ta = a - dir * k * 0.03;
          var tx = Math.cos(ta) * R,
            ty = Math.sin(ta) * R * squash;
          var f = 1 - k / 19;
          tg.globalAlpha = f * f * 0.55;
          var ts = 0.8 + f * 2.4;
          tg.fillRect(
            cx + tx * rc - ty * rs - ts / 2,
            cy + tx * rs + ty * rc - ts / 2,
            ts,
            ts,
          );
        }
      }

      for (var m = 0; m < c.moons.length; m++) {
        var mo = c.moons[m];
        var ma = mo.phase + t * mo.speed;
        var mr = RING_K[0] * W * 0.29;
        var mx = x + Math.cos(ma) * mr,
          my = y + Math.sin(ma) * mr * squash;
        mo.el.style.transform =
          "translate(-50%, -50%) translate3d(" +
          mx.toFixed(1) +
          "px," +
          my.toFixed(1) +
          "px,0) scale(" +
          (sc * 0.9).toFixed(3) +
          ")";
        mo.el.style.zIndex = Math.sin(ma) > 0 ? 31 : 9;
        mo.el.style.opacity = ((0.55 + pd * 0.45) * grow).toFixed(3);
      }
    }

    // ── tanlangan mehmonga quyoshdan yulduzli chiziq ──
    if (focusConf) {
      front.fillStyle = COLS[2];
      for (var s = 1; s < 26; s++) {
        var q = s / 26;
        front.globalAlpha =
          0.25 + 0.55 * Math.abs(Math.sin(q * Math.PI * 3 - now * 0.004));
        var ls = 1.2 + q * 1.2;
        front.fillRect(
          cx + (focusConf.x - cx) * q - ls / 2,
          cy + (focusConf.y - cy) * q - ls / 2,
          ls,
          ls,
        );
      }
    }

    // ── uchar yulduzlar ──
    if (!rm && assemble >= 1) {
      if (now > meteorAt && meteors.length < 2) {
        meteors.push({
          x: Math.random() * W * 0.8,
          y: -10,
          vx: 3 + Math.random() * 3,
          vy: 1.6 + Math.random() * 1.6,
          life: 1,
        });
        meteorAt = now + 2600 + Math.random() * 4200;
      }
      back.lineCap = "round";
      for (i = meteors.length - 1; i >= 0; i--) {
        var me = meteors[i];
        me.x += me.vx * dt * 60;
        me.y += me.vy * dt * 60;
        me.life -= dt * 0.55;
        if (me.life <= 0 || me.x > W + 40 || me.y > H + 40) {
          meteors.splice(i, 1);
          continue;
        }
        var lg = back.createLinearGradient(
          me.x,
          me.y,
          me.x - me.vx * 16,
          me.y - me.vy * 16,
        );
        lg.addColorStop(
          0,
          "rgba(255,250,236," + (0.8 * me.life).toFixed(3) + ")",
        );
        lg.addColorStop(1, "rgba(255,250,236,0)");
        back.globalAlpha = 1;
        back.strokeStyle = lg;
        back.lineWidth = 1.3;
        back.beginPath();
        back.moveTo(me.x, me.y);
        back.lineTo(me.x - me.vx * 16, me.y - me.vy * 16);
        back.stroke();
      }
    }
    back.globalAlpha = front.globalAlpha = 1;
  }

  resize();
  var resizeT;
  window.addEventListener("resize", function () {
    clearTimeout(resizeT);
    resizeT = setTimeout(resize, 150);
  });

  if (rm) {
    render(0, 0); // bitta statik, yig'ilgan kadr
    return;
  }

  var running = false;
  if ("IntersectionObserver" in window) {
    new IntersectionObserver(
      function (entries) {
        running = entries[0].isIntersecting;
        if (running && !assembleAt) assembleAt = performance.now(); // birinchi ko'rinishda yig'iladi
      },
      { rootMargin: "0px", threshold: 0.2 },
    ).observe(stage);
  } else {
    running = true;
    assembleAt = performance.now();
  }

  var last = performance.now();
  (function frame(now) {
    requestAnimationFrame(frame);
    var dt = Math.min((now - last) / 1000, 0.05);
    last = now;
    if (!running) return;
    render(now, dt);
  })(last);
})();
