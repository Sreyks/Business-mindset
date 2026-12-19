/* Кабинет · Платежи. История денег и «уравнение месяца».
   Данные: карточка договора (месяц и 12 месяцев уже посчитаны на сервере, см. shared.contract_card)
   и GET /api/cabinet/operations — все операции с остатком после каждой (VIEW v_ledger). */
import { boot, Connect } from "./shell.js";
import { $, $$, h, fill, rub, day, monthTitle, toDate } from "./dom.js";
import { balanceChart, balanceSeries, monthBars } from "./chart.js";

const PAGE = 30;                 // сколько строк показываем за раз
let operations = [], filter = "all", shown = PAGE, view = "balance", months = [], balance = 0, days = null, asc = [];

boot(async (card) => {
  operations = await Connect.cabinet.operations();
  filter = "all"; shown = PAGE; view = "balance"; months = card.monthly; balance = card.balance_kop; days = null;   // страница могла открываться раньше — начинаем с чистого листа
  // операции от старых к новым; при одинаковом времени (два списания в одну секунду) порядок задаёт номер
  asc = operations.map((op) => ({ t: toDate(op.happened_at).getTime(), v: op.balance_after_kop / 100, amt: op.amount_kop / 100, title: op.title, id: op.id }))
    .sort((a, b) => a.t - b.t || a.id - b.id);
  drawMonth(card);
  drawChart();
  drawHistory();
  $$("[data-days]").forEach((b) => b.addEventListener("click", () => { days = +b.dataset.days; drawChart(); }));
  $$("[data-view]").forEach((b) => b.addEventListener("click", () => {
    view = b.dataset.view;
    $$("[data-view]").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    drawChart();
  }));
  $$("[data-filter]").forEach((b) => b.addEventListener("click", () => {
    filter = b.dataset.filter; shown = PAGE;
    $$("[data-filter]").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    drawHistory();
  }));
  $("#more").addEventListener("click", () => { shown += PAGE; drawHistory(); });
});

/* ---------- блок: было + пришло − потратили = сейчас ---------- */
function drawMonth(card) {
  const m = card.month;
  fill(document, {
    "eq-title": "Этот месяц: " + monthTitle(m.month_start),
    "eq-start-label": "Было на " + day(m.month_start),
    "eq-start": rub(m.start_kop),
    "eq-in": rub(m.income_kop, { sign: true }),
    "eq-out": m.spent_kop ? rub(-m.spent_kop) : rub(0),
    "eq-now": rub(card.balance_kop),
  });
}

/* ---------- график ----------
   «Сумма на счёте»: для каждой операции в истории уже посчитан остаток после неё (balance_after_kop, VIEW v_ledger).
   chart.js берёт сумму в 30–40 моментов выбранного периода и проводит гладкую кривую.
   Период по умолчанию выбирается сам — самый наглядный: самый короткий из «3 месяца / 6 месяцев / год», где есть хотя бы
   20 операций: тогда на кривой видно 5–6 чётких волн (на пустом графике — ровная линия, на слишком длинном — детали сливаются). */
const RANGES = [91, 182, 365];
function autoRange(now) {
  for (const d of RANGES) if (asc.filter((p) => p.t >= now - d * 86400000).length >= 20) return d;
  return 365;
}
function drawChart() {
  const host = $("#chart"), now = Date.now();
  $("#legend").hidden = view !== "months";
  if (days === null) days = autoRange(now);
  const monthly = view === "months";
  $('[data-days="30"]').hidden = monthly;                       // у столбиков по месяцам «месяц» не имеет смысла
  if (monthly && days === 30) days = 91;
  $$("[data-days]").forEach((b) => b.setAttribute("aria-pressed", String(+b.dataset.days === days)));
  host._drawn = false;                                          // при смене периода и вида график вырисовывается заново
  if (monthly) {
    const list = months.slice(-(days <= 91 ? 3 : days <= 182 ? 6 : 12));
    monthBars(host, list);
    const inc = list.reduce((s, m) => s + m.income_kop, 0), out = list.reduce((s, m) => s + m.spent_kop, 0);
    stats([["Пополнено", rub(inc), "up"], ["Списано", rub(out), ""], ["Разница", rub(inc - out, { sign: true }), inc - out >= 0 ? "up" : "down"]]);
    return;
  }
  const series = balanceSeries(asc, days, now, balance / 100);
  balanceChart(host, series);
  const k = (v) => rub(Math.round(v * 100), { sign: false });
  stats([["Сейчас на счёте", k(series.now), ""], ["За период", rub(Math.round(series.delta * 100), { sign: true }), series.delta >= 0 ? "up" : "down"],
    ["Минимум", k(series.min), ""], ["Максимум", k(series.max), ""]]);
}
function stats(items) {                                        // строка итогов над графиком
  $("#ch-sum").replaceChildren(...items.map(([name, value, tone]) => h("div", {}, h("span", { text: name }), h("b", { class: tone, text: value }))));
}

/* ---------- блок 3: история, сгруппированная по месяцам ---------- */
function drawHistory() {
  const list = operations.filter((op) => filter === "all" || (filter === "in" ? op.amount_kop > 0 : op.amount_kop < 0));
  const box = $("#history");
  if (!list.length) {
    box.replaceChildren(h("p", { class: "empty", text: filter === "all" ? "Операций пока нет." : "Таких операций пока нет." }));
    $("#more").hidden = true;
    return;
  }
  const nodes = [];
  let month = "", rows = null;
  for (const op of list.slice(0, shown)) {
    const d = toDate(op.happened_at), key = d.getFullYear() + "-" + d.getMonth();
    if (key !== month) {          // начался другой месяц — новый заголовок и новый список
      month = key;
      rows = h("ul", { class: "rows" });
      nodes.push(h("h3", { class: "rows-month", text: monthTitle(d) }), rows);
    }
    rows.append(h("li", {},
      h("span", { class: "when", text: day(op.happened_at) }),
      h("span", { class: "what" }, op.title, h("small", { text: (op.comment ? op.comment + " · " : "") + "остаток " + rub(op.balance_after_kop) })),
      h("b", { class: "amt" + (op.amount_kop > 0 ? " plus" : ""), text: rub(op.amount_kop, { sign: true }) })));
  }
  box.replaceChildren(...nodes);
  const more = $("#more");
  more.hidden = list.length <= shown;
  more.textContent = `Показать ещё (осталось ${list.length - shown})`;
}
