/* Кабинет: общий «скелет» всех страниц. Подключается каждой страницей кабинета (cabinet, services, payments…).
   Что делает:
     1) ОХРАНА: спрашивает у сервера карточку договора (GET /api/cabinet). Сервер узнаёт человека по cookie сессии.
        Не вошёл (ответ 401) — отправляем на страницу входа. Страница сама ничего не решает: решает сервер.
     2) ШАПКА: логотип, меню-капсула, колокольчик уведомлений, тема, «Выйти» — одна на все страницы.
     3) ОБЩИЕ МЕЛОЧИ: окно-вопрос ask(), всплывающая строка toast(), разбор ошибок oops().
   Страница зовёт boot(функция) — и получает уже загруженную карточку договора. */
import { Connect } from "../../connect/endpoints.js";
import { $, $$, h, icon } from "./dom.js";
import { initPill } from "./pill.js";

export { Connect };

/* Пункты меню. Каждый пункт — ОТДЕЛЬНАЯ страница (не прокрутка): так работает кнопка «Назад» и ссылку можно сохранить. */
const MENU = [
  { id: "overview", label: "Обзор", href: "cabinet.html", icon: "home", fx: "glow" },
  { id: "services", label: "Тарифы", href: "services.html", icon: "tariff", fx: "wave" },
  { id: "speed", label: "Скорость", href: "speed.html", icon: "speed", fx: "wave" },
  { id: "payments", label: "Платежи", href: "payments.html", icon: "wallet", fx: "pop" },
  { id: "requests", label: "Заявки", href: "requests.html", icon: "help", fx: "wave" },
  { id: "settings", label: "Настройки", href: "settings.html", icon: "user", fx: "pop" },
];
const MENU_OF = { payment: "payments", tariff: "services" };   // пополнение подсвечивает «Платежи», смена тарифа — «Тарифы»

const root = document.documentElement;
let main = $("#main");
let page = document.body.dataset.page || "";
let navEl = null, navApi = null;

/* ================= шапка ================= */
function drawHeader() {
  const current = MENU_OF[page] || page;
  const known = MENU.some((m) => m.id === current);

  // title — подсказка у мыши, когда на среднем экране остаются одни значки; --i — номер пункта для «лесенки» анимации на телефоне
  navEl = h("nav", { class: "nimbus-nav" + (known ? "" : " no-active"), "data-tone": "light", "aria-label": "Разделы кабинета", style: `--n:${MENU.length}` },
    MENU.map((m, i) => h("a", { class: "nimbus-item", href: m.href, title: m.label, style: `--i:${i}`, "data-fx": m.fx, "aria-current": m.id === current ? "page" : null },
      h("span", { class: "nv-ico" }, icon(m.icon)), h("span", { class: "nimbus-label", text: m.label }))),
    // кнопка-«бургер»: видна только на телефоне, когда меню свёрнуто в кружок (js/cab/pill.js)
    h("button", { class: "nv-burger", type: "button", "aria-label": "Открыть меню", "aria-expanded": "true", tabindex: "-1" }, icon("menu", 24)));

  const themeBtn = h("button", { class: "icon-btn", id: "theme", type: "button", onclick: toggleTheme }, icon("sun", 22, "t-sun"), icon("moon", 22, "t-moon"));
  const top = $("#top");
  top.replaceChildren(
    h("a", { class: "brand", href: "cabinet.html", "aria-label": "АСВТ — личный кабинет, на «Обзор»" },
      h("img", { src: "img/asvt-logo.svg", width: 44, height: 44, alt: "" }),
      h("span", { class: "brand-text" }, h("b", { text: "АСВТ" }), h("small", { text: "личный кабинет" }))),
    navEl,
    h("div", { class: "top-actions" },
      h("a", { class: "icon-btn", id: "bell", href: "notifications.html", "aria-label": "Уведомления" }, icon("bell", 22), h("span", { class: "n-badge", id: "bell-n", hidden: true })),
      themeBtn,
      h("button", { class: "cbtn cbtn-small", id: "exit", type: "button", "aria-label": "Выйти из кабинета", onclick: logout }, icon("exit"), h("span", { text: "Выйти" }))),
  );
  // невидимый фильтр: даёт стеклу меню лёгкое «преломление» фона (Chrome, Edge). Строка постоянная, не данные.
  const defs = document.createElement("template");
  defs.innerHTML = '<svg class="svg-defs" width="0" height="0" aria-hidden="true"><filter id="nimbus-refract" x="0" y="0" width="100%" height="100%" color-interpolation-filters="sRGB"><feTurbulence type="fractalNoise" baseFrequency="0.006 0.02" numOctaves="2" seed="7" result="noise"/><feGaussianBlur in="noise" stdDeviation="2" result="soft"/><feDisplacementMap in="SourceGraphic" in2="soft" scale="60" xChannelSelector="R" yChannelSelector="G"/></filter></svg>';
  top.append(defs.content);

  setTheme(root.dataset.theme === "dark" ? "dark" : "light");
  if (window.LiquidNav) navApi = window.LiquidNav(navEl);          // «водяная» капля под выбранным пунктом (js/liquid-nav.js)
  initPill(navEl, () => navApi);                                  // на телефоне меню сворачивается в кружок-бургер при прокрутке

  const onScroll = () => top.classList.toggle("is-scrolled", window.scrollY > 24);
  window.addEventListener("scroll", onScroll, { passive: true });
  onScroll();
}

