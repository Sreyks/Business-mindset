/* Фон страницы 404: стеклянные складки (js/glass-fold.js) в цветах АСВТ. Без WebGL остаётся тёмно-синий градиент из css. */
(function () {
  var bg = document.querySelector(".nf-bg");
  if (!bg || !window.AsvtGlassFold) return;
  AsvtGlassFold.mount(bg, { color1: "#1d3fc4", color2: "#050a22", color3: "#6fb6ff", speed: 0.4, scale: 2.3, noise: 0.05, resolution: 1, fps: 30 });
})();
