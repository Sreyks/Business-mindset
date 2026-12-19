/* Кабинет · новый абонент: выбор первого тарифа.
   Путь человека: видит тарифы → «Купить» → подтверждает почту (код) → проходит проверку личности (Сбер / Госуслуги) → тариф подключён.
   Порядок проверяет СЕРВЕР (POST /api/cabinet/purchase отвечает need_email / need_identity), а этот файл только показывает нужный шаг.
   ЧЕСТНО: письма не отправляются, а Сбер и Госуслуги — учебная имитация (подробнее в backend/app/routers/onboarding.py). */
import { Connect, toast, oops, navigate } from "./shell.js";
import { h, icon, rub } from "./dom.js";

export async function drawOnboard(root, card) {
  const tariffs = await Connect.site.tariffs();
  let chosen = null;                                        // код тарифа, который человек нажал «Купить»

  const tariffCard = (t) => h("li", { class: "tcard" },
    h("div", {}, h("h3", { text: t.name }), h("p", { class: "muted", text: `Интернет до ${t.speed_mbps} Мбит/с` }),
      t.description ? h("p", { class: "muted small", text: t.description }) : ""),
    h("div", { class: "tbuy" }, h("b", { class: "tprice", text: rub(t.price_kop) + " / мес" }),
      h("button", { type: "button", class: "cbtn cbtn-main", text: "Купить", onclick: () => buy(t) })));

  async function buy(t) {
    chosen = t;
    try { await Connect.cabinet.buyTariff(t.code); bought(t); }
    catch (e) {
      if (e.message === "need_email" || e.message === "need_identity") await steps();
      else oops(e);
    }
  }

  function bought(t) {
    toast(`Тариф «${t.name}» подключён.`);
    navigate("cabinet.html");                               // «Обзор» перерисуется уже как у обычного абонента
    setTimeout(() => location.reload(), 250);               // карточка договора поменялась целиком — берём свежую
  }

  /* шаги: что ещё нужно, чтобы купить */
  async function steps() {
    const st = await Connect.cabinet.onboarding();
    const done = st.email_verified && st.identity_verified;
    if (done) { await buy(chosen); return; }
    const box = h("section", { class: "blk gb-glass steps", role: "region", "aria-label": "Подтверждение перед покупкой" },
      h("h2", { text: `Покупка тарифа «${chosen.name}»` }),
      h("p", { class: "muted", text: "Чтобы подключить тариф, нужно подтвердить почту и пройти проверку личности. Это нужно один раз." }),
      st.email_verified ? stepDone("Почта подтверждена") : emailStep(),
      st.identity_verified ? stepDone("Личность подтверждена") : identityStep(st),
      h("div", { class: "acts" }, h("button", { type: "button", class: "cbtn", text: "Вернуться к тарифам", onclick: draw })));
    root.replaceChildren(box);
    box.scrollIntoView({ block: "start", behavior: "smooth" });
  }

  const stepDone = (text) => h("p", { class: "state ok" }, icon("check", 18), " " + text);

  function emailStep() {
    const out = h("p", { class: "state warn", role: "status", hidden: true });
    const input = h("input", { class: "input", inputmode: "numeric", maxlength: "6", placeholder: "6 цифр из письма", "aria-label": "Код из письма", autocomplete: "one-time-code" });
    const confirm = h("button", { type: "button", class: "cbtn cbtn-main", text: "Подтвердить", onclick: async () => {
      try { await Connect.cabinet.confirmEmail(input.value.trim()); toast("Почта подтверждена."); await steps(); } catch (e) { oops(e); }
    } });
    const send = h("button", { type: "button", class: "cbtn", text: "Получить код на почту " + (card.email || ""), onclick: async () => {
      try {
        const r = await Connect.cabinet.sendEmailCode();
        out.hidden = false;
        out.textContent = `Учебная версия: письма не отправляются, поэтому код показываем здесь — ${r.code}. Он же лежит в «Уведомлениях».`;
      } catch (e) { oops(e); }
    } });
    return h("div", { class: "step" }, h("h3", { text: "1. Подтвердите почту" }), send, out, h("div", { class: "row-in" }, input, confirm));
  }

  function identityStep(st) {
    const disabled = st.identity_mode !== "sandbox";
    const go = (method, name) => h("button", { type: "button", class: "cbtn", disabled, text: name, onclick: async () => {
      try { await Connect.cabinet.verifyIdentity(method); toast("Личность подтверждена."); await steps(); } catch (e) { oops(e); }
    } });
    return h("div", { class: "step" }, h("h3", { text: "2. Подтвердите личность" }),
      h("div", { class: "acts acts-tight" }, go("sber", "Через Сбер ID"), go("gosuslugi", "Через Госуслуги")),
      h("p", { class: "muted small", text: disabled
        ? "Проверка личности сейчас отключена."
        : "Учебная имитация: договорённости со Сбером и Госуслугами нет, настоящего обращения к ним не происходит и данные не передаются." }));
  }

  function draw() {
    root.replaceChildren(
      h("section", { class: "blk gb-glass" },
        h("div", { class: "blk-name" }, h("h2", { text: "Выберите тариф" })),
        h("p", { class: "muted", text: "Пока вы ничего не подключили — денег на счёте и списаний нет. Выберите тариф и нажмите «Купить»." }),
        h("ul", { class: "tlist" }, ...tariffs.map(tariffCard))));
  }
  draw();
}
