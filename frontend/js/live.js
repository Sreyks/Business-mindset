/* [(0) НЕ ДЛЯ МЕНЯ СЕЙЧАС — дизайн и внешний вид] */
export function live(onNote) {
  if (!("EventSource" in window)) return;
  const es = new EventSource("/api/cabinet/stream");
  es.addEventListener("notify", (e) => {
    try { onNote(JSON.parse(e.data)); } catch {  }
  });
  addEventListener("pagehide", () => es.close());
}