/* ================= светлая / тёмная тема ================= */
export function setTheme(theme) {
  root.dataset.theme = theme;
  try { localStorage.setItem("asvt-theme", theme); } catch { /* браузер без памяти — просто не запомним */ }
  if (navEl) navEl.dataset.tone = theme;
  const btn = $("#theme");
  if (btn) btn.setAttribute("aria-label", theme === "dark" ? "Включить светлую тему" : "Включить тёмную тему");
  document.dispatchEvent(new CustomEvent("asvt:theme", { detail: theme }));
}
function toggleTheme() { setTheme(root.dataset.theme === "dark" ? "light" : "dark"); }

/* ================= всплывающая строка ================= */
export function toast(text, kind = "") {
  let box = $(".toasts");
  if (!box) { box = h("div", { class: "toasts", role: "status", "aria-live": "polite" }); document.body.append(box); }
  const item = h("div", { class: "toast " + kind, text });
  box.append(item);
  setTimeout(() => item.remove(), 6000);
}

/* ================= окно-вопрос =================
   ask({ title, text, yes, no }) возвращает обещание: true — человек согласился, false — отказался.
   По умолчанию выбрана безопасная кнопка «нет»; Esc и щелчок мимо окна — тоже «нет». Фокус не уходит за окно. */
export function ask({ title, text = "", yes = "Да", no = "Отмена", body = null }) {
  return new Promise((resolve) => {
    const before = document.activeElement;
    const noBtn = h("button", { class: "cbtn", type: "button", text: no });
    const yesBtn = h("button", { class: "cbtn cbtn-main", type: "button", text: yes });
    const wrap = h("div", { class: "dlg-wrap" },
      h("div", { class: "dlg gb-glass", role: "alertdialog", "aria-modal": "true", "aria-labelledby": "dlg-t", "aria-describedby": "dlg-p" },
        h("h2", { id: "dlg-t", text: title }), h("p", { id: "dlg-p", text }), body, h("div", { class: "dlg-btns" }, noBtn, yesBtn)));
    const close = (answer) => { document.removeEventListener("keydown", onKey); wrap.remove(); if (before && before.focus) before.focus(); resolve(answer); };
    const onKey = (e) => {
      if (e.key === "Escape") close(false);
      if (e.key === "Tab") {
        const f = $$("button, input, a[href]", wrap), i = f.indexOf(document.activeElement);
        e.preventDefault();
        f[(i + (e.shiftKey ? -1 : 1) + f.length) % f.length].focus();
      }
    };
    noBtn.addEventListener("click", () => close(false));
    yesBtn.addEventListener("click", () => close(true));
    wrap.addEventListener("click", (e) => { if (e.target === wrap) close(false); });
    document.addEventListener("keydown", onKey);
    document.body.append(wrap);
    noBtn.focus();
  });
}

