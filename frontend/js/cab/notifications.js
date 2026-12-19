/* Кабинет · Уведомления. Список — GET /api/cabinet/notifications, «прочитано» — POST /api/cabinet/notifications/read. */
import { boot, Connect, setBadge } from "./shell.js";
import { $, h, fill, dayTime, plural } from "./dom.js";

boot(async () => {
  await load(true);
  document.addEventListener("asvt:notify", () => load(false));   // пришло новое — перечитываем список
});

async function load(markRead) {
  const data = await Connect.cabinet.notifications();
  const n = data.unread;
  fill(document, { summary: !data.items.length ? "Сообщения от оператора появятся здесь."
    : n ? `${n} ${plural(n, "новое", "новых", "новых")} — ${plural(n, "оно отмечено", "они отмечены", "они отмечены")} синей полоской.` : "Новых уведомлений нет." });
  const box = $("#notes");
  if (!data.items.length) { box.replaceChildren(h("p", { class: "empty", text: "Уведомлений пока нет." })); return; }
  box.replaceChildren(...data.items.map((x) => h("article", { class: "note" + (x.read_at ? "" : " unread") },
    h("b", {}, x.title, x.read_at ? null : h("span", { class: "sr-only", text: " (новое)" })),
    x.body ? h("p", { text: x.body }) : null,
    h("time", { datetime: x.created_at, text: dayTime(x.created_at) }))));
  // человек увидел список — отмечаем прочитанным на сервере и гасим счётчик на колокольчике
  if (markRead && n) { try { await Connect.cabinet.readAllNotifications(); setBadge(0); } catch { /* отметим в следующий раз */ } }
}
