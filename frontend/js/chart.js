/* [(0) НЕ ДЛЯ МЕНЯ СЕЙЧАС — дизайн и внешний вид] */
import { raw, esc, rub, num, monthShort, dm } from "./ui.js";

const niceMax = (v) => {
  if (v <= 0) return 1;
  const p = Math.pow(10, Math.floor(Math.log10(v))), n = v / p;
  return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10) * p;
};

export function barChart(monthly) {
  const W = 640, H = 230, L = 8, R = 8, T = 14, B = 30;
  const max = niceMax(Math.max(...monthly.flatMap((m) => [m.income_kop, m.spent_kop]), 1));
  const iw = W - L - R, ih = H - T - B, step = iw / monthly.length, bw = Math.min(18, step / 3);
  const y = (v) => T + ih - (v / max) * ih;
  let g = "";
  for (let i = 0; i <= 3; i++) {
    const yy = T + (ih / 3) * i;
    g += `<line class="grid" x1="${L}" x2="${W - R}" y1="${yy}" y2="${yy}"/>`;
  }
  const bars = monthly.map((m, i) => {
    const cx = L + step * i + step / 2, mi = Number(m.month.slice(5, 7)) - 1;
    const hi = Math.max(0, (m.income_kop / max) * ih), hs = Math.max(0, (m.spent_kop / max) * ih);
    return `<g tabindex="0"><title>${esc(monthShort(mi))} ${m.month.slice(0, 4)}: пришло ${esc(rub(m.income_kop))}, потрачено ${esc(rub(m.spent_kop))}</title>
      <rect class="bar-in" x="${cx - bw - 1.5}" y="${y(m.income_kop)}" width="${bw}" height="${hi}" rx="4"/>
      <rect class="bar-out" x="${cx + 1.5}" y="${y(m.spent_kop)}" width="${bw}" height="${hs}" rx="4"/>
      <text class="axis" x="${cx}" y="${H - 9}" text-anchor="middle">${esc(monthShort(mi))}</text></g>`;
  }).join("");
  const sumIn = monthly.reduce((a, m) => a + m.income_kop, 0), sumOut = monthly.reduce((a, m) => a + m.spent_kop, 0);
  return raw(`<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Платежи и списания за 12 месяцев: пришло ${esc(rub(sumIn))}, потрачено ${esc(rub(sumOut))}">${g}${bars}</svg>`);
}

export function areaChart(days) {
  const W = 640, H = 210, L = 34, R = 8, T = 12, B = 28;
  if (!days.length) return raw('<p class="muted">Пока нет данных о трафике.</p>');
  const down = days.map((d) => Number(d.down_gb)), up = days.map((d) => Number(d.up_gb));
  const max = niceMax(Math.max(...down, 1));
  const iw = W - L - R, ih = H - T - B;
  const x = (i) => L + (days.length === 1 ? iw / 2 : (iw / (days.length - 1)) * i);
  const y = (v) => T + ih - (v / max) * ih;
  const pts = (arr) => arr.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`);
  const line = pts(down).join(" L");
  let g = "";
  for (let i = 0; i <= 3; i++) {
    const v = (max / 3) * (3 - i), yy = T + (ih / 3) * i;
    g += `<line class="grid" x1="${L}" x2="${W - R}" y1="${yy}" y2="${yy}"/><text class="axis" x="${L - 6}" y="${yy + 4}" text-anchor="end">${num(v, 0)}</text>`;
  }
  let ticks = "";
  const every = Math.ceil(days.length / 6);
  days.forEach((d, i) => { if (i % every === 0 || i === days.length - 1) ticks += `<text class="axis" x="${x(i)}" y="${H - 8}" text-anchor="middle">${esc(dm(d.day).replace(/ (\S{3})\S*$/, " $1"))}</text>`; });
  const hits = days.map((d, i) => `<circle class="hit" cx="${x(i)}" cy="${y(down[i])}" r="9" tabindex="0"><title>${esc(dm(d.day))}: скачано ${num(down[i])} ГБ, отдано ${num(up[i])} ГБ</title></circle>`).join("");
  const total = down.reduce((a, b) => a + b, 0);
  return raw(`<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Трафик за ${days.length} дн.: скачано ${num(total, 0)} ГБ">
    ${g}<path class="area" d="M${x(0)},${T + ih} L${line} L${x(days.length - 1)},${T + ih} Z"/>
    <path class="line" d="M${line}"/><path class="line-up" d="M${pts(up).join(" L")}"/>${ticks}${hits}</svg>`);
}

export function spark(values) {
  const W = 120, H = 36, max = Math.max(...values, 1), n = values.length;
  const p = values.map((v, i) => `${((W / (n - 1)) * i).toFixed(1)},${(H - 3 - (v / max) * (H - 6)).toFixed(1)}`).join(" L");
  return raw(`<svg class="spark" viewBox="0 0 ${W} ${H}" aria-hidden="true"><path class="line" d="M${p}"/></svg>`);
}