/* ================= вход, выход, ошибки ================= */
/* Кабинет открыт как ПРИЛОЖЕНИЕ (установленное на телефон/ПК или окно десктопа)? Тогда «Выйти» и конец сессии ведут
   не на сайт для гостей, а на экран входа приложения (/app). Метку «asvt-app» ставит app.html. */
function inApp() {
  try { if (sessionStorage.getItem("asvt-app") === "1") return true; } catch { /* память закрыта — смотрим по режиму окна */ }
  return !!(window.matchMedia && matchMedia("(display-mode: standalone)").matches);
}
function toLogin() {
  if (inApp()) { location.replace("app.html?from=session"); return; }
  const here = location.pathname.split("/").pop() + location.search;
  location.replace("login.html?next=" + encodeURIComponent(here));
}
/** Ошибка про вход? Тогда уводим человека куда нужно и отвечаем true. */
function authFail(e) {
  if (e && e.status === 401) { toLogin(); return true; }                 // сессии нет или она закончилась
  if (e && e.status === 403) { location.replace("/admin"); return true; } // вошёл сотрудник — ему в рабочее место оператора
  return false;
}
/** Ошибка после действия (кнопки): сессия кончилась — на вход, остальное — показать человеку. */
export function oops(e) {
  if (authFail(e)) return;
  toast((e && e.message) || "Что-то пошло не так. Попробуйте ещё раз.", "err");
}
async function logout() {
  if (!(await ask({ title: "Выйти из кабинета?", text: "Чтобы зайти снова, понадобятся логин и пароль.", yes: "Выйти", no: "Остаться" }))) return;
  try { await Connect.auth.logout(); } catch { /* даже если сети нет — уходим со страницы */ }
  location.href = inApp() ? "app.html?from=exit" : "index.html";
}
function fatal(e) {
  main.removeAttribute("aria-busy");
  main.replaceChildren(h("div", { class: "blocks" }, h("section", { class: "blk gb-glass" },
    h("div", { class: "blk-name" }, h("h2", { text: "Не получилось загрузить данные" })),
    h("p", { class: "msg err", text: (e && e.message) || "Сервер не ответил." }),
    h("div", { class: "acts" }, h("button", { class: "cbtn cbtn-main", type: "button", text: "Попробовать ещё раз", onclick: () => location.reload() })))));
}

/* ================= уведомления: счётчик на колокольчике + «живая труба» ================= */
let unread = 0;
function setBadge(n) {
  unread = Math.max(0, n);
  const b = $("#bell-n");
  if (!b) return;
  b.hidden = unread === 0;
  b.textContent = unread > 99 ? "99+" : String(unread);
  $("#bell").setAttribute("aria-label", unread ? `Уведомления: ${unread} непрочитанных` : "Уведомления");
}
export { setBadge };
async function watchNotifications() {
  try { setBadge((await Connect.cabinet.notifications()).unread); } catch { /* счётчик — не главное */ }
  // SSE: сервер сам присылает событие, когда worker создал уведомление (например, «платёж зачислен»)
  try {
    Connect.live.notifications((n) => {
      setBadge(unread + 1);
      toast((n && n.title) || "Новое уведомление");
      document.dispatchEvent(new CustomEvent("asvt:notify", { detail: n }));
    });
  } catch { /* старый браузер без EventSource — просто без живых уведомлений */ }
}

