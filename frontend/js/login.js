/* Вход и регистрация: форма справа (сцена слева — js/scene.js). Оба действия — настоящие запросы к серверу:
   POST /api/login и POST /api/register (backend/app/routers/auth.py). После входа — личный кабинет (cabinet.html),
   сотрудник попадает в рабочее место оператора (/admin). */
(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return [].slice.call((r || document).querySelectorAll(s)); };
  var calm = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---------- вкладки ---------- */
  var tabs = $(".lg-tabs"), tabIn = $("#tab-in"), tabUp = $("#tab-up"), fIn = $("#form-in"), fUp = $("#form-up");
  var card = $(".lg-card"), panel = $(".lg-panel");
  var TXT = {
    "in": ["Добро пожаловать", "Войдите, чтобы посмотреть баланс и платежи, сменить тариф или оставить заявку."],
    up: ["Создайте аккаунт", "Это займёт минуту. После регистрации вы увидите баланс и тариф и сможете оставлять заявки."]
  };
  // Раньше форма сжималась под высоту окна и «дышала» при каждой ошибке. Теперь размер не меняется,
  // а если места мало — страница просто прокручивается.
  function fit() {}
  function show(which) {
    var isIn = which === "in";
    tabs.dataset.on = which;
    tabIn.setAttribute("aria-selected", isIn); tabUp.setAttribute("aria-selected", !isIn);
    tabIn.tabIndex = isIn ? 0 : -1; tabUp.tabIndex = isIn ? -1 : 0;
    fIn.hidden = !isIn; fUp.hidden = isIn;
    var f = isIn ? fIn : fUp;
    f.classList.remove("in"); void f.offsetWidth; f.classList.add("in");
    $("#lg-title").textContent = TXT[which][0];
    $("#lg-lead").textContent = TXT[which][1];
    fit();
  }
  tabIn.addEventListener("click", function () { show("in"); });
  tabUp.addEventListener("click", function () { show("up"); });
  $$(".lg-tab").forEach(function (t) {
    t.addEventListener("keydown", function (e) {
      if (e.key === "ArrowRight" || e.key === "ArrowLeft") { var n = t === tabIn ? "up" : "in"; show(n); (n === "in" ? tabIn : tabUp).focus(); }
    });
  });
  addEventListener("resize", fit);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(fit);
  fit();
  if (new URLSearchParams(location.search).get("mode") === "register") show("up");

  /* ---------- глазок и сила пароля ---------- */
  var EYE = '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg>';
  var EYE_OFF = '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 3l18 18"/><path d="M10.6 5.1A10.4 10.4 0 0 1 12 5c6.4 0 10 7 10 7a17 17 0 0 1-3.2 4.1M6.6 6.6A16.7 16.7 0 0 0 2 12s3.6 7 10 7a9.9 9.9 0 0 0 4.2-.9"/><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2"/></svg>';
  $$(".lg-eye").forEach(function (b) {
    b.innerHTML = EYE;
    b.addEventListener("click", function () {
      var i = document.getElementById(b.dataset.eye), vis = i.type === "password";
      i.type = vis ? "text" : "password"; b.innerHTML = vis ? EYE_OFF : EYE;
      b.setAttribute("aria-label", vis ? "Скрыть пароль" : "Показать пароль");
    });
  });
  var up = $("#up-pass"), bars = $$(".lg-meter i"), hint = $("#up-hint");
  var COL = ["#dfe6f5", "#e5586b", "#f0a030", "#7cc24a", "#14935a"], WORDS = ["", "Слабый", "Так себе", "Хороший", "Надёжный"];
  up.addEventListener("input", function () {
    var v = up.value, s = 0;
    if (v.length >= 8) s++;
    if (/[a-zа-я]/.test(v) && /[A-ZА-Я]/.test(v)) s++;
    if (/\d/.test(v)) s++;
    if (/[^\wа-яА-Я]/.test(v) || v.length >= 12) s++;
    if (!v) s = 0;
    bars.forEach(function (b, i) { b.style.background = i < s ? COL[s] : COL[0]; });
    hint.textContent = v ? WORDS[s] : "";
  });

  /* ---------- запросы к серверу ---------- */
  function api(path, body) {
    return fetch(path, { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json", "X-ASVT": "1" }, body: JSON.stringify(body) })
      .then(function (r) {
        return r.json().catch(function () { return {}; }).then(function (j) {
          if (r.ok) return j;
          var d = j.detail, m = typeof d === "string" ? d : (Array.isArray(d) && d[0] && d[0].msg ? String(d[0].msg).replace(/^Value error, /, "") : "Проверьте введённые данные");
          var e = new Error(m); e.status = r.status; throw e;
        });
      }, function () { var e = new Error("Нет связи с сервером. Проверьте интернет и попробуйте ещё раз."); e.status = 0; throw e; });
  }
  function fail(form, msg, field) {
    var e = $(".lg-err", form);
    e.textContent = msg;
    $$("input", form).forEach(function (i) { i.removeAttribute("aria-invalid"); });
    if (field) { field.setAttribute("aria-invalid", "true"); field.focus(); }
    fit();
  }
  /* Куда вести после входа. Адрес «next» приходит из строки браузера, а ей доверять нельзя: злоумышленник может
     прислать ссылку login.html?next=https://плохой-сайт. Поэтому пускаем только на СВОИ страницы кабинета по списку. */
  var NEXT_OK = /^(cabinet|services|payments|payment|requests|notifications|settings)\.html(\?[\w=&%.-]*)?$/;
  function nextPage() {
    var n = new URLSearchParams(location.search).get("next") || "";
    return NEXT_OK.test(n) ? n : "cabinet.html";
  }
  function enter(r) {
    if (r && r.role && r.role !== "subscriber") { location.href = "/admin"; return; }     // сотрудник — в рабочее место оператора
    location.href = nextPage();
  }
  function busy(btn, text) { btn.disabled = true; btn.dataset.t = btn.textContent; btn.textContent = text; }
  function idle(btn) { btn.disabled = false; btn.textContent = btn.dataset.t || btn.textContent; }

  /* Уже вошли? Тогда форма не нужна — сразу в кабинет. GET /api/session всегда отвечает 200 (у гостя role = null). */
  fetch("/api/session", { credentials: "same-origin" }).then(function (r) { return r.json(); }).then(function (s) {
    if (s && s.role) enter(s);
  }).catch(function () { /* сервер недоступен — просто показываем форму */ });

  /* ВХОД. Пароль проверяет ТОЛЬКО сервер: POST /api/login сравнивает его с argon2-хэшем в базе.
     Если всё верно, сервер ставит cookie сессии (HttpOnly — скрипты страницы её не видят) и отвечает ролью.
     Неверно — 401; слишком много попыток — 429. В браузере нет ни паролей, ни «запасных» логинов. */
  fIn.addEventListener("submit", function (e) {
    e.preventDefault(); $(".lg-err", fIn).textContent = "";
    var lg = $("#in-email"), pw = $("#in-pass"), btn = $(".lg-submit", fIn);
    var raw = lg.value.trim();
    var login = /^[\d\s-]+$/.test(raw) ? raw.replace(/\D/g, "") : raw;   // номер договора «513 152» или «513-152» → 513152
    if (!login) return fail(fIn, "Введите почту или номер договора.", lg);
    if (!pw.value) return fail(fIn, "Введите пароль.", pw);
    busy(btn, "Входим…");
    api("/api/login", { login: login, password: pw.value }).then(function (r) {
      btn.textContent = "Добро пожаловать!";
      enter(r);
    }, function (err) {
      idle(btn);
      pw.value = "";
      fail(fIn, err.status === 401 ? "Неверная почта, номер договора или пароль." : err.message, err.status === 401 ? pw : null);
    });
  });
  fUp.addEventListener("submit", function (e) {
    e.preventDefault(); $(".lg-err", fUp).textContent = "";
    var nm = $("#up-name"), em = $("#up-email"), pw = $("#up-pass"), btn = $(".lg-submit", fUp);
    if (!nm.value.trim()) return fail(fUp, "Как к вам обращаться? Введите имя.", nm);
    if (!/^\S+@\S+\.\S+$/.test(em.value.trim())) return fail(fUp, "Проверьте адрес почты — он должен выглядеть как name@example.ru.", em);
    if (pw.value.length < 8) return fail(fUp, "Пароль должен быть не короче 8 символов.", pw);
    if (!$("#up-agree").checked) return fail(fUp, "Отметьте согласие, чтобы продолжить.");
    busy(btn, "Создаём аккаунт…");
    api("/api/register", { name: nm.value.trim(), email: em.value.trim(), password: pw.value }).then(function (r) {
      btn.textContent = "Аккаунт создан!";
      var ok = $(".lg-ok", fUp); ok.hidden = false; ok.textContent = "Ваш номер договора — " + r.contract + ". Входить можно и по нему.";
      setTimeout(function () { enter(r); }, 1600);
    }, function (err) {
      idle(btn);
      fail(fUp, err.message, err.status === 409 ? em : null);
    });
  });

  /* ---------- «Забыли пароль» ----------
     Сброса по почте пока нет. Пароль абоненту меняет оператор: сверяет последние 4 цифры паспорта и выдаёт временный
     (см. «Сброс пароля по паспорту» в рабочем месте оператора). Здесь честно говорим, что делать. */
  $("#forgot").addEventListener("click", function () {
    var n = $("#in-note");
    n.textContent = "Позвоните в поддержку или напишите на странице «Поддержка»: оператор сверит данные паспорта и выдаст временный пароль.";
    fit();
  });
  /* Сбер ID и Госуслуги — обычные ссылки на сайты сервисов (открываются в новой вкладке). Сам вход через них
     не подключён: для него нужен договор оператора со Сбером и с Минцифры (ЕСИА). */
})();
