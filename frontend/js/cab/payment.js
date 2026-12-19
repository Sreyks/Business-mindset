/* Кабинет · Пополнение счёта: сумма → подтверждение → квитанция.
   Сервер: POST /api/cabinet/topup { amount_rub } (routers/cabinet.py). Он сам проверяет границы суммы (10…10 000 ₽),
   кто вошёл и включён ли приём платежей. Проверка на странице — только для удобства, защищает сервер. */
import { boot, Connect, moneyState, oops } from "./shell.js";
import { $, $$, h, fill, rub, dayTime } from "./dom.js";

const MIN = 10, MAX = 10000;
const METHOD = { sbp: "По QR-коду (СБП)", card: "Банковской картой" };
let card, amount = 0, method = "sbp";

boot(async (loaded) => {
  card = loaded;
  fill(document, { where: `Договор № ${card.number} · ${fullName(card)}`, now: rub(card.balance_kop) });

  // предлагаем суммы: сначала ту, которой не хватает до ближайшего списания, потом круглые
  const m = moneyState(card);
  const fromLink = parseInt(new URLSearchParams(location.search).get("amount"), 10);
  const suggest = [...new Set([m.topup, 300, 500, 1000, 2000].filter((v) => v >= MIN && v <= MAX))].slice(0, 5);
  $("#sum-chips").replaceChildren(...suggest.map((v) => h("button", { class: "chip", type: "button", data: { sum: v }, "aria-pressed": "false", onclick: () => setAmount(v, true) },
    rub(v * 100), v === m.topup && m.short > 0 ? h("small", { text: " · до списания" }) : null)));
  if (m.short > 0) { const hint = $('[data-f="hint"]'); hint.hidden = false; hint.textContent = `До ближайшего списания не хватает ${rub(m.short)}.`; }
  setAmount(fromLink >= MIN && fromLink <= MAX ? fromLink : suggest[0], true);

  $("#sum").addEventListener("input", (e) => {
    e.target.value = e.target.value.replace(/\D/g, "").slice(0, 5);        // только цифры
    setAmount(parseInt(e.target.value, 10) || 0, false);
  });
  $$("[name=method]").forEach((r) => r.addEventListener("change", () => { method = r.value; }));
  $("#pay-form").addEventListener("submit", toConfirm);
  $("#back1").addEventListener("click", () => show(1));
  $("#confirm").addEventListener("click", pay);
  $("#print").addEventListener("click", () => window.print());
});

const fullName = (c) => [c.surname, c.first_name, c.patronymic].filter(Boolean).join(" ");

function setAmount(value, fromChip) {
  amount = value;
  if (fromChip) $("#sum").value = value || "";
  $$("#sum-chips .chip").forEach((c) => c.setAttribute("aria-pressed", String(+c.dataset.sum === value)));
  $("#sum").classList.remove("bad");
  $("#sum-err").textContent = "";
  fill(document, { add: rub(value * 100, { sign: true }), after: rub(card.balance_kop + value * 100) });
}

/* ---------- шаг 1 → шаг 2 ---------- */
function toConfirm(e) {
  e.preventDefault();
  if (!(amount >= MIN && amount <= MAX)) {
    $("#sum-err").textContent = amount < MIN ? `Минимальная сумма — ${rub(MIN * 100)}.` : `За один раз можно положить не больше ${rub(MAX * 100)}.`;
    $("#sum").classList.add("bad");
    $("#sum").focus();
    return;
  }
  fill(document, { "c-contract": "№ " + card.number, "c-method": METHOD[method], "c-sum": rub(amount * 100) });
  $("#qr-box").hidden = method !== "sbp";
  $("#pay-err").textContent = "";
  show(2);
}

/* ---------- шаг 2 → шаг 3: настоящий запрос к серверу ---------- */
async function pay() {
  const btn = $("#confirm");
  btn.disabled = true;                       // вторая строка в истории от двойного щелчка нам не нужна
  btn.textContent = "Проводим платёж…";
  try {
    const result = await Connect.cabinet.topup(amount);          // сервер добавил строку в operations и вернул новый баланс
    const last = (await Connect.cabinet.operations())[0];        // только что созданная операция — первая в списке
    fill(document, {
      "r-title": `Счёт пополнен на ${rub(amount * 100)}`,
      "r-contract": "№ " + card.number, "r-name": fullName(card),
      "r-when": dayTime(last ? last.happened_at : new Date()),
      "r-method": METHOD[method], "r-id": last ? String(last.id) : "—",
      "r-sum": rub(amount * 100), "r-balance": rub(result.balance_kop),
    });
    show(3);
  } catch (err) {
    if (err.status === 401) return oops(err);
    $("#pay-err").textContent = err.status === 403 ? "Приём платежей сейчас отключён. Попробуйте позже или обратитесь в поддержку." : err.message;
  } finally {
    btn.disabled = false;
    btn.textContent = "Подтвердить платёж";
  }
}

/* ---------- переключение шагов ---------- */
function show(n) {
  [1, 2, 3].forEach((i) => { $("#step" + i).hidden = i !== n; });
  $$("#psteps li").forEach((li, i) => {
    li.classList.toggle("done", i + 1 < n);
    if (i + 1 === n) li.setAttribute("aria-current", "step"); else li.removeAttribute("aria-current");
  });
  window.scrollTo({ top: 0 });
  const focusTo = n === 3 ? $("#receipt") : n === 2 ? $("#confirm") : $("#sum");
  if (focusTo) focusTo.focus({ preventScroll: true });
}
