/* [(1)(2)(3) ВСЕ ЭТАПЫ: единый список адресов API — «меню» для страницы]
   Страница НЕ ходит на сервер сама: она зовёт функцию отсюда, а та через client.js делает запрос.
   Хочешь новый адрес — добавь строку здесь и вызови из страницы: Connect.группа.имя(...).
   Что на каком этапе курса:
     ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL: вход, кабинет, админка, CSV
     ЭТАП 2 Advanced   — Web UI, Redis, worker, Docker: живые уведомления (SSE), кэш, health/ready/metrics
     ЭТАП 3 Kubernetes — пробы live/ready и метрики, которые читает кластер */
import { api } from "./client.js";

const q = encodeURIComponent;

export const Connect = {
  // ── ЭТАП 1 · Foundation ───────────────────────────────────────────────
  auth: {
    login: (login, password) => api("/api/login", { method: "POST", body: { login, password } }),
    register: ({ name, email, password, phone }) =>
      api("/api/register", { method: "POST", body: { name, email, password, ...(phone ? { phone } : {}) } }),
    me: () => api("/api/me"),
    session: () => api("/api/session"),   // всегда 200: { role: "subscriber" | роль сотрудника | null }
    logout: () => api("/api/logout", { method: "POST" }),
  },

  site: {
    tariffs: () => api("/api/tariffs"),
    services: () => api("/api/services"),
    faq: (text = "") => api(`/api/faq?q=${q(text)}`),
  },

  cabinet: {
    card: () => api("/api/cabinet"),
    // первый тариф нового абонента: почта → личность → покупка (сервер сам проверяет порядок)
    onboarding: () => api("/api/cabinet/onboarding"),
    sendEmailCode: () => api("/api/cabinet/email/send", { method: "POST" }),
    confirmEmail: (code) => api("/api/cabinet/email/confirm", { method: "POST", body: { code } }),
    verifyIdentity: (method) => api("/api/cabinet/identity", { method: "POST", body: { method } }),
    buyTariff: (tariffCode) => api("/api/cabinet/purchase", { method: "POST", body: { tariff_code: tariffCode } }),
    operations: () => api("/api/cabinet/operations"),
    usage: (days = 30) => api(`/api/cabinet/usage?days=${days}`),
    topup: (amountRub) => api("/api/cabinet/topup", { method: "POST", body: { amount_rub: amountRub } }),
    requests: (limit) => api("/api/cabinet/requests" + (limit ? `?limit=${limit}` : "")),
    newRequest: (kind, text) => api("/api/cabinet/requests", { method: "POST", body: { kind, body: text } }),
    // чат внутри заявки: последние 10 сообщений, before — id самого раннего из уже показанных
    requestMessages: (id, before) => api(`/api/cabinet/requests/${id}/messages${before ? `?before=${before}` : ""}`),
    sendRequestMessage: (id, body, files = []) => api(`/api/cabinet/requests/${id}/messages`, { method: "POST", body: { body, files } }),
    chatFile: (id) => `/api/cabinet/chat-files/${id}`,
    // окно «Поддержка» (чат из любого места кабинета): первое сообщение создаёт заявку, помощник зовёт оператора
    support: (before) => api(`/api/cabinet/support${before ? `?before=${before}` : ""}`),
    sendSupport: (body, files = []) => api("/api/cabinet/support/messages", { method: "POST", body: { body, files } }),
    notifications: () => api("/api/cabinet/notifications"),
    readAllNotifications: () => api("/api/cabinet/notifications/read", { method: "POST" }),
    changePassword: (old_password, new_password) => api("/api/cabinet/password", { method: "POST", body: { old_password, new_password } }),
  },

  // Проверка скорости: потоковые адреса, поэтому здесь только сами пути — читает их страница speed.js через fetch
  speed: {
    ping: "/api/health",
    down: "/api/cabinet/speedtest/down",
    up: "/api/cabinet/speedtest/up",
  },

  admin: {
    stats: () => api("/api/admin/stats"),
    requests: (status = "open") => api(`/api/admin/requests?status=${status}`),
    answer: (id, status, answer) => api(`/api/admin/requests/${id}`, { method: "POST", body: { status, answer } }),
    requestsSummary: () => api("/api/admin/requests/summary"),
    take: (id, force = false) => api(`/api/admin/requests/${id}/take${force ? "?force=true" : ""}`, { method: "POST" }),
    messages: (id, before) => api(`/api/admin/requests/${id}/messages${before ? `?before=${before}` : ""}`),
    sendMessage: (id, body, files = []) => api(`/api/admin/requests/${id}/messages`, { method: "POST", body: { body, files } }),
    chatFile: (id) => `/api/admin/chat-files/${id}`,
    // задачи мастера: заказы услуг (внешний IP, роутер, приставка), которые ждут его подтверждения
    tasks: () => api("/api/admin/tasks"),
    confirmTask: (contractId, code) => api(`/api/admin/tasks/${contractId}/${code}/confirm`, { method: "POST" }),
    declineTask: (contractId, code, reason) => api(`/api/admin/tasks/${contractId}/${code}/decline`, { method: "POST", body: { reason } }),
    // обзвон: гости, которые просили перезвонить
    callbacks: () => api("/api/admin/callbacks"),
    // очередь изменений: тариф, услуги и статус вступают в силу через 5 минут, до этого их можно отменить
    changes: () => api("/api/admin/changes"),
    cancelChange: (id) => api(`/api/admin/changes/${id}/cancel`, { method: "POST" }),
    callResult: (id, result, note = "") => api(`/api/admin/inquiries/${id}/call`, { method: "POST", body: { result, note } }),
    me: () => api("/api/admin/me"),
    roles: () => api("/api/admin/roles"),
    setRolePerms: (code, permissions) => api(`/api/admin/roles/${code}/permissions`, { method: "POST", body: { permissions } }),
    staff: () => api("/api/admin/staff"),
    departments: () => api("/api/admin/departments"),
    staffPerms: (id) => api(`/api/admin/staff/${id}/permissions`),
    setStaffPerms: (id, allow, deny) => api(`/api/admin/staff/${id}/permissions`, { method: "POST", body: { allow, deny } }),
    createStaff: (body) => api("/api/admin/staff", { method: "POST", body }),
    updateStaff: (id, body) => api(`/api/admin/staff/${id}`, { method: "POST", body }),
    resetStaffPassword: (id) => api(`/api/admin/staff/${id}/reset-password`, { method: "POST" }),
    changeMyPassword: (old_password, new_password) => api("/api/admin/me/password", { method: "POST", body: { old_password, new_password } }),
    tariffs: () => api("/api/tariffs"),
    services: () => api("/api/services"),
    setTariff: (id, tariff_code, comment = "") => api(`/api/admin/contracts/${id}/tariff`, { method: "POST", body: { tariff_code, comment } }),
    setService: (id, code, on) => api(`/api/admin/contracts/${id}/services`, { method: "POST", body: { code, on } }),
    setStatus: (id, status, comment = "") => api(`/api/admin/contracts/${id}/status`, { method: "POST", body: { status, comment } }),
    resetSubscriberPassword: (id, passport_tail) => api(`/api/admin/contracts/${id}/reset-password`, { method: "POST", body: { passport_tail } }),
    inquiries: (status = "open") => api(`/api/admin/inquiries?status=${status}`),
    answerInquiry: (id, status, answer) => api(`/api/admin/inquiries/${id}`, { method: "POST", body: { status, answer } }),
    // «светофор»: сотрудник меняет уровень срочности (green / orange / red) вручную
    setRequestPriority: (id, priority) => api(`/api/admin/requests/${id}/priority`, { method: "POST", body: { priority } }),
    setInquiryPriority: (id, priority) => api(`/api/admin/inquiries/${id}/priority`, { method: "POST", body: { priority } }),
    subscribers: ({ q: text = "", debtors = false, offset = 0 } = {}) =>
      api(`/api/admin/subscribers?q=${q(text)}&debtors=${debtors}&offset=${offset}`),
    contract: (id) => api(`/api/admin/contracts/${id}`),
    addOperation: (id, kind, amountKop, comment) =>
      api(`/api/admin/contracts/${id}/operations`, { method: "POST", body: { kind, amount_kop: amountKop, comment } }),
    audit: ({ action = "", staffId = "", offset = 0 } = {}) => api(`/api/admin/audit?action=${q(action)}&offset=${offset}${staffId ? `&staff_id=${staffId}` : ""}`),
    // Приём CSV (колонки contract;date;amount_rub): отправляем текст файла, сервер считает статистику
    uploadCsv: (fileName, csvText) =>
      api(`/api/admin/csv?filename=${q(fileName)}`, { method: "POST", body: csvText, type: "text/csv" }),
    csvList: () => api("/api/admin/csv"),
    csvOne: (id) => api(`/api/admin/csv/${id}`),
  },

  // ── ЭТАП 2 · Advanced (Redis, worker, Docker) ────────────────────────
  live: {
    /** Живая «труба» уведомлений (SSE). onNotify(объект) вызывается, когда worker положил новое уведомление.
     *  Возвращает функцию «закрыть». Если сервер без Redis — просто тихо держит соединение. */
    notifications(onNotify) {
      const es = new EventSource("/api/cabinet/stream");
      es.addEventListener("notify", (e) => onNotify(JSON.parse(e.data)));
      return () => es.close();
    },
    /** Живая лента для СОТРУДНИКОВ (SSE): on(имя, данные). Имена: "hello" (первые счётчики), "incoming" (новая заявка или
     *  обращение с уровнем срочности), "counts" (сколько открытых по уровням и просроченных), "online" / "offline" (связь).
     *  Браузер сам переподключается при обрыве. Возвращает функцию «закрыть». */
    staff(on) {
      const es = new EventSource("/api/admin/stream");
      for (const name of ["hello", "incoming", "counts"]) es.addEventListener(name, (e) => on(name, JSON.parse(e.data)));
      es.onopen = () => on("online");
      es.onerror = () => on("offline");
      return () => es.close();
    },
  },

  // ── ЭТАП 3 · Kubernetes (то, что опрашивает кластер) ─────────────────
  ops: {
    health: () => api("/api/health"),   // liveness: «процесс жив»
    ready: () => api("/api/ready"),     // readiness: «база и Redis отвечают, можно слать людей»
  },
};
