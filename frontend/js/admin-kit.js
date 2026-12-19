/* Набор компонентов рабочего места: окно-подтверждение, выбор-«сегмент», чат с файлами.
   Зачем отдельный файл: админка и кабинет абонента пользуются одним и тем же чатом, а окна нужны на каждой странице.
   Правило то же, что везде: данные с сервера вставляются только через `h` (экранирование), никаких встроенных скриптов (CSP). */
import { h, raw, $, $$, hm, dm, toast as uiToast } from "./ui.js";
import { Connect } from "/connect/endpoints.js";

// Значки берём из общего набора /icons/*.svg — так компоненты работают и в админке, и в кабинете абонента (там нет ASVT_THEME)
const icon = (name) => raw(`<svg class="i" aria-hidden="true"><use href="/icons/${window.ASVT_THEME?.design?.() || "soft"}.svg#${name}"/></svg>`);
let notify = uiToast;     // кабинет подставляет свою всплывающую строку
export const setKitToast = (fn) => { notify = fn; };
const toNode = (html) => { const t = document.createElement("template"); t.innerHTML = String(html); return t.content.firstElementChild; };
export const fromHtml = toNode;

/* ---------- окно ---------- */
export function modal(inner, { label = "Окно", cls = "" } = {}) {
  const scrim = document.createElement("div"), box = document.createElement("div");
  scrim.className = "kit-scrim"; box.className = `kit-modal ${cls}`; box.setAttribute("role", "dialog"); box.setAttribute("aria-modal", "true"); box.setAttribute("aria-label", label);
  box.innerHTML = String(inner);
  document.body.append(scrim, box);
  const prev = document.activeElement;
  let closed = false;
  const api = { box, scrim, close() { if (closed) return; closed = true; removeEventListener("keydown", esc); scrim.remove(); box.remove(); prev?.focus?.(); api.onClose?.(); } };
  const esc = (e) => { if (e.key === "Escape") { e.stopPropagation(); api.close(); } };
  addEventListener("keydown", esc);
  scrim.addEventListener("click", () => api.close());
  return api;
}

/* Вопрос «Вы уверены?» в нашем виде (вместо серого окна браузера). Возвращает Promise:
   true / введённый текст — подтвердили, null — отказались. Кнопка «Отмена» стоит первой в фокусе: случайный Enter ничего не ломает. */
export function ask({ title, text = "", ok = "Да", cancel = "Отмена", danger = false, input = null }) {
  return new Promise((done) => {
    const m = modal(h`<h3>${title}</h3>${text ? h`<p class="muted">${text}</p>` : ""}
      ${input ? h`<label class="kit-lbl" for="kit-in">${input.label}</label><textarea class="input" id="kit-in" rows="3" maxlength="${input.max || 300}" placeholder="${input.placeholder || ""}"></textarea><p class="error-text" id="kit-err" role="alert"></p>` : ""}
      <div class="kit-actions"><button class="btn ghost" type="button" data-no>${cancel}</button><button class="btn ${danger ? "danger" : ""}" type="button" data-yes>${ok}</button></div>`, { label: title, cls: "kit-ask" });
    let result = null;
    m.onClose = () => done(result);
    $("[data-no]", m.box).addEventListener("click", () => m.close());
    $("[data-yes]", m.box).addEventListener("click", () => {
      if (input) {
        const v = $("#kit-in", m.box).value.trim();
        if (v.length < (input.min || 1)) { $("#kit-err", m.box).textContent = `Напишите хотя бы ${input.min} знака`; $("#kit-in", m.box).focus(); return; }
        result = v;
      } else result = true;
      m.close();
    });
    (input ? $("#kit-in", m.box) : $("[data-no]", m.box)).focus();
  });
}

/* ---------- сегмент: все варианты на виду, выбранный подсвечен ---------- */
// options: [[значение, подпись, css-класс цвета]]
export function seg({ name, options, value, label, extra = "" }) {
  return h`<div class="seg" role="radiogroup" aria-label="${label}" data-name="${name}" ${raw(extra)}>${options.map(([v, t, cls]) =>
    h`<button type="button" class="seg-b ${cls || ""}" role="radio" aria-checked="${v === value}" data-v="${v}"><i class="seg-dot"></i>${t}</button>`)}</div>`;
}
export const segValue = (root, name) => $(`.seg[data-name="${name}"] [aria-checked="true"]`, root)?.dataset.v;
/* Выбор меняется «на месте»: страница не перерисовывается. Если обработчик отказал (вернул false или упал) — выбор возвращается. */
export function wireSeg(root, handlers) {      // handlers: { имя_сегмента: async (значение, группа, кнопка) => … }; null — только переключить
  root.addEventListener("click", async (e) => {
    const b = e.target.closest(".seg-b");
    if (!b || !root.contains(b) || b.getAttribute("aria-checked") === "true") return;
    const group = b.closest(".seg"), prev = $('[aria-checked="true"]', group), handler = handlers[group.dataset.name];
    if (handler === undefined || group.classList.contains("busy")) return;       // чужой сегмент — не наш
    group.classList.add("busy");
    const set = (el) => $$(".seg-b", group).forEach((x) => x.setAttribute("aria-checked", String(x === el)));
    set(b);
    try { if ((await handler?.(b.dataset.v, group, b)) === false) set(prev); }
    catch (ex) { set(prev); notify("Не получилось", ex.message, "bad"); }
    finally { group.classList.remove("busy"); }
  });
}