/* ================= запуск страницы и переходы без перезагрузки =================
   Раньше каждый пункт меню грузил страницу заново: шапка и «капля» создавались с нуля и «телепортировались».
   Теперь шапка рисуется ОДИН раз. По ссылке на другую страницу кабинета мы сами скачиваем её HTML, берём из него
   только <main> и подменяем текущий; адрес в строке меняем через history.pushState, поэтому «Назад» и «Вперёд» работают,
   а каждую страницу по-прежнему можно открыть прямой ссылкой. Скрипт страницы подгружаем один раз (import) и дальше
   просто вызываем его render ещё раз — он каждый раз рисует свежие данные. */
const renders = {};               // имя страницы → её функция render
let lastRender = null;            // render, который страница только что зарегистрировала в boot()
let started = false, ticket = 0;
const pages = {};                 // адрес → обещание с HTML страницы (кэш и предзагрузка)

async function paint(render) {
  main.setAttribute("aria-busy", "true");
  try {
    const card = await Connect.cabinet.card();
    const small = $(".brand small");
    if (small) small.textContent = "договор № " + card.number;
    // Новый абонент ещё ничего не купил: платежи, тариф и скорость ему не нужны — ведём на «Обзор», где выбор тарифа
    if (card.status === "new" && ["services", "payments", "payment", "tariff", "speed"].includes(page)) { navigate("cabinet.html"); return; }
    await render(card);
  } catch (e) { if (!authFail(e)) fatal(e); return; }
  main.removeAttribute("aria-busy");
}

/** boot(render): страница вызывает её один раз. В первый заход рисует шапку и страницу; при переходе без
 *  перезагрузки только запоминает render — запустит его маршрутизатор. */
export async function boot(render) {
  lastRender = render;
  if (started) return;
  started = true;
  renders[page] = render;
  // В приложении первая загрузка кабинета идёт под белым экраном с анимацией значка (js/cab/apploader.js), как и вход.
  let loader = null;
  if (inApp()) loader = import("./apploader.js").then((m) => { m.showLoader(); return m; }, () => null);
  drawHeader();
  initRouter();
  await paint(render);
  if (loader) loader.then((m) => { if (m) setTimeout(m.hideLoader, 450); });   // чуть задерживаем: анимация не должна вспыхнуть и пропасть
  watchNotifications();
  supportButton();
}

/** Плавающая кнопка «Поддержка»: чат с помощником и оператором, доступен на любой странице кабинета.
 *  Код чата и стили общие с админкой (js/admin-kit.js, css/admin-work.css) — подгружаем их при первом показе кнопки. */
function supportButton() {
  if ($("#support-fab")) return;
  if (!$('link[href$="admin-work.css"]')) document.head.append(h("link", { rel: "stylesheet", href: "/css/admin-work.css" }));
  document.body.append(h("button", { class: "support-fab", id: "support-fab", type: "button", "aria-label": "Открыть чат поддержки", onclick: async () => {
    const kit = await import("../admin-kit.js");
    kit.setKitToast((title, text, kind) => toast(text ? `${title}. ${text}` : title, kind === "bad" ? "bad" : ""));
    kit.openChat(null, "sub", { support: true });
  } }, icon("chat", 24), h("span", { text: "Поддержка" })));
}

const CAB_PAGE = /(^|\/)(cabinet|services|payments|payment|requests|notifications|settings|speed|tariff)\.html$/;
function inner(a) {
  if (!a || a.target || a.hasAttribute("download")) return null;
  const u = new URL(a.href, location.href);
  if (u.origin !== location.origin || !CAB_PAGE.test(u.pathname)) return null;
  return u;
}
function fetchPage(url) {
  const key = url.split("#")[0];
  return pages[key] || (pages[key] = fetch(key, { credentials: "same-origin" })
    .then((r) => { if (!r.ok) throw new Error(r.status); return r.text(); })
    .catch((e) => { delete pages[key]; throw e; }));
}

