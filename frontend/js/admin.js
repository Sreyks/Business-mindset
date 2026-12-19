/* [(0) НЕ ДЛЯ МЕНЯ СЕЙЧАС — дизайн и внешний вид] */
import { h, raw, $, $$, icon, rub, num, dmy, dm, hm, ago, plural, phoneFmt, api, toast, themeButtons } from "./ui.js";
import { Connect } from "/connect/endpoints.js";
import { initPill } from "/js/cab/pill.js";
import { modal, ask, seg, segValue, wireSeg, openChat, fromHtml } from "./admin-kit.js";

const main = $("#main");
let user = null;
let me = null;      // кто я и какие у меня права (ответ /api/admin/me)
let flash = null;   // разовое сообщение на странице (например, временный пароль): показывается один раз
const can = (p) => !!me?.permissions?.includes(p);

const REQ_KIND = { question: "Вопрос", tariff_change: "Смена тарифа", pause: "Приостановка", master: "Вызов мастера" };
const REQ_STATUS = { new: ["Новая", "bad"], in_work: ["В работе", "warn"], done: ["Выполнена", "good"], rejected: ["Отклонена", "bad"] };
const STATUS = { active: ["Активен", "good"], paused: ["Приостановлен", "warn"], closed: ["Закрыт", "bad"] };
const ACTION = { tariff_change: "Сменил тариф", service_on: "Подключил услугу", service_off: "Отключил услугу", contract_status: "Изменил статус договора",
  password_reset: "Выдал временный пароль абоненту", passport_verify: "Проверил паспорт (последние цифры)", staff_create: "Создал сотрудника", staff_update: "Изменил сотрудника", staff_perms: "Изменил личные права сотрудника",
  staff_password_reset: "Сбросил пароль сотруднику", staff_password_change: "Сменил свой пароль", role_perms: "Изменил права роли", csv_import: "Загрузил CSV с платежами", inquiry_answer: "Ответил на обращение гостя", card_view: "Открыл карточку договора", passport_view: "Посмотрел паспорт", operation_add: "Добавил операцию", request_answer: "Ответил на заявку", priority_change: "Изменил уровень срочности",
  request_take: "Взял заявку в работу", service_order: "Заказал услугу у мастера", service_confirm: "Подтвердил подключение услуги", service_decline: "Отклонил заказ услуги", inquiry_call: "Позвонил гостю", change_schedule: "Поставил изменение в очередь", change_cancel: "Отменил изменение в очереди" };

const NAV = [["", "gauge", "Обзор", "stats.view"], ["subscribers", "users", "Абоненты", "subscribers.view"], ["requests", "send", "Заявки", "requests.handle"], ["inquiries", "mail", "Обращения", "inquiries.handle"],
  ["tasks", "wrench", "Задачи", "services.confirm"], ["staff", "user", "Сотрудники", "staff.view"], ["roles", "shield", "Роли и права", "staff.view"], ["audit", "list", "Журнал", "audit.view"]];
// «Светофор» срочности: красный — немедленно, оранжевый — быстро, зелёный — обычная очередь (уровень ставит система, сотрудник может поменять)
const LVL = { red: ["Срочно", "lvl-red"], orange: ["Быстро", "lvl-orange"], green: ["Обычная", "lvl-green"] };
const INQ_KIND = { connect: "Подключение", address: "Проверка адреса", contact: "Вопрос с сайта", callback: "Перезвонить" };

const head = (t, sub = "") => h`<div class="page-head"><div><h1>${t}</h1>${sub ? h`<p>${sub}</p>` : ""}</div></div>`;
const empty = (ic, t, s) => h`<div class="empty">${icon(ic)}<strong>${t}</strong><p>${s}</p></div>`;

// Заявка «Перейти на тариф … (INET300)» или «Подключить услугу … (TV_BASE)»: код в скобках — по нему оператор применяет в один клик
function applyBtn(r) {
  if (r.status !== "new" && r.status !== "in_work") return "";
  const m = /\(([A-Z0-9_]{3,20})\)/.exec(r.body || "");
  if (!m) return "";
  const code = m[1];
  if (r.kind === "tariff_change" && /^INET/.test(code) && can("tariff.change")) return h`<div class="inline-row"><button class="btn small" type="button" data-apply="tariff" data-code="${code}" data-cid="${r.contract_id}" data-rid="${r.id}">Применить: тариф ${code}</button></div>`;
  if (r.kind === "question" && !/^INET/.test(code) && can("services.manage")) {
    const on = !/Отключить/i.test(r.body);
    return h`<div class="inline-row"><button class="btn small" type="button" data-apply="service" data-on="${on ? 1 : 0}" data-code="${code}" data-cid="${r.contract_id}" data-rid="${r.id}">${on ? "Подключить" : "Отключить"} услугу ${code}</button></div>`;
  }
  return "";
}
// сколько осталось до срока ответа (или насколько просрочено)
function dueInfo(r) {
  if (!(r.status === "new" || r.status === "in_work") || !r.due_at) return "";
  const left = new Date(r.due_at) - Date.now(), m = Math.max(1, Math.round(Math.abs(left) / 60000));
  const span = m >= 120 ? `${Math.floor(m / 60)} ч` : `${m} мин`;
  return left < 0 ? h`<span class="due over">просрочено на ${span}</span>` : h`<span class="due">ответить в течение ${span}</span>`;
}
const isOpen = (r) => r.status === "new" || r.status === "in_work";
const REQS = new Map();     // id → последняя известная строка заявки: по ней карточка обновляется «на месте», без перерисовки списка
const sigOf = (r) => JSON.stringify([r.status, r.priority, r.taken_by, r.answer, r.messages, Math.floor(Date.now() / 60000)]);
const hasDraft = (el) => { const ta = $("textarea", el); return !!(ta && (ta.value.trim() || document.activeElement === ta)); };

// Уровень срочности: три кнопки, всегда на виду (раньше был скрытый выпадающий список). Выбор сохраняется сразу, страница не перерисовывается.
function lvlBox(r, src) {
  const [t, cls] = LVL[r.priority] || LVL.green;
  return h`<div class="inline-row lvl-row">${isOpen(r) && can("requests.priority")
    ? seg({ name: "lvl", label: "Уровень срочности", value: r.priority, options: Object.entries(LVL).map(([k, [tt, c]]) => [k, tt, c]), extra: `data-src="${src}" data-id="${Number(r.id)}"` })
    : h`<span class="lvl ${cls}" title="${r.priority_reason || ""}">${t}</span>`}${dueInfo(r)}</div>`;
}
async function prioPick(v, g, root) {
  const id = Number(g.dataset.id);
  await (g.dataset.src === "request" ? Connect.admin.setRequestPriority : Connect.admin.setInquiryPriority)(id, v);
  const row = REQS.get(id); if (row && g.dataset.src === "request") row.priority = v;
  toast("Уровень изменён", LVL[v][0], "good"); root._ctx?.changed?.();
}

// «Кто ведёт заявку»: пока никто — кнопка «Взять в работу»; взяли — видно имя сотрудника (и кнопка «Перехватить» у остальных)
function takenBox(r) {
  if (!isOpen(r)) return r.taken_name ? h`<span class="taken done">${icon("user")} Вёл: ${r.taken_name}</span>` : "";
  if (r.status === "new" || !r.taken_by) return h`<button class="btn soft small" type="button" data-take="${r.id}">Взять в работу</button>`;
  const mine = r.taken_by === me.id;
  return h`<span class="taken ${mine ? "mine" : ""}">${icon("user")} В работе: <b>${mine ? "вы" : r.taken_name}</b></span>${mine ? "" : h`<button class="btn ghost small" type="button" data-take="${r.id}" data-force="1">Перехватить</button>`}`;
}
const reqTop = (r, wc) => { const [t, k] = REQ_STATUS[r.status]; return h`<span class="badge ${k}">${t}</span><strong>${REQ_KIND[r.kind]}${r.via_chat ? " · из чата" : ""}</strong>${wc ? h`<a href="#/subscribers" data-open="${r.contract_id}">${r.name} · № ${r.number}</a>` : ""}<span class="muted small">${ago(r.created_at)}</span>`; };
const reqState = (r) => h`${lvlBox(r, "request")}${takenBox(r)}`;
const reqAnswer = (r) => r.answer ? h`<div class="answer small"><b>Ответ:</b> ${r.answer}</div>` : "";
const reqForm = (r) => h`<form data-id="${r.id}"><textarea class="input" name="answer" placeholder="Ответ абоненту — без него заявку не закрыть (можно ответить и в чате)" aria-label="Ответ абоненту" maxlength="2000"></textarea>
  <div class="rc-actions"><button class="btn small" type="button" data-done="${r.id}">Выполнено</button>
  <button class="btn ghost small" type="button" data-chat="${r.id}">${icon("send")} Чат<span class="chat-n" ${r.messages ? "" : "hidden"}>${r.messages || 0}</span></button></div></form>`;

