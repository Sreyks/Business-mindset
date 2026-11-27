/* Кабинет · меню-«таблетка» на телефоне (ширина экрана до 600 px).
   Это переписанный на чистый JS компонент AnimatedNavFramer, который прислал хозяин (в оригинале — React + Framer Motion):
     — меню висит сверху по центру, как «островок»;
     — когда листаешь страницу ВНИЗ, оно сжимается в круглую кнопку-бургер;
     — нажал на кружок или потянул страницу ВВЕРХ — меню разворачивается обратно.
   Пружинную анимацию Framer Motion заменяют CSS-переходы с «упругой» кривой (cubic-bezier с перелётом): она считается видеокартой,
   поэтому плавнее и не требует библиотеки. Здесь только «мозг» (когда сворачивать); весь вид — в css/cabinet.css, раздел «меню на телефоне».
   На широком и среднем экране этот файл ничего не делает: меню всегда развёрнуто. */

const COLLAPSE_AFTER = 150;     // начинаем сворачивать, когда страницу прокрутили вниз дальше этого (px)
const EXPAND_AFTER = 80;        // разворачиваем, когда потянули вверх хотя бы на столько (px)
const SETTLE_MS = 900;          // сколько длится переход: на это время «воду» под значком не перемеряем (api.hold)

export function initPill(nav, getApi) {
  const phone = window.matchMedia("(max-width: 600px)");
  const burger = nav.querySelector(".nv-burger");
  let collapsed = false, lastY = window.scrollY, anchorY = 0, frame = 0, timer = 0;

  function set(next) {
    if (next === collapsed) return;
    collapsed = next;
    const api = getApi();
    if (api) api.hold(true);                       // пока ширина меню меняется, капля стоит на месте
    nav.classList.add("is-moving");
    nav.dataset.collapsed = String(next);
    burger.setAttribute("aria-expanded", String(!next));
    burger.setAttribute("aria-label", next ? "Открыть меню" : "Меню открыто");
    burger.tabIndex = next ? 0 : -1;
    clearTimeout(timer);
    timer = setTimeout(() => {
      nav.classList.remove("is-moving");
      const a = getApi();
      if (a) a.hold(false);                        // переход закончился: ставим каплю под выбранный пункт
    }, SETTLE_MS);
  }

  function onScroll() {
    frame = 0;
    if (!phone.matches) return;
    const y = window.scrollY;
    if (y < 8) { set(false); }                                              // у самого верха меню всегда развёрнуто
    else if (!collapsed && y > lastY && y > COLLAPSE_AFTER && !nav.contains(document.activeElement)) {
      anchorY = y;                                                          // запоминаем, где свернули
      set(true);
    } else if (collapsed && y < lastY && anchorY - y > EXPAND_AFTER) set(false);
    lastY = y;
  }
  // прокрутка стреляет очень часто — обрабатываем не чаще одного раза за кадр
  window.addEventListener("scroll", () => { if (!frame) frame = requestAnimationFrame(onScroll); }, { passive: true });

  burger.addEventListener("click", () => set(false));                       // нажали на кружок — разворачиваем
  nav.addEventListener("click", (e) => { if (collapsed && e.target === nav) set(false); });   // и на сам кружок, мимо кнопки
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !collapsed && phone.matches && window.scrollY > COLLAPSE_AFTER) set(true); });
  // после перехода на другую страницу (она прокручивается наверх) меню должно быть развёрнуто
  document.addEventListener("asvt:page", () => set(false));
  // окно стало шире телефона — всегда развёрнуто и без служебных меток
  phone.addEventListener("change", () => { if (!phone.matches) { set(false); nav.classList.remove("is-moving"); } });
}
