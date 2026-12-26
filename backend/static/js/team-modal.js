/* team-modal.js — jamoa a'zosi detail modali.
   Ochilish — "Tanos" effekti (dust.js): panel changdan yig'iladi, zarralar bosilgan
   kartadan uchib chiqadi. Yopilish — teskari FLIP (panel karta o'rniga qaytadi):
   backdrop / × / Esc. Har a'zoda bitta portret; AI agentda «AI agent» nishoni
   chiqadi va tajriba yili ko'rsatilmaydi.
   prefers-reduced-motion: effektsiz, darhol ochiladi/yopiladi.
   Ma'lumot: {{ team_payload|json_script }} → faqat textContent bilan DOMga
   (XSS yo'q); linklar http(s) validatsiyadan o'tadi.
   rAF-throttle muhitida fallback'lar ochilishni kafolatlaydi (lightbox.js
   bilan bir xil qoida — memory: rAF'gagina bog'lanma). */
(function () {
  var dataEl = document.getElementById("team-data");
  var cfgEl = document.getElementById("team-modal-cfg");
  if (!dataEl) return;
  var DATA;
  try {
    DATA = JSON.parse(dataEl.textContent);
  } catch (e) {
    return;
  }
  var L = (cfgEl && cfgEl.dataset) || {};

  var OPEN_MS = 420; // yopilish (teskari FLIP) davomiyligi
  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var overlay = null;
  var lastCard = null;
  var animating = false;
  var openSeq = 0; // eskirgan yopilish callback'i yangi ochilgan modalni yopmasin

  function el(tag, cls) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    return n;
  }

  function buildOverlay() {
    var o = el("div", "tm-overlay");
    o.setAttribute("role", "dialog");
    o.setAttribute("aria-modal", "true");
    o.setAttribute("aria-labelledby", "tm-name");

    var backdrop = el("div", "tm-backdrop");
    var panel = el("div", "tm-panel");

    var head = el("div", "tm-head");
    var photo = el("div", "tm-photo");
    var img = el("img", "tm-img");
    img.alt = "";
    img.decoding = "async";
    var initials = el("span", "tm-initials");
    photo.append(img, initials);

    var who = el("div", "tm-who");
    var title = el("div", "tm-title");
    var name = el("h3", "tm-name");
    name.id = "tm-name";
    var ai = el("span", "tag tag--ai"); // AI agent belgisi (TeamMember.is_ai_agent)
    ai.textContent = L.labelAi || "AI agent";
    title.append(name, ai);
    var role = el("span", "mono-label tm-role");
    var meta = el("span", "tm-meta");
    who.append(title, role, meta);
    head.append(photo, who);

    var quote = el("p", "tm-quote");
    var bio = el("p", "tm-bio");
    var skills = el("div", "tm-skills");
    var links = el("div", "tm-links");

    var close = el("button", "tm-close");
    close.type = "button";
    close.setAttribute("aria-label", L.labelClose || "Close");
    close.innerHTML =
      '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12"/></svg>';

    panel.append(close, head, quote, bio, skills, links);
    o.append(backdrop, panel);
    document.body.appendChild(o);

    backdrop.addEventListener("click", closeModal);
    close.addEventListener("click", closeModal);

    return {
      root: o,
      panel: panel,
      img: img,
      initials: initials,
      name: name,
      ai: ai,
      role: role,
      meta: meta,
      quote: quote,
      bio: bio,
      skills: skills,
      links: links,
      close: close,
    };
  }

  function safeUrl(u) {
    return /^https?:\/\//i.test(u || "") ? u : "";
  }

  function fill(lb, m) {
    lb.name.textContent = m.name || "";
    lb.ai.hidden = !m.ai;
    lb.role.textContent = m.role || "";
    // tajriba yili faqat inson a'zoda
    lb.meta.textContent = !m.ai && m.years ? m.years + " " + (L.labelYears || "y") : "";
    lb.meta.hidden = !lb.meta.textContent;
    lb.quote.textContent = m.quote ? "“" + m.quote + "”" : "";
    lb.quote.hidden = !m.quote;
    lb.bio.textContent = m.bio || "";

    lb.skills.textContent = "";
    (m.skills || []).forEach(function (s) {
      var t = el("span", "tag");
      t.textContent = s;
      lb.skills.appendChild(t);
    });

    lb.links.textContent = "";
    [
      ["Telegram", safeUrl(m.telegram)],
      ["GitHub", safeUrl(m.github)],
      ["LinkedIn", safeUrl(m.linkedin)],
    ].forEach(function (pair) {
      if (!pair[1]) return;
      var a = el("a", "btn btn-sm tm-link");
      a.href = pair[1];
      a.target = "_blank";
      a.rel = "noopener";
      a.textContent = pair[0];
      lb.links.appendChild(a);
    });
    lb.links.hidden = !lb.links.childNodes.length;

    // Portret: kartadagi rasmning o'zi; rasm bo'lmasa — bosh harflar
    if (m.photo) {
      lb.img.src = m.photo;
      lb.img.hidden = false;
      lb.initials.hidden = true;
    } else {
      lb.img.hidden = true;
      lb.img.removeAttribute("src");
      lb.initials.hidden = false;
      lb.initials.textContent = m.initials || "";
    }
  }

  function openModal(card) {
    if (animating) return;
    var m = DATA[card.dataset.teamId];
    if (!m) return;
    lastCard = card;

    if (!overlay) overlay = buildOverlay();
    var lb = overlay;
    openSeq++;
    fill(lb, m);

    document.documentElement.classList.add("tm-open");
    lb.root.classList.add("is-visible");
    lb.panel.scrollTop = 0;
    lb.close.focus({ preventScroll: true });

    if (reduce) {
      lb.root.classList.add("is-open");
      return;
    }

    // "Tanos" ochilishi: panel o'z joyida turadi va changdan yig'iladi (dust.js)
    lb.panel.style.transition = "none";
    lb.panel.style.transform = "none";
    lb.root.classList.add("is-open");
    if (!window.XIVA_DUST) return;
    animating = true;
    var started = window.XIVA_DUST.assemble(lb.panel, {
      from: card,
      layer: lb.root,
      photo: lb.img,
      done: function () {
        animating = false;
      },
    });
    if (!started) animating = false;
  }

  function closeModal() {
    if (!overlay || !overlay.root.classList.contains("is-visible") || animating)
      return;
    var lb = overlay;
    var seq = ++openSeq;
    document.documentElement.classList.remove("tm-open");
    if (lastCard && lastCard.focus) {
      lastCard.focus({ preventScroll: true });
    }

    if (reduce || !lastCard) {
      lb.root.classList.remove("is-open", "is-visible");
      return;
    }

    var pr = lb.panel.getBoundingClientRect();
    var cr = lastCard.getBoundingClientRect();
    var sx = cr.width / pr.width,
      sy = cr.height / pr.height;
    var dx = cr.left - pr.left,
      dy = cr.top - pr.top;

    animating = true;
    lb.root.classList.remove("is-open");
    lb.panel.style.transformOrigin = "top left";
    lb.panel.style.transition =
      "transform " + OPEN_MS + "ms cubic-bezier(0.16,1,0.3,1)";
    lb.panel.style.transform =
      "translate(" + dx + "px," + dy + "px) scale(" + sx + "," + sy + ")";

    var done = function () {
      lb.root.classList.remove("is-visible");
      lb.panel.style.transition = "none";
      lb.panel.style.transform = "none";
      animating = false;
    };
    var onEnd = function (e) {
      if (e.propertyName !== "transform") return;
      lb.panel.removeEventListener("transitionend", onEnd);
      if (seq !== openSeq) return; // eskirgan — yangi ochilgan modalni yopmasin
      done();
    };
    lb.panel.addEventListener("transitionend", onEnd);
    setTimeout(function () {
      lb.panel.removeEventListener("transitionend", onEnd);
      if (seq !== openSeq) return;
      if (animating) done();
    }, OPEN_MS + 120);
  }

  // A native button already handles Enter and Space.
  document.addEventListener("click", function (e) {
    var card = e.target.closest("[data-team-id]");
    if (card && !e.target.closest("a")) {
      openModal(card);
    }
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") {
      closeModal();
      return;
    }
    if (e.key !== "Tab" || !overlay || !overlay.root.classList.contains("is-open")) return;
    var first = overlay.close;
    var last = overlay.links.lastElementChild || first;
    if ((e.shiftKey && document.activeElement === first) ||
        (!e.shiftKey && document.activeElement === last)) {
      e.preventDefault();
      (e.shiftKey ? last : first).focus();
    }
  });
})();
