/* Режим «приложение»: подключается в <head> каждой страницы кабинета ДО отрисовки (обычный скрипт, не модуль).
   Если кабинет открыт как приложение (метку asvt-app ставит app.html, либо окно установленного PWA — display-mode: standalone),
   сразу, ещё до первого кадра, натягиваем БЕЛЫЙ экран со значком и крутилкой внизу — ровно такой же, как в конце входа.
   Благодаря этому между экраном входа и кабинетом нет ни белой «дыры», ни повторной анимации: значок просто стоит на месте,
   пока кабинет подгружает данные. Убирает экран js/cab/shell.js (hideLoader), когда страница нарисована. */
(function () {
  "use strict";
  var app = false;
  try { app = sessionStorage.getItem("asvt-app") === "1"; } catch (e) { /* без памяти — смотрим по режиму окна */ }
  if (!app && window.matchMedia && matchMedia("(display-mode: standalone)").matches) app = true;
  if (!app) return;

  var text = "";
  try { text = sessionStorage.getItem("asvt-ld-text") || ""; sessionStorage.removeItem("asvt-ld-text"); } catch (e) { /* не страшно */ }

  var root = document.documentElement;
  var cover = document.createElement("div");
  cover.className = "ld is-ready";
  cover.setAttribute("role", "status");
  // inline-стиль: экран работает, даже если appshell.css ещё не успел загрузиться
  cover.style.cssText = "position:fixed;inset:0;z-index:9999;background:#fff;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:24px";
  cover.innerHTML = '<div class="ld-box"><img class="ld-still" src="img/asvt-logo.svg" alt="" width="120" height="120" style="display:block;width:120px;height:120px;border-radius:34px"><span class="ld-anim" aria-hidden="true"></span></div><p class="ld-text" style="margin:0;min-height:26px;font:17px Geologica,Segoe UI,sans-serif;color:#46506b"></p><span class="ld-spin"></span>';
  cover.querySelector(".ld-text").textContent = text;
  root.appendChild(cover);

  var link = document.createElement("link");
  link.rel = "stylesheet"; link.href = "css/appshell.css?v=2";
  document.head.appendChild(link);

  // страховка: если страница по какой-то причине не убрала экран, не держим человека перед крутилкой вечно
  setTimeout(function () { if (cover.parentNode) cover.parentNode.removeChild(cover); }, 20000);
})();
