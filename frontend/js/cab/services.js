/* Кабинет · Тариф и услуги.
   Данные: тарифы — GET /api/tariffs, услуги — GET /api/services, мой договор — карточка из boot(),
   уже отправленные заявки — GET /api/cabinet/requests (чтобы не отправить одну и ту же заявку дважды).

   ФОРМАТ ТЕКСТА ЗАЯВКИ менять нельзя: «Перейти на тариф «Дом 300» (INET300)», «Подключить услугу «…» (TV_BASE)».
   Код в скобках читает рабочее место оператора (frontend/js/admin.js, функция applyBtn) и показывает кнопку «Применить». */
import { boot, Connect, ask, toast, oops } from "./shell.js";
import { $, h, fill, rub, day, nextChargeDate } from "./dom.js";

let card, tariffs, services, requests;

boot(async (loaded) => {
  card = loaded;
  [tariffs, services, requests] = await Promise.all([Connect.site.tariffs(), Connect.site.services(), Connect.cabinet.requests()]);
  draw();
});

/** Есть ли уже открытая заявка с таким текстом (её ещё не выполнил и не отклонил оператор)? */
const pending = (text) => requests.some((r) => (r.status === "new" || r.status === "in_work") && r.body === text);

function draw() {
  fill(document, { "next-date": day(nextChargeDate()) });
  drawPlans();
  drawServices();
}

/* ---------- тарифы ----------
   Свой тариф в списке не показываем (он на «Обзоре»): здесь выбирают, КУДА перейти. Кнопка ведёт на страницу
   «Смена тарифа» (tariff.html?code=…), где видно «было → станет» и отправляется заявка. */
function drawPlans() {
  const list = tariffs.filter((t) => t.code !== card.tariff_code);
  $("#plans").replaceChildren(...list.map((t) => {
    const text = `Перейти на тариф «${t.name}» (${t.code})`;
    const diff = t.price_kop - card.tariff_price_kop;
    const foot = pending(text) ? h("span", { class: "tag warn", text: "Заявка у оператора" })
      : card.status !== "active" ? h("span", { class: "tag", text: "Недоступно: договор не активен" })
      : h("a", { class: "cbtn", href: "tariff.html?code=" + encodeURIComponent(t.code), text: "Выбрать", "aria-label": `Выбрать тариф ${t.name}` });
    return h("article", { class: "plan gb-glass" },
      h("h3", { text: t.name }),
      h("p", { class: "speed" }, String(t.speed_mbps), " ", h("small", { text: "Мбит/с" })),
      h("p", { class: "price", text: rub(t.price_kop) + " в месяц" }),
      h("p", { class: "diff", text: diff === 0 ? "цена та же, что сейчас" : `${diff > 0 ? "дороже" : "дешевле"} на ${rub(Math.abs(diff))} в месяц` }),
      foot);
  }));
}

/* ---------- услуги ---------- */
function drawServices() {
  const mine = new Set(card.services.map((s) => s.code));
  const wait = new Map((card.pending_services || []).map((x) => [x.code, x]));     // заказано, ждёт подтверждения мастера
  $("#svcs").replaceChildren(...services.map((s) => {
    const on = mine.has(s.code), w = wait.get(s.code);
    const text = `${on ? "Отключить" : "Подключить"} услугу «${s.name}» (${s.code})`;
    const action = w ? h("span", { class: "tag warn", text: "Ждёт мастера" })
      : pending(text) ? h("span", { class: "tag warn", text: "Заявка у оператора" })
      : card.status !== "active" ? null
      : h("button", { class: "cbtn cbtn-small", type: "button", text: on ? "Отключить" : "Подключить", "aria-label": `${on ? "Отключить" : "Подключить"} услугу ${s.name}`, onclick: () => changeService(s, on, text) });
    return h("div", { class: "svc" },
      h("div", {}, h("b", { text: s.name }), h("small", { text: `${s.description} · ${rub(s.price_kop)} в месяц` }),
        on ? h("span", { class: "tag ok", text: "Подключена" }) : null,
        w ? h("small", { text: `Ожидает отклика мастера: ${w.master_name || "мастер назначается"}${w.master_phone ? `, тел. ${w.master_phone}` : ""}. Услуга заработает после его подтверждения.` }) : null),
      action);
  }));
}

async function changeService(s, on, text) {
  const ok = await ask({
    title: on ? `Отключить «${s.name}»?` : `Подключить «${s.name}»?`,
    text: on ? `Плата в месяц уменьшится на ${rub(s.price_kop)}. Заявку применит оператор.` : `Плата в месяц вырастет на ${rub(s.price_kop)}. Заявку применит оператор.`,
    yes: "Отправить заявку", no: "Отмена",
  });
  if (ok) send("question", text, `Заявка отправлена: услугу «${s.name}» ${on ? "отключит" : "подключит"} оператор.`);
}

/* ---------- отправка заявки ---------- */
async function send(kind, text, done) {
  try {
    await Connect.cabinet.newRequest(kind, text);
    requests = await Connect.cabinet.requests();   // перечитываем: теперь у карточки появится пометка «Заявка у оператора»
    draw();
    toast(done);
  } catch (e) { oops(e); }
}

/* оператор применил заявку → пришло уведомление → перечитываем договор, чтобы страница показала новый тариф без перезагрузки */
document.addEventListener("asvt:notify", async () => {
  if (!$("#plans")) return;                        // со страницы «Тарифы» уже ушли
  try { [card, requests] = await Promise.all([Connect.cabinet.card(), Connect.cabinet.requests()]); draw(); } catch { /* не страшно: обновится при следующем заходе */ }
});
