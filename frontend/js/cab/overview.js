/* Кабинет · Обзор. Заполняет блоки страницы cabinet.html данными с сервера.
   Путь цифры «На счёте»: таблица operations → VIEW v_balance → GET /api/cabinet → card.balance_kop → rub() → экран. */
import { boot, Connect, moneyState } from "./shell.js";
import { $, h, fill, rub, day, nextChargeDate, phone, plural } from "./dom.js";
import { REQUEST_STATUS } from "../../connect/format.js";

boot(async (card) => {
  const isNew = card.status === "new";                    // ещё ничего не купил: без счёта, списаний и операций
  $("#main-blocks").hidden = isNew;
  $("#onboard").hidden = !isNew;
  if (isNew) {
    fill(document, { hello: `Здравствуйте, ${card.first_name}!`, where: `Договор № ${card.number} · тариф пока не подключён` });
    const { drawOnboard } = await import("./onboard.js");
    await drawOnboard($("#onboard"), card);
    return;
  }
  // историю и заявки просим одновременно: Promise.all ждёт оба ответа, а не один за другим
  const [operations, requests] = await Promise.all([Connect.cabinet.operations(), Connect.cabinet.requests()]);
  drawHello(card);
  drawMoney(card);
  drawTariff(card);
  drawOperations(operations);
  drawContract(card);
  drawRequests(requests);
});

function drawHello(card) {
  const name = [card.first_name, card.patronymic].filter(Boolean).join(" ");
  fill(document, { hello: `Здравствуйте, ${name}!`, where: `Договор № ${card.number} · ${card.service_address || "адрес не указан"}` });
}

/* ---------- блок 1: счёт ---------- */
function drawMoney(card) {
  const m = moneyState(card);
  const first = nextChargeDate(new Date(), 1), second = nextChargeDate(new Date(), 2);
  fill(document, { balance: rub(m.balance) });
  $(".sum").classList.toggle("is-debt", m.debt);

  // одна фраза о главном: всё ли в порядке
  let kind = "ok", text = `Денег хватит на списание ${day(first)}.`;
  if (m.closed) { kind = "bad"; text = "Договор закрыт. Услуги не предоставляются."; }
  else if (m.paused) { kind = "bad"; text = "Договор приостановлен, интернет отключён. Пополните счёт и напишите в «Заявки» — оператор возобновит услуги."; }
  else if (m.debt) { kind = "bad"; text = `На счёте долг ${rub(-m.balance)}. Пополните счёт, чтобы услуги не приостановили.`; }
  else if (m.short > 0) { kind = "warn"; text = `До списания ${day(first)} не хватает ${rub(m.short)}.`; }
  const state = $("#money-state");
  state.className = "state " + kind;
  state.textContent = text;
  state.hidden = false;

  // что будет дальше: два ближайших списания. Приостановленным и закрытым договорам плата не начисляется.
  const next = $("#money-next");
  next.replaceChildren();
  if (!m.paused && !m.closed && m.fee > 0) {
    const after2 = m.after - m.fee;
    next.append(
      h("li", { class: m.after < 0 ? "warn" : "" }, h("b", { text: day(first) }),
        h("span", { text: m.after >= 0
          ? `спишем ${rub(m.fee)} за тариф и услуги — на счёте останется ${rub(m.after)}`
          : `спишем ${rub(m.fee)} за тариф и услуги — не хватит ${rub(m.short)}` })),
      h("li", { class: after2 < 0 ? "warn" : "" }, h("b", { text: day(second) }),
        h("span", { text: after2 >= 0
          ? `спишем ещё ${rub(m.fee)} — останется ${rub(after2)}`
          : `не хватит ${rub(-after2)} — пополните счёт заранее` })),
    );
  }

  // кнопка сразу предлагает нужную сумму — человеку не надо считать самому
  const pay = $("#pay-btn");
  if (m.closed) pay.hidden = true;
  else if (m.topup > 0) { pay.textContent = `Пополнить на ${rub(m.topup * 100)}`; pay.href = "payment.html?amount=" + m.topup; }
}

/* ---------- блок 2: тариф и услуги ---------- */
function drawTariff(card) {
  fill(document, { tariff: card.tariff_name, speed: `Интернет до ${card.speed_mbps} Мбит/с` });
  const row = (name, kop, cls = "") => h("div", { class: cls }, h("dt", { text: name }), h("dd", { text: rub(kop) }));
  $("#fee-list").replaceChildren(
    row(`Тариф «${card.tariff_name}»`, card.tariff_price_kop),
    ...card.services.map((s) => row(s.name, s.price_kop)),
    row("Всего в месяц", card.monthly_fee_kop, "total"),
  );
}

/* ---------- блок 3: последние операции ---------- */
function drawOperations(operations) {
  const list = $("#ops");
  if (!operations.length) { list.replaceWith(h("p", { class: "empty", text: "Операций пока нет. После первого пополнения они появятся здесь." })); return; }
  list.replaceChildren(...operations.slice(0, 5).map((op) =>
    h("li", {}, h("span", { class: "when", text: day(op.happened_at) }),
      h("span", { class: "what", text: op.title }),
      h("b", { class: "amt" + (op.amount_kop > 0 ? " plus" : ""), text: rub(op.amount_kop, { sign: true }) }))));
}

/* ---------- блок 4: договор ---------- */
function drawContract(card) {
  const STATUS = { active: ["Действует", "ok"], paused: ["Приостановлен", "bad"], closed: ["Закрыт", ""] };
  const [label, cls] = STATUS[card.status] || [card.status, ""];
  const tag = $("#contract-tag");
  tag.textContent = label; tag.className = "tag " + cls; tag.hidden = false;
  fill(document, { number: "№ " + card.number, signed: card.signed_at ? day(card.signed_at) : "—",
    address: card.service_address || "не указан", phone: phone(card.phone), email: card.email || "не указана" });
}

/* ---------- блок 5: заявки ---------- */
function drawRequests(requests) {
  const open = requests.filter((r) => r.status === "new" || r.status === "in_work");
  const box = $("#reqs");
  if (!open.length) {
    box.replaceChildren(h("p", { class: "empty", text: "Открытых заявок нет. Если что-то не работает — сообщите, и оператор возьмёт заявку в работу." }));
    return;
  }
  box.replaceChildren(
    h("p", { class: "muted", text: `Сейчас у оператора ${open.length} ${plural(open.length, "заявка", "заявки", "заявок")}:` }),
    ...open.slice(0, 3).map((r) => h("article", { class: "req" },
      h("div", { class: "req-top" },
        h("h3", {}, shorten(r.body), h("small", { text: `№ ${r.id} · ${day(r.created_at)}` })),
        h("span", { class: "tag " + (r.status === "in_work" ? "ok" : "warn"), text: REQUEST_STATUS[r.status] || r.status })))),
  );
}
const shorten = (text, max = 90) => (text.length > max ? text.slice(0, max).trimEnd() + "…" : text);
