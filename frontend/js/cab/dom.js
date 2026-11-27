/* Кабинет: маленькие помощники для работы со страницей и для показа денег и дат.
   Здесь нет ни одного запроса к серверу — только «как нарисовать».

   ГЛАВНОЕ ПРАВИЛО БЕЗОПАСНОСТИ ЭТОЙ ПАПКИ: данные с сервера попадают на страницу только как ТЕКСТ
   (textContent), никогда как HTML (innerHTML). Тогда даже если в базе окажется строка
   «<script>…</script>», браузер покажет её буквами, а не выполнит. Такая атака называется XSS. */

export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

/** Создать элемент: h("p", { class: "muted" }, "текст", h("b", {}, "жирный")).
 *  Особые свойства: class, text, data: {ключ: значение}, onclick/oninput/… (функция). Остальное — обычные атрибуты. */
export function h(tag, props = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value == null || value === false) continue;
    if (key === "class") el.className = value;
    else if (key === "text") el.textContent = value;
    else if (key === "data") Object.assign(el.dataset, value);
    else if (key.startsWith("on") && typeof value === "function") el.addEventListener(key.slice(2), value);
    else el.setAttribute(key, value === true ? "" : value);
  }
  for (const kid of kids.flat()) if (kid != null && kid !== false) el.append(kid);   // строки добавляются как текст
  return el;
}

/** Вписать значения в «ячейки» блока: <b data-f="balance">—</b> получит values.balance. */
export function fill(root, values) {
  for (const [key, value] of Object.entries(values)) {
    for (const cell of $$(`[data-f="${key}"]`, root)) cell.textContent = value ?? "—";
  }
}

/** Создать SVG-элемент (для графиков): svg("rect", { x: 0, width: 10 }). Атрибуты — обычные, как в разметке. */
export function svg(tag, props = {}, ...kids) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(props || {})) if (value != null && value !== false) el.setAttribute(key, value);
  for (const kid of kids.flat()) if (kid != null && kid !== false) el.append(kid);
  return el;
}

/* ---------- значки ----------
   Рисунки значков — наши собственные постоянные строки (не данные с сервера), поэтому их можно разобрать как разметку. */
const PATHS = {
  home: '<path d="M3.5 11.2 12 4l8.5 7.2"/><path d="M6 9.6V20h12V9.6"/><path class="nv-door" d="M10 20v-5h4v5Z"/>',
  tariff: '<path d="M3.5 12.2V4.5h7.7l9.3 9.3a1.6 1.6 0 0 1 0 2.3l-5.4 5.4a1.6 1.6 0 0 1-2.3 0Z"/><circle cx="8" cy="9" r="1.3"/>',
  speed: '<path d="M4.5 17a8.5 8.5 0 1 1 15 0"/><path d="M12 13.5l4-5"/><circle cx="12" cy="14" r="1.4"/>',
  wallet: '<rect x="3.5" y="6" width="17" height="13" rx="3"/><path d="M3.5 10h17M15.5 14.5h1.5"/>',
  help: '<path d="M4.5 14v-2a7.5 7.5 0 0 1 15 0v2"/><rect x="3.5" y="13" width="4" height="6" rx="1.8"/><rect x="16.5" y="13" width="4" height="6" rx="1.8"/><path d="M18.5 19c0 1.6-1.6 2.4-4 2.4"/>',
  user: '<circle cx="12" cy="8.5" r="3.8"/><path d="M4.8 20c1.2-3.4 4-5 7.2-5s6 1.6 7.2 5"/>',
  bell: '<path d="M6 16.5V11a6 6 0 0 1 12 0v5.5l1.5 2h-15Z"/><path d="M10 21a2.2 2.2 0 0 0 4 0"/>',
  exit: '<path d="M9.5 4.5h-4a1 1 0 0 0-1 1v13a1 1 0 0 0 1 1h4"/><path d="M15 8l4 4-4 4M19 12H9.5"/>',
  sun: '<circle cx="12" cy="12" r="4.2"/><path d="M12 2.8v2.4M12 18.8v2.4M2.8 12h2.4M18.8 12h2.4M5.5 5.5l1.7 1.7M16.8 16.8l1.7 1.7M5.5 18.5l1.7-1.7M16.8 7.2l1.7-1.7"/>',
  moon: '<path d="M20 14.2A8.2 8.2 0 0 1 9.8 4a8.2 8.2 0 1 0 10.2 10.2Z"/>',
  back: '<path d="M19 12H5M11 18l-6-6 6-6"/>',
  check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
  wifi: '<path d="M2.5 9a14 14 0 0 1 19 0M5.7 12.3a9.5 9.5 0 0 1 12.6 0M9 15.6a5 5 0 0 1 6 0"/><circle cx="12" cy="19" r="1.1"/><path d="M4 4l16 16"/>',
  tv: '<rect x="3" y="5" width="18" height="12.5" rx="2.5"/><path d="M8.5 21h7M12 17.5V21"/>',
  pin: '<path d="M12 21s6.5-5.7 6.5-11a6.5 6.5 0 0 0-13 0c0 5.3 6.5 11 6.5 11Z"/><circle cx="12" cy="10" r="2.3"/>',
  chat: '<path d="M4.5 5.5h15a1 1 0 0 1 1 1v9.5a1 1 0 0 1-1 1H11l-4.5 3.5V17h-2a1 1 0 0 1-1-1V6.5a1 1 0 0 1 1-1Z"/><path d="M8 10h8M8 13h5"/>',
  eye: '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
};
export function icon(name, size = 20, cls = "") {
  const t = document.createElement("template");
  t.innerHTML = `<svg viewBox="0 0 24 24" width="${size}" height="${size}" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${PATHS[name] || ""}</svg>`;
  const svg = t.content.firstChild;
  if (cls) svg.setAttribute("class", cls);
  return svg;
}

