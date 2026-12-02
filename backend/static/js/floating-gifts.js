/* floating-gifts.js — a blog post's animated Telegram gifts (Post.floating_gifts) drifting behind the text.
   Each .gift-sky__item names a Lottie file; lottie-web (blog/vendor, canvas renderer) draws it.

   The gifts take turns, the way Telegram itself shows them: a gift plays its own animation once and
   then rests on its first frame while the next one wakes; at most ALIVE of them move at a time, and only
   ONE frame of one gift is drawn per screen frame. Drawing a gift costs 1–11 ms (measured, 2026-11-30:
   eight of them playing at once took 400+ ms of every second and halved the page's frame rate), so this
   is what keeps scrolling smooth. A gift that is slow to draw gets fewer frames, and one that proves far too slow on this
   device stops and stays still. Nothing runs while the tab is hidden; with prefers-reduced-motion every gift stays on its first
   frame. The constant slow drifting is CSS (.gift-sky__item) and costs nothing here. */
(function () {
  var sky = document.getElementById("gift-sky");
  if (!sky || !window.lottie) return;

  var FPS = 30; // of a gift that is playing
  var ALIVE = window.innerWidth > 900 ? 2 : 1; // gifts playing at the same time
  var PAUSE = 500; // ms between one gift waking and the next
  var TOO_SLOW = 25; // ms a frame, once it has warmed up: slower than this and the gift stays still
  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var gifts = []; // in the order they loaded
  var alive = [];
  var next = 0;
  var wakeAt = 0;
  var raf = 0;

  function wake(now) {
    for (var tried = 0; tried < gifts.length; tried++) {
      var g = gifts[next++ % gifts.length];
      if (g.still || alive.indexOf(g) !== -1) continue;
      g.start = now;
      g.drawn = 0;
      alive.push(g);
      wakeAt = now + PAUSE;
      return;
    }
  }

  function tick(now) {
    raf = requestAnimationFrame(tick);
    if (alive.length < ALIVE && now >= wakeAt) wake(now);
    if (!alive.length) return;
    // one gift per screen frame: the one that has waited longest
    var g = alive[0];
    for (var i = 1; i < alive.length; i++)
      if (alive[i].drawn < g.drawn) g = alive[i];
    // a gift that is slow to draw gets fewer frames, so it never takes more than a quarter of the time
    if (now - g.drawn < Math.max(1000 / FPS, g.cost * 4)) return;
    var frame = ((now - g.start) / 1000) * g.fps;
    var over = frame >= g.frames - 1;
    var before = performance.now();
    g.anim.goToAndStop(over ? 0 : frame, true);
    var cost = performance.now() - before;
    g.drawn = now;
    g.count++;
    if (g.count > 2) g.cost = g.cost ? g.cost * 0.8 + cost * 0.2 : cost; // the first frames pay for warming up
    if (g.count > 8 && g.cost > TOO_SLOW && !over) {
      g.still = true;
      g.anim.goToAndStop(0, true);
    }
    if (over || g.still) alive.splice(alive.indexOf(g), 1);
  }
  function run() {
    if (!raf && !reduce && gifts.length && !document.hidden)
      raf = requestAnimationFrame(tick);
  }
  function pause() {
    cancelAnimationFrame(raf);
    raf = 0;
  }

  function loadGift(el) {
    fetch(el.dataset.giftSrc)
      .then(function (response) {
        if (!response.ok) throw new Error(response.status);
        return response.json();
      })
      .then(function (data) {
        var anim = window.lottie.loadAnimation({
          container: el,
          renderer: "canvas",
          loop: false,
          autoplay: false,
          animationData: data,
          rendererSettings: {
            clearCanvas: true,
            dpr: Math.min(window.devicePixelRatio || 1, 2),
          },
        });
        anim.goToAndStop(0, true);
        gifts.push({
          anim: anim,
          fps: data.fr,
          frames: data.op - data.ip,
          start: 0,
          drawn: 0,
          cost: 0,
          count: 0,
          still: false,
        });
        el.classList.add("is-ready");
        run();
      })
      .catch(function () {
        el.remove(); // a gift that cannot load leaves no empty box
      });
  }
  function loadGifts() {
    Array.prototype.forEach.call(
      sky.querySelectorAll("[data-gift-src]"),
      loadGift,
    );
  }

  // The gifts are decoration, so they wait for the post's cover (the page preloads it): on a slow phone
  // connection their ~340 KB were taking the bandwidth the cover needed. Asking for the same URL again
  // costs nothing - the browser hands back the download already under way. No cover, or it failed: load now.
  var cover = document.querySelector('link[rel="preload"][as="image"]');
  if (cover) {
    var probe = new Image();
    probe.onload = probe.onerror = loadGifts;
    probe.src = cover.href;
  } else {
    loadGifts();
  }

  document.addEventListener("visibilitychange", function () {
    if (document.hidden) pause();
    else run();
  });
  window.addEventListener("resize", function () {
    gifts.forEach(function (g) {
      g.anim.resize();
    });
  });
})();
