/* dust.js — "Tanos" effekti, faqat ochilish uchun: element changdan yig'iladi.
   Ikki qatlam: (1) elementning o'ziga CSS niqob — chapdan o'ngga "qotish" to'lqini va uning
   oldida quyuqlashib boradigan donador qoldiq; (2) ustidagi bitta canvas'da zarralar — har biri
   to'lqin yetib kelishiga ulgurib o'z joyiga qo'nadi.
   (SVG filtr sinab ko'rilgan: katta elementda sekundiga 5–8 kadr berdi — shuning uchun niqob.)

   Ishlatilishi:
     XIVA_DUST.assemble(el, { from, layer, photo, duration, done }) → boshlangan bo'lsa true
       from   — zarralar shu elementning ichidan uchib chiqadi (bo'lmasa — o'ng-yuqoridan, shamoldek)
       layer  — canvas qo'shiladigan element (sukut: body)
       photo  — <img>: uning ustiga qo'nadigan zarralar rasm rangida bo'ladi
     Sahifa ochilganda [data-dust-in] elementi o'zi yig'iladi (partials/dust_in_head.html).
   prefers-reduced-motion yoki element ekranda bo'lmasa — effektsiz (false qaytaradi).
   rAF bo'g'ilgan muhitda (yashirin tab) ham taymer holatni to'g'ri yakunlaydi. */
