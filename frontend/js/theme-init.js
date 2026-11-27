/* Тема кабинета (светлая / тёмная). Запускается в <head> ДО отрисовки страницы,
   чтобы не мигало: сначала ставим тему, потом браузер рисует. Выбор хранится в браузере.
   По умолчанию — СВЕТЛАЯ (системную тему компьютера не спрашиваем). */
(function () {
  "use strict";
  var theme = "";
  try { theme = localStorage.getItem("asvt-theme") || ""; } catch (e) { /* без памяти браузера — светлая */ }
  document.documentElement.dataset.theme = theme === "dark" ? "dark" : "light";
})();
