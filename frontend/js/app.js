/* Приложение АСВТ: заставка → вход/регистрация → кабинет. Один файл на всё приложение (экраны — в app.html).
   Вход и регистрация — настоящие запросы к серверу (POST /api/login и /api/register), те же, что на сайте: один сервер, одна база.
   Экран загрузки с анимацией значка — js/cab/apploader.js (его же показывает сам кабинет, пока открывается). */
import { showLoader, hideLoader, playLogo, loadGlass } from "./cab/apploader.js";

const $ = (s, r) => (r || document).querySelector(s);
const $$ = (s, r) => [...(r || document).querySelectorAll(s)];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// Метка «мы внутри приложения»: по ней кабинет (shell.js) при выходе ведёт сюда, а не на сайт для гостей.
try { sessionStorage.setItem("asvt-app", "1"); } catch { /* без памяти — кабинет определит по режиму окна */ }

const params = new URLSearchParams(location.search);
const splash = $("#splash"), auth = $("#auth");

/* ---------- кто сейчас вошёл ---------- */
const sessionReady = fetch("/api/session", { credentials: "same-origin" })
  .then((r) => r.json()).catch(() => ({ role: null }));
loadGlass();                                   // заранее скачиваем анимацию, чтобы она стартовала сразу

/** Надпись с экрана загрузки переходит на экран кабинета (js/app-mode.js читает её): значок и текст стоят на месте, ничего не мигает. */
function handoff(text) { try { sessionStorage.setItem("asvt-ld-text", text || ""); } catch { /* не страшно */ } }
function enter(r) {
  if (r && r.role && r.role !== "subscriber") { location.href = "/admin"; return; }   // сотрудник — в рабочее место оператора
  location.href = "cabinet.html";
}

/* ---------- 1. заставка: сама, без нажатия ----------
   Белый экран, значок играет анимацию «стекло проявляет знак». Закончилась — значок остаётся на месте, внизу появляется крутилка.
   Дальше: уже входили — открываем кабинет (там тот же значок и та же крутилка, поэтому без «мигания»), нет — экран входа. */
async function runSplash() {
  await showLoader(null, { animate: true });   // выполнится, когда анимация закончилась и значок встал на место
  const s = await sessionReady;
  await sleep(500);                            // крутилка успевает показаться, а не мелькнуть
  if (s && s.role) { enter(s); return; }
  showAuth();
}

/* ---------- 2. вход ---------- */
function showAuth() {
  auth.hidden = false;
  auth.classList.add("is-in");
  const sp = document.querySelector(".ld-splash");
  if (sp) { sp.classList.add("is-out"); setTimeout(() => sp.remove(), 560); }   // убираем совсем: чтобы экран загрузки при входе не путался с ним
  setTimeout(() => $("#in-email").focus({ preventScroll: true }), 650);
}
let brandBusy = false;
async function playBrand() {                   // значок над формой: по нажатию проигрывает ту же анимацию ещё раз (как на сайте)
  if (brandBusy) return;
  brandBusy = true;
  const btn = $("#au-logo");
  btn.classList.add("is-animating");
  const p = await playLogo($("#au-anim"));
  await p.done;
  p.stop();
  btn.classList.remove("is-animating");
  brandBusy = false;
}
$("#au-logo").addEventListener("click", playBrand);

// Пришли после выхода или конца сессии — заставка не нужна, сразу вход.
if (params.get("from")) {
  splash.remove();
  showAuth();
  sessionReady.then((s) => { if (s && s.role && params.get("from") === "session") enter(s); });
} else runSplash();

