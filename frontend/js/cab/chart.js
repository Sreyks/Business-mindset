/* Кабинет · графики (чистый SVG, без библиотек).
   Два вида:
     balanceChart — как менялась сумма на счёте: ПЛАВНАЯ кривая с градиентной заливкой, линия «вырисовывается»;
     monthBars    — столбики «пополнено / списано» по месяцам (вырастают снизу).
   Как получается плавная кривая. Деньги на счёте меняются скачками (пополнили, списали), поэтому «честный» график — лесенка.
   Но лесенка выглядит как забор. Мы делаем так, как делают банковские приложения: берём сумму на счёте в 30–40 равноудалённых
   моментов времени (balanceSeries) и проводим через эти точки гладкую кривую (monoPath — «монотонный кубический сплайн»:
   он не даёт выбросов выше и ниже самих точек, то есть нигде не рисует денег, которых не было).
   Оба графика рисуются под ширину блока и перерисовываются при изменении окна. Данные попадают в SVG только как текст
   (setAttribute / textContent), поэтому «вредной» строки из базы можно не бояться.
   Цвета — классы .ch-* в css/cabinet.css (переменные --c-*), поэтому обе темы работают сами. */
import { h, svg, rub, day, monthTitle, monthShort } from "./dom.js";

const DAY = 86400000;
let uid = 0;                                       // у каждого градиента на странице свой номер

