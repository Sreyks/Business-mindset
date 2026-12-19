/* Кабинет · Проверка скорости. НАСТОЯЩИЙ замер, а не картинка.
   Как это работает (так устроены все спидтесты — Ookla, Fast.com, Cloudflare):
     1) Сервер   — берём публичный сервер замера Cloudflare (speed.cloudflare.com), он стоит в интернете, а не в ноутбуке.
                   Если он недоступен — запасной «сервер АСВТ» (наш собственный; на одном компьютере это не скорость интернета).
     2) Пинг     — 10 раз просим у сервера пустой ответ и меряем, за сколько он пришёл.
     3) Загрузка — качаем данные в НЕСКОЛЬКО потоков сразу (один поток не заполнит гигабитный канал), ~8 секунд.
     4) Отдача   — так же, но шлём данные на сервер (XMLHttpRequest, чтобы видеть, сколько уже ушло).
   Скорость = байты × 8 / время. Первые секунды (разгон TCP) в итог не идут, итог — среднее за остальное время.
   Считает браузер: серверу «верить на слово» было бы бессмысленно. */
import { boot, Connect, oops } from "./shell.js";
import { $, $$, h, dayTime } from "./dom.js";

const KEY = "asvt-speed-history";
const PING_N = 10;
const DOWN_MS = 8000, DOWN_WARM = 2000;     // первые 2 с — разгон, в итог не идут
const UP_MS = 7000, UP_WARM = 2000;
const CF = "https://speed.cloudflare.com";
const rnd = () => Math.random().toString(36).slice(2);

/* Серверы замера. Своего «настоящего» тест-сервера у вымышленного оператора нет, поэтому основной — Cloudflare. */
const SERVERS = {
  cf: {
    id: "cf", name: "Cloudflare", real: true, cred: "omit",
    ping: () => `${CF}/__down?bytes=0&r=${rnd()}`,
    down: () => `${CF}/__down?bytes=25000000&r=${rnd()}`,
    up: () => `${CF}/__up?r=${rnd()}`, upType: "text/plain", upHeaders: {},
  },
  own: {
    id: "own", name: "сервер АСВТ (на этом же компьютере)", real: false, cred: "same-origin",
    ping: () => Connect.speed.ping + "?t=" + rnd(),
    down: () => Connect.speed.down,
    up: () => Connect.speed.up, upType: "application/octet-stream", upHeaders: { "X-ASVT": "1" },
  },
};

let card = null, running = false;

boot(async (loaded) => {
  card = loaded;
  $("#r-plan").textContent = `до ${card.speed_mbps} Мбит/с`;
  buildTicks();
  $("#go").addEventListener("click", run);
  $("#clear").addEventListener("click", () => { save([]); drawHistory(); });
  drawHistory();
});

/* ---------- стрелка: шкала до 1000 Мбит/с, неравномерная, как у Ookla (малые скорости тоже читаются) ---------- */
const TICKS = [0, 10, 50, 100, 250, 500, 750, 1000];
function pos(v) {                                   // скорость → доля дуги 0…1
  if (v <= 0) return 0;
  if (v >= TICKS[TICKS.length - 1]) return 1;
  let i = 0;
  while (v > TICKS[i + 1]) i++;
  return (i + (v - TICKS[i]) / (TICKS[i + 1] - TICKS[i])) / (TICKS.length - 1);
}
function buildTicks() {                             // подписи 100 · 250 · 500 · 750 вдоль дуги
  const g = $("#gauge");
  if (!g || g.querySelector(".g-tick")) return;
  [100, 250, 500, 750].forEach((v) => {
    const a = Math.PI * pos(v);                     // угол от левого края дуги
    const x = 120 - 110 * Math.cos(a), y = 126 - 110 * Math.sin(a);   // центр дуги (120;126), подпись чуть снаружи (r=110)
    const t = h("span", { class: "g-tick", text: String(v) });
    t.style.left = `${(x / 240) * 100}%`; t.style.top = `${(y / 140) * 100}%`;
    g.append(t);
  });
}
let shown = 0, target = 0, raf = 0;
function setGauge(mbps, snap = false) {
  target = Math.max(0, mbps);
  if (snap || document.hidden) { shown = target; paintGauge(); return; }   // итог показываем сразу; на скрытой вкладке кадры не идут
  if (!raf) raf = requestAnimationFrame(tick);
}
function paintGauge() {
  const fillEl = $("#g-fill"), num = $("#g-num");
  if (!fillEl) return;                             // со страницы уже ушли
  fillEl.style.strokeDasharray = `${pos(shown) * 100} 100`;
  num.textContent = shown >= 100 ? String(Math.round(shown)) : shown.toFixed(1).replace(".", ",");
}
function tick() {                                  // стрелка плывёт к значению, а не прыгает
  raf = 0;
  shown += (target - shown) * 0.18;
  if (Math.abs(target - shown) < 0.05) shown = target;
  paintGauge();
  if (shown !== target) raf = requestAnimationFrame(tick);
}

