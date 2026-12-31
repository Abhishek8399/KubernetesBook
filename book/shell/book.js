(function () {
  "use strict";
  var root = document.documentElement;
  var store = {
    get: function (k) { try { return window.localStorage.getItem(k); } catch (e) { return null; } },
    set: function (k, v) { try { window.localStorage.setItem(k, v); } catch (e) { /* storage unavailable */ } }
  };

  /* ---- theme: system -> light -> dark ---- */
  var order = ["system", "light", "dark"];
  function applyTheme(t) {
    if (t === "light" || t === "dark") root.setAttribute("data-theme", t); else root.removeAttribute("data-theme");
    var label = t === "system" ? "Theme: auto" : t === "light" ? "Theme: light" : "Theme: dark";
    document.querySelectorAll("[data-theme-toggle]").forEach(function (b) { b.textContent = label; });
  }
  var theme = store.get("codex-theme") || "system";
  applyTheme(theme);
  document.querySelectorAll("[data-theme-toggle]").forEach(function (b) {
    b.addEventListener("click", function () {
      theme = order[(order.indexOf(theme) + 1) % order.length];
      store.set("codex-theme", theme);
      applyTheme(theme);
    });
  });

  /* ---- mobile rail ---- */
  var rail = document.getElementById("rail");
  var menu = document.getElementById("menu");
  function setRail(open) {
    if (!rail) return;
    rail.classList.toggle("open", open);
    if (open && filter) filter.focus();
    if (menu) menu.setAttribute("aria-expanded", open ? "true" : "false");
  }
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && rail.classList.contains("open")) {
      setRail(false);
      menu.focus();
    }
  });
  if (menu) menu.addEventListener("click", function () { setRail(!rail.classList.contains("open")); });
  var closeBtn = document.getElementById("rail-close");
  if (closeBtn) closeBtn.addEventListener("click", function () { setRail(false); });
  if (rail) rail.addEventListener("click", function (e) {
    if (e.target.closest("a") && window.matchMedia("(max-width: 1080px)").matches) setRail(false);
  });

  /* ---- filter ---- */
  var filter = document.getElementById("rail-filter");
  if (filter && rail) {
    filter.addEventListener("input", function () {
      var q = filter.value.trim().toLowerCase();
      rail.classList.toggle("filtering", q.length > 0);
      rail.querySelectorAll(".rail-ch").forEach(function (li) {
        if (!q) { li.classList.remove("hide"); li.querySelectorAll(".rail-secs a").forEach(function (a) { a.classList.remove("hide"); }); return; }
        var own = (li.firstElementChild.textContent || "").toLowerCase().indexOf(q) >= 0;
        var any = false;
        li.querySelectorAll(".rail-secs a").forEach(function (a) {
          var hit = own || a.textContent.toLowerCase().indexOf(q) >= 0;
          a.classList.toggle("hide", !hit);
          any = any || hit;
        });
        li.classList.toggle("hide", !(own || any));
      });
      rail.querySelectorAll(".rail-part").forEach(function (p) {
        var visible = p.querySelector(".rail-ch:not(.hide)");
        p.classList.toggle("hide", !visible);
      });
    });
  }

  /* ---- active chapter + section tracking ---- */
  var chapters = Array.prototype.slice.call(document.querySelectorAll("article.chapter"));
  var railItems = {};
  if (rail) rail.querySelectorAll(".rail-ch[data-target]").forEach(function (li) { railItems[li.getAttribute("data-target")] = li; });
  var progress = document.getElementById("progress");
  var ticking = false;
  function onScroll() {
    ticking = false;
    var y = window.scrollY || window.pageYOffset;
    var h = document.documentElement.scrollHeight - window.innerHeight;
    if (progress) progress.style.width = (h > 0 ? Math.min(100, (y / h) * 100) : 0) + "%";
    var current = null;
    for (var i = 0; i < chapters.length; i++) {
      if (chapters[i].getBoundingClientRect().top <= 120) current = chapters[i]; else break;
    }
    Object.keys(railItems).forEach(function (k) { railItems[k].classList.toggle("active", !!current && current.id === k); });
    if (current && railItems[current.id]) {
      var heads = current.querySelectorAll(".ch-body > h2[id]");
      var on = null;
      for (var j = 0; j < heads.length; j++) { if (heads[j].getBoundingClientRect().top <= 140) on = heads[j].id; else break; }
      railItems[current.id].querySelectorAll(".rail-secs a").forEach(function (a) { a.classList.toggle("on", a.getAttribute("href") === "#" + on); });
    }
  }
  window.addEventListener("scroll", function () { if (!ticking) { ticking = true; window.requestAnimationFrame(onScroll); } }, { passive: true });
  onScroll();

  // Let small screens see the whole route first, then pan through the labels.
  document.querySelectorAll(".fig-frame").forEach(function (frame) {
    var zoom = document.createElement("button");
    zoom.type = "button";
    zoom.className = "btn fig-zoom";
    zoom.textContent = "Enlarge diagram";
    zoom.setAttribute("aria-pressed", "false");
    zoom.addEventListener("click", function () {
      var large = frame.classList.toggle("enlarged");
      zoom.setAttribute("aria-pressed", String(large));
      zoom.textContent = large ? "Fit diagram" : "Enlarge diagram";
      frame.scrollLeft = 0;
    });
    frame.after(zoom);
  });

  /* ---- copy buttons ---- */
  document.addEventListener("click", function (e) {
    var btn = e.target.closest(".copy");
    if (!btn) return;
    var pre = btn.closest(".codeblock").querySelector("pre");
    var text = pre.innerText;
    if (pre.classList.contains("term")) {
      var cmds = text.split("\n").filter(function (l) { return l.indexOf("$ ") === 0; }).map(function (l) { return l.slice(2); });
      if (cmds.length) text = cmds.join("\n");
    }
    function done(ok) { btn.textContent = ok ? "Copied" : "Select and copy"; setTimeout(function () { btn.textContent = "Copy"; }, 1600); }
    function fallback() {
      var r = document.createRange(); r.selectNodeContents(pre);
      var s = window.getSelection(); s.removeAllRanges(); s.addRange(r); done(false);
    }
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(function () { done(true); }, fallback);
      else fallback();
    } catch (err) { fallback(); }
  });
})();