function reqCard(r, withContract = true) {
  REQS.set(r.id, { ...r });
  return h`<article class="req-card" data-rid="${r.id}" data-wc="${withContract ? 1 : 0}" data-sig="${sigOf(r)}">
    <div class="inline-row rc-top">${reqTop(r, withContract)}</div><div class="rc-state">${reqState(r)}</div>
    <p class="rc-body">${r.body}</p><div class="rc-answer">${reqAnswer(r)}</div><div class="rc-apply">${applyBtn(r)}</div>${isOpen(r) ? reqForm(r) : ""}</article>`;
}
// Обновить карточку «на месте»: меняем только верх, уровень, «кто взял», ответ и счётчик чата. Поле ответа не трогаем — текст не пропадает.
function patchReq(card, r) {
  const wc = card.dataset.wc === "1";
  REQS.set(r.id, { ...r });
  $(".rc-top", card).innerHTML = String(reqTop(r, wc));
  $(".rc-state", card).innerHTML = String(reqState(r));
  $(".rc-answer", card).innerHTML = String(reqAnswer(r));
  $(".rc-apply", card).innerHTML = String(applyBtn(r));
  const n = $(".chat-n", card); if (n) { n.textContent = r.messages || 0; n.hidden = !r.messages; }
  if (!isOpen(r) && !hasDraft(card)) $("form", card)?.remove();
  card.dataset.sig = sigOf(r);
}
// Мягкая синхронизация списка: новые карточки появляются сверху, изменённые обновляются на месте, закрытые уходят.
// Карточку, в которой что-то набирают, не убираем и не пересоздаём.
function syncCards(el, rows, render, empty) {
  el.querySelector(":scope > .empty")?.remove();
  const have = new Map($$(":scope > .req-card", el).map((c) => [Number(c.dataset.rid), c])), ids = new Set(rows.map((r) => r.id));
  let cursor = el.querySelector(":scope > .req-card");
  for (const r of rows) {
    let c = have.get(r.id);
    if (c) {
      if (sigOf(r) !== c.dataset.sig) patchReq(c, r);
      if (c === cursor) cursor = c.nextElementSibling; else el.insertBefore(c, cursor);
    } else { c = fromHtml(render(r)); c.classList.add("fresh"); el.insertBefore(c, cursor); }
  }
  for (const [id, c] of have) if (!ids.has(id)) {
    if (hasDraft(c)) { if (!$(".stale-note", c)) c.insertAdjacentHTML("afterbegin", '<p class="stale-note">Заявку уже закрыл или забрал кто-то другой. Ваш текст сохранён — скопируйте его, если нужно.</p>'); }
    else c.remove();
  }
  if (!el.querySelector(":scope > .req-card")) el.insertAdjacentHTML("beforeend", String(empty));
}

async function takeReq(b, ctx) {
  const id = Number(b.dataset.take), force = b.dataset.force === "1", row = REQS.get(id), card = b.closest(".req-card");
  if (force && !(await ask({ title: "Перехватить заявку?", text: `Сейчас её ведёт ${row?.taken_name}. Он увидит, что заявку забрали.`, ok: "Перехватить" }))) return;
  b.classList.add("is-loading");
  try {
    const r = await Connect.admin.take(id, force);
    if (row && card) patchReq(card, { ...row, status: "in_work", taken_by: me.id, taken_name: r.taken_name });
    toast("Заявка у вас в работе", "Коллеги видят, кто её ведёт", "good"); ctx.changed?.();
  } catch (ex) { b.classList.remove("is-loading"); toast("Не получилось", ex.message, "bad"); ctx.refresh?.(); }
}
async function doneReq(b, ctx) {
  const f = b.closest("form"), id = Number(f.dataset.id), row = REQS.get(id), answer = f.answer.value.trim(), card = f.closest(".req-card");
  if (answer.length < 2 && !row?.messages) { toast("Сначала напишите ответ", "Абонент увидит его в уведомлениях. Можно ответить и в чате.", "bad"); f.answer.focus(); return; }
  b.classList.add("is-loading");
  try {
    await Connect.admin.answer(id, "done", answer);
    toast("Заявка закрыта", "Абонент получил ответ", "good");
    card.classList.add("leaving"); setTimeout(() => { ctx.refresh?.(); ctx.changed?.(); }, 300);
  } catch (ex) { b.classList.remove("is-loading"); toast("Не получилось", ex.message, "bad"); }
}
async function applyReq(b, ctx) {
  b.classList.add("is-loading");
  try {
    let queued = false;
    if (b.dataset.apply === "tariff") queued = (await Connect.admin.setTariff(b.dataset.cid, b.dataset.code, "по заявке абонента")).pending;
    else {
      const r = await Connect.admin.setService(b.dataset.cid, b.dataset.code, b.dataset.on === "1");
      queued = r.pending && !("master_name" in r);
      if ("master_name" in r) {      // услуга требует мастера: заказ ушёл ему, заявку закрываем с понятным ответом
        await Connect.admin.answer(b.dataset.rid, "done", `Заказ передан мастеру${r.master_name ? `: ${r.master_name}` : ""}${r.master_phone ? `, тел. ${r.master_phone}` : ""}. Услуга заработает после его подтверждения.`);
        toast("Заказ отправлен мастеру", r.master_name || "", "good"); ctx.refresh?.(); ctx.changed?.(); return;
      }
    }
    await Connect.admin.answer(b.dataset.rid, "done", queued ? "Изменение принято и вступит в силу в течение 5 минут. Мы пришлём уведомление, когда оно применится." : "Изменение выполнено оператором, абонент получил уведомление.");
    toast(queued ? "Принято" : "Выполнено", queued ? "Вступит в силу через 5 минут, до этого его можно отменить в карточке договора" : "Изменение применено, заявка закрыта", "good"); ctx.refresh?.(); ctx.changed?.();
  } catch (ex) { b.classList.remove("is-loading"); toast("Не получилось", ex.message, "bad"); }
}
// Один раз вешаем обработчики на весь список (делегирование): карточки приходят и обновляются сами, а обработчики остаются.
// ctx = { refresh: мягко перечитать список, changed: обновить счётчики }
function wireReqs(root, ctx = {}) {
  root._ctx = ctx;
  if (root._wired) return;
  root._wired = true;
  wireSeg(root, { lvl: (v, g) => prioPick(v, g, root) });
  root.addEventListener("submit", (e) => e.preventDefault());
  root.addEventListener("click", (e) => {
    const t = e.target, c = root._ctx; let b;
    if ((b = t.closest("[data-open]"))) { e.preventDefault(); openCard(Number(b.dataset.open)); }
    else if ((b = t.closest("[data-take]"))) takeReq(b, c);
    else if ((b = t.closest("[data-done]"))) doneReq(b, c);
    else if ((b = t.closest("[data-chat]"))) openChat(Number(b.dataset.chat), "staff", { onChange: () => c.refresh?.() });
    else if ((b = t.closest("[data-apply]"))) applyReq(b, c);
  });
}

// ---- обращения гостей ----
function inqCard(r) {
  const [t, k] = REQ_STATUS[r.status];
  return h`<article class="req-card"><div class="inline-row"><span class="badge ${k}">${t}</span><strong>${INQ_KIND[r.kind]}</strong>
    <span><b>${r.name}</b>${r.phone ? h` · <a class="tel" href="tel:${r.phone}">${phoneFmt(r.phone)}</a>` : ""}${r.email ? h` · ${r.email}` : ""}</span>${r.at_night ? h`<span class="badge night">ночью</span>` : ""}<span class="muted small">${ago(r.created_at)}</span></div>
    ${lvlBox({ ...r, status: r.status }, "inquiry")}
    <p class="rc-body">${r.body}</p>${r.answer ? h`<div class="answer small"><b>Итог:</b> ${r.answer}</div>` : ""}
    ${isOpen(r) ? h`<form data-id="${r.id}"><textarea class="input" name="answer" placeholder="Заметка или итог (что сказали клиенту)" aria-label="Итог по обращению" maxlength="2000"></textarea>
      <div class="rc-actions"><button class="btn small" type="button" data-s="done">Обработано</button><button class="btn soft small" type="button" data-s="in_work">Взять в работу</button><button class="btn ghost small" type="button" data-s="rejected">Отклонить</button></div></form>` : ""}</article>`;
}
function cbCard(r) {
  return h`<article class="req-card" data-cb="${r.id}"><div class="inline-row"><strong>${r.name}</strong><a class="tel" href="tel:${r.phone}">${phoneFmt(r.phone)}</a>
    ${r.at_night ? h`<span class="badge night">просил ночью</span>` : ""}${r.attempts ? h`<span class="badge warn">звонили: ${r.attempts} ${plural(r.attempts, "раз", "раза", "раз")}, не ответил</span>` : ""}<span class="muted small">${ago(r.created_at)}</span></div>
    ${r.body ? h`<p class="rc-body">${r.body}</p>` : ""}
    <div class="rc-actions"><button class="btn small" type="button" data-call="reached">Дозвонился</button><button class="btn soft small" type="button" data-call="no_answer">Не дозвонился</button></div></article>`;
}
function wireInqs(root, ctx = {}) {
  root._ctx = ctx;
  if (root._wired) return;
  root._wired = true;
  wireSeg(root, { lvl: (v, g) => prioPick(v, g, root) });
  root.addEventListener("submit", (e) => e.preventDefault());
  root.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-s], [data-call]"); if (!b) return;
    const c = root._ctx;
    if (b.dataset.call) {
      const card = b.closest("[data-cb]"), id = Number(card.dataset.cb);
      b.classList.add("is-loading");
      try {
        await Connect.admin.callResult(id, b.dataset.call);
        toast(b.dataset.call === "reached" ? "Готово" : "Записали попытку", b.dataset.call === "reached" ? "Обращение закрыто" : "Он останется в списке — позвоните позже", "good");
        c.refresh?.();
      } catch (ex) { b.classList.remove("is-loading"); toast("Не получилось", ex.message, "bad"); }
      return;
    }
    const f = b.closest("form"), answer = f.answer.value.trim();
    if (answer.length < 2) { toast("Напишите итог", "Он останется в базе для коллег", "bad"); f.answer.focus(); return; }
    b.classList.add("is-loading");
    try { await Connect.admin.answerInquiry(f.dataset.id, b.dataset.s, answer); toast("Сохранено", "Статус обращения обновлён", "good"); c.refresh?.(); }
    catch (ex) { b.classList.remove("is-loading"); toast("Не получилось", ex.message, "bad"); }
  });
}