/* ---------- состояние экрана ---------- */
function stage(name, text) {
  $("#phase").textContent = text;
  const order = ["ping", "down", "up"];
  $$("#stepper li").forEach((li) => {
    const i = order.indexOf(li.dataset.s), now = order.indexOf(name);
    li.className = name === "done" || i < now ? "done" : i === now ? "now" : "";
  });
}
const left = () => !!$("#go") && $("#go").isConnected && document.body.dataset.page === "speed";   // человек ещё на этой странице?
const gone = () => Object.assign(new Error("left"), { name: "AbortError" });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const mbpsText = (v) => `${v >= 100 ? Math.round(v) : v.toFixed(1).replace(".", ",")} Мбит/с`;
const httpFail = (r) => Object.assign(new Error("HTTP " + r.status), { status: r.status });

/* ---------- сам замер ---------- */
async function run() {
  if (running) return;
  running = true;
  const go = $("#go"), verdict = $("#verdict");
  go.disabled = true; go.textContent = "Идёт проверка…";
  verdict.hidden = true;
  ["r-down", "r-up", "r-ping", "r-jit", "r-srv"].forEach((id) => { $("#" + id).textContent = "—"; });
  $("#r-note").textContent = "";
  setGauge(0, true);
  try {
    stage("ping", "Ищем сервер замера…");
    const srv = await pickServer();
    $("#r-srv").textContent = srv.label;

    stage("ping", "Проверяем отклик…");
    const ping = await measurePing(srv);
    $("#r-ping").textContent = `${ping.ms.toFixed(0)} мс`;
    $("#r-jit").textContent = `${ping.jitter.toFixed(1).replace(".", ",")} мс`;

    stage("down", "Измеряем загрузку…");
    const down = await transfer("down", srv);
    $("#r-down").textContent = mbpsText(down.mbps);

    stage("up", "Измеряем отдачу…");
    const up = await transfer("up", srv);
    $("#r-up").textContent = mbpsText(up.mbps);

    stage("done", "Проверка завершена");
    setGauge(down.mbps, true);
    $("#r-note").textContent = `Среднее за ${(DOWN_MS - DOWN_WARM) / 1000} с без разгона. Пик загрузки ${mbpsText(down.peak)}, пик отдачи ${mbpsText(up.peak)}. Передано ${Math.round((down.bytes + up.bytes) / 1e6)} МБ.`;
    judge(down.mbps, srv);
    remember({ t: Date.now(), down: down.mbps, up: up.mbps, ping: ping.ms, srv: srv.id });
    drawHistory();
  } catch (e) {
    if (e.name === "AbortError") return;
    stage("", "Не получилось");
    setGauge(0);
    if (e.status === 429) { verdict.className = "msg warn"; verdict.textContent = "Слишком много проверок подряд. Подождите минуту и попробуйте снова."; verdict.hidden = false; }
    else if (e.status === 401 || e.status === 403) oops(e);
    else { verdict.className = "msg err"; verdict.textContent = "Не удалось измерить: нет связи с сервером замера. Проверьте интернет и повторите."; verdict.hidden = false; }
  } finally {
    running = false;
    if (left()) { go.disabled = false; go.textContent = "Проверить ещё раз"; }
  }
}

