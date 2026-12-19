/* Кабинет · Заявки. Список — GET /api/cabinet/requests?limit=N, новая — POST /api/cabinet/requests { kind, body }.
   Вид заявки (kind) сервер принимает только из списка: question | tariff_change | pause | master (routers/cabinet.py, RequestIn).
   Форма: «что случилось» — плитки (радиокнопки), «когда удобно» — сегменты. Это обычные <input type="radio">: работают с клавиатуры
   и читаются экранным диктором, а выглядят как карточки.
   Список: сначала 3 последние заявки (кратко, подробности раскрываются по клику), потом «последние 10», потом «все». */
import { boot, Connect, toast, oops } from "./shell.js";
import { $, h, dayTime, icon } from "./dom.js";
import { REQUEST_KIND, REQUEST_STATUS } from "../../connect/format.js";
import { openChat, setKitToast } from "../admin-kit.js";   // тот же чат, что у оператора: последние 10 сообщений, фото и документы
setKitToast((title, text, kind) => toast(text ? `${title}. ${text}` : title, kind === "bad" ? "bad" : ""));

/* Слова на плитках можно править здесь: v — что попадёт в текст заявки, ic — значок. */
const TYPES = [
  { v: "Нет интернета", ic: "wifi" },
  { v: "Интернет работает медленно", ic: "speed" },
  { v: "Не работает телевидение", ic: "tv" },
  { v: "Перенос подключения на новый адрес", ic: "pin" },
  { v: "Вопрос по оплате", ic: "wallet" },
  { v: "Другое", ic: "chat" },
];
const WHEN = ["Любое время", "Утром", "Днём", "Вечером"];
const QUESTIONS = new Set(["Вопрос по оплате", "Другое"]);   // остальное — нужен мастер
const STEPS = ["Принята", "В работе", "Выполнена"];
const STAGE = { new: 1, in_work: 2, done: 3, rejected: 3 };
const TAG = { new: "warn", in_work: "ok", done: "ok", rejected: "bad" };
const FEW = 3, MORE = 10, ALL = 1000;       // сколько заявок показываем на каждом шаге (ALL — потолок сервера)

let mode = FEW;                              // сколько показывать сейчас: 3, 10 или все
let loaded = [];                             // что пришло с сервера в последний раз
const opened = new Set();                    // номера раскрытых заявок: при обновлении по таймеру они не схлопываются

boot(async () => {
  mode = FEW; opened.clear();                // страница могла открываться раньше — начинаем с чистого листа
  buildForm();
  await load();
  $("#req-form").addEventListener("submit", send);
  if (location.hash === "#new") $("#req-text").focus();
  // статусы меняет оператор: подтягиваем их, когда пришло живое уведомление, и раз в полминуты, пока вкладка открыта
  document.addEventListener("asvt:notify", refresh);
  setInterval(() => { if (document.visibilityState === "visible") refresh(); }, 30000);
});

/* ---------- форма: плитки и сегменты ---------- */
function buildForm() {
  $("#req-types").replaceChildren(...TYPES.map((t, i) => h("label", { class: "tile" },
    h("input", { type: "radio", name: "type", value: t.v, checked: i === 0 }),
    h("span", { class: "tile-in" }, icon(t.ic, 22), h("b", { text: t.v })))));
  $("#req-when").replaceChildren(...WHEN.map((w, i) => h("label", { class: "seg-i" },
    h("input", { type: "radio", name: "when", value: w, checked: i === 0 }),
    h("span", { text: w }))));
}
const picked = (name) => document.querySelector(`#req-form input[name="${name}"]:checked`)?.value || "";

/* ---------- список ---------- */
// Просим у сервера на одну заявку больше, чем показываем: так знаем, есть ли что открывать дальше.
const want = () => (mode === ALL ? ALL : MORE + 1);

async function load() { loaded = await Connect.cabinet.requests(want()); draw(); }
async function refresh() {
  try { loaded = await Connect.cabinet.requests(want()); draw(); } catch { /* тихо: попробуем в следующий раз */ }
}

