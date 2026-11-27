/* [(2) ЭТАП 2 Advanced — Web UI, Redis, worker, Docker: Web UI, связь страницы с API] */
export class ApiError extends Error { constructor(msg, status) { super(msg); this.status = status; } }

const FIELD_MSG = { name: "Укажите имя (от двух букв)", email: "Проверьте адрес почты", password: "Пароль — не короче 8 символов", phone: "Телефон в виде +7XXXXXXXXXX" };
const fieldMsg = (d) => FIELD_MSG[d[0]?.loc?.[1]] || "Проверьте введённые данные";

export async function api(path, { method = "GET", body, type } = {}) {
  const isText = typeof body === "string";
  let res;
  try {
    res = await fetch(path, {
      method, credentials: "same-origin",
      headers: { "X-ASVT": "1", ...(body ? { "Content-Type": isText ? (type || "text/plain") : "application/json" } : {}) },
      body: body ? (isText ? body : JSON.stringify(body)) : undefined,
    });
  } catch { throw new ApiError("Нет связи с сервером. Проверьте интернет и попробуйте ещё раз.", 0); }
  let data = null;
  try { data = await res.json(); } catch {  }
  if (!res.ok) {
    const d = data?.detail;
    const msg = typeof d === "string" ? d : Array.isArray(d) ? fieldMsg(d) : "Что-то пошло не так";
    throw new ApiError(msg, res.status);
  }
  return data;
}