// ── Линия счётчиков (главная) и блок чисел (страница «Заявки») ──
let kpiPeriod = "today";
const PERIODS = [["today", "Сегодня"], ["3d", "3 дня"], ["7d", "Неделя"]];
const PERIOD_WORD = { today: "сегодня", "3d": "за 3 дня", "7d": "за неделю" };
const tile = (v, k, cls = "") => h`<div class="kpi-tile ${cls}"><span class="kv">${v}</span><span class="kk">${k}</span></div>`;
function kpiBody(s, cbN) {
  const done = { today: s.done_today, "3d": s.done_3d, "7d": s.done_7d }[kpiPeriod];
  return h`<div class="kpi-line">${tile(s.open_requests, "Открыто сейчас", s.open_requests ? "alert" : "")}${tile(s.in_work_requests, "В работе")}${tile(s.overdue_requests, "Просрочено", s.overdue_requests ? "alert" : "")}
    ${tile(done, `Решено ${PERIOD_WORD[kpiPeriod]}`, "good")}${tile(s.new_today, "Пришло сегодня")}</div>
    <div class="kpi-links">${can("inquiries.handle") ? h`<a href="#/inquiries">Обращения гостей <b>${s.open_inquiries}</b></a>` : ""}${cbN != null ? h`<a href="#/inquiries?tab=callback">Перезвонить <b>${cbN}</b></a>` : ""}
      ${can("services.confirm") ? h`<a href="#/tasks">Ждут мастера <b>${s.pending_services}</b></a>` : ""}${can("subscribers.view") && s.pending_changes ? h`<a href="#chg">Изменений в очереди <b>${s.pending_changes}</b></a>` : ""}${can("subscribers.view") ? h`<a href="#/subscribers">Должники <b>${s.debtors}</b></a>` : ""}</div>`;
}
const chgBody = (rows) => h`<div class="card-head"><h2>Изменения в очереди</h2><span class="muted small">Вступают в силу сами, до этого их можно отменить</span></div>
  ${rows.map((q) => h`<div class="q-row"><span><b>${q.summary}</b> · ${q.subscriber}, № ${q.number} · ${leftWord(q.apply_at)} · поставил: ${q.requested_name || "система"}</span>
    ${q.requested_by === me.id || me.role === "owner" || me.role === "root" ? h`<button class="btn ghost small" type="button" data-cancel="${q.id}">Отменить</button>` : ""}</div>`)}`;
const sumBody = (s) => h`<div class="kpi-line">${tile(s.open, "Открытые", s.open ? "alert" : "")}${tile(s.in_work, "В работе")}${tile(s.overdue, "Просрочено", s.overdue ? "alert" : "")}${tile(s.closed, "Закрытые", "good")}${tile(s.total, "Всего")}${tile(s.mine, "Мои в работе")}</div>`;

// ── Смена своего пароля (красный блок в «Сотрудниках» и окно по значку-аватару) ──
const pwForm = () => h`<form class="inline-form" data-pw novalidate>
  <div class="field"><label>Текущий пароль</label><input class="input" name="old" type="password" autocomplete="current-password"></div>
  <div class="field"><label>Новый пароль (8+ знаков, буквы и цифры)</label><input class="input" name="new" type="password" autocomplete="new-password"></div>
  <p class="error-text full" data-err role="alert"></p><div class="full"><button class="btn danger" type="submit">Сменить пароль</button></div></form>`;
function wirePw(root, done) {
  $("[data-pw]", root).addEventListener("submit", async (e) => {
    e.preventDefault(); const f = e.currentTarget, err = $("[data-err]", f); err.textContent = "";
    try { await Connect.admin.changeMyPassword(f.old.value, f.new.value); toast("Пароль изменён", "Используйте его при следующем входе", "good"); f.reset(); done?.(); }
    catch (ex) { err.textContent = ex.message; }
  });
}
function openPassword() {
  const m = modal(h`<h3>Сменить свой пароль</h3><p class="muted small">Пароль защищает данные абонентов. Меняйте его, если кто-то мог его подсмотреть.</p>${pwForm()}<div class="kit-actions"><button class="btn ghost" type="button" data-no>Закрыть</button></div>`, { label: "Сменить пароль" });
  $("[data-no]", m.box).addEventListener("click", () => m.close());
  wirePw(m.box, () => m.close());
  $("input", m.box).focus();
}

