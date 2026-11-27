/* Приложение АСВТ · экран загрузки. Белый фон, значок АСВТ по центру, внизу крутилка.
   Анимация значка («стекло проявляет знак») — та же, что слева сверху на главной странице гостя. Играет ОДИН раз, потом значок
   остаётся на месте и стоит, пока идёт загрузка. Повторно анимацию не запускаем: раньше при входе она «откатывалась» заново
   на мгновение — это и было видимое глазу «лагание».
   Один и тот же экран (элемент .ld) используют: заставка и вход (js/app.js), а в кабинете — js/app-mode.js, который ставит его
   ещё до первого кадра; здесь мы его находим и убираем. Анимацию рисует js/glass-logo.js (WebGL); если видеокарта её не тянет или
   включено «уменьшить движение» — значок просто стоит и крутилка идёт: приложение работает так же, только тише. */

const SCRIPT = "js/glass-logo.js?v=9";
const STYLE = "css/appshell.css?v=2";
const MARKUP = '<div class="ld-box"><img class="ld-still" src="img/asvt-logo.svg" alt="" width="120" height="120"><span class="ld-anim" aria-hidden="true"></span></div>' +
  '<p class="ld-text"></p><span class="ld-spin"></span>';
let scriptPromise = null;

/** Подключить стили приложения (если страница их ещё не знает). */
export function ensureStyle() {
  if ([...document.styleSheets].some((s) => (s.href || "").includes("css/appshell.css"))) return;
  if (document.querySelector("link[data-app-css]")) return;
  const link = document.createElement("link");
  link.rel = "stylesheet"; link.href = STYLE; link.dataset.appCss = "1";
  document.head.append(link);
}

/** Загрузить скрипт анимации один раз. Всегда завершается (даже при ошибке) — тогда просто без анимации. */
export function loadGlass() {
  if (window.AsvtGlassLogo) return Promise.resolve(true);
  if (!scriptPromise) scriptPromise = new Promise((resolve) => {
    const s = document.createElement("script");
    s.src = SCRIPT; s.async = true;
    s.onload = () => resolve(!!window.AsvtGlassLogo);
    s.onerror = () => resolve(false);
    document.head.append(s);
  });
  return scriptPromise;
}

export const calm = () => !!(window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches);

/** Проиграть анимацию значка в «держателе» holder ОДИН раз. Обещание done выполняется, когда она закончилась
 *  (или сразу, если показать её нельзя). */
export async function playLogo(holder) {
  const ok = !calm() && (await loadGlass());
  if (!ok) return { done: Promise.resolve(), stop() {}, played: false };
  let finish;
  const done = new Promise((r) => { finish = r; });
  let engine = null;
  try { engine = window.AsvtGlassLogo.mount(holder, { transparent: true, loop: false, onDone: () => finish() }); } catch { engine = null; }
  if (!engine) return { done: Promise.resolve(), stop() {}, played: false };
  const safety = setTimeout(finish, 7000);                       // на случай, если «готово» не придёт
  return {
    done, played: true,
    stop() { clearTimeout(safety); try { if (engine.dispose) engine.dispose(); } catch { /* уже убрано */ } holder.replaceChildren(); },
  };
}

const box = () => document.querySelector(".ld:not(.is-out)");

/** Показать экран загрузки. text — надпись под значком (не задан — оставить как есть).
 *  animate: true — сыграть анимацию значка один раз (обещание выполнится, когда она закончилась и значок встал на место). */
export async function showLoader(text, { animate = false } = {}) {
  ensureStyle();
  let el = box();
  if (!el) {
    el = document.createElement("div");
    el.className = "ld";
    el.setAttribute("role", "status");
    el.innerHTML = MARKUP;                                       // наша постоянная разметка, не данные с сервера
    (document.body || document.documentElement).append(el);
  }
  if (text != null) el.querySelector(".ld-text").textContent = text;
  if (!animate || el.dataset.played || calm()) { el.classList.add("is-ready"); return; }
  el.dataset.played = "1";
  el.classList.remove("is-ready");
  el.classList.add("is-playing");                                // значок пока спрятан — холст рисует его проявление
  const p = await playLogo(el.querySelector(".ld-anim"));
  el._player = p;
  if (!el.isConnected || el.classList.contains("is-out")) { p.stop(); return; }   // пока грузили анимацию, экран уже убрали
  await p.done;
  if (!el.isConnected || el.classList.contains("is-out")) { p.stop(); return; }
  el.classList.remove("is-playing");                             // значок встал на место и остаётся
  el.classList.add("is-ready");                                  // и внизу появилась крутилка
  setTimeout(() => { if (el._player === p) p.stop(); }, 600);    // холст уже не нужен (под ним значок), убираем после проявления
}

/** Плавно убрать экран загрузки. */
export function hideLoader() {
  const el = box();
  if (!el) return;
  const p = el._player;
  el.classList.add("is-out");
  setTimeout(() => { if (p) p.stop(); el.remove(); }, 380);
}
