/* Кабинет · Смена тарифа (tariff.html?code=КОД).
   Откуда данные: тарифы — GET /api/tariffs, договор — карточка из boot(), заявки — GET /api/cabinet/requests.
   Что делает: показывает «сейчас → станет», считает новую плату и хватит ли денег, отправляет заявку.
   Договор сам НЕ меняется: заявку применяет оператор (кнопка «Применить» в его рабочем месте).

   ФОРМАТ ТЕКСТА ЗАЯВКИ менять нельзя: «Перейти на тариф «Дом 300» (INET300)». Код в скобках читает frontend/js/admin.js (applyBtn). */
import { boot, Connect, toast, oops, navigate } from "./shell.js";
import { $, h, fill, icon, rub, day, nextChargeDate } from "./dom.js";

boot(async (card) => {
  $("#back-ico").replaceChildren(icon("back", 18));
  const [tariffs, requests] = await Promise.all([Connect.site.tariffs(), Connect.cabinet.requests()]);
  const code = new URLSearchParams(location.search).get("code");
  const target = tariffs.find((t) => t.code === code);
  if (!target || target.code === card.tariff_code) { navigate("services.html"); return; }   // кода нет или это уже ваш тариф — назад к списку
  draw(card, target, tariffs, requests);
});

function draw(card, t, tariffs, requests) {
  const text = `Перейти на тариф «${t.name}» (${t.code})`;
  const open = requests.some((r) => (r.status === "new" || r.status === "in_work") && r.body === text);
  const first = nextChargeDate();
  const diff = t.price_kop - card.tariff_price_kop;
  const feeNow = card.monthly_fee_kop, feeNew = feeNow + diff;     // услуги те же, меняется только цена тарифа
  const row = (label, now, next, mark = false) => h("tr", {}, h("th", { scope: "row", text: label }), h("td", { text: now }), h("td", { class: mark ? "up" : "", text: next }));

  fill(document, { lead: `Переход с «${card.tariff_name}» на «${t.name}»` });
  $("#cmp").replaceChildren(
    h("thead", {}, h("tr", {}, h("th", { text: "" }), h("th", { text: "Сейчас" }), h("th", { text: "Станет" }))),
    h("tbody", {},
      row("Тариф", card.tariff_name, t.name, true),
      row("Скорость", `до ${card.speed_mbps} Мбит/с`, `до ${t.speed_mbps} Мбит/с`, t.speed_mbps !== card.speed_mbps),
      row("Цена тарифа", rub(card.tariff_price_kop) + " в мес.", rub(t.price_kop) + " в мес.", diff !== 0),
      row("Всего в месяц", rub(feeNow), rub(feeNew), diff !== 0)));

  // что будет с деньгами в первое списание по новой цене
  const after = card.balance_kop - feeNew;
  const effect = $("#effect");
  let kind = "ok", msg = `Новая цена начнётся со следующего списания, ${day(first)}. ${diff === 0 ? "Плата не изменится." : `Плата станет ${diff > 0 ? "больше" : "меньше"} на ${rub(Math.abs(diff))} в месяц.`}`;
  if (after < 0) { kind = "warn"; msg += ` Чтобы хватило на списание, нужно ещё ${rub(-after)} на счёте.`; }
  effect.className = "state " + kind; effect.textContent = msg; effect.hidden = false;

  const send = $("#send");
  if (open) { send.disabled = true; send.textContent = "Заявка уже у оператора"; }
  else send.addEventListener("click", async () => {
    send.disabled = true; send.textContent = "Отправляем…";
    try {
      await Connect.cabinet.newRequest("tariff_change", text);
      done(t);
    } catch (e) { send.disabled = false; send.textContent = "Отправить заявку"; oops(e); }
  });

  $("#other").replaceChildren(...tariffs.filter((x) => x.code !== card.tariff_code && x.code !== t.code).map((x) =>
    h("li", {}, h("span", { class: "what" }, h("a", { class: "link", href: "tariff.html?code=" + encodeURIComponent(x.code), text: x.name }), h("small", { text: `${x.speed_mbps} Мбит/с` })), h("b", { class: "amt", text: rub(x.price_kop) }))));
  if (!$("#other").children.length) $("#other").replaceChildren(h("li", {}, h("span", { class: "empty", text: "Других тарифов нет." })));
}

/* заявка ушла: вместо кнопок — понятное «что дальше» */
function done(t) {
  toast("Заявка на смену тарифа отправлена.");
  $("#stage").replaceChildren(h("section", { class: "blk gb-glass", role: "status" },
    h("span", { class: "receipt-ok" }, icon("check", 34)),
    h("h2", { class: "done-title", text: "Заявка отправлена" }),
    h("p", { class: "muted", text: `Оператор переведёт вас на «${t.name}» и пришлёт уведомление. Следить за статусом можно на странице «Заявки».` }),
    h("div", { class: "acts" },
      h("a", { class: "cbtn cbtn-main", href: "requests.html", text: "Мои заявки" }),
      h("a", { class: "cbtn", href: "cabinet.html", text: "На обзор" }))));
}