// ── Управление договором: состояние, тариф, услуги, пароль. Всё на виду, каждое действие — через понятное окно «Вы уверены?» ──
const NEED_MASTER = new Set(["STATIC_IP", "ROUTER", "TVBOX"]);
const leftWord = (at) => { const m = Math.max(0, Math.ceil((new Date(at) - Date.now()) / 60000)); return m ? `вступит в силу через ${m} мин` : "вступит в силу с минуты на минуту"; };
const DELAY_NOTE = " Изменение вступит в силу через 5 минут, до этого его можно отменить.";
let CATALOG = null;     // тарифы и услуги меняются редко — читаем один раз
async function catalog() {
  if (!CATALOG) { const [t, s] = await Promise.all([Connect.admin.tariffs(), Connect.admin.services()]); CATALOG = { tariffs: t.filter((x) => x.active !== false), services: s }; }
  return CATALOG;
}
const manageAny = () => can("tariff.change") || can("services.manage") || can("contract.status") || can("password.reset");
function manageHtml(c, cat, pick) {
  const have = new Set((c.services || []).map((x) => x.code)), wait = new Map((c.pending_services || []).map((x) => [x.code, x])), chosen = pick || c.tariff_code;
  return h`<h3 class="mb3">Управление договором</h3>
    ${(c.pending_changes || []).length ? h`<div class="mg-queue" role="status"><b>Ждут применения</b>${c.pending_changes.map((q) => h`<div class="q-row"><span>${q.summary} · ${leftWord(q.apply_at)} · поставил: ${q.requested_name || "система"}</span><button class="btn ghost small" type="button" data-cancel="${q.id}">Отменить</button></div>`)}</div>` : ""}
    ${can("contract.status") && c.status !== "closed" ? h`<div class="mg-sec"><h4>Состояние договора</h4>
      ${seg({ name: "cstatus", label: "Состояние договора", value: c.status, options: [["active", "Действует"], ["paused", "Приостановлен"]] })}
      <p class="hint">При приостановке интернет отключается, абонент получает уведомление.</p></div>` : ""}
    ${can("tariff.change") ? h`<div class="mg-sec"><h4>Тариф</h4><div class="tar-grid" role="radiogroup" aria-label="Тариф">${cat.tariffs.map((t) =>
      h`<button type="button" class="tar ${t.code === c.tariff_code ? "now" : ""}" role="radio" aria-checked="${t.code === chosen}" data-tar="${t.code}"><b>${t.name}</b><span>${rub(t.price_kop)}/мес</span></button>`)}</div>
      <div><button class="btn small" type="button" id="tar-go" ${chosen !== c.tariff_code ? "" : raw("disabled")}>Сменить тариф</button></div></div>` : ""}
    ${can("services.manage") ? h`<div class="mg-sec"><h4>Услуги</h4>${cat.services.map((x) => {
      const on = have.has(x.code), w = wait.get(x.code);
      return h`<div class="svc-row"><div class="svc-name"><b>${x.name}</b><small>${rub(x.price_kop)}/мес${NEED_MASTER.has(x.code) ? " · подключает мастер" : ""}</small></div>
        ${on ? h`<span class="badge good">Подключена</span><button class="btn ghost small" type="button" data-svc="${x.code}" data-on="0">Отключить</button>`
          : w ? h`<span class="badge warn">Ждёт мастера</span>`
          : h`<span class="badge">Не подключена</span><button class="btn small" type="button" data-svc="${x.code}" data-on="1">Подключить</button>`}
        ${w ? h`<div class="svc-wait">В ожидании отклика мастера: <b>${w.master_name || "мастер не назначен"}</b>${w.master_phone ? h`, тел. <b>${phoneFmt(w.master_phone)}</b>` : ""}. Услуга заработает после его подтверждения.</div>` : ""}</div>`;
    })}</div>` : ""}
    ${can("password.reset") ? h`<div class="mg-sec"><h4>Сброс пароля абонента</h4><div class="inline-row"><input class="input num" id="m-tail" inputmode="numeric" maxlength="4" placeholder="Последние 4 цифры паспорта" aria-label="Последние 4 цифры паспорта" style="max-width:240px"><button class="btn soft small" id="m-reset" type="button">Выдать временный пароль</button></div>
      <p class="hint">Пароль абонента никто не знает. Оператор называет цифры паспорта по телефону — совпало, система выдаёт временный пароль.</p><div id="m-res" role="status"></div></div>` : ""}`;
}
async function mountManage(host, c0, id, redrawAll) {
  let c = c0, pick = null;
  const cat = await catalog();
  const paint = () => { host.innerHTML = String(manageHtml(c, cat, pick)); };
  const reload = async () => { c = await Connect.admin.contract(id); pick = null; paint(); };      // перерисовываем только этот блок, не всю карточку
  paint();
  wireSeg(host, { cstatus: async (v) => {
    const pause = v === "paused";
    if (!(await ask({ title: pause ? "Приостановить договор?" : "Возобновить договор?", text: (pause ? "Интернет у абонента отключится. Он получит уведомление." : "Интернет снова заработает, абонент получит уведомление.") + DELAY_NOTE, ok: pause ? "Приостановить" : "Возобновить", danger: pause }))) return false;
    const r = await Connect.admin.setStatus(id, v); toast(r.pending ? "Принято" : "Состояние изменено", r.pending ? "Вступит в силу через 5 минут" : "", "good"); redrawAll();
  } });
  host.addEventListener("click", async (e) => {
    let b;
    if ((b = e.target.closest("[data-tar]"))) {
      pick = b.dataset.tar;
      $$("[data-tar]", host).forEach((x) => x.setAttribute("aria-checked", String(x === b)));
      $("#tar-go", host).disabled = pick === c.tariff_code;
    } else if ((b = e.target.closest("#tar-go"))) {
      const t = cat.tariffs.find((x) => x.code === pick); if (!t) return;
      if (!(await ask({ title: `Перейти на тариф «${t.name}»?`, text: `Стоимость станет ${rub(t.price_kop)} в месяц. Абонент получит уведомление.` + DELAY_NOTE, ok: "Сменить тариф" }))) return;
      b.classList.add("is-loading");
      try { const r = await Connect.admin.setTariff(id, pick); toast(r.pending ? "Принято" : "Тариф изменён", r.pending ? "Вступит в силу через 5 минут. Абонент уже уведомлён" : "Абонент получил уведомление", "good"); redrawAll(); } catch (ex) { b.classList.remove("is-loading"); toast("Не получилось", ex.message, "bad"); }
    } else if ((b = e.target.closest("[data-svc]"))) {
      const code = b.dataset.svc, on = b.dataset.on === "1", s = cat.services.find((x) => x.code === code);
      const text = !on ? "Услуга перестанет действовать, плата за неё прекратится." + DELAY_NOTE : NEED_MASTER.has(code) ? "Заказ уйдёт мастеру. Услуга заработает только после его подтверждения, до этого денег за неё не берём." : `Услуга подключится за ${rub(s.price_kop)} в месяц.` + DELAY_NOTE;
      if (!(await ask({ title: `${on ? "Подключить" : "Отключить"} «${s.name}»?`, text, ok: on ? "Подключить" : "Отключить", danger: !on }))) return;
      b.classList.add("is-loading");
      try {
        const r = await Connect.admin.setService(id, code, on);
        if ("master_name" in r) toast("Заказ отправлен мастеру", `${r.master_name || "мастер не назначен"}${r.master_phone ? ", " + phoneFmt(r.master_phone) : ""}`, "good");
        else toast(r.pending ? "Принято" : on ? "Услуга подключена" : "Услуга отключена", r.pending ? "Вступит в силу через 5 минут" : "Абонент получил уведомление", "good");
        await reload();
      } catch (ex) { b.classList.remove("is-loading"); toast("Не получилось", ex.message, "bad"); }
    } else if ((b = e.target.closest("[data-cancel]"))) {
      try { await Connect.admin.cancelChange(Number(b.dataset.cancel)); toast("Изменение отменено", "Ничего не изменилось, абонент уведомлён", "good"); await reload(); }
      catch (ex) { toast("Не получилось", ex.message, "bad"); }
    } else if ((b = e.target.closest("#m-reset"))) {
      const tail = $("#m-tail", host).value.trim(), out = $("#m-res", host);
      if (!/^\d{4}$/.test(tail)) { out.innerHTML = '<p class="error-text">Нужны ровно 4 цифры.</p>'; return; }
      try {
        const r = await Connect.admin.resetSubscriberPassword(id, tail);
        out.innerHTML = h`<div class="answer"><b>Временный пароль: <span class="num">${r.temp_password}</span></b><p class="small">${r.note} Показывается один раз.</p></div>`.s;
        $("#m-tail", host).value = "";
      } catch (ex) { out.innerHTML = h`<p class="error-text">${ex.message}</p>`.s; }
    }
  });
}

