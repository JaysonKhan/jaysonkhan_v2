/* Admin: clickable motif chips under Post.star_motifs. A click adds the motif key to the
   comma-separated field or takes it out; words typed by hand ("70", "K-LAB") are left alone. */
(function () {
  "use strict";

  function tokens(input) {
    return input.value
      .split(",")
      .map(function (t) { return t.trim(); })
      .filter(Boolean);
  }

  function paint(picker, input) {
    var chosen = tokens(input).map(function (t) { return t.toLowerCase(); });
    picker.querySelectorAll("[data-motif]").forEach(function (chip) {
      var on = chosen.indexOf(chip.dataset.motif) !== -1;
      chip.setAttribute("aria-pressed", on ? "true" : "false");
      chip.style.borderColor = on ? "var(--accent, currentColor)" : "";
      chip.style.color = on ? "var(--accent, inherit)" : "";
    });
  }

  function setUp(picker) {
    var input = document.getElementById(picker.dataset.for);
    if (!input) return;
    picker.addEventListener("click", function (event) {
      var chip = event.target.closest("[data-motif]");
      if (!chip) return;
      var key = chip.dataset.motif;
      var list = tokens(input);
      var at = list.map(function (t) { return t.toLowerCase(); }).indexOf(key);
      if (at === -1) list.push(key);
      else list.splice(at, 1);
      input.value = list.join(", ");
      paint(picker, input);
    });
    input.addEventListener("input", function () { paint(picker, input); });
    paint(picker, input);
  }

  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("[data-star-motifs]").forEach(setUp);
  });
})();