/** Шкала с «круглыми» делениями, где обязательно есть ноль: axis(−300, 1180) → от −500 до 1500 шагом 500. */
function axis(min, max) {
  min = Math.min(min, 0); max = Math.max(max, 0);
  const raw = ((max - min) || 100) / 3, p = 10 ** Math.floor(Math.log10(raw)), f = raw / p;
  const step = (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * p;
  return { lo: Math.floor(min / step) * step, hi: Math.ceil(max / step) * step, step };
}
const short = (rubles) => {                         // подпись на оси: 2 000 → «2 тыс.»
  const a = Math.abs(rubles), s = rubles < 0 ? "−" : "";
  return a >= 1000 ? s + (a / 1000).toLocaleString("ru-RU", { maximumFractionDigits: 1 }) + " тыс." : s + Math.round(a);
};
const shortDate = (t) => new Date(t).toLocaleDateString("ru-RU", { day: "numeric", month: "short" }).replace(".", "");

/** Гладкая кривая через точки [[x, y], …] (x растёт). Монотонный кубический сплайн: между соседними точками не «перелетает» их. */
function monoPath(pts) {
  const n = pts.length;
  if (n < 2) return `M ${pts[0][0]} ${pts[0][1]}`;
  const dx = [], m = [], t = [];
  for (let i = 0; i < n - 1; i++) { dx[i] = pts[i + 1][0] - pts[i][0]; m[i] = (pts[i + 1][1] - pts[i][1]) / dx[i]; }
  t[0] = m[0]; t[n - 1] = m[n - 2];
  for (let i = 1; i < n - 1; i++) {                 // наклон в точке: среднее гармоническое соседних, а на изломе — ноль
    if (m[i - 1] * m[i] <= 0) { t[i] = 0; continue; }
    const w1 = 2 * dx[i] + dx[i - 1], w2 = dx[i] + 2 * dx[i - 1];
    t[i] = (w1 + w2) / (w1 / m[i - 1] + w2 / m[i]);
  }
  let d = `M ${pts[0][0]} ${pts[0][1]}`;
  for (let i = 0; i < n - 1; i++) {
    const k = dx[i] / 3;
    d += ` C ${pts[i][0] + k} ${pts[i][1] + t[i] * k} ${pts[i + 1][0] - k} ${pts[i + 1][1] - t[i + 1] * k} ${pts[i + 1][0]} ${pts[i + 1][1]}`;
  }
  return d;
}

/** Подсказка под курсором: тонкий блок поверх графика. */
function tipper(host) {
  const tip = h("div", { class: "ch-tip", role: "presentation", hidden: true });
  host.append(tip);
  return {
    show(x, lines) {
      tip.replaceChildren(...lines.map((l, i) => h(i ? "span" : "b", { text: l })));
      tip.hidden = false;
      const w = tip.offsetWidth;
      tip.style.left = Math.max(0, Math.min(host.clientWidth - w, x - w / 2)) + "px";
    },
    hide() { tip.hidden = true; },
  };
}

/** Рамка: шкала слева, тонкие линии сетки. */
function frame(host, { lo, hi, step }, H) {
  const W = Math.max(260, host.clientWidth || 520);
  const m = { l: 12 + 8 * Math.max(...[lo, hi].map((v) => short(v).length)), r: 12, t: 14, b: 32 };
  const iw = W - m.l - m.r, ih = H - m.t - m.b;
  const y = (v) => m.t + ih - ((v - lo) / (hi - lo)) * ih;
  const root = svg("svg", { class: "ch", viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: "img" });
  const grid = svg("g");
  for (let i = 0, n = Math.round((hi - lo) / step); i <= n; i++) {
    const v = lo + step * i, zero = Math.abs(v) < 1e-9;
    grid.append(
      svg("line", { class: "ch-grid" + (zero ? " zero" : ""), x1: m.l, x2: W - m.r, y1: y(v), y2: y(v) }),
      Object.assign(svg("text", { class: "ch-txt", x: m.l - 10, y: y(v) + 5, "text-anchor": "end" }), { textContent: short(v) }));
  }
  root.append(grid);
  return { W, H, m, iw, ih, y, root };
}

/* ====================== сумма на счёте ====================== */

/** ops: [{ t, v, amt, title }] по возрастанию времени (v — сумма после операции, amt — сама операция, рубли).
    Возвращает ряд точек для графика и итоги периода. */
export function balanceSeries(ops, days, now, balanceNow) {
  let from = now - days * DAY;
  if (ops.length) from = Math.max(from, ops[0].t - 2 * DAY);      // до первой операции счёта «не было» — не рисуем пустоту
  if (now - from < 7 * DAY) from = now - 7 * DAY;
  const n = days <= 31 ? 31 : days <= 100 ? 34 : days <= 190 ? 38 : 42;
  let cur = ops.length ? ops[0].v - ops[0].amt : balanceNow, j = 0;
  const points = [];
  for (let i = 0; i < n; i++) {
    const t = i === n - 1 ? now : from + ((now - from) * i) / (n - 1);
    const evs = [];
    while (j < ops.length && ops[j].t <= t) { cur = ops[j].v; evs.push(ops[j]); j++; }
    points.push({ t, v: cur, evs });
  }
  const vs = points.map((p) => p.v);
  return { points, now: points[n - 1].v, delta: points[n - 1].v - points[0].v, min: Math.min(...vs), max: Math.max(...vs), from, to: now };
}

/** Подписи оси времени: начала месяцев для длинных периодов, равные промежутки для коротких. Не больше maxN, чтобы не наезжали. */
function timeTicks(t0, t1, maxN) {
  const span = (t1 - t0) / DAY, out = [];
  if (span > 75) {
    const d = new Date(t0);
    let c = new Date(d.getFullYear(), d.getMonth() + 1, 1);
    while (c.getTime() < t1 - 8 * DAY) {
      out.push({ t: c.getTime(), label: c.toLocaleDateString("ru-RU", { month: "short" }).replace(".", "") });
      c = new Date(c.getFullYear(), c.getMonth() + 1, 1);
    }
    const step = Math.max(1, Math.ceil(out.length / maxN));
    return out.filter((_, i) => i % step === 0);
  }
  const n = Math.max(1, Math.min(maxN - 1, Math.floor(span / 6)));
  for (let i = 0; i <= n; i++) { const t = t0 + ((t1 - t0) * i) / n; out.push({ t, label: shortDate(t) }); }
  return out;
}

export function balanceChart(host, series) {
  host.replaceChildren();
  host.classList.add("ch-host");
  const pts = series.points;
  const H = (host.clientWidth || 520) < 420 ? 236 : 280;
  const ax = axis(series.min, series.max);
  const f = frame(host, ax, H);
  const { m } = f, t0 = series.from, t1 = series.to;
  const x = (t) => m.l + ((t - t0) / Math.max(1, t1 - t0)) * f.iw;
  const xy = pts.map((p) => [x(p.t), f.y(p.v)]);
  const id = `chg${++uid}`;

  // градиент заливки: сверху цвет линии, к низу растворяется
  const defs = svg("defs", {},
    svg("linearGradient", { id, x1: 0, y1: 0, x2: 0, y2: 1 },
      svg("stop", { class: "ch-s0", offset: "0" }), svg("stop", { class: "ch-s1", offset: "1" })));
  f.root.append(defs);

  const line = monoPath(xy), bottom = m.t + f.ih;
  const area = `${line} L ${xy[xy.length - 1][0]} ${bottom} L ${xy[0][0]} ${bottom} Z`;
  f.root.append(
    svg("path", { class: "ch-area", d: area, fill: `url(#${id})` }),
    svg("path", { class: "ch-glow", d: line, pathLength: 1 }),
    svg("path", { class: "ch-line", d: line, pathLength: 1 }));

  // подписи по оси времени
  const maxN = Math.max(2, Math.floor(f.iw / 84));
  timeTicks(t0, t1, maxN).forEach(({ t, label }) => {
    const px = x(t), anchor = px < m.l + 26 ? "start" : px > f.W - m.r - 26 ? "end" : "middle";
    f.root.append(Object.assign(svg("text", { class: "ch-txt", x: px, y: H - 8, "text-anchor": anchor }), { textContent: label }));
  });

  // сегодняшняя точка с мягким ореолом и «ползунок» под курсором
  const end = xy[xy.length - 1];
  const guide = svg("line", { class: "ch-guide", y1: m.t, y2: bottom });
  const halo = svg("circle", { class: "ch-halo", cx: end[0], cy: end[1], r: 10 });
  const live = svg("circle", { class: "ch-dot ch-live", cx: end[0], cy: end[1], r: 5.5 });
  const dot = svg("circle", { class: "ch-dot", r: 6 });
  guide.style.display = "none"; dot.style.display = "none";
  f.root.append(guide, halo, live, dot);
  f.root.setAttribute("aria-label", `График суммы на счёте: с ${day(new Date(t0))} по ${day(new Date(t1))}. Сейчас ${rub(Math.round(series.now * 100))}, ` +
    `меньше всего ${rub(Math.round(series.min * 100))}, больше всего ${rub(Math.round(series.max * 100))}`);
  f.root.setAttribute("tabindex", "0");
  if (host._drawn) f.root.classList.add("ch-still");           // перерисовка при смене ширины окна — без повторной анимации
  host._drawn = true;
  host.append(f.root);

  const tip = tipper(host);
  let idx = -1;
  const showAt = (i) => {
    idx = Math.max(0, Math.min(pts.length - 1, i));
    const p = pts[idx], [cx, cy] = xy[idx];
    guide.setAttribute("x1", cx); guide.setAttribute("x2", cx); guide.style.display = "";
    dot.setAttribute("cx", cx); dot.setAttribute("cy", cy); dot.style.display = "";
    const lines = [rub(Math.round(p.v * 100)), day(new Date(p.t))];
    p.evs.slice(-2).forEach((e) => lines.push(`${e.amt > 0 ? "+" : "−"}${Math.abs(e.amt).toLocaleString("ru-RU")} ₽ · ${e.title}`));
    if (p.evs.length > 2) lines.push(`и ещё ${p.evs.length - 2}`);
    tip.show((cx / f.W) * host.clientWidth, lines);
  };
  const off = () => { guide.style.display = "none"; dot.style.display = "none"; tip.hide(); idx = -1; };
  f.root.addEventListener("pointermove", (e) => {
    const r = f.root.getBoundingClientRect();
    const px = ((e.clientX - r.left) / r.width) * f.W;
    let best = 0;
    for (let i = 1; i < xy.length; i++) if (Math.abs(xy[i][0] - px) < Math.abs(xy[best][0] - px)) best = i;
    showAt(best);
  });
  f.root.addEventListener("pointerleave", off);
  f.root.addEventListener("keydown", (e) => {     // стрелками можно ходить по точкам без мыши
    if (e.key === "ArrowLeft") { showAt(idx < 0 ? pts.length - 1 : idx - 1); e.preventDefault(); }
    else if (e.key === "ArrowRight") { showAt(idx < 0 ? 0 : idx + 1); e.preventDefault(); }
    else if (e.key === "Escape") off();
  });
  f.root.addEventListener("blur", off);
  watch(host, () => balanceChart(host, series));
}

/* ====================== по месяцам ====================== */

/** months: [{ month: "2026-11", income_kop, spent_kop }] по возрастанию. */
export function monthBars(host, months) {
  host.replaceChildren();
  host.classList.add("ch-host");
  if (!months.length) { host.append(h("p", { class: "empty", text: "Данных для графика пока нет." })); return; }
  const ax = axis(0, Math.max(...months.map((m) => Math.max(m.income_kop, m.spent_kop))) / 100), top = ax.hi;
  const H = (host.clientWidth || 520) < 420 ? 236 : 280;
  const f = frame(host, ax, H);
  const slot = f.iw / months.length, bw = Math.max(6, Math.min(22, slot * 0.32));
  const tip = tipper(host);
  months.forEach((m, i) => {
    const cx = f.m.l + slot * (i + 0.5);
    const bar = (kop, cls, dx) => {
      const hgt = Math.max(kop ? 4 : 0, (kop / 100 / top) * f.ih);
      const r = svg("rect", { class: cls, x: cx + dx, y: f.m.t + f.ih - hgt, width: bw, height: hgt, rx: Math.min(6, bw / 2) });
      r.style.animationDelay = `${i * 45}ms`;
      return r;
    };
    const g = svg("g", { class: "ch-col", tabindex: 0, role: "img",
      "aria-label": `${monthTitle(m.month + "-01")}: пополнено ${rub(m.income_kop)}, списано ${rub(m.spent_kop)}` },
      svg("rect", { class: "ch-hit", x: cx - slot / 2, y: f.m.t, width: slot, height: f.ih, rx: 10 }),
      bar(m.income_kop, "ch-in", -bw - 2), bar(m.spent_kop, "ch-out", 2),
      Object.assign(svg("text", { class: "ch-txt", x: cx, y: H - 8, "text-anchor": "middle" }), { textContent: monthShort(m.month) }));
    const on = () => tip.show((cx / f.W) * host.clientWidth, [monthTitle(m.month + "-01"), "Пополнено " + rub(m.income_kop), "Списано " + rub(m.spent_kop)]);
    g.addEventListener("pointerenter", on); g.addEventListener("focus", on);
    g.addEventListener("pointerleave", tip.hide); g.addEventListener("blur", tip.hide);
    f.root.append(g);
  });
  f.root.setAttribute("aria-label", "Пополнения и списания по месяцам");
  if (host._drawn) f.root.classList.add("ch-still");
  host._drawn = true;
  host.append(f.root);
  watch(host, () => monthBars(host, months));
}

/** Перерисовать график, когда блок стал другой ширины (окно сузили или расширили). Наблюдатель один на блок. */
function watch(host, redraw) {
  if (host._ro) host._ro.disconnect();
  let w = host.clientWidth;
  host._ro = new ResizeObserver(() => {
    if (Math.abs(host.clientWidth - w) < 8) return;
    w = host.clientWidth;
    host._ro.disconnect();
    redraw();
  });
  host._ro.observe(host);
}