const PAGES = {
  async "" () {
    const [s, reqs, cb, chg] = await Promise.all([Connect.admin.stats(), can("requests.handle") ? Connect.admin.requests("open") : Promise.resolve([]),
      can("inquiries.handle") ? Connect.admin.callbacks().catch(() => []) : Promise.resolve(null),
      can("subscribers.view") ? Connect.admin.changes().catch(() => []) : Promise.resolve([])]);
    const html = h`${head(`Здравствуйте, ${user.name.split(" ")[1] || user.name}`, "Что требует внимания сегодня")}
      <section class="card kpi" id="kpi"><div class="kpi-top"><h2>Заявки</h2>${seg({ name: "period", label: "За какой период показать решённые", value: kpiPeriod, options: PERIODS })}</div>
        <div id="kpi-body">${kpiBody(s, cb?.length ?? null)}</div></section>
      <section class="card mt4" id="chg" ${chg.length ? "" : raw("hidden")}>${chgBody(chg)}</section>
      ${can("requests.handle") ? h`<section class="card mt4"><div class="card-head"><h2>Свежие заявки</h2><a class="small" href="#/requests">Все заявки</a></div><div id="list"></div></section>` : ""}`;
    let last = s, lastCb = cb?.length ?? null;
    const list = () => $("#list");
    const sync = (rows) => list() && syncCards(list(), rows.slice(0, 5), (r) => reqCard(r), empty("check", "Очередь пуста", "Новых заявок нет — можно выдохнуть."));
    const refresh = async () => {
      const [st, rows, c2, ch2] = await Promise.all([Connect.admin.stats(), can("requests.handle") ? Connect.admin.requests("open") : Promise.resolve([]), can("inquiries.handle") ? Connect.admin.callbacks().catch(() => lastCb) : Promise.resolve(null),
        can("subscribers.view") ? Connect.admin.changes().catch(() => []) : Promise.resolve([])]);
      last = st; lastCb = Array.isArray(c2) ? c2.length : lastCb;
      if ($("#chg")) { $("#chg").innerHTML = String(chgBody(ch2)); $("#chg").hidden = !ch2.length; }
      if ($("#kpi-body")) $("#kpi-body").innerHTML = String(kpiBody(st, lastCb));
      sync(rows);
    };
    return { title: "Обзор", html, refresh, after: () => {
      $("#chg")?.addEventListener("click", async (e) => {
        const b = e.target.closest("[data-cancel]"); if (!b) return;
        try { await Connect.admin.cancelChange(Number(b.dataset.cancel)); toast("Изменение отменено", "Ничего не изменилось", "good"); refresh(); } catch (ex) { toast("Не получилось", ex.message, "bad"); }
      });
      wireSeg($("#kpi"), { period: (v) => { kpiPeriod = v; $("#kpi-body").innerHTML = String(kpiBody(last, lastCb)); } });
      if (list()) { wireReqs(list(), { refresh, changed: refresh }); sync(reqs); }
    } };
  },

  async subscribers() {
    const html = h`${head("Абоненты", "Поиск по ФИО, телефону или номеру договора")}
      <section class="card"><div class="toolbar"><div class="search">${icon("search")}<input class="input" id="q" type="search" placeholder="Фамилия, телефон или номер договора" aria-label="Поиск абонента"></div>
        <button class="chip" id="debt" type="button" aria-pressed="false">Только должники</button></div>
        <div class="table-wrap"><table class="t"><thead><tr><th>Абонент</th><th>Договор</th><th>Телефон</th><th>Тариф</th><th class="r">Баланс</th><th>Статус</th></tr></thead><tbody id="rows"></tbody></table></div>
        <p class="center mt4"><button class="btn soft" id="more" type="button" hidden>Показать ещё</button></p></section>`;
    const after = () => {
      let offset = 0, q = "", debt = false, timer;
      const load = async (append = false) => {
        const rows = await Connect.admin.subscribers({ q, debtors: debt, offset });
        const body = rows.map((r) => { const [t, k] = STATUS[r.status]; return h`<tr class="row" tabindex="0" data-id="${r.contract_id}"><td><b>${r.full_name}</b></td><td class="num">${r.number}</td><td class="num">${phoneFmt(r.phone)}</td><td>${r.tariff_code}</td>
          <td class="r num ${r.balance_kop < 0 ? "neg" : ""}">${rub(r.balance_kop)}</td><td><span class="badge ${k}">${t}</span></td></tr>`; }).map(String).join("");
        $("#rows").innerHTML = (append ? $("#rows").innerHTML : "") + (body || (append ? "" : `<tr><td colspan="6">${empty("search", "Никого не нашли", "Проверьте написание или сбросьте фильтр.")}</td></tr>`));
        $("#more").hidden = rows.length < 50;
      };
      $("#q").addEventListener("input", (e) => { clearTimeout(timer); timer = setTimeout(() => { q = e.target.value.trim(); offset = 0; load(); }, 250); });
      $("#debt").addEventListener("click", (e) => { debt = !debt; e.currentTarget.setAttribute("aria-pressed", String(debt)); offset = 0; load(); });
      $("#more").addEventListener("click", () => { offset += 50; load(true); });
      $("#rows").addEventListener("click", (e) => { const tr = e.target.closest("tr[data-id]"); if (tr) openCard(Number(tr.dataset.id)); });
      $("#rows").addEventListener("keydown", (e) => { if (e.key === "Enter") { const tr = e.target.closest("tr[data-id]"); if (tr) openCard(Number(tr.dataset.id)); } });
      load();
    };
    return { title: "Абоненты", html, after };
  },

  // Заявки: сверху — блок с числами (открытые, в работе, закрытые, всего), ниже — список, который обновляется сам
  async requests() {
    const sum0 = await Connect.admin.requestsSummary();
    const html = h`${head("Заявки")}
      <section class="card kpi" id="sum">${sumBody(sum0)}</section>
      <div class="tabs mt4" role="tablist" aria-label="Статус заявок"><button role="tab" type="button" data-s="open" aria-selected="true">Открытые</button><button role="tab" type="button" data-s="closed" aria-selected="false">Закрытые</button></div>
      <section class="card mt4" id="list"></section>`;
    let st = "open", token = 0;
    const load = async (soft) => {
      const my = ++token;
      const [rows, sm] = await Promise.all([Connect.admin.requests(st), Connect.admin.requestsSummary()]);
      if (my !== token || !$("#list")) return;
      if (!soft) $("#list").innerHTML = "";
      syncCards($("#list"), rows, (r) => reqCard(r), empty("check", "Здесь пусто", st === "open" ? "Все заявки обработаны." : "Закрытых заявок пока нет."));
      $("#sum").innerHTML = String(sumBody(sm));
    };
    return { title: "Заявки", html, refresh: () => load(true), after: () => {
      wireReqs($("#list"), { refresh: () => load(true), changed: () => load(true) });
      $$(".tabs [data-s]").forEach((b) => b.addEventListener("click", () => { st = b.dataset.s; $$(".tabs [data-s]").forEach((x) => x.setAttribute("aria-selected", String(x === b))); load(false); }));
      load(false);
    } };
  },

  // Обращения гостей: «Открытые», «Перезвонить» (звонили ночью или не дозвонились) и «Закрытые»
  async inquiries() {
    const cbs0 = await Connect.admin.callbacks().catch(() => []);
    let st = /tab=callback/.test(location.hash) ? "callback" : "open", token = 0;
    const html = h`${head("Обращения гостей", "Заявки с сайта от людей, у которых ещё нет договора")}
      <div class="tabs" role="tablist" aria-label="Раздел обращений"><button role="tab" type="button" data-s="open" aria-selected="${st === "open"}">Открытые</button>
        <button role="tab" type="button" data-s="callback" aria-selected="${st === "callback"}">Перезвонить <span class="chat-n" id="cb-n" ${cbs0.length ? "" : "hidden"}>${cbs0.length}</span></button>
        <button role="tab" type="button" data-s="closed" aria-selected="false">Закрытые</button></div>
      <section class="card mt4" id="list"></section>`;
    const load = async (soft) => {
      const my = ++token, list = $("#list");
      if (soft && hasDraft(list)) return;                 // пишут итог — не перерисовываем
      const [rows, cbs] = await Promise.all([st === "callback" ? Connect.admin.callbacks() : Connect.admin.inquiries(st), Connect.admin.callbacks().catch(() => [])]);
      if (my !== token || !$("#list")) return;
      const n = $("#cb-n"); if (n) { n.textContent = cbs.length; n.hidden = !cbs.length; }
      const drawCard = st === "callback" ? cbCard : inqCard;
      list.innerHTML = rows.length ? rows.map(drawCard).map(String).join("")
        : String(empty("check", "Здесь пусто", st === "callback" ? "Некому перезванивать — все дозвонились." : st === "open" ? "Все обращения разобраны." : "Закрытых обращений пока нет."));
    };
    return { title: "Обращения", html, refresh: () => load(true), after: () => {
      wireInqs($("#list"), { refresh: () => load(false) });
      $$(".tabs [data-s]").forEach((b) => b.addEventListener("click", () => { st = b.dataset.s; $$(".tabs [data-s]").forEach((x) => x.setAttribute("aria-selected", String(x === b))); load(false); }));
      load(false);
    } };
  },

  // Задачи мастера: заказы услуг (внешний IP, роутер, приставка). Подтвердить может только тот, за кем заказ закреплён.
  async tasks() {
    const boss = me.role === "owner" || me.role === "root";
    const draw = (t) => {
      const mine = t.assigned_to == null || t.assigned_to === me.id || boss;
      return h`<article class="req-card" data-task="${t.contract_id}" data-code="${t.code}"><div class="inline-row"><span class="badge warn">Ждёт мастера</span><strong>${t.service}</strong><span class="muted small">${rub(t.price_kop)}/мес · заказ ${ago(t.requested_at)}</span></div>
        <p class="rc-body"><b>${t.subscriber}</b> · договор № ${t.number}${t.subscriber_phone ? h` · <a class="tel" href="tel:${t.subscriber_phone}">${phoneFmt(t.subscriber_phone)}</a>` : ""}<br>${t.service_address || "Адрес уточняется"}</p>
        <p class="small muted">Мастер: <b>${t.master_name || "не назначен"}</b>${t.master_phone ? h`, ${phoneFmt(t.master_phone)}` : ""}${t.requested_name ? h` · оформил: ${t.requested_name}` : ""}</p>
        ${mine ? h`<div class="rc-actions"><button class="btn small" type="button" data-ok>Подтвердить подключение</button><button class="btn ghost small" type="button" data-no>Отклонить</button></div>`
          : h`<p class="small muted">Подтвердить может только закреплённый мастер.</p>`}</article>`;
    };
    const none = empty("check", "Задач нет", "Заказы на подключение услуг появятся здесь.");
    const load = async () => { const rows = await Connect.admin.tasks(), el = $("#list"); if (!el) return; el.innerHTML = rows.length ? rows.map(draw).map(String).join("") : String(none); };
    const html = h`${head("Задачи мастера", "Услуги, которые оператор заказал и которые ждут вашего подтверждения")}<section class="card" id="list"></section>`;
    return { title: "Задачи", html, refresh: load, after: () => {
      load();
      $("#list").addEventListener("click", async (e) => {
        const b = e.target.closest("[data-ok], [data-no]"); if (!b) return;
        const card = b.closest("[data-task]"), cid = Number(card.dataset.task), code = card.dataset.code, name = $("strong", card).textContent;
        if (b.hasAttribute("data-ok")) {
          if (!(await ask({ title: `Подтвердить «${name}»?`, text: "Услуга станет действующей, плата начнётся с сегодняшнего дня. Абонент получит уведомление.", ok: "Подтвердить" }))) return;
          try { await Connect.admin.confirmTask(cid, code); toast("Услуга подключена", "Абонент получил уведомление", "good"); load(); } catch (ex) { toast("Не получилось", ex.message, "bad"); }
        } else {
          const why = await ask({ title: `Отклонить «${name}»?`, text: "Заказ будет удалён. Абонент увидит причину.", ok: "Отклонить", danger: true, input: { label: "Причина (её увидит абонент)", min: 3, placeholder: "Например: нет технической возможности по адресу" } });
          if (!why) return;
          try { await Connect.admin.declineTask(cid, code, why); toast("Заказ отклонён", "Абонент получил причину", "good"); load(); } catch (ex) { toast("Не получилось", ex.message, "bad"); }
        }
      });
    } };
  },

  async staff() {
    const [list, rl, deps] = await Promise.all([Connect.admin.staff(), Connect.admin.roles(), Connect.admin.departments()]);
    const manage = can("staff.manage"), lower = (rank) => rank < me.rank;
    const opts = rl.roles.filter((r) => lower(r.rank));
    const note = flash; flash = null;
    const tag = (x) => !x.active ? ["Отключён", "bad"] : x.locked ? ["Заблокирован входом", "warn"] : ["Работает", "good"];
    const html = h`${head("Сотрудники", `${list.filter((x) => x.active).length} работают. Управлять можно теми, кто ниже вас по должности.`)}
      ${note ? h`<div class="card answer"><b>${note.title}</b><p class="num" style="font-size:20px;margin:6px 0">${note.text}</p><p class="small">Передайте лично. Показывается один раз: в базе остаётся только хэш.</p></div>` : ""}
      ${manage && opts.length ? h`<section class="card"><h2>Новый сотрудник</h2><form class="inline-form" id="nf" novalidate>
        <div class="field"><label for="n-login">Логин</label><input class="input" id="n-login" placeholder="operator11" autocomplete="off"></div>
        <div class="field"><label for="n-name">ФИО</label><input class="input" id="n-name" placeholder="Иванова Мария Петровна" autocomplete="off"></div>
        <div class="field"><label for="n-role">Роль</label><select class="input" id="n-role">${opts.map((r) => h`<option value="${r.code}">${r.name}</option>`)}</select></div>
        <div class="field"><label for="n-title">Должность</label><input class="input" id="n-title" placeholder="Оператор колл-центра"></div>
        <div class="field"><label for="n-dep">Отдел</label><select class="input" id="n-dep"><option value="">Не указан</option>${deps.map((d) => h`<option value="${d.code}">${d.name}</option>`)}</select></div>
        <p class="error-text full" id="n-err" role="alert"></p><div class="full"><button class="btn" id="n-go">Создать и выдать пароль</button></div></form></section>` : ""}
      <section class="card mt4"><div class="table-wrap"><table class="t"><thead><tr><th>Сотрудник</th><th>Роль и отдел</th>${manage ? h`<th>Управление</th>` : ""}</tr></thead><tbody>
      ${list.map((x) => { const [t, k] = tag(x), mine = x.id === me.id, can2 = manage && !mine && lower(x.rank); return h`<tr><td><b>${x.full_name}</b><br><small class="muted">${x.login}${x.title ? " · " + x.title : ""}</small><br><span class="badge ${k}">${t}</span></td>
        <td><span class="badge ${x.role === "owner" || x.role === "root" ? "good" : ""}">${x.role_name}</span><br><small class="muted">${x.department_name || "—"}${x.overrides ? " · личных исключений: " + x.overrides : ""}</small><br><small class="muted">действовал: ${x.last_action ? ago(x.last_action) : "—"}</small></td>
        ${manage ? h`<td><div class="acts">${can2 ? h`<select class="input small" data-role="${x.id}" aria-label="Роль">${opts.map((r) => h`<option value="${r.code}" ${r.code === x.role ? raw("selected") : ""}>${r.name}</option>`)}</select>
          <button class="btn soft small" data-act="toggle" data-id="${x.id}" data-on="${x.active ? 0 : 1}">${x.active ? "Отключить" : "Включить"}</button>
          <button class="btn ghost small" data-act="reset" data-id="${x.id}">Сбросить пароль</button>
          <button class="btn ghost small" data-act="perms" data-id="${x.id}" data-name="${x.full_name}">Права человека</button>` : mine ? h`<span class="muted small">это вы</span>` : h`<span class="muted small">выше или равен вам</span>`}</div></td>` : ""}</tr>`; })}
      </tbody></table></div></section>
      <section class="card danger-zone mt4" id="pw-box"><h2>Сменить свой пароль</h2><p class="small">Это ваш личный пароль для входа. Он защищает данные абонентов — меняйте его, если кто-то мог его подсмотреть.</p>${pwForm()}</section>`;
    const after = () => {
      wirePw($("#pw-box"));
      $("#nf")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const err = $("#n-err"); err.textContent = "";
        const body = { login: $("#n-login").value.trim().toLowerCase(), full_name: $("#n-name").value.trim(), role: $("#n-role").value, title: $("#n-title").value.trim(), department: $("#n-dep").value || null };
        try { const r = await Connect.admin.createStaff(body); flash = { title: `Создан ${r.login}. Временный пароль:`, text: r.temp_password }; route(); }
        catch (ex) { err.textContent = ex.message; }
      });
      $$("[data-role]").forEach((sel) => sel.addEventListener("change", async () => {
        try { await Connect.admin.updateStaff(sel.dataset.role, { role: sel.value }); toast("Роль изменена", "", "good"); route(); }
        catch (ex) { toast("Не получилось", ex.message, "bad"); route(); }
      }));
      $$("[data-act]").forEach((b) => b.addEventListener("click", async () => {
        try {
          if (b.dataset.act === "perms") return openPersonPerms(b.dataset.id, b.dataset.name, rl);
          if (b.dataset.act === "toggle") { await Connect.admin.updateStaff(b.dataset.id, { active: b.dataset.on === "1" }); toast("Готово", "", "good"); }
          else { const r = await Connect.admin.resetStaffPassword(b.dataset.id); flash = { title: "Временный пароль:", text: r.temp_password }; }
          route();
        } catch (ex) { toast("Не получилось", ex.message, "bad"); }
      }));
    };
    return { title: "Сотрудники", html, after };
  },

  async roles() {
    const rl = await Connect.admin.roles(), owner = me.role === "owner" || me.role === "root";
    const groups = [...new Set(rl.permissions.map((p) => p.grp))];
    const html = h`${head("Роли и права", owner ? "Вы — Глава или Разработчик: можно раздавать и отбирать права. Права Главы и Разработчика не меняются." : "Кто что может в системе. Менять права могут только Глава компании и Разработчик системы.")}
      <section class="card"><div class="table-wrap"><table class="t perm"><thead><tr><th>Право</th>${rl.roles.map((r) => h`<th class="c" title="${r.description}">${r.name}<br><small class="muted">ранг ${r.rank} · ${r.staff_count} чел.</small></th>`)}</tr></thead><tbody>
      ${groups.map((g) => h`<tr><td colspan="${rl.roles.length + 1}"><b>${g}</b></td></tr>${rl.permissions.filter((p) => p.grp === g).map((p) => h`<tr><td>${p.description}<br><small class="muted">${p.code}</small></td>
        ${rl.roles.map((r) => { const on = r.permissions.includes(p.code); return owner && r.code !== "owner" && r.code !== "root" ? h`<td class="c"><input type="checkbox" data-role="${r.code}" data-perm="${p.code}" ${on ? raw("checked") : ""} aria-label="${r.name}: ${p.description}"></td>` : h`<td class="c">${on ? "✓" : "—"}</td>`; })}</tr>`)}`)}
      </tbody></table></div>
      ${owner ? h`<div class="inline-row mt4"><button class="btn" id="save-perms" type="button" disabled>Сохранить изменения</button><span class="muted small" id="perm-note">Отметьте или снимите права — изменения применятся сразу после сохранения.</span></div>` : ""}</section>
      <section class="card mt4"><h2>Описание ролей</h2>${rl.roles.map((r) => h`<p><b>${r.name}</b> — ${r.description}</p>`)}</section>`;
    const after = () => {
      const dirty = new Set();
      $$("input[data-role]").forEach((cb) => cb.addEventListener("change", () => { dirty.add(cb.dataset.role); $("#save-perms").disabled = false; }));
      $("#save-perms")?.addEventListener("click", async () => {
        try {
          for (const role of dirty) await Connect.admin.setRolePerms(role, $$(`input[data-role="${role}"]:checked`).map((c) => c.dataset.perm));
          toast("Права сохранены", `Изменено ролей: ${dirty.size}`, "good"); route();
        } catch (ex) { toast("Не получилось", ex.message, "bad"); }
      });
    };
    return { title: "Роли и права", html, after };
  },

  async audit() {
    if (!can("audit.view")) return { title: "Журнал", html: h`${head("Журнал действий")}<section class="card">${empty("shield", "Нет доступа", "Журнал виден только тем, у кого есть право «Читать журнал действий».")}</section>` };
    const people = can("staff.view") ? await Connect.admin.staff() : [];
    const row = (r) => h`<tr><td class="num">${dm(r.at)}, ${hm(r.at)}</td><td>${r.full_name || r.login || "система"}</td><td class="num">${r.number || "—"}</td><td>${ACTION[r.action] || r.action}</td><td class="muted">${(r.details || "").replace(/→ done$/, "→ выполнена").replace(/→ in_work$/, "→ в работе").replace(/→ rejected$/, "→ отклонена")}</td></tr>`;
    const html = h`${head("Журнал действий", "Кто и что делал с данными абонентов. Паспортные данные сюда не попадают — только факт просмотра.")}
      <section class="card"><div class="inline-row" style="flex-wrap:wrap;margin-bottom:12px">
        <select class="input small" id="f-action" aria-label="Действие"><option value="">Все действия</option>${Object.entries(ACTION).map(([k, v]) => h`<option value="${k}">${v}</option>`)}</select>
        ${people.length ? h`<select class="input small" id="f-staff" aria-label="Сотрудник"><option value="">Все сотрудники</option>${people.map((x) => h`<option value="${x.id}">${x.full_name}</option>`)}</select>` : ""}</div>
        <div class="table-wrap"><table class="t"><thead><tr><th>Когда</th><th>Сотрудник</th><th>Договор</th><th>Действие</th><th>Подробности</th></tr></thead><tbody id="a-rows"></tbody></table></div>
        <div class="inline-row mt4"><button class="btn soft small" id="a-more" type="button" hidden>Показать ещё</button><span class="muted small" id="a-empty"></span></div></section>`;
    const after = () => {
      let offset = 0;
      const load = async (reset) => {
        if (reset) { offset = 0; $("#a-rows").innerHTML = ""; }
        const rows = await Connect.admin.audit({ action: $("#f-action").value, staffId: $("#f-staff")?.value ?? "", offset });
        $("#a-rows").insertAdjacentHTML("beforeend", rows.map((r) => row(r)).map(String).join(""));
        offset += rows.length;
        $("#a-more").hidden = rows.length < 100;
        $("#a-empty").textContent = offset === 0 ? "Записей нет." : "";
      };
      $("#f-action").addEventListener("change", () => load(true)); $("#f-staff")?.addEventListener("change", () => load(true));
      $("#a-more").addEventListener("click", () => load(false));
      load(true);
    };
    return { title: "Журнал", html, after };
  },
};