/* ---------- чат по заявке ---------- */
const KB = (n) => n >= 1048576 ? `${(n / 1048576).toFixed(1)} МБ` : `${Math.max(1, Math.round(n / 1024))} КБ`;
const ACCEPT = ".jpg,.jpeg,.png,.webp,.gif,.pdf,.docx,.xlsx,.txt";

const GREETING = "Здравствуйте! На связи помощник АСВТ. Какая у вас проблема? Опишите её одним-двумя предложениями.";
function adapter(side, support) {
  const a = side === "staff" ? Connect.admin : Connect.cabinet;
  if (support) return { load: (_id, before) => a.support(before), send: (_id, body, files) => a.sendSupport(body, files), file: a.chatFile };   // окно «Поддержка»: заявка создаётся с первым сообщением
  return side === "staff"
    ? { load: (id, before) => a.messages(id, before), send: (id, body, files) => a.sendMessage(id, body, files), file: a.chatFile }
    : { load: (id, before) => a.requestMessages(id, before), send: (id, body, files) => a.sendRequestMessage(id, body, files), file: a.chatFile };
}
const readB64 = (f) => new Promise((ok, bad) => { const r = new FileReader(); r.onload = () => ok(String(r.result).split(",")[1] || ""); r.onerror = () => bad(new Error("Не удалось прочитать файл")); r.readAsDataURL(f); });

