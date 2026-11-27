/* [(0) НЕ ДЛЯ МЕНЯ СЕЙЧАС — дизайн и внешний вид] */
(function () {
  var root = document.documentElement;
  var DESIGNS = ["mix", "strict", "contour", "soft"];
  var store = {
    get: function (k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set: function (k, v) { try { localStorage.setItem(k, v); } catch (e) {  } },
  };
  var params = new URLSearchParams(location.search);

  var design = params.get("design");
  if (DESIGNS.indexOf(design) < 0) design = store.get("asvt-design");
  if (DESIGNS.indexOf(design) < 0) design = "mix";
  else if (params.get("design")) store.set("asvt-design", design);
  root.setAttribute("data-design", design);
  root.setAttribute("data-theme", "light");

  var now = new Date(), m = now.getMonth() + 1, d = now.getDate();
  var festive = (m === 12 && d >= 15) || (m === 1 && d <= 15);
  var q = params.get("season");
  if (q === "ny" || q === "off") store.set("asvt-season", q);
  var season = store.get("asvt-season") || (festive ? "ny" : "off");
  if (season === "ny") root.setAttribute("data-season", "ny");

  function swapIcons() {
    var cur = root.getAttribute("data-design");
    var uses = document.querySelectorAll('use[href^="/icons/"]');
    for (var i = 0; i < uses.length; i++) {
      var h = uses[i].getAttribute("href");
      uses[i].setAttribute("href", h.replace(/^\/icons\/[a-z]+\.svg/, "/icons/" + cur + ".svg"));
    }
  }
  document.addEventListener("DOMContentLoaded", swapIcons);

  window.ASVT_THEME = {
    designs: DESIGNS,
    design: function () { return root.getAttribute("data-design"); },
    setDesign: function (name) {
      if (DESIGNS.indexOf(name) < 0) return;
      root.setAttribute("data-design", name); store.set("asvt-design", name);
      swapIcons();
      document.dispatchEvent(new CustomEvent("asvt-design", { detail: name }));
    },
    toggleSeason: function () {
      var on = root.getAttribute("data-season") !== "ny";
      if (on) root.setAttribute("data-season", "ny"); else root.removeAttribute("data-season");
      store.set("asvt-season", on ? "ny" : "off");
      document.dispatchEvent(new CustomEvent("asvt-season", { detail: on }));
      return on;
    },
    isNY: function () { return root.getAttribute("data-season") === "ny"; },
    swapIcons: swapIcons,
  };
})();