async function openCard(id) {
  const scrim = document.createElement("div"), box = document.createElement("aside");
  scrim.className = "drawer-scrim"; box.className = "drawer"; box.setAttribute("role", "dialog"); box.setAttribute("aria-modal", "true"); box.setAttribute("aria-label", "Карточка договора");
  box.innerHTML = '<div class="skel sk-44"></div><div class="skel sk-160"></div><div class="skel sk-280"></div>';
  document.body.append(scrim, box);
  const prev = document.activeElement;
  const close = () => { scrim.remove(); box.remove(); removeEventListener("keydown", esc); prev?.focus?.(); };
  const esc = (e) => { if (e.key === "Escape") close(); };
  addEventListener("keydown", esc);
  scrim.addEventListener("click", close);
  try {
    const draw = async () => {
      const keepTop = box.scrollTop;
      const c = await Connect.admin.contract(id), [st, k] = STATUS[c.status];
      box.innerHTML = h`
        <div class="drawer-head"><div><h2>${c.surname} ${c.first_name} ${c.patronymic}</h2><p class="muted">Договор № ${c.number} · <span class="badge ${k}">${st}</span></p></div>
          <button class="icon-btn" type="button" id="x" aria-label="Закрыть">${icon("x")}</button></div>
        <div class="card"><p class="label">Баланс</p><p class="num stat"><span class="v ${c.balance_kop < 0 ? "neg" : ""}">${rub(c.balance_kop)}</span></p>
          <p class="muted small">Тариф ${c.tariff_name}, ${rub(c.monthly_fee_kop)} в месяц</p></div>
        <div class="card"><dl class="kv"><div><dt>Телефон</dt><dd class="num">${c.phone ? phoneFmt(c.phone) : "скрыт (нет права)"}</dd></div><div><dt>Почта</dt><dd>${c.email || "скрыта (нет права)"}</dd></div>
          <div><dt>Адрес подключения</dt><dd>${c.service_address || (can("subscribers.contacts") ? "уточняется" : "скрыт (нет права)")}</dd></div><div><dt>Заключён</dt><dd>${dmy(c.signed_at)}</dd></div>
          <div><dt>Паспорт</dt><dd class="num pass-mask" id="pass">${c.passport_mask || "не внесён"}</dd></div></dl>
          <p class="hint mt2">Паспорт целиком не показывается никому — только последние цифры. Ими сверяют личность при сбросе пароля.</p></div>
        ${manageAny() ? h`<div class="card" id="manage-host"></div>` : ""}
        ${can("operations.add") ? h`<div class="card"><h3 class="mb3">Провести операцию</h3>
          <form class="inline-form" id="op" novalidate>
            <div class="field full"><label>Тип операции</label>${seg({ name: "kind", label: "Тип операции", value: "payment", options: [["payment", "Платёж +"], ...(can("operations.refund") ? [["refund", "Возврат −"]] : []), ["correction", "Корректировка ±"]] })}</div>
            <div class="field"><label for="sum">Сумма, ₽</label><input class="input num" id="sum" inputmode="decimal" placeholder="500"></div>
            <div class="field full"><label for="cm">Комментарий</label><input class="input" id="cm" maxlength="500" placeholder="Почему проводим"></div>
            <p class="error-text full" id="op-err" role="alert"></p><div class="full"><button class="btn" id="op-go">Провести</button></div></form></div>` : ""}
        <div class="card"><h3 class="mb3">Заявки</h3>${c.requests.length ? c.requests.map((r) => reqCard({ ...r, name: "", number: c.number, contract_id: id }, false)) : empty("send", "Заявок нет", "Абонент пока не писал.")}</div>
        <div class="card"><h3 class="mb3">История операций</h3>${can("operations.add") ? "" : h`<p class="hint">Баланс может менять только Разработчик системы.</p>`}${!can("operations.view") ? empty("eye-off", "Нет доступа", "История денег недоступна вашей роли.") : c.operations.length ? h`<ul class="ops">${c.operations.slice(0, 25).map((o) => h`<li><span class="op-ico ${o.kind}">${icon(o.amount_kop > 0 ? "arrow-down" : "arrow-up")}</span>
          <div><strong>${o.title}</strong><span class="meta">${dm(o.happened_at)}${o.comment ? " · " + o.comment : ""}</span></div><div class="amt"><b class="num ${o.amount_kop > 0 ? "pos" : ""}">${rub(o.amount_kop, { sign: true })}</b><small class="num">${rub(o.balance_after_kop)}</small></div></li>`)}</ul>` : empty("list", "Пусто", "")}</div>`.s;
      $("#x", box).addEventListener("click", close);
      wireReqs(box, { refresh: draw });
      if (!box._segs) { box._segs = true; wireSeg(box, { kind: null }); }
      if ($("#manage-host", box)) mountManage($("#manage-host", box), c, id, draw);
      box.scrollTop = keepTop;
      $("#op", box)?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const kind = segValue(box, "kind"), raw = Number($("#sum", box).value.replace(",", ".").replace(/\s/g, "")), cm = $("#cm", box).value.trim(), err = $("#op-err", box);
        err.textContent = "";
        if (!Number.isFinite(raw) || raw === 0) { err.textContent = "Введите сумму в рублях"; return; }
        if (cm.length < 3) { err.textContent = "Напишите комментарий — он попадёт в историю"; return; }
        const kop = Math.round(Math.abs(raw) * 100) * (kind === "payment" ? 1 : kind === "refund" ? -1 : Math.sign(raw));
        const b = $("#op-go", box); b.classList.add("is-loading");
        try { await Connect.admin.addOperation(id, kind, kop, cm); toast("Операция проведена", `${rub(kop, { sign: true })}`, "good"); draw(); }
        catch (ex) { b.classList.remove("is-loading"); err.textContent = ex.message; }
      });
    };
    await draw();
    $("#x", box)?.focus();
  } catch (e) { close(); toast("Не удалось открыть карточку", e.message, "bad"); }
}