export function openChat(id, side, { onChange, support = false } = {}) {
  const A = adapter(side, support);
  const K = side === "staff" ? { main: "btn small", ghost: "btn ghost small", input: "input" } : { main: "cbtn cbtn-main cbtn-small", ghost: "cbtn cbtn-small", input: "cin" };
  const m = modal(h`<div class="chat-head"><div><h3 id="ch-title">${support ? "Поддержка" : `Чат по заявке № ${id}`}</h3><p class="muted small" id="ch-sub">загружаем…</p></div>
      <button class="icon-btn" type="button" data-x aria-label="Закрыть чат">${icon("x")}</button></div>
    <div class="chat-list" id="ch-list" role="log" aria-live="polite" tabindex="0"></div>
    <div class="chat-files" id="ch-picked"></div>
    <form class="chat-form" id="ch-form" novalidate>
      <textarea class="${K.input}" id="ch-text" rows="2" maxlength="2000" placeholder="${side === "staff" ? "Сообщение абоненту" : "Ваше сообщение"}" aria-label="Сообщение"></textarea>
      <div class="chat-tools"><label class="${K.ghost} chat-attach">${icon("file")} Файл<input type="file" id="ch-file" multiple accept="${ACCEPT}" hidden></label>
        <span class="muted small chat-hint">до 3 файлов по 3 МБ: фото, PDF, Word, Excel, TXT</span><button class="${K.main}" id="ch-send" type="submit">Отправить</button></div>
    </form>`, { label: support ? "Чат поддержки" : `Чат по заявке № ${id}`, cls: "kit-chat" });
  const box = m.box, list = $("#ch-list", box), picked = [];
  let msgs = [], hasMore = false, open = true, timer = 0, busy = false;

  const bubble = (x) => h`<div class="msg ${x.mine ? "mine" : "their"} ${x.author === "bot" ? "bot" : ""}" data-mid="${x.id}"><div class="msg-meta"><b>${x.name || (x.author === "staff" ? "Оператор" : "Абонент")}</b><span>${dm(x.created_at)}, ${hm(x.created_at)}</span></div>
    ${x.body ? h`<p class="msg-body">${x.body}</p>` : ""}
    ${x.files.length ? h`<div class="msg-files">${x.files.map((f) => f.image
      ? h`<a class="msg-img" href="${A.file(f.id)}" target="_blank" rel="noopener"><img src="${A.file(f.id)}" alt="${f.name}" loading="lazy"></a>`
      : h`<a class="msg-doc" href="${A.file(f.id)}" download>${icon("file")}<span>${f.name}<small>${KB(f.size)}</small></span></a>`)}</div>` : ""}</div>`;

  const paint = (keepScroll) => {
    const atBottom = list.scrollHeight - list.scrollTop - list.clientHeight < 80, h0 = list.scrollHeight;
    list.innerHTML = String(h`${hasMore ? h`<button class="${K.ghost} chat-more" type="button" id="ch-more">Показать более ранние</button>` : ""}
      ${msgs.length ? msgs.map(bubble) : support ? h`<div class="msg their bot"><div class="msg-meta"><b>Помощник АСВТ</b></div><p class="msg-body">${GREETING}</p></div>` : h`<p class="muted center chat-empty">Сообщений пока нет. Напишите первым.</p>`}`);
    if (keepScroll === "top") list.scrollTop = list.scrollHeight - h0; else if (keepScroll === "stay" && !atBottom) list.scrollTop = list.scrollTop; else list.scrollTop = list.scrollHeight;
  };
  const head = (r) => {
    if (!r) { $("#ch-sub", box).textContent = "Помощник АСВТ · если не справится, подключит оператора"; return; }
    $("#ch-sub", box).textContent = `${side === "staff" ? `${r.subscriber} · договор № ${r.number}` : "Переписка с оператором"} · ${r.open ? (r.taken_name ? `в работе: ${r.taken_name}` : "ждёт ответа") : "заявка закрыта"}`;
    const form = $("#ch-form", box);
    form.classList.toggle("closed", !r.open);
    $$("textarea, button, input", form).forEach((x) => { x.disabled = !r.open; });
  };
  const merge = (page, mode) => {
    if (mode === "older") { msgs = [...page.messages, ...msgs]; hasMore = page.has_more; }
    else if (mode === "init") { msgs = page.messages; hasMore = page.has_more; }
    else { const known = new Set(msgs.map((x) => x.id)); const fresh = page.messages.filter((x) => !known.has(x.id)); if (!fresh.length) return false; msgs = [...msgs, ...fresh]; }
    return true;
  };
  const fetchNew = async (mode = "new") => {
    try { const page = await A.load(id); head(page.request); if (merge(page, mode)) paint(mode === "init" ? "" : "stay"); }
    catch (ex) { if (mode === "init") { notify("Чат не открылся", ex.message, "bad"); m.close(); } }
  };
  const tick = () => { if (!open) return; if (!document.hidden && !busy) fetchNew(); timer = setTimeout(tick, 5000); };   // новые сообщения подтягиваем раз в 5 секунд
  m.onClose = () => { open = false; clearTimeout(timer); onChange?.(); };

  const drawPicked = () => { $("#ch-picked", box).innerHTML = String(h`${picked.map((f, i) => h`<span class="pick">${icon("file")}${f.name} <small>${KB(f.size)}</small><button type="button" data-rm="${i}" aria-label="Убрать файл ${f.name}">${icon("x")}</button></span>`)}`); };
  $("#ch-file", box).addEventListener("change", (e) => {
    for (const f of e.target.files) {
      if (picked.length >= 3) { notify("Не больше 3 файлов", "", "warn"); break; }
      if (f.size > 3 * 1048576) { notify("Файл больше 3 МБ", f.name, "bad"); continue; }
      picked.push(f);
    }
    e.target.value = ""; drawPicked();
  });
  $("#ch-picked", box).addEventListener("click", (e) => { const b = e.target.closest("[data-rm]"); if (b) { picked.splice(Number(b.dataset.rm), 1); drawPicked(); } });
  list.addEventListener("click", async (e) => {
    if (!e.target.closest("#ch-more")) return;
    try { const page = await A.load(id, msgs[0].id); merge(page, "older"); paint("top"); } catch (ex) { notify("Не загрузилось", ex.message, "bad"); }
  });
  $("[data-x]", box).addEventListener("click", () => m.close());
  const form = $("#ch-form", box), ta = $("#ch-text", box);
  ta.addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) form.requestSubmit(); });
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const text = ta.value.trim();
    if (!text && !picked.length) { ta.focus(); return; }
    const btn = $("#ch-send", box); btn.classList.add("is-loading"); busy = true;
    try {
      const files = await Promise.all(picked.map(async (f) => ({ name: f.name, data: await readB64(f) })));
      await A.send(id, text, files);
      ta.value = ""; picked.length = 0; drawPicked();
      const page = await A.load(id); head(page.request); merge(page, "new"); paint();
      onChange?.();
    } catch (ex) { notify("Не отправилось", ex.message, "bad"); }
    finally { btn.classList.remove("is-loading"); busy = false; ta.focus(); }
  });
  fetchNew("init").then(() => { timer = setTimeout(tick, 5000); ta.focus(); });
  return m;
}