(function () {
  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var COLS = [
    "rgb(244,238,222)",
    "rgb(196,190,176)",
    "rgb(140,235,220)",
    "rgb(233,148,106)",
  ];
  var GRAIN_STEPS = 10,
    GRAIN_SIZE = 96,
    BAND = 22; // to'lqin old chizig'ining kengligi (% da)
  var tiles = null;

  function rnd(i) {
    var x = Math.sin(i * 127.1 + 311.7) * 43758.5453;
    return x - Math.floor(x);
  }
  function clamp01(v) {
    return v < 0 ? 0 : v > 1 ? 1 : v;
  }

  // Bir marta: donador niqob plitkalari (0 — zich ... oxirgisi — siyrak)
  function grainTiles() {
    var noise = new Uint8Array(GRAIN_SIZE * GRAIN_SIZE),
      i;
    for (i = 0; i < noise.length; i++)
      noise[i] = Math.floor(rnd(i * 1.7 + 3) * 256);
    var c = document.createElement("canvas");
    c.width = c.height = GRAIN_SIZE;
    var g = c.getContext("2d");
    var out = [];
    for (var k = 0; k < GRAIN_STEPS; k++) {
      var cut = ((k + 1) / (GRAIN_STEPS + 1)) * 256;
      var img = g.createImageData(GRAIN_SIZE, GRAIN_SIZE);
      for (i = 0; i < noise.length; i++)
        img.data[i * 4 + 3] = noise[i] > cut ? 255 : 0;
      g.putImageData(img, 0, 0);
      out.push("url(" + c.toDataURL("image/png") + ")");
    }
    return out;
  }

  function setMask(el, image, size, repeat) {
    ["-webkit-mask-image", "mask-image"].forEach(function (prop) {
      el.style.setProperty(prop, image);
    });
    ["-webkit-mask-size", "mask-size"].forEach(function (prop) {
      el.style.setProperty(prop, size);
    });
    ["-webkit-mask-repeat", "mask-repeat"].forEach(function (prop) {
      el.style.setProperty(prop, repeat);
    });
  }
  function clearMask(el) {
    [
      "-webkit-mask-image",
      "mask-image",
      "-webkit-mask-size",
      "mask-size",
      "-webkit-mask-repeat",
      "mask-repeat",
    ].forEach(function (prop) {
      el.style.removeProperty(prop);
    });
  }

  /* p: 1 — to'liq chang (hech narsa ko'rinmaydi), 0 — butun element.
     Niqob = to'lqin ortidagi butun qism ∪ oldidagi donador qoldiq (vaqt o'tgan sari quyuqlashadi). */
  function setDust(el, p) {
    if (p <= 0.001) {
      clearMask(el);
      return;
    }
    var front = (-0.25 + (1 - p) * 1.5) * 100;
    var wave =
      "linear-gradient(to right, black " +
      (front - BAND).toFixed(1) +
      "%, transparent " +
      front.toFixed(1) +
      "%)";
    var step = Math.floor(p * GRAIN_STEPS);
    if (step >= GRAIN_STEPS) setMask(el, wave, "100% 100%", "no-repeat");
    else
      setMask(
        el,
        wave + ", " + tiles[step],
        "100% 100%, " + GRAIN_SIZE + "px " + GRAIN_SIZE + "px",
        "no-repeat, repeat",
      );
  }
  // Vaqt (0..1) → p: tez boshlanib yumshoq qotadi
  function dustAt(t) {
    return Math.pow(1 - t, 2.2);
  }
  // To'lqin x (0..1) nuqtaga qachon yetadi (vaqt, 0..1) — zarralar shu bilan sinxron qo'nadi
  function waveTime(x) {
    return 1 - Math.pow(1 - clamp01((x + 0.25) / 1.5), 1 / 2.2);
  }

  /* Zarralar qo'nadigan joylar. Fonli element (modal paneli) — butun yuzasi; shaffof konteyner
     (sahifa tepasi) — faqat ichidagi matn satrlari va rasmlar, bo'sh joyga chang qo'nmasin. */
  function landingSpots(target, pr) {
    var bg = getComputedStyle(target).backgroundColor;
    if (bg && bg !== "transparent" && !/,\s*0\)$/.test(bg)) return [pr];
    var out = [];
    function add(r) {
      if (r.width > 2 && r.height > 2) out.push(r);
    }
    var walker = document.createTreeWalker(target, NodeFilter.SHOW_TEXT);
    var range = document.createRange(),
      node;
    while ((node = walker.nextNode())) {
      if (!node.nodeValue.trim()) continue;
      range.selectNodeContents(node);
      Array.prototype.forEach.call(range.getClientRects(), add);
    }
    Array.prototype.forEach.call(
      target.querySelectorAll("img, svg"),
      function (m) {
        add(m.getBoundingClientRect());
      },
    );
    return out.length ? out : [pr];
  }

  // Rasmning ranglari (12×12 to'r); o'qib bo'lmasa — null
  function photoColors(img) {
    if (!img || img.hidden || !img.complete || !img.naturalWidth) return null;
    try {
      var c = document.createElement("canvas");
      c.width = c.height = 12;
      var g = c.getContext("2d");
      g.drawImage(img, 0, 0, 12, 12);
      var d = g.getImageData(0, 0, 12, 12).data,
        out = [];
      for (var i = 0; i < d.length; i += 4)
        out.push("rgb(" + d[i] + "," + d[i + 1] + "," + d[i + 2] + ")");
      return out;
    } catch (e) {
      return null;
    }
  }

  function assemble(target, opts) {
    opts = opts || {};
    if (reduce || !target) return false;
    var W = window.innerWidth,
      H = window.innerHeight;
    var pr = target.getBoundingClientRect();
    if (!pr.width || !pr.height || pr.bottom < 0 || pr.top > H) return false;
    if (!tiles) tiles = grainTiles();

    var ms = opts.duration || 950;
    var canvas = document.createElement("canvas");
    canvas.className = "dust-layer";
    canvas.setAttribute("aria-hidden", "true");
    var dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(W * dpr);
    canvas.height = Math.round(H * dpr);
    var ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    (opts.layer || document.body).appendChild(canvas);

    var spots = landingSpots(target, pr);
    var total = 0,
      i;
    for (i = 0; i < spots.length; i++)
      total += spots[i].width * spots[i].height;
    var fr = opts.from ? opts.from.getBoundingClientRect() : null;
    var tones = photoColors(opts.photo);
    var ph = tones ? opts.photo.getBoundingClientRect() : null;

    var n = W < 560 ? 420 : 900;
    var parts = new Array(n);
    for (i = 0; i < n; i++) {
      var r1 = rnd(i * 7 + 1),
        r2 = rnd(i * 7 + 2),
        r3 = rnd(i * 7 + 3),
        r4 = rnd(i * 7 + 4),
        r5 = rnd(i * 7 + 5),
        r6 = rnd(i * 7 + 6);
      // qo'nish joyi: yuzasiga mutanosib tanlangan quti ichidagi nuqta
      var pick = r1 * total,
        s = 0;
      while (s < spots.length - 1 && pick > spots[s].width * spots[s].height) {
        pick -= spots[s].width * spots[s].height;
        s++;
      }
      var tx = spots[s].left + r2 * spots[s].width,
        ty = spots[s].top + r3 * spots[s].height;
      var col = COLS[r6 < 0.5 ? 0 : r6 < 0.78 ? 1 : r6 < 0.9 ? 2 : 3];
      if (
        ph &&
        tx >= ph.left &&
        tx <= ph.right &&
        ty >= ph.top &&
        ty <= ph.bottom
      ) {
        var cx = Math.min(11, Math.floor(((tx - ph.left) / ph.width) * 12)),
          cy = Math.min(11, Math.floor(((ty - ph.top) / ph.height) * 12));
        col = tones[cy * 12 + cx];
      }
      var hit = waveTime((tx - pr.left) / pr.width); // to'lqin shu joyga yetadigan payt
      parts[i] = {
        tx: tx,
        ty: ty,
        sx: fr ? fr.left + r4 * fr.width : tx + 90 + r4 * 260,
        sy: fr ? fr.top + r5 * fr.height : ty - 30 - r5 * 170,
        from: Math.max(0, hit - 0.42 - r5 * 0.1),
        to: Math.max(0.12, hit),
        swirl: (r4 - 0.5) * 70,
        size: 0.8 + r6 * 1.9,
        col: col,
      };
    }

    setDust(target, 1);
    var start = performance.now(),
      finished = false;
    function finish() {
      if (finished) return;
      finished = true;
      clearMask(target);
      canvas.remove();
      if (opts.done) opts.done();
    }
    function frame(now) {
      if (finished) return;
      var t = Math.min(1, (now - start) / ms);
      setDust(target, dustAt(t));

      ctx.clearRect(0, 0, W, H);
      for (var i = 0; i < n; i++) {
        var q = parts[i];
        if (t < q.from) continue;
        var u = clamp01((t - q.from) / Math.max(0.001, q.to - q.from));
        var alpha = Math.min(1, u * 5) * (1 - Math.pow(u, 5)); // yetib borganda elementga "singadi"
        if (alpha <= 0.01) continue;
        var e = 1 - Math.pow(1 - u, 3);
        var x = q.sx + (q.tx - q.sx) * e + Math.sin(u * Math.PI) * q.swirl,
          y = q.sy + (q.ty - q.sy) * e - Math.sin(u * Math.PI) * 26;
        ctx.globalAlpha = alpha;
        ctx.fillStyle = q.col;
        ctx.fillRect(x - q.size / 2, y - q.size / 2, q.size, q.size);
      }
      ctx.globalAlpha = 1;

      if (t < 1) requestAnimationFrame(frame);
      else finish();
    }
    requestAnimationFrame(frame);
    setTimeout(finish, ms + 300);
    return true;
  }

  window.XIVA_DUST = { assemble: assemble };

  // Sahifa ochilishi: [data-dust-in] (blog va loyiha sahifasining tepasi) changdan yig'iladi.
  // Avval niqob qo'yiladi, keyin "dust-pending" olinadi — element oldindan miltillab ko'rinmaydi.
  var hero = document.querySelector("[data-dust-in]");
  if (hero) assemble(hero, { duration: 1100 });
  document.documentElement.classList.remove("dust-pending");
})();