// Личные исключения: отметки по каждому праву; «из роли» помечено, снятая отметка у права из роли = запрет лично этому человеку
async function openPersonPerms(id, name, rl) {
  const cur = await Connect.admin.staffPerms(id);
  const base = new Set(cur.role_permissions), now = new Set([...base, ...cur.allow].filter((c) => !cur.deny.includes(c)));
  const mine = new Set(me.permissions), groups = [...new Set(rl.permissions.map((p) => p.grp))];
  const box = document.createElement("div");
  box.className = "card"; box.style.cssText = "position:fixed;inset:5% 4%;z-index:60;overflow:auto;box-shadow:0 20px 60px rgba(0,0,0,.35)";
  box.setAttribute("role", "dialog"); box.setAttribute("aria-label", "Права сотрудника");
  box.innerHTML = String(h`<h2>Права: ${name}</h2><p class="muted small">Галочка с пометкой «роль» — право от должности. Снимете — отнимете лично у этого человека. Право без пометки можно добавить лично, если оно есть у вас самих.</p>
    ${groups.map((g) => h`<h3 class="mt4">${g}</h3>${rl.permissions.filter((p) => p.grp === g).map((p) => {
      const can2 = base.has(p.code) || (mine.has(p.code) && p.code !== "staff.manage");
      return h`<label style="display:flex;gap:8px;align-items:flex-start;padding:4px 0"><input type="checkbox" data-p="${p.code}" ${now.has(p.code) ? raw("checked") : ""} ${can2 ? "" : raw("disabled")}><span>${p.description}${base.has(p.code) ? h` <span class="badge">роль</span>` : ""}</span></label>`;
    })}`)}
    <p class="error-text" id="pp-err" role="alert"></p>
    <div class="inline-row mt4"><button class="btn" id="pp-save" type="button">Сохранить</button><button class="btn ghost" id="pp-close" type="button">Закрыть</button></div>`);
  document.body.append(box);
  const close = () => box.remove();
  box.querySelector("#pp-close").addEventListener("click", close);
  box.addEventListener("keydown", (e) => { if (e.key === "Escape") close(); });
  box.querySelector("#pp-save").addEventListener("click", async () => {
    const on = new Set([...box.querySelectorAll("input[data-p]:checked")].map((c) => c.dataset.p));
    const allow = [...on].filter((c) => !base.has(c)), deny = [...base].filter((c) => !on.has(c));
    try { await Connect.admin.setStaffPerms(id, allow, deny); toast("Права сохранены", `+${allow.length} / −${deny.length}`, "good"); close(); route(); }
    catch (ex) { box.querySelector("#pp-err").textContent = ex.message; }
  });
  box.querySelector("input")?.focus();
}