function summary(r) {
  const head = (r.body.split(/\.\s/)[0] || r.body).slice(0, 70);          // «Нет интернета. Подробности…» → «Нет интернета»
  return h("summary", {},
    h("span", { class: "req-main" },
      h("b", { text: head }),
      h("small", { text: `№ ${r.id} · ${dayTime(r.created_at)}` })),
    h("span", { class: "tag " + (TAG[r.status] || ""), text: REQUEST_STATUS[r.status] || r.status }));
}

function card(r) {
  const stage = STAGE[r.status] || 1, rejected = r.status === "rejected";
  const el = h("details", { class: "req", open: opened.has(r.id) },
    summary(r),
    h("div", { class: "req-more" },
      h("p", { text: r.body }),
      r.answer ? h("p", { class: "answer" }, h("b", { text: "Ответ оператора: " }), r.answer) : null,
      h("p", { class: "req-kind", text: REQUEST_KIND[r.kind] || "Заявка" }),
      h("button", { class: "cbtn cbtn-small", type: "button", text: (r.status === "new" || r.status === "in_work") ? "Написать оператору в чат" : "Открыть переписку",
        onclick: () => openChat(r.id, "sub", { onChange: refresh }) }),
      h("div", { class: "prog", "aria-hidden": "true" }, STEPS.map((name, i) =>
        h("div", { class: i + 1 <= stage ? (rejected && i === 2 ? "done rej" : "done") : "", text: rejected && i === 2 ? "Отклонена" : name })))));
  el.addEventListener("toggle", () => { if (el.open) opened.add(r.id); else opened.delete(r.id); });
  return el;
}

function draw() {
  const box = $("#reqs"), more = $("#req-more"), count = $("#req-count");
  const limit = mode === ALL ? Infinity : mode;
  const list = loaded.slice(0, limit);
  if (!loaded.length) {
    box.replaceChildren(h("p", { class: "empty", text: "Заявок пока нет. Хорошо, если всё работает. Если что-то случится — напишите в форме рядом." }));
    more.replaceChildren(); count.hidden = true;
    return;
  }
  box.replaceChildren(...list.map(card));
  count.hidden = false;
  count.textContent = mode === ALL ? `все: ${list.length}` : `последние ${list.length}`;

  const btns = [];
  const extra = loaded.length > list.length;                  // есть заявки, которые мы пока не показали
  if (mode === FEW && loaded.length > FEW) btns.push([loaded.length >= MORE ? "Показать последние 10" : `Показать все ${loaded.length}`, () => (mode = MORE), "cbtn"]);
  if (mode !== ALL && (extra && loaded.length > MORE)) btns.push(["Показать все заявки", () => (mode = ALL), "cbtn"]);
  if (mode === ALL && loaded.length >= ALL) box.append(h("p", { class: "empty", text: `Показаны последние ${ALL} заявок.` }));
  if (mode !== FEW) btns.push([`Свернуть до ${FEW}`, () => { mode = FEW; window.scrollTo?.({ top: 0 }); }, "cbtn cbtn-quiet"]);
  more.replaceChildren(...btns.map(([text, act, cls]) => h("button", { class: cls, type: "button", text, onclick: async () => { act(); await refresh(); } })));
}

/* ---------- отправка ---------- */
async function send(e) {
  e.preventDefault();
  const type = picked("type"), details = $("#req-text").value.trim(), when = picked("when") || WHEN[0];
  const err = $("#req-err"), btn = $("#req-send");
  err.textContent = "";
  if (type === "Другое" && details.length < 5) {
    err.textContent = "Опишите в двух словах, что случилось.";
    $("#req-text").focus();
    return;
  }
  // текст заявки собираем в одну строку — оператор читает её целиком
  const body = type + (details ? ". " + details.replace(/[.\s]+$/, "") : "") + ". Удобно: " + when.toLowerCase() + ".";
  btn.disabled = true;
  try {
    await Connect.cabinet.newRequest(QUESTIONS.has(type) ? "question" : "master", body);
    $("#req-text").value = "";
    toast("Заявка принята. Статус будет меняться на этой странице.");
    await refresh();
  } catch (e2) {
    if (e2.status === 401) oops(e2); else err.textContent = e2.message;
  } finally { btn.disabled = false; }
}
