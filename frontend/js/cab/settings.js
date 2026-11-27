/* Кабинет · Настройки: мои данные, смена пароля, тема.
   Смена пароля — POST /api/cabinet/password { old_password, new_password }: сервер проверяет старый пароль
   и сохраняет argon2-хэш нового. Сам пароль в базе не хранится нигде. */
import { boot, Connect, toast, oops, setTheme } from "./shell.js";
import { $, $$, fill, icon, phone } from "./dom.js";

boot(async (card) => {
  fill(document, {
    fio: [card.surname, card.first_name, card.patronymic].filter(Boolean).join(" "),
    phone: phone(card.phone), email: card.email || "не указана",
    passport: card.passport_mask || "не указан",
    contract: `№ ${card.number}`, address: card.service_address || "не указан",
  });
  $("#me-form").addEventListener("submit", sendChange);
  $("#pass-form").addEventListener("submit", changePassword);
  $("#p-new").addEventListener("input", meter);
  $$(".pw-eye").forEach((b) => { b.append(icon("eye", 22)); b.addEventListener("click", () => toggleEye(b)); });
  $$("[data-theme-pick]").forEach((b) => b.addEventListener("click", () => setTheme(b.dataset.themePick)));
  markTheme();
  document.addEventListener("asvt:theme", markTheme);
});

/* ---------- заявка на изменение данных ---------- */
async function sendChange(e) {
  e.preventDefault();
  const text = $("#me-text").value.trim(), err = $("#me-err"), btn = $("#me-send");
  err.textContent = "";
  if (text.length < 5) { err.textContent = "Напишите, что нужно изменить."; $("#me-text").focus(); return; }
  btn.disabled = true;
  try {
    await Connect.cabinet.newRequest("question", "Изменить данные абонента: " + text);
    $("#me-text").value = "";
    toast("Заявка отправлена. Ответ оператора появится в разделе «Заявки».");
  } catch (e2) { if (e2.status === 401) oops(e2); else err.textContent = e2.message; }
  finally { btn.disabled = false; }
}

/* ---------- смена пароля ---------- */
function strength(v) {
  let s = 0;
  if (v.length >= 8) s++;
  if (/[a-zа-яё]/.test(v) && /[A-ZА-ЯЁ]/.test(v)) s++;
  if (/\d/.test(v)) s++;
  if (/[^\wа-яёА-ЯЁ]/.test(v) || v.length >= 14) s++;
  return v ? s : 0;
}
function meter() {
  const s = strength($("#p-new").value);
  const color = ["", "var(--c-bad)", "var(--c-warn)", "var(--c-ok)", "var(--c-ok)"][s];
  $$(".meter i").forEach((bar, i) => { bar.style.background = i < s ? color : ""; });
  $("#p-hint").textContent = ["Не короче 8 символов. Лучше — фраза из нескольких слов.", "Слабый пароль: добавьте длину, цифры или большие буквы.", "Так себе: добавьте длину или знаки.", "Хороший пароль.", "Надёжный пароль."][s];
}
async function changePassword(e) {
  e.preventDefault();
  const old = $("#p-old"), fresh = $("#p-new"), again = $("#p-new2"), err = $("#pass-err"), btn = $("#pass-send");
  [old, fresh, again].forEach((x) => x.classList.remove("bad"));
  const bad = (msg, field) => { err.textContent = msg; field.classList.add("bad"); field.focus(); };
  if (!old.value) return bad("Введите текущий пароль.", old);
  if (fresh.value.length < 8) return bad("Новый пароль — не короче 8 символов.", fresh);
  if (fresh.value === old.value) return bad("Новый пароль должен отличаться от текущего.", fresh);
  if (fresh.value !== again.value) return bad("Пароли не совпадают — введите новый пароль ещё раз.", again);
  err.textContent = "";
  btn.disabled = true;
  try {
    await Connect.cabinet.changePassword(old.value, fresh.value);
    old.value = fresh.value = again.value = "";
    meter();
    toast("Пароль изменён. На других устройствах кабинет закрыт.");
  } catch (e2) {
    if (e2.status === 401) oops(e2);
    else bad(e2.status === 403 ? "Текущий пароль указан неверно." : e2.message, e2.status === 403 ? old : fresh);
  } finally { btn.disabled = false; }
}
function toggleEye(btn) {
  const input = document.getElementById(btn.dataset.eye), show = input.type === "password";
  input.type = show ? "text" : "password";
  btn.setAttribute("aria-label", show ? "Скрыть пароль" : "Показать пароль");
}

/* ---------- тема ---------- */
function markTheme() {
  const now = document.documentElement.dataset.theme === "dark" ? "dark" : "light";
  $$("[data-theme-pick]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.themePick === now)));
}
