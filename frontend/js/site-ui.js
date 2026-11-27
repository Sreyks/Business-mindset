/* Новый сайт АСВТ — поведение страниц для гостей: формы заявок, вопросы-ответы, окно «Заказать звонок»,
   проверка статуса заявки, выбор тарифа, отклик на вакансию, оплата.
   Всё держится на «делегировании»: один обработчик на весь документ. Так страницы продолжают работать,
   даже когда layout.js подменяет содержимое <main> без перезагрузки. Заявки уходят на настоящий адрес сайта
   POST /api/inquiries (тот же бэкенд и та же база, что у основного проекта). Данные на страницах вымышленные. */
(function () {
  "use strict";

  var $ = function (sel, root) { return (root || document).querySelector(sel); };
  var $$ = function (sel, root) { return [].slice.call((root || document).querySelectorAll(sel)); };
  var digits = function (s) { return String(s || "").replace(/\D/g, ""); };
  var calm = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }

  /* ---------- отправка заявки на сервер ---------- */
  function readError(res, data) {
    if (res.status === 429) return (data && data.detail) || "Слишком много обращений. Попробуйте позже или позвоните нам.";
    var d = data && data.detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d) && d[0] && d[0].msg) return String(d[0].msg).replace(/^Value error, /, "");
    return "Не получилось отправить. Позвоните нам или попробуйте чуть позже.";
  }
  function sendInquiry(payload) {
    return fetch("/api/inquiries", { method: "POST", headers: { "Content-Type": "application/json", "X-ASVT": "1" }, body: JSON.stringify(payload) })
      .then(function (res) { return res.json().catch(function () { return null; }).then(function (data) { return { res: res, data: data }; }); })
      .then(function (r) {
        if (!r.res.ok) throw new Error(readError(r.res, r.data));
        return r.data;
      }, function () { throw new Error("Нет связи с сервером. Проверьте интернет или позвоните нам."); });
  }

  /* ---------- проверка и отправка формы ---------- */
  function setBad(fld, msg) {
    fld.classList.toggle("bad", !!msg);
    var e = $(".err", fld);
    if (!e && msg) { e = el("span", "err"); e.setAttribute("role", "alert"); fld.appendChild(e); }
    if (e) e.textContent = msg || "";
  }
  function fieldOf(form, name) { var i = form.elements[name]; return i ? i.closest(".fld") : null; }

  function validate(form) {
    var ok = true, first = null;
    function bad(name, msg) { var f = fieldOf(form, name); if (f) setBad(f, msg); if (msg) { ok = false; if (!first) first = form.elements[name]; } }
    var name = form.elements.name, phone = form.elements.phone, email = form.elements.email, text = form.elements.text;
    if (name) bad("name", name.value.trim() ? "" : "Как к вам обращаться?");
    var needBoth = form.dataset.contact === "phone";   // у быстрых форм — только телефон
    var pd = phone ? digits(phone.value) : "";
    var hasPhone = pd.length >= 10 && pd.length <= 15;
    var hasMail = email && /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.value.trim());
    if (phone) {
      var msg = "";
      if (phone.value.trim() && !hasPhone) msg = "Телефон: от 10 цифр";
      else if (!phone.value.trim() && (needBoth || !email)) msg = "Укажите телефон";
      else if (!phone.value.trim() && email && !email.value.trim()) msg = "Оставьте телефон или почту";
      bad("phone", msg);
    }
    if (email) bad("email", email.value.trim() && !hasMail ? "Проверьте почту" : "");
    if (text && text.required) bad("text", text.value.trim().length >= 2 ? "" : "Напишите пару слов");
    var addr = form.elements.address;
    if (addr && addr.required) bad("address", addr.value.trim().length >= 4 ? "" : "Укажите адрес");
    if (!ok && first) first.focus();
    return ok;
  }

  function composeBody(form) {
    var lines = [];
    var prefix = form.dataset.prefix;
    if (prefix) lines.push(prefix);
    $$("[data-label]", form).forEach(function (f) {
      var v = (f.value || "").trim();
      if (v) lines.push(f.dataset.label + ": " + v);
    });
    var txt = form.elements.text && !form.elements.text.hasAttribute("data-label") ? form.elements.text.value.trim() : "";
    if (txt) lines.push(txt);
    var s = lines.join("\n");
    return s.length >= 2 ? s.slice(0, 2000) : (form.dataset.fallback || "Заявка с сайта");
  }

  function onSubmit(form) {
    if (!validate(form)) return;
    var btn = $('button[type="submit"]', form), old = btn ? btn.textContent : "";
    var err = $(".form-err", form);
    if (err) err.remove();
    var payload = {
      kind: form.dataset.form,
      name: form.elements.name.value.trim(),
      phone: form.elements.phone && form.elements.phone.value.trim() ? form.elements.phone.value.trim() : null,
      email: form.elements.email && form.elements.email.value.trim() ? form.elements.email.value.trim() : null,
      body: composeBody(form)
    };
    if (btn) { btn.disabled = true; btn.textContent = "Отправляем…"; }
    sendInquiry(payload).then(function (data) {
      var done = el("div", "form-done");
      done.setAttribute("role", "status");
      done.appendChild(el("b", "", "Заявка № " + data.id + " принята"));
      done.appendChild(el("p", "", form.dataset.thanks || "Мы перезвоним в рабочее время. Статус заявки можно проверить на странице «Поддержка» по номеру и телефону."));
      form.replaceWith(done);
      if (form.closest(".modal")) setTimeout(closeModal, 2600);
    }).catch(function (e) {
      if (btn) { btn.disabled = false; btn.textContent = old; }
      var box = el("p", "form-err", e.message);
      box.setAttribute("role", "alert");
      form.insertBefore(box, btn || null);
    });
  }

  /* ---------- окно «Заказать звонок» ---------- */
  var modal = null, lastFocus = null;
  function openModal() {
    if (modal) return;
    lastFocus = document.activeElement;
    modal = el("div", "modal");
    modal.innerHTML =
      '<div class="modal-box" role="dialog" aria-modal="true" aria-labelledby="m-t">' +
      '<button class="modal-x" type="button" aria-label="Закрыть" data-close><svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg></button>' +
      '<h2 id="m-t">Заказать звонок</h2><p>Оставьте имя и телефон — перезвоним в рабочее время.</p>' +
      '<form class="form" data-form="callback" data-contact="phone" data-fallback="Просьба перезвонить" novalidate>' +
      '<label class="fld"><span>Имя</span><input name="name" autocomplete="name" maxlength="120"></label>' +
      '<label class="fld"><span>Телефон</span><input name="phone" type="tel" autocomplete="tel" inputmode="tel" placeholder="+7 900 000-00-00" maxlength="40"></label>' +
      '<button class="btn btn-main btn-big" type="submit">Жду звонка</button>' +
      '<p class="form-note">Нажимая кнопку, вы соглашаетесь на обработку телефона для ответа на заявку.</p></form></div>';
    document.body.appendChild(modal);
    requestAnimationFrame(function () { modal.classList.add("is-on"); });
    $("input", modal).focus();
  }
  function closeModal() {
    if (!modal) return;
    var m = modal; modal = null;
    m.classList.remove("is-on");
    setTimeout(function () { m.remove(); }, calm ? 0 : 320);
    if (lastFocus && lastFocus.focus) lastFocus.focus();
  }

  /* ---------- выбор тарифа: карточка → форма подключения ---------- */
  function rememberPick(name) { try { sessionStorage.setItem("asvt-pick", name); } catch (e) { /* без памяти браузера просто не запомним */ } }
  function applyPick() {
    var sel = $("select[name=tariff]");
    if (!sel) return;
    var name = null;
    try { name = sessionStorage.getItem("asvt-pick"); sessionStorage.removeItem("asvt-pick"); } catch (e) { /* ничего */ }
    if (!name) return;
    for (var i = 0; i < sel.options.length; i++) if (sel.options[i].value === name) { sel.selectedIndex = i; break; }
  }

  /* ---------- вопросы-ответы ---------- */
  function toggleAcc(btn) {
    var item = btn.closest(".acc-item"), open = !item.classList.contains("open");
    item.classList.toggle("open", open);
    btn.setAttribute("aria-expanded", open ? "true" : "false");
  }
  function filterFaq(inp) {
    var q = inp.value.trim().toLowerCase(), box = inp.closest("[data-faq]") || document, n = 0;
    $$(".acc-item", box).forEach(function (it) {
      var hit = !q || it.textContent.toLowerCase().indexOf(q) > -1;
      it.hidden = !hit;
      if (hit) n++;
    });
    var empty = $(".acc-empty", box);
    if (empty) empty.hidden = n > 0;
  }

  /* ---------- статус заявки ---------- */
  var STATUS = {
    "new": ["принята, оператор скоро возьмёт её в работу", "#b7791f"],
    "in_work": ["в работе, мы уже занимаемся", "#2457c5"],
    "done": ["обработана", "#14935a"],
    "rejected": ["закрыта без выполнения, подробности уточните по телефону", "#b42318"]
  };
  function checkStatus(form) {
    var out = $(".status-res", form.parentNode), num = digits(form.elements.num.value), key = form.elements.key.value.trim();
    out.hidden = false;
    out.textContent = "";
    if (!num) { out.textContent = "Введите номер заявки (цифры)."; return; }
    if (!key) { out.textContent = "Введите почту или телефон, который указывали в заявке."; return; }
    out.textContent = "Ищем…";
    fetch("/api/inquiries/" + encodeURIComponent(num) + "/status?contact=" + encodeURIComponent(key))
      .then(function (r) { return r.json().catch(function () { return null; }).then(function (d) { return { r: r, d: d }; }); })
      .then(function (x) {
        if (!x.r.ok) { out.textContent = (x.d && typeof x.d.detail === "string") ? x.d.detail : "Не получилось проверить. Попробуйте чуть позже."; return; }
        var s = STATUS[x.d.status] || ["принята", "#46506b"];
        out.textContent = "";
        out.appendChild(document.createTextNode("Заявка № " + x.d.id + " от " + String(x.d.created_at).slice(0, 10) + ": "));
        var b = el("b", "", s[0]); b.style.color = s[1]; out.appendChild(b); out.appendChild(document.createTextNode("."));
      }, function () { out.textContent = "Нет связи с сервером. Попробуйте чуть позже."; });
  }

  /* ---------- оплата ----------
     Гостю платёж не принимаем: без входа нельзя быть уверенным, на чей счёт пойдут деньги.
     Страница только запоминает сумму и ведёт на вход; после входа человек попадает на payment.html с этой суммой. */
  var rubFmt = function (n) { return Number(n).toLocaleString("ru-RU") + " ₽"; };
  var payState = { number: "", sum: 0 };
  function payApi(path, body) {
    return fetch(path, { method: "POST", headers: { "Content-Type": "application/json", "X-ASVT": "1" }, body: JSON.stringify(body) })
      .then(function (res) { return res.json().catch(function () { return null; }).then(function (data) {
        if (!res.ok) throw new Error(readError(res, data)); return data; }); },
        function () { throw new Error("Нет связи с сервером. Попробуйте чуть позже."); });
  }
  function payShow(n) {
    $("#pay-form").hidden = n !== 1; $("#pay-step2").hidden = n !== 2; $("#pay-step3").hidden = n !== 3;
    $("#pay-title").textContent = n === 1 ? "Пополнить баланс" : n === 2 ? "Проверьте платёж" : "Счёт пополнен";
    $("#pay-lead").hidden = n !== 1;
    var focus = n === 3 ? $("#pay-step3") : n === 2 ? $("#p2-go") : $("#pay-form").elements.number;
    if (focus) focus.focus({ preventScroll: true });
  }
  function drawQr() {        // учебная «мозаика», не настоящий QR: показывает, как будет выглядеть шаг
    var svg = $("#p2-qrsvg"), seed = Number(payState.number) % 997 + payState.sum, NS = "http://www.w3.org/2000/svg";
    while (svg.firstChild) svg.removeChild(svg.firstChild);
    for (var y = 0; y < 21; y++) for (var x = 0; x < 21; x++) {
      var fx = x % 14, fy = y % 14, finder = (x < 7 && y < 7) || (x > 13 && y < 7) || (x < 7 && y > 13);
      var on = finder ? (fx === 0 || fx === 6 || fy === 0 || fy === 6 || (fx > 1 && fx < 5 && fy > 1 && fy < 5))
                      : ((x * 31 + y * 17 + seed * (x + 3) * (y + 5)) % 7) < 3;
      if (on) { var r = document.createElementNS(NS, "rect"); r.setAttribute("x", x); r.setAttribute("y", y); r.setAttribute("width", 1); r.setAttribute("height", 1); svg.appendChild(r); }
    }
  }
  function paySubmit(form) {
    var sum = Number(digits(form.elements.sum.value)), number = digits(form.elements.number.value);
    var okN = number.length >= 3, ok = sum >= 10 && sum <= 10000;      // те же границы проверяет сервер (routers/guestpay.py)
    setBad(fieldOf(form, "number"), okN ? "" : "Введите номер договора — он указан в договоре");
    setBad(fieldOf(form, "sum"), ok ? "" : "Сумма от 10 до 10 000 ₽");
    if (!okN) { form.elements.number.focus(); return; }
    if (!ok) { form.elements.sum.focus(); return; }
    var btn = form.querySelector("button[type=submit]"); btn.disabled = true;
    payApi("/api/pay/lookup", { number: number }).then(function (r) {
      payState = { number: r.number, sum: sum };
      $("#p2-num").textContent = "№ " + r.number; $("#p2-holder").textContent = r.holder; $("#p2-sum").textContent = rubFmt(sum);
      $("#p2-err").textContent = ""; drawQr(); payMethod(); payShow(2);
    }).catch(function (err) { setBad(fieldOf(form, "number"), err.message); form.elements.number.focus(); })
      .then(function () { btn.disabled = false; });
  }
  function payMethod() {
    var card = ($("input[name=gmethod]:checked") || {}).value === "card";
    $("#p2-qr").hidden = card; $("#p2-card").hidden = !card;
  }
  function payConfirm() {
    var btn = $("#p2-go"), method = $("input[name=gmethod]:checked").value;
    btn.disabled = true; btn.textContent = "Проводим платёж…";
    payApi("/api/pay", { number: payState.number, amount_rub: payState.sum, method: method }).then(function (r) {
      $("#p3-num").textContent = "№ " + r.number; $("#p3-holder").textContent = r.holder; $("#p3-sum").textContent = rubFmt(r.amount_kop / 100);
      $("#p3-id").textContent = String(r.operation_id); $("#p3-when").textContent = new Date().toLocaleString("ru-RU", { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" });
      payShow(3);
    }).catch(function (err) { $("#p2-err").textContent = err.message; })
      .then(function () { btn.disabled = false; btn.textContent = "Подтвердить платёж"; });
  }
  document.addEventListener("click", function (e) {
    var t = e.target;
    if (t.closest("#p2-go")) payConfirm();
    else if (t.closest("#p2-back")) payShow(1);
    else if (t.closest("#p3-print")) window.print();
  });
  document.addEventListener("change", function (e) { if (e.target.name === "gmethod") payMethod(); });

  /* ---------- общие обработчики ---------- */
  document.addEventListener("click", function (e) {
    var t = e.target;
    var cb = t.closest("[data-callback]");
    if (cb) { e.preventDefault(); openModal(); return; }
    if (modal && (t.closest("[data-close]") || t === modal)) { closeModal(); return; }
    var acc = t.closest(".acc-btn");
    if (acc) { toggleAcc(acc); return; }
    var pick = t.closest("[data-pick]");
    if (pick) { rememberPick(pick.dataset.pick); var s = $("select[name=tariff]"); if (s) { applyPick2(s, pick.dataset.pick); } return; }
    var chip = t.closest(".chip[data-sum]");
    if (chip) {
      var f = chip.closest("form"); f.elements.sum.value = chip.dataset.sum;
      $$(".chip[data-sum]", f).forEach(function (c) { c.setAttribute("aria-pressed", c === chip ? "true" : "false"); });
      setBad(fieldOf(f, "sum"), "");
      return;
    }
    var ap = t.closest("[data-apply]");
    if (ap) {
      var form = $("#apply-form");
      if (form) {
        form.elements.vacancy.value = ap.dataset.apply;
        var h = $("#apply-title"); if (h) h.textContent = "Отклик: " + ap.dataset.apply;
        var done = $("#apply .form-done"); if (done) { done.remove(); }
        form.scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "center" });
        setTimeout(function () { form.elements.name.focus({ preventScroll: true }); }, 500);
      }
    }
  });
  function applyPick2(sel, name) {   // на той же странице: сразу выбрать тариф в форме (ссылка-якорь прокрутит сама)
    for (var i = 0; i < sel.options.length; i++) if (sel.options[i].value === name) { sel.selectedIndex = i; break; }
  }

  document.addEventListener("submit", function (e) {
    var f = e.target;
    if (f.matches("form[data-form]")) { e.preventDefault(); onSubmit(f); }
    else if (f.matches("#status-form")) { e.preventDefault(); checkStatus(f); }
    else if (f.matches("#pay-form")) { e.preventDefault(); paySubmit(f); }
  });
  document.addEventListener("input", function (e) {
    var t = e.target;
    if (t.matches("[data-faq-search]")) filterFaq(t);
    var fld = t.closest && t.closest(".fld.bad");
    if (fld) setBad(fld, "");
    if (t.name === "sum" && t.form && t.form.id === "pay-form") {
      $$(".chip[data-sum]", t.form).forEach(function (c) { c.setAttribute("aria-pressed", c.dataset.sum === digits(t.value) ? "true" : "false"); });
    }
  });
  document.addEventListener("keydown", function (e) {
    if (!modal) return;
    if (e.key === "Escape") closeModal();
    if (e.key === "Tab") {      // фокус не уходит за окно
      var f = $$("button, input", modal).filter(function (x) { return !x.disabled; }), i = f.indexOf(document.activeElement);
      if (!f.length) return;
      e.preventDefault();
      f[(i + (e.shiftKey ? -1 : 1) + f.length) % f.length].focus();
    }
  });

  function onPage() { applyPick(); }
  onPage();
  document.addEventListener("asvt:page", onPage);
})();
