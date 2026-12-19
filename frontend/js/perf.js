/* [(0) НЕ ДЛЯ МЕНЯ СЕЙЧАС — дизайн и внешний вид] */
(function () {
  var root = document.documentElement;
  var KEY = "asvt-perf";
  try { if (sessionStorage.getItem(KEY) === "low") root.setAttribute("data-perf", "low"); } catch (e) {  }
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) root.setAttribute("data-perf", "low");

  function sample(done) {
    var frames = 0, slow = 0, last = 0, t0 = 0;
    function tick(t) {
      if (document.hidden) { requestAnimationFrame(tick); return; }
      if (!t0) t0 = t;
      if (last) { frames++; if (t - last > 34) slow++; }
      last = t;
      if (t - t0 < 2500) requestAnimationFrame(tick); else done(frames, slow, (t - t0) / Math.max(frames, 1));
    }
    requestAnimationFrame(tick);
  }

  function check() {
    if (root.getAttribute("data-perf") === "low") return;
    sample(function (frames, slow, avg) {
      if (frames > 20 && (slow / frames > 0.33 || avg > 28)) {
        root.setAttribute("data-perf", "low");
        try { sessionStorage.setItem(KEY, "low"); } catch (e) {  }
        document.dispatchEvent(new CustomEvent("asvt-perf", { detail: "low" }));
      }
    });
  }

  addEventListener("load", function () { setTimeout(check, 1200); setTimeout(check, 60000); });
  window.ASVT_PERF = { low: function () { return root.getAttribute("data-perf") === "low"; } };
})();
