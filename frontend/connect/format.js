/* [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL: подписи для кодов из базы]
   База хранит КОДЫ (sex = 'M' / 'F', status = 'paused'), а человеку мы показываем ПОДПИСИ (М / Ж, «приостановлен»).
   Так делают везде: код стабильный и короткий, подпись можно поменять, не трогая данные.
   Все подписи — в одном месте: хочешь переименовать — правишь здесь. */

export const SEX = { M: "М", F: "Ж" };                       // пол: в базе M/F, на экране М/Ж
export const sexLabel = (code) => SEX[code] ?? "—";

export const CONTRACT_STATUS = { active: "Активен", paused: "Приостановлен", closed: "Закрыт" };
export const REQUEST_KIND = { question: "Вопрос", tariff_change: "Смена тарифа", pause: "Пауза", master: "Вызов мастера" };
export const REQUEST_STATUS = { new: "Новая", in_work: "В работе", done: "Выполнена", rejected: "Отклонена" };
export const OPERATION_KIND = { payment: "Платёж", charge: "Списание", correction: "Корректировка", refund: "Возврат" };

/** Копейки → «1 234,50 ₽». Деньги в базе целыми копейками, делим только при показе. */
export const rub = (kop) => (kop / 100).toLocaleString("ru-RU", { minimumFractionDigits: 0, maximumFractionDigits: 2 }) + " ₽";
