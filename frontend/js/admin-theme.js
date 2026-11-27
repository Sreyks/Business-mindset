/* Рабочее место оператора · тема. Запускается в <head> до отрисовки, чтобы страница не мигала.
   Выбор «светлая / тёмная» общий с кабинетом абонента (ключ asvt-theme в памяти браузера). Светлая — по умолчанию.
   Старые четыре «дизайна» оператора (mix / strict / contour / soft) убраны: теперь вид один, как у кабинета.
   ASVT_THEME оставлен как заглушка: на него ещё опираются иконки (js/ui.js) и кнопки выбора дизайна. */
(function () {
  "use strict";
  var theme = "";
  try { theme = localStorage.getItem("asvt-theme") || ""; } catch (e) { /* без памяти браузера — светлая */ }
  document.documentElement.dataset.theme = theme === "dark" ? "dark" : "light";
  window.ASVT_THEME = {
    designs: ["mix"], design: function () { return "mix"; }, setDesign: function () {},
    isNY: function () { return false; }, toggleSeason: function () { return false; },
  };
})();