/* ---------- деньги ----------
   В базе деньги лежат целыми КОПЕЙКАМИ (integer): так компьютер не ошибается в дробях (0.1 + 0.2 ≠ 0.3).
   В рубли превращаем только в момент показа. */
const NBSP = " ";   // неразрывный пробел: «1 250 ₽» не разорвётся переносом строки
export function rub(kop, { sign = false } = {}) {
  const value = Math.abs(kop) / 100;
  const text = value.toLocaleString("ru-RU", { minimumFractionDigits: Number.isInteger(value) ? 0 : 2, maximumFractionDigits: 2 });
  const prefix = kop < 0 ? "−" : sign && kop > 0 ? "+" : "";
  return prefix + text + NBSP + "₽";
}

/* ---------- даты ---------- */
/** Строка с сервера → дата. «2026-11-01» (без времени) читаем как местную полночь, а не как время по Гринвичу. */
export function toDate(value) {
  if (value instanceof Date) return value;
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(value));
  return m ? new Date(+m[1], +m[2] - 1, +m[3]) : new Date(value);
}
/** «1 ноября», а если год не текущий — «1 ноября 2025». */
export function day(value) {
  const d = toDate(value);
  const opts = { day: "numeric", month: "long" };
  if (d.getFullYear() !== new Date().getFullYear()) opts.year = "numeric";
  return d.toLocaleDateString("ru-RU", opts).replace(/\s*г\.$/, "");
}
/** «1 ноября, 14:05». */
export const dayTime = (value) => day(value) + ", " + toDate(value).toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" });
/** «ноябрь 2026» — заголовок группы в истории. */
export const monthTitle = (value) => toDate(value).toLocaleDateString("ru-RU", { month: "long", year: "numeric" }).replace(/\s*г\.$/, "");
/** «ноя» — подпись столбика. Принимает «2026-11». */
export const monthShort = (ym) => new Date(+ym.slice(0, 4), +ym.slice(5, 7) - 1, 1).toLocaleDateString("ru-RU", { month: "short" }).replace(".", "");

/** Первое число следующего месяца: в этот день биллинг (backend/app/billing.py) списывает абонентскую плату. */
export function nextChargeDate(from = new Date(), monthsAhead = 1) {
  return new Date(from.getFullYear(), from.getMonth() + monthsAhead, 1);
}

/** Склонение: plural(3, "заявка", "заявки", "заявок") → «заявки». */
export function plural(n, one, few, many) {
  const a = Math.abs(n) % 100, b = a % 10;
  return a > 10 && a < 20 ? many : b === 1 ? one : b >= 2 && b <= 4 ? few : many;
}

/** Телефон из базы «+79001234567» → «+7 900 123-45-67». Что-то другое показываем как есть. */
export function phone(value) {
  const m = /^\+7(\d{3})(\d{3})(\d{2})(\d{2})$/.exec(String(value || ""));
  return m ? `+7 ${m[1]} ${m[2]}-${m[3]}-${m[4]}` : (value || "не указан");
}
