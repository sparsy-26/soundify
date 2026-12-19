// Soundify — lecteur accessible et copie du lien. Aucune dépendance.
(function () {
  "use strict";
  function fmt(s) { return s.toFixed(1).replace(".", ",") + " s"; }

  document.querySelectorAll("[data-player]").forEach(function (root) {
    var audio = root.querySelector("[data-audio]");
    var btn = root.querySelector("[data-play]");
    var icon = root.querySelector("[data-icon]");
    var seek = root.querySelector("[data-seek]");
    var bar = root.querySelector(".progress");
    var title = btn.getAttribute("aria-label").replace(/^Lire /, "");
    var vb = root.querySelector("svg.wave").viewBox.baseVal.width;

    function update() {
      var d = audio.duration || parseFloat(seek.getAttribute("aria-valuemax")) || 1;
      var t = audio.currentTime || 0;
      bar.setAttribute("width", String(Math.min(1, t / d) * vb));
      seek.setAttribute("aria-valuenow", t.toFixed(1));
      seek.setAttribute("aria-valuetext", fmt(t) + " sur " + fmt(d));
    }
    function toggle() {
      if (audio.paused) { audio.play().catch(function () { var e = root.parentNode.querySelector("[data-error]"); if (e) e.textContent = "Lecture impossible dans ce navigateur. Utilisez le lien de téléchargement."; }); } else { audio.pause(); }
    }
    function jump(delta) {
      var d = audio.duration || parseFloat(seek.getAttribute("aria-valuemax")) || 0;
      audio.currentTime = Math.max(0, Math.min(d, (audio.currentTime || 0) + delta));
      update();
    }
    audio.addEventListener("play", function () { icon.textContent = "❚❚"; btn.setAttribute("aria-label", "Pause " + title); });
    audio.addEventListener("pause", function () { icon.textContent = "▶"; btn.setAttribute("aria-label", "Lire " + title); });
    audio.addEventListener("ended", function () { audio.currentTime = 0; update(); });
    audio.addEventListener("timeupdate", update);
    btn.addEventListener("click", toggle);
    seek.addEventListener("click", function (e) {
      var r = seek.getBoundingClientRect();
      if (audio.duration) { audio.currentTime = ((e.clientX - r.left) / r.width) * audio.duration; update(); }
    });
    seek.addEventListener("keydown", function (e) {
      var step = Math.max(0.5, (audio.duration || 5) / 10);
      if (e.key === "ArrowRight" || e.key === "ArrowUp") { jump(step); e.preventDefault(); }
      else if (e.key === "ArrowLeft" || e.key === "ArrowDown") { jump(-step); e.preventDefault(); }
      else if (e.key === "Home") { audio.currentTime = 0; update(); e.preventDefault(); }
      else if (e.key === "End") { jump(1e9); e.preventDefault(); }
      else if (e.key === "PageUp") { jump(step * 2); e.preventDefault(); }
      else if (e.key === "PageDown") { jump(-step * 2); e.preventDefault(); }
    });
  });

  // Recherche côté navigateur (site statique) : filtre les cartes selon ?q=
  var cards = document.querySelectorAll("[data-search]");
  if (cards.length) {
    var params = new URLSearchParams(window.location.search);
    var q = (params.get("q") || "").trim();
    var input = document.getElementById("q");
    if (input) input.value = q;
    if (q) {
      var norm = function (t) { return t.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, ""); };
      var words = norm(q).split(/\s+/).filter(Boolean);
      var shown = 0;
      cards.forEach(function (c) {
        var hay = norm(c.getAttribute("data-search"));
        var ok = words.every(function (w) { return hay.indexOf(w) !== -1; });
        c.hidden = !ok; if (ok) shown++;
      });
      var h = document.querySelector("[data-heading]"), lead = document.querySelector("[data-lead]"), empty = document.querySelector("[data-empty]");
      if (h) h.textContent = "Résultats pour « " + q + " »";
      if (lead) lead.textContent = shown + (shown > 1 ? " sons trouvés" : " son trouvé");
      if (empty) empty.hidden = shown !== 0;
      document.title = "« " + q + " » — Soundify";
    }
  }

  document.querySelectorAll("[data-copy]").forEach(function (b) {
    b.addEventListener("click", function () {
      var input = document.querySelector(b.getAttribute("data-copy"));
      var status = document.querySelector("[data-copied]");
      function done(ok) { if (status) status.textContent = ok ? "Lien copié." : "Copie impossible : sélectionnez le lien et copiez-le."; }
      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(input.value).then(function () { done(true); }, function () { input.select(); done(false); });
      } else { input.select(); try { done(document.execCommand("copy")); } catch (e) { done(false); } }
    });
  });
})();