/** Перейти на страницу кабинета без перезагрузки (из кода страницы: navigate("tariff.html?code=X")). */
export function navigate(url) { go(new URL(url, location.href).href, true); }

async function go(url, push) {
  const my = ++ticket;
  main.classList.add("is-leaving");                                   // старое содержимое гаснет…
  let html;
  try { [html] = await Promise.all([fetchPage(url), new Promise((ok) => setTimeout(ok, 140))]); }
  catch { location.href = url; return; }
  if (my !== ticket) return;
  const doc = new DOMParser().parseFromString(html, "text/html");
  const next = doc.querySelector("main"), mod = doc.querySelector('script[type="module"][src*="js/cab/"]');
  if (!next || !mod || doc.body.dataset.area !== "cabinet") { location.href = url; return; }
  const fresh = document.importNode(next, true);
  fresh.classList.add("is-entering");                                 // …новое проявляется
  main.replaceWith(fresh);
  main = fresh;
  page = doc.body.dataset.page || "";
  document.body.dataset.page = page;
  document.title = doc.title;
  if (push) history.pushState(null, "", url);
  markMenu();
  document.dispatchEvent(new CustomEvent("asvt:page"));               // меню-таблетка на телефоне разворачивается (js/cab/pill.js)
  const hash = new URL(url).hash, anchor = hash && document.getElementById(decodeURIComponent(hash.slice(1)));
  if (anchor) anchor.scrollIntoView(); else window.scrollTo(0, 0);
  fresh.tabIndex = -1; fresh.focus({ preventScroll: true });          // чтение с экрана и клавиатура начинают с нового содержимого
  if (!renders[page]) {                                               // скрипт этой страницы ещё не грузили — грузим и ловим её render
    lastRender = null;
    try { await import(new URL(mod.getAttribute("src"), location.href).href); } catch { location.href = url; return; }
    renders[page] = lastRender;
  }
  if (my !== ticket) return;
  if (renders[page]) await paint(renders[page]); else location.href = url;
}

function markMenu() {
  const current = MENU_OF[page] || page;
  const i = MENU.findIndex((m) => m.id === current);
  navEl.classList.toggle("no-active", i < 0);
  [...navEl.querySelectorAll(".nimbus-item")].forEach((a, k) => (k === i ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current")));
  if (i >= 0 && navApi) navApi.setActive(i, true);                    // капля плывёт к новому пункту
}

function initRouter() {
  document.addEventListener("click", (e) => {
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    const a = e.target.closest("a[href]"), u = inner(a);
    if (!u) return;
    e.preventDefault();
    if (u.pathname === location.pathname && u.search === location.search) { if (u.hash) location.hash = u.hash; else window.scrollTo({ top: 0, behavior: "smooth" }); return; }
    go(u.href, true);
  });
  document.addEventListener("pointerover", (e) => {                   // навели мышь — заранее качаем страницу, переход мгновенный
    const u = inner(e.target.closest && e.target.closest("a[href]"));
    if (u && u.pathname !== location.pathname) fetchPage(u.href).catch(() => {});
  });
  window.addEventListener("popstate", () => go(location.href, false));
}

/* ================= расчёты, общие для нескольких страниц ================= */
/** Что с деньгами: хватает ли на ближайшее списание и сколько не хватает.
 *  Считаем из двух чисел карточки: balance_kop (сейчас на счёте) и monthly_fee_kop (тариф + услуги в месяц). */
export function moneyState(card) {
  const balance = card.balance_kop, fee = card.monthly_fee_kop;
  const after = balance - fee;                       // что останется после ближайшего списания
  const short = Math.max(0, -after);                 // сколько не хватает до него
  const topup = Math.ceil(short / 1000) * 10;        // сумма пополнения в рублях, округлённая вверх до 10 ₽
  return { balance, fee, after, short, topup, paused: card.status === "paused", closed: card.status === "closed", debt: balance < 0 };
}