/* ---------- вкладки «Вход / Регистрация» ---------- */
const tabs = $(".lg-tabs"), tabIn = $("#tab-in"), tabUp = $("#tab-up"), fIn = $("#form-in"), fUp = $("#form-up");
const TXT = {
  in: ["Добро пожаловать", "Войдите, чтобы посмотреть баланс и платежи, сменить тариф или оставить заявку."],
  up: ["Создайте аккаунт", "Это займёт минуту. После регистрации вы увидите баланс и тариф и сможете оставлять заявки."],
};
function show(which) {
  const isIn = which === "in";
  tabs.dataset.on = which;
  tabIn.setAttribute("aria-selected", isIn); tabUp.setAttribute("aria-selected", !isIn);
  tabIn.tabIndex = isIn ? 0 : -1; tabUp.tabIndex = isIn ? -1 : 0;
  fIn.hidden = !isIn; fUp.hidden = isIn;
  const f = isIn ? fIn : fUp;
  f.classList.remove("in"); void f.offsetWidth; f.classList.add("in");
  $("#lg-title").textContent = TXT[which][0];
  $("#lg-lead").textContent = TXT[which][1];
}
tabIn.addEventListener("click", () => show("in"));
tabUp.addEventListener("click", () => show("up"));
$$(".lg-tab").forEach((t) => t.addEventListener("keydown", (e) => {
  if (e.key === "ArrowRight" || e.key === "ArrowLeft") { const n = t === tabIn ? "up" : "in"; show(n); (n === "in" ? tabIn : tabUp).focus(); }
}));
if (params.get("mode") === "register") show("up");

/* ---------- глазок и сила пароля ---------- */
const EYE = '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg>';
const EYE_OFF = '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 3l18 18"/><path d="M10.6 5.1A10.4 10.4 0 0 1 12 5c6.4 0 10 7 10 7a17 17 0 0 1-3.2 4.1M6.6 6.6A16.7 16.7 0 0 0 2 12s3.6 7 10 7a9.9 9.9 0 0 0 4.2-.9"/><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2"/></svg>';
$$(".lg-eye").forEach((b) => {
  b.innerHTML = EYE;                           // значки — наши постоянные строки, не данные с сервера
  b.addEventListener("click", () => {
    const i = document.getElementById(b.dataset.eye), vis = i.type === "password";
    i.type = vis ? "text" : "password"; b.innerHTML = vis ? EYE_OFF : EYE;
    b.setAttribute("aria-label", vis ? "Скрыть пароль" : "Показать пароль");
  });
});
const upPass = $("#up-pass"), bars = $$(".lg-meter i"), hint = $("#up-hint");
const COL = ["#dfe6f5", "#e5586b", "#f0a030", "#7cc24a", "#14935a"], WORDS = ["", "Слабый", "Так себе", "Хороший", "Надёжный"];
upPass.addEventListener("input", () => {
  const v = upPass.value;
  let s = 0;
  if (v.length >= 8) s++;
  if (/[a-zа-я]/.test(v) && /[A-ZА-Я]/.test(v)) s++;
  if (/\d/.test(v)) s++;
  if (/[^\wа-яА-Я]/.test(v) || v.length >= 12) s++;
  if (!v) s = 0;
  bars.forEach((b, i) => { b.style.background = i < s ? COL[s] : COL[0]; });
  hint.textContent = v ? WORDS[s] : "";
});