// ---- живая лента: новые заявки приходят сами (Connect.live.staff, сервер app/routers/live.py) ----
let liveCounts = {};          // {requests: {red, orange, green, overdue}, inquiries: {...}} — открытые по уровням
let curKey = "";
function navBadge(k) {
  const c = liveCounts[k];
  if (!c) return "";
  const total = c.red + c.orange + c.green;
  if (!total) return "";
  const worst = c.red ? "red" : c.orange ? "orange" : "green";
  return h`<span class="nav-n ${worst}" title="Открытых: ${total}, срочных: ${c.red}, просрочено: ${c.overdue}">${total}</span>`;
}
let refreshTimer = 0, curRefresh = null;
// Мягкое обновление текущей страницы (ничего не перерисовывается целиком, текст в полях ответа не пропадает).
// Идёт само раз в 30 секунд и сразу, когда по живой ленте пришла новая заявка.
function softRefresh() { if (curRefresh && !document.hidden) curRefresh().catch(() => {}); }
setInterval(softRefresh, 30000);
function startLive() {
  if (!(can("requests.handle") || can("inquiries.handle")) || !window.EventSource) return;
  const dot = $("#live");
  Connect.live.staff((name, d) => {
    if (name === "online") { dot.hidden = false; dot.classList.remove("off"); }
    else if (name === "offline") dot.classList.add("off");
    else if (name === "hello" || name === "counts") { liveCounts = d; renderNav(curKey); }
    else if (name === "incoming") {
      const [lvl] = LVL[d.priority], what = d.src === "request" ? "Новая заявка" : "Новое обращение";
      toast(`${what} · ${lvl}`, `${d.name}${d.number ? " · № " + d.number : ""}: ${d.text}`, d.priority === "red" ? "bad" : d.priority === "orange" ? "warn" : "good");
      clearTimeout(refreshTimer); refreshTimer = setTimeout(softRefresh, 600);
    }
  });
}

// ---- шапка и меню-«капелька»: та же, что в кабинете абонента (js/cab/shell.js, js/liquid-nav.js, js/cab/pill.js) ----
const NAV_FX = { "": "glow", subscribers: "wave", requests: "wave", inquiries: "pop", staff: "pop", roles: "wave", audit: "wave", tasks: "pop" };
const SVG = (cls, body) => `<svg class="i ${cls}" width="24" height="24" viewBox="0 0 24 24" aria-hidden="true">${body}</svg>`;   // константы, не данные с сервера
let navEl = null, navApi = null, navKeys = [];

function buildTop() {
  const items = NAV.filter(([, , , perm]) => !perm || can(perm));
  navKeys = items.map(([k]) => k);
  const hashKey = location.hash.replace(/^#\/?/, "").split("?")[0];
  const startIdx = Math.max(0, navKeys.indexOf(hashKey));        // пункт, который открыт сейчас: капля сразу встаёт под него
  const initials = user.name.split(" ").slice(-2).map((x) => x[0]).join("");
  const top = $("#top");
  top.innerHTML = h`
    <a class="brand" href="#/" aria-label="АСВТ — рабочее место, на «Обзор»"><img src="/img/asvt-logo.svg" width="44" height="44" alt=""><span class="brand-text"><b>АСВТ</b><small>рабочее место</small></span></a>
    <nav class="nimbus-nav${items.length > 6 ? " many" : ""}" data-tone="light" aria-label="Разделы рабочего места" style="--n:${items.length}">
      ${items.map(([k, ic, t], i) => h`<a class="nimbus-item" href="#/${k}" title="${t}" style="--i:${i}" data-fx="${NAV_FX[k] || "wave"}" ${i === startIdx ? raw('aria-current="page"') : ""}><span class="nv-ico">${icon(ic)}</span><span class="nimbus-label">${t}</span><span class="nav-slot" data-slot="${k}"></span></a>`)}
      <button class="nv-burger" type="button" aria-label="Открыть меню" aria-expanded="true" tabindex="-1">${raw(SVG("", '<path d="M4 7h16M4 12h16M4 17h16" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"/>'))}</button>
    </nav>
    <div class="top-actions">
      <span class="live" id="live" hidden title="Новые заявки приходят сами, обновлять страницу не нужно">онлайн</span>
      <button class="avatar" type="button" id="me-btn" title="${user.name} — ${me.title || me.role_name}. Нажмите, чтобы сменить пароль" aria-label="Сменить свой пароль">${initials}</button>
      <button class="icon-btn" id="theme" type="button">${raw(SVG("t-sun", '<circle cx="12" cy="12" r="4" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6 7 7M17 17l1.4 1.4M5.6 18.4 7 17M17 7l1.4-1.4" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>'))}${raw(SVG("t-moon", '<path d="M20.5 13.2A8.5 8.5 0 1 1 10.8 3.5a6.8 6.8 0 0 0 9.7 9.7z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/>'))}</button>
      <button class="cbtn cbtn-small" id="exit" type="button" aria-label="Выйти">${icon("logout")}<span>Выйти</span></button>
    </div>
    <svg class="svg-defs" width="0" height="0" aria-hidden="true"><filter id="nimbus-refract" x="0" y="0" width="100%" height="100%" color-interpolation-filters="sRGB"><feTurbulence type="fractalNoise" baseFrequency="0.006 0.02" numOctaves="2" seed="7" result="noise"/><feGaussianBlur in="noise" stdDeviation="2" result="soft"/><feDisplacementMap in="SourceGraphic" in2="soft" scale="60" xChannelSelector="R" yChannelSelector="G"/></filter></svg>`.s;
  navEl = $(".nimbus-nav", top);
  $("#exit").addEventListener("click", logout);
  $("#me-btn").addEventListener("click", openPassword);
  $("#theme").addEventListener("click", () => setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"));
  setTheme(document.documentElement.dataset.theme === "dark" ? "dark" : "light");
  if (window.LiquidNav) navApi = window.LiquidNav(navEl);        // «водяная» капля под выбранным пунктом
  initPill(navEl, () => navApi);                                 // на телефоне меню сворачивается в кружок при прокрутке
  const onScroll = () => top.classList.toggle("is-scrolled", window.scrollY > 24);
  addEventListener("scroll", onScroll, { passive: true });
  onScroll();
}

function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  try { localStorage.setItem("asvt-theme", theme); } catch { /* без памяти браузера — не запомним */ }
  if (navEl) navEl.dataset.tone = theme;
  $("#theme")?.setAttribute("aria-label", theme === "dark" ? "Включить светлую тему" : "Включить тёмную тему");
}

function renderNav(key) {
  curKey = key;
  if (!navEl) return;
  const idx = navKeys.indexOf(key);
  if (idx >= 0 && navApi && navApi.active !== idx) navApi.setActive(idx, true);
  navEl.classList.toggle("no-active", idx < 0);
  $$(".nimbus-item", navEl).forEach((a, i) => { if (i === idx) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current"); });
  $$(".nav-slot", navEl).forEach((slot) => { slot.innerHTML = String(navBadge(slot.dataset.slot)); });   // счётчики открытых заявок
}

let seq = 0;
async function route() {
  const key = location.hash.replace(/^#\/?/, "").split("?")[0];
  const allowed = NAV.filter(([, , , perm]) => !perm || can(perm)).map(([k]) => k);
  let page = PAGES[key] ? key : "";
  if (!allowed.includes(page)) { page = allowed[0] ?? ""; if (location.hash !== "#/" + page) { location.hash = "#/" + page; return; } }
  const my = ++seq;
  curRefresh = null;
  renderNav(page);
  // плавность как в кабинете: старый экран гаснет (140 мс), пока грузится новый, потом новый «въезжает»
  const first = !main.firstElementChild;
  if (first) main.innerHTML = '<div class="page"><div class="skel sk-44"></div><div class="skel sk-280"></div></div>';
  else main.classList.add("is-leaving");
  try {
    const [r] = await Promise.all([PAGES[page](), new Promise((ok) => setTimeout(ok, first ? 0 : 140))]);
    if (my !== seq) return;
    main.innerHTML = `<div class="page">${r.html}</div>`;
    main.classList.remove("is-leaving");
    document.title = `${r.title} — АСВТ · рабочее место`;
    curRefresh = r.refresh || null;
    r.after?.();
    window.scrollTo({ top: 0 });
    document.dispatchEvent(new Event("asvt:page"));   // меню-таблетка на телефоне разворачивается
  } catch (e) {
    if (e.status === 401) { location.href = "/"; return; }
    main.classList.remove("is-leaving");
    main.innerHTML = h`<div class="page card">${empty("wifi", "Не удалось загрузить", e.message)}</div>`.s;
  }
}

async function logout() { try { await Connect.auth.logout(); } finally { location.href = "/"; } }

(async function boot() {
  themeButtons(document);
  try { user = await Connect.auth.me(); } catch { location.href = "/"; return; }
  if (user.role === "subscriber") { location.href = "/cabinet"; return; }
  try { me = await Connect.admin.me(); } catch { location.href = "/"; return; }
  buildTop();
  addEventListener("hashchange", route);
  document.addEventListener("asvt-design", () => { route(); });
  route();
  startLive();
})();