/* Выбор сервера: сначала Cloudflare (за 4 секунды должен ответить), иначе запасной. */
async function pickServer() {
  const cf = SERVERS.cf;
  try {
    const ctl = new AbortController(), timer = setTimeout(() => ctl.abort(), 4000);
    const r = await fetch(cf.ping(), { cache: "no-store", credentials: "omit", signal: ctl.signal });
    clearTimeout(timer);
    if (!r.ok) throw httpFail(r);
    await r.arrayBuffer();
    return { ...cf, label: "Cloudflare" };
  } catch {
    return { ...SERVERS.own, label: SERVERS.own.name };
  }
}

async function measurePing(srv) {
  const times = [];
  for (let i = 0; i < PING_N; i++) {
    const t0 = performance.now();
    const r = await fetch(srv.ping(), { cache: "no-store", credentials: srv.cred });
    if (!r.ok) throw httpFail(r);
    await r.arrayBuffer();
    if (i > 0) times.push(performance.now() - t0);   // самый первый запрос включает «знакомство» с сервером — не считаем
    if (!left()) throw gone();
  }
  const ms = times.reduce((a, b) => a + b, 0) / times.length;
  const jitter = times.slice(1).reduce((a, b, i) => a + Math.abs(b - times[i]), 0) / Math.max(1, times.length - 1);
  return { ms, jitter };
}

/* ---------- передача данных: общий движок для загрузки и отдачи ----------
   Несколько потоков пишут в один счётчик meter.bytes; раз в 0,1 с берём снимок и считаем скорость за последние ~0,6 с
   (для стрелки). Итог — байты после разгона / время после разгона. Если за первую секунду скорость высокая,
   добавляем потоков: чем быстрее канал, тем больше соединений нужно, чтобы его заполнить. */
async function transfer(kind, srv) {
  const down = kind === "down";
  const cfg = down ? { ms: DOWN_MS, warm: DOWN_WARM, first: 4, more: 4 } : { ms: UP_MS, warm: UP_WARM, first: 4, more: 2 };
  const ctl = new AbortController();
  const meter = { bytes: 0 };
  const body = down ? null : payload(srv.real ? 8 << 20 : 4 << 20);
  const t0 = performance.now(), end = t0 + cfg.ms;
  const pool = [];
  let failure = null;
  const spawn = (n) => {
    for (let i = 0; i < n; i++) {
      const job = down ? downWorker(srv, meter, ctl, end) : upWorker(srv, meter, ctl, end, body);
      pool.push(job.catch((e) => { if (!ctl.signal.aborted && !failure) failure = e; }));
    }
  };
  spawn(cfg.first);

  let warm = null, peak = 0, ramped = false;
  const win = [{ t: t0, b: 0 }];
  try {
    for (;;) {
      await sleep(100);
      const now = performance.now();
      if (!left()) throw gone();
      if (failure && meter.bytes === 0) throw failure;       // ни одного байта — это ошибка, а не «медленный интернет»
      win.push({ t: now, b: meter.bytes });
      while (win.length > 2 && now - win[1].t > 600) win.shift();
      const a = win[0];
      const inst = ((meter.bytes - a.b) * 8) / (Math.max(1, now - a.t) * 1000);
      if (warm === null && now - t0 >= cfg.warm) warm = { t: now, b: meter.bytes };
      if (warm) peak = Math.max(peak, inst);
      setGauge(inst);
      if (!ramped && now - t0 >= 1200) { ramped = true; if (inst > 120) spawn(cfg.more); }
      if (now >= end) break;
    }
  } finally {
    ctl.abort();
    await Promise.allSettled(pool);
  }
  const tEnd = performance.now();
  const from = warm || { t: t0, b: 0 };
  return { mbps: ((meter.bytes - from.b) * 8) / (Math.max(1, tEnd - from.t) * 1000), peak, bytes: meter.bytes };
}

async function downWorker(srv, meter, ctl, end) {
  while (performance.now() < end && !ctl.signal.aborted) {
    const r = await fetch(srv.down(), { cache: "no-store", credentials: srv.cred, signal: ctl.signal });
    if (!r.ok) throw httpFail(r);
    const reader = r.body.getReader();
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      meter.bytes += value.length;
      if (performance.now() >= end) { await reader.cancel(); return; }
    }
  }
}