/* ---------- запросы к серверу ---------- */
function api(path, body) {
  return fetch(path, { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json", "X-ASVT": "1" }, body: JSON.stringify(body) })
    .then((r) => r.json().catch(() => ({})).then((j) => {
      if (r.ok) return j;
      const d = j.detail;
      const m = typeof d === "string" ? d : (Array.isArray(d) && d[0] && d[0].msg ? String(d[0].msg).replace(/^Value error, /, "") : "Проверьте введённые данные");
      const e = new Error(m); e.status = r.status; throw e;
    }), () => { const e = new Error("Нет связи с сервером. Проверьте интернет и попробуйте ещё раз."); e.status = 0; throw e; });
}
function fail(form, msg, field) {
  $(".lg-err", form).textContent = msg;
  $$("input", form).forEach((i) => i.removeAttribute("aria-invalid"));
  if (field) { field.setAttribute("aria-invalid", "true"); field.focus(); }
}
/** Запрос + экран загрузки с анимацией значка. Успех: ждём, пока анимация доиграет (значок встанет на место) — и отдаём результат.
 *  Ошибка: экран загрузки сразу убираем (не раньше чем через 0,7 с, чтобы не мелькнул). */
async function withLoader(text, job, okText) {
  const t0 = performance.now();
  const shown = showLoader(text, { animate: true });
  let res;
  try { res = { ok: true, value: await job() }; } catch (error) { res = { ok: false, error }; }
  if (!res.ok) { await sleep(Math.max(0, 700 - (performance.now() - t0))); hideLoader(); return res; }
  if (okText) { const t = $(".ld:not(.is-out) .ld-text"); if (t) t.textContent = okText(res.value); }
  await Promise.race([shown, sleep(7500)]);
  return res;
}

/* ВХОД. Пароль проверяет ТОЛЬКО сервер (argon2-хэш в базе); сервер ставит cookie сессии и отвечает ролью. */
fIn.addEventListener("submit", async (e) => {
  e.preventDefault(); $(".lg-err", fIn).textContent = "";
  const lg = $("#in-email"), pw = $("#in-pass"), btn = $(".lg-submit", fIn);
  const raw = lg.value.trim();
  const login = /^[\d\s-]+$/.test(raw) ? raw.replace(/\D/g, "") : raw;     // «513 152» → 513152
  if (!login) return fail(fIn, "Введите почту или номер договора.", lg);
  if (!pw.value) return fail(fIn, "Введите пароль.", pw);
  btn.disabled = true;
  const res = await withLoader("Добро пожаловать!", () => api("/api/login", { login, password: pw.value }));
  if (res.ok) { handoff("Добро пожаловать!"); enter(res.value); return; }
  btn.disabled = false; pw.value = "";
  fail(fIn, res.error.status === 401 ? "Неверная почта, номер договора или пароль." : res.error.message, res.error.status === 401 ? pw : null);
});
fUp.addEventListener("submit", async (e) => {
  e.preventDefault(); $(".lg-err", fUp).textContent = "";
  const nm = $("#up-name"), em = $("#up-email"), pw = upPass, btn = $(".lg-submit", fUp);
  if (!nm.value.trim()) return fail(fUp, "Как к вам обращаться? Введите имя.", nm);
  if (!/^\S+@\S+\.\S+$/.test(em.value.trim())) return fail(fUp, "Проверьте адрес почты — он должен выглядеть как name@example.ru.", em);
  if (pw.value.length < 8) return fail(fUp, "Пароль должен быть не короче 8 символов.", pw);
  if (!$("#up-agree").checked) return fail(fUp, "Отметьте согласие, чтобы продолжить.");
  btn.disabled = true;
  const okText = (v) => "Аккаунт создан! Ваш договор № " + v.contract;
  const res = await withLoader("Создаём аккаунт…", () => api("/api/register", { name: nm.value.trim(), email: em.value.trim(), password: pw.value }), okText);
  if (res.ok) { handoff(okText(res.value)); enter(res.value); return; }
  btn.disabled = false;
  fail(fUp, res.error.message, res.error.status === 409 ? em : null);
});

/* ---------- «Забыли пароль» и вход через Сбер ID / Госуслуги ---------- */
$("#forgot").addEventListener("click", () => {
  $("#in-note").textContent = "Позвоните в поддержку: оператор сверит данные паспорта и выдаст временный пароль. Сброса по почте пока нет.";
});
/* Настоящий вход через Сбер ID и Госуслуги (ЕСИА) требует договора компании со Сбером и с Минцифры. Пока проект учебный, кнопки
   честно говорят об этом и никуда не уводят: приложение не должно выбрасывать человека на чужой сайт. */
$$(".lg-alt button").forEach((b) => b.addEventListener("click", () => {
  const who = b.dataset.id === "sber" ? "Сбер ID" : "Госуслуги";
  const note = $(".lg-note", b.closest("form"));
  note.textContent = `Вход через «${who}» подключается отдельным договором компании с этим сервисом. Пока входите по паролю — аккаунт можно создать на вкладке «Регистрация».`;
}));

/* ---------- установка приложения ---------- */
let installEvent = null;
window.addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); installEvent = e; $("#install").hidden = false; });
$("#install").addEventListener("click", async () => {
  if (!installEvent) return;
  installEvent.prompt();
  try { await installEvent.userChoice; } catch { /* закрыли окно */ }
  installEvent = null; $("#install").hidden = true;
});
window.addEventListener("appinstalled", () => { $("#install").hidden = true; });

/* ---------- служебный скрипт: работа без сети и быстрый запуск ---------- */
if ("serviceWorker" in navigator) addEventListener("load", () => navigator.serviceWorker.register("sw.js").catch(() => { /* не страшно: приложение работает и без него */ }));
