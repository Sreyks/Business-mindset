/* [(0) НЕ ДЛЯ МЕНЯ СЕЙЧАС — дизайн и внешний вид] */

class Safe { constructor(s) { this.s = s; } toString() { return this.s; } }
export const raw = (s) => new Safe(s);
const ESC = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ESC[c]);
const part = (v) => (v instanceof Safe ? v.s : Array.isArray(v) ? v.map(part).join("") : esc(v));
export function h(strings, ...vals) {
  let out = "";
  strings.forEach((s, i) => { out += s + (i < vals.length ? part(vals[i]) : ""); });
  return new Safe(out);
}

export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

export const icon = (name, cls = "") => raw(`<svg class="i ${cls}" aria-hidden="true"><use href="/icons/${window.ASVT_THEME.design()}.svg#${name}"/></svg>`);

const nf0 = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 });
const nf2 = new Intl.NumberFormat("ru-RU", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export const rub = (kop, { sign = false } = {}) => {
  const v = kop / 100, abs = Math.abs(v);
  const txt = (Number.isInteger(abs) ? nf0 : nf2).format(abs).replace(/ /g, " ");
  const s = v < 0 ? "−" : sign && v > 0 ? "+" : "";
  return `${s}${txt} ₽`;
};
export const num = (n, d = 1) => new Intl.NumberFormat("ru-RU", { maximumFractionDigits: d }).format(n);
const MON = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"];
const MON_SHORT = ["янв", "фев", "мар", "апр", "май", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"];
export const monthShort = (i) => MON_SHORT[i];
export const dmy = (iso) => { if (!iso) return "не указана"; const d = new Date(iso); return `${d.getDate()} ${MON[d.getMonth()]} ${d.getFullYear()}`; };
export const dm = (iso) => { const d = new Date(iso); return `${d.getDate()} ${MON[d.getMonth()]}`; };
export const hm = (iso) => new Date(iso).toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" });
export function ago(iso) {
  const s = (Date.now() - new Date(iso)) / 1000;
  if (s < 60) return "только что";
  if (s < 3600) return `${Math.floor(s / 60)} мин назад`;
  if (s < 86400) return `${Math.floor(s / 3600)} ч назад`;
  if (s < 86400 * 7) return `${Math.floor(s / 86400)} дн назад`;
  return dm(iso);
}
export const plural = (n, a, b, c) => { const m = Math.abs(n) % 100, k = m % 10; return m > 10 && m < 20 ? c : k > 1 && k < 5 ? b : k === 1 ? a : c; };
export const phoneFmt = (p) => !p ? "не указан" : p.replace(/^\+7(\d{3})(\d{3})(\d{2})(\d{2})$/, "+7 ($1) $2-$3-$4");
export const contractFmt = (n) => String(n);

export { api, ApiError } from "/connect/client.js";

export function toast(title, text = "", kind = "") {
  let box = $(".toasts");
  if (!box) { box = document.createElement("div"); box.className = "toasts"; box.setAttribute("role", "status"); box.setAttribute("aria-live", "polite"); document.body.append(box); }
  const el = document.createElement("div");
  el.className = `toast ${kind}`;
  el.innerHTML = h`<span class="badge ${kind}">${icon(kind === "bad" ? "x" : kind === "good" ? "check" : "bell")}</span>
    <div><strong>${title}</strong>${text ? h`<span class="t">${text}</span>` : ""}</div>
    <button type="button" aria-label="Закрыть">×</button>`.s;
  const close = () => { el.remove(); };
  el.querySelector("button").addEventListener("click", close);
  box.prepend(el);
  setTimeout(close, 7000);
}

export function countTo(el, from, to, fmt, ms = 900) {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches || from === to) { el.textContent = fmt(to); return; }
  const t0 = performance.now();
  const step = (t) => {
    const k = Math.min(1, (t - t0) / ms), e = 1 - Math.pow(1 - k, 4);
    el.textContent = fmt(Math.round(from + (to - from) * e));
    if (k < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

const DESIGN_NAMES = { strict: "Строгий", contour: "Контур", soft: "Мягкий" };
export function designSwitch(root = document) {
  $$("[data-design-switch]", root).forEach((box) => {
    box.classList.add("design-switch"); box.setAttribute("role", "group"); box.setAttribute("aria-label", "Дизайн");
    const draw = () => {
      box.innerHTML = window.ASVT_THEME.designs.map((d) => `<button type="button" data-d="${d}" aria-pressed="${window.ASVT_THEME.design() === d}">${DESIGN_NAMES[d]}</button>`).join("");
    };
    draw();
    box.addEventListener("click", (e) => { const b = e.target.closest("button[data-d]"); if (b) { window.ASVT_THEME.setDesign(b.dataset.d); } });
    document.addEventListener("asvt-design", draw);
  });
}

export function themeButtons(root = document) {
  designSwitch(root);
  $$("[data-act=season]", root).forEach((b) => {
    b.setAttribute("aria-pressed", String(window.ASVT_THEME.isNY()));
    b.addEventListener("click", () => b.setAttribute("aria-pressed", String(window.ASVT_THEME.toggleSeason())));
  });
}