function payload(size) {                           // случайные байты (нулевые мог бы сжать любой посредник)
  const buf = new Uint8Array(size);
  for (let i = 0; i < size; i += 65536) crypto.getRandomValues(buf.subarray(i, Math.min(size, i + 65536)));
  return new Blob([buf], { type: "application/octet-stream" });
}

function upWorker(srv, meter, ctl, end, body) {
  return new Promise((resolve, reject) => {
    const next = () => {
      if (performance.now() >= end || ctl.signal.aborted) return resolve();
      const x = new XMLHttpRequest();
      x.open("POST", srv.up());
      x.withCredentials = srv.cred !== "omit";
      x.setRequestHeader("Content-Type", srv.upType);
      for (const [k, v] of Object.entries(srv.upHeaders)) x.setRequestHeader(k, v);
      let sent = 0;
      x.upload.onprogress = (e) => { meter.bytes += e.loaded - sent; sent = e.loaded; };   // сколько уже ушло в сеть
      x.onload = () => {
        if (x.status >= 400) return reject(Object.assign(new Error("HTTP " + x.status), { status: x.status }));
        meter.bytes += body.size - sent;
        next();
      };
      x.onerror = () => reject(new Error("network"));
      x.onabort = () => resolve();
      ctl.signal.addEventListener("abort", () => x.abort(), { once: true });
      x.send(body);
    };
    next();
  });
}

/* ---------- вывод словами ---------- */
function judge(down, srv) {
  const plan = card.speed_mbps, share = down / plan;
  const v = $("#verdict");
  let kind, text;
  if (!srv.real) {
    kind = "warn";
    text = "Внешний сервер замера недоступен, поэтому проверка шла до сервера АСВТ на этом же компьютере. Это не скорость вашего интернета — проверьте подключение к сети и повторите.";
  } else if (share >= 1.15) { kind = "ok"; text = `Отлично: ${mbpsText(down)} — это даже выше тарифа по договору (до ${plan} Мбит/с).`; }
  else if (share >= 0.85) { kind = "ok"; text = `Всё в порядке: ${Math.round(share * 100)}% от скорости тарифа (до ${plan} Мбит/с).`; }
  else if (share >= 0.6) { kind = "warn"; text = `Чуть ниже тарифа (${Math.round(share * 100)}%). Проверьте по кабелю: по Wi-Fi скорость обычно ниже.`; }
  else { kind = "bad"; text = `Скорость заметно ниже тарифа (${Math.round(share * 100)}%). Перезагрузите роутер и повторите; если не помогло — сообщите оператору.`; }
  v.className = "msg " + (kind === "bad" ? "err" : kind);
  v.replaceChildren(text, ...(kind === "bad" ? [" ", h("a", { class: "link", href: "requests.html#new", text: "Сообщить о проблеме" })] : []));
  v.hidden = false;
}

/* ---------- история: только в этом браузере (localStorage), на сервер не уходит ---------- */
function load() { try { return JSON.parse(localStorage.getItem(KEY) || "[]"); } catch { return []; } }
function save(list) { try { localStorage.setItem(KEY, JSON.stringify(list)); } catch { /* память браузера недоступна — не страшно */ } }
function remember(item) { save([item, ...load()].slice(0, 8)); }
function drawHistory() {
  const list = load();
  const box = $("#hist");
  $("#clear").hidden = !list.length;
  if (!list.length) { box.replaceChildren(h("li", {}, h("span", { class: "empty", text: "Проверок пока не было. Нажмите «Начать проверку»." }))); return; }
  box.replaceChildren(...list.map((x) => h("li", {},
    h("span", { class: "when", text: dayTime(x.t) }),
    h("span", { class: "what", text: `загрузка ${mbpsText(x.down)} · отдача ${mbpsText(x.up)}${x.srv === "own" ? " · запасной сервер" : ""}` }),
    h("b", { class: "amt", text: `${Math.round(x.ping)} мс` }))));
}
