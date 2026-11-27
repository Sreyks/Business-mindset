/* Общая шапка нового сайта. Шапка одна на все страницы, поэтому она описана здесь один раз,
   а каждая страница только говорит о себе в теге <body>:
     data-area="guest"   — сайт для гостей,   data-area="cabinet" — личный кабинет
     data-page="internet" — какой пункт меню подсветить
   Ссылки ведут только на страницы этой папки: старый сайт с новым не связан. */
(function () {
  "use strict";

  function svg(d) {
    return '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + d + "</svg>";
  }
  var ICON = {
    home: svg('<path d="M3.5 11.2 12 4l8.5 7.2"/><path d="M6 9.6V20h12V9.6"/><path class="nv-door" d="M10 20v-5h4v5Z"/>'),
    globe: svg('<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c2.6 2.4 2.6 14.6 0 17M12 3.5c-2.6 2.4-2.6 14.6 0 17"/>'),
    tv: svg('<path class="nv-door" d="M3.5 6.5h17v10.5h-17Z"/><path d="M8.5 20.5h7M9 3.5l3 3 3-3"/>'),
    jobs: svg('<rect x="3.5" y="7.5" width="17" height="12" rx="2.5"/><path d="M9 7.5V6a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2v1.5M3.5 13h17"/>'),
    help: svg('<path d="M4.5 14v-2a7.5 7.5 0 0 1 15 0v2"/><rect x="3.5" y="13" width="4" height="6" rx="1.8"/><rect x="16.5" y="13" width="4" height="6" rx="1.8"/><path d="M18.5 19c0 1.6-1.6 2.4-4 2.4"/>'),
    wallet: svg('<rect x="3.5" y="6" width="17" height="13" rx="3"/><path d="M3.5 10h17M15.5 14.5h1.5"/>'),
    speed: svg('<path d="M4.5 17a8.5 8.5 0 1 1 15 0"/><path d="M12 13.5l4-5"/><circle cx="12" cy="14" r="1.4"/>'),
    biz: svg('<rect x="4.5" y="3.5" width="9" height="17" rx="1.6"/><path d="M13.5 9.5h4.2a1.8 1.8 0 0 1 1.8 1.8v9.2M8 7.5h2M8 11h2M8 14.5h2M3.5 20.5h17"/>'),
    info: svg('<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5.2M12 7.8v.1"/>'),
    user: svg('<circle cx="12" cy="8.5" r="3.8"/><path d="M4.8 20c1.2-3.4 4-5 7.2-5s6 1.6 7.2 5"/>')
  };

  // пункты меню: для гостя — ссылки на отдельные страницы, в кабинете — разделы кабинета
  var MENU = {
    guest: [
      { id: "home", label: "Главная", href: "index.html", icon: "home", fx: "glow" },
      { id: "internet", label: "Интернет", href: "internet.html", icon: "globe", fx: "spin" },
      { id: "tv", label: "Телевидение", href: "tv.html", icon: "tv", fx: "glow" },
      { id: "about", label: "Компания", href: "about.html", icon: "info", fx: "pop" },
      { id: "support", label: "Поддержка", href: "support.html", icon: "help", fx: "wave" }
    ]
  };
  // Личный кабинет рисует свою шапку сам (js/cab/shell.js) — этот файл только для гостевых страниц.

  var body = document.body;
  var area = "guest";
  var page = body.dataset.page || "";
  var items = MENU[area];
  var cur = items.findIndex(function (it) { return it.id === page; }); // -1: страницы нет в меню (например «Оплата»)

  var start = Math.max(cur, 0);

  var logo =
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" width="44" height="44" aria-hidden="true"><path d="M100.00 50.00 L99.99 61.82 L99.96 65.78 L99.91 68.68 L99.84 71.05 L99.74 73.08 L99.63 74.89 L99.49 76.51 L99.34 78.00 L99.16 79.37 L98.97 80.65 L98.75 81.85 L98.51 82.97 L98.24 84.03 L97.96 85.03 L97.65 85.98 L97.32 86.88 L96.97 87.74 L96.60 88.55 L96.20 89.33 L95.77 90.07 L95.33 90.77 L94.85 91.45 L94.35 92.09 L93.83 92.70 L93.28 93.28 L92.70 93.83 L92.09 94.35 L91.45 94.85 L90.77 95.33 L90.07 95.77 L89.33 96.20 L88.55 96.60 L87.74 96.97 L86.88 97.32 L85.98 97.65 L85.03 97.96 L84.03 98.24 L82.97 98.51 L81.85 98.75 L80.65 98.97 L79.37 99.16 L78.00 99.34 L76.51 99.49 L74.89 99.63 L73.08 99.74 L71.05 99.84 L68.68 99.91 L65.78 99.96 L61.82 99.99 L50.00 100.00 L38.18 99.99 L34.22 99.96 L31.32 99.91 L28.95 99.84 L26.92 99.74 L25.11 99.63 L23.49 99.49 L22.00 99.34 L20.63 99.16 L19.35 98.97 L18.15 98.75 L17.03 98.51 L15.97 98.24 L14.97 97.96 L14.02 97.65 L13.12 97.32 L12.26 96.97 L11.45 96.60 L10.67 96.20 L9.93 95.77 L9.23 95.33 L8.55 94.85 L7.91 94.35 L7.30 93.83 L6.72 93.28 L6.17 92.70 L5.65 92.09 L5.15 91.45 L4.67 90.77 L4.23 90.07 L3.80 89.33 L3.40 88.55 L3.03 87.74 L2.68 86.88 L2.35 85.98 L2.04 85.03 L1.76 84.03 L1.49 82.97 L1.25 81.85 L1.03 80.65 L0.84 79.37 L0.66 78.00 L0.51 76.51 L0.37 74.89 L0.26 73.08 L0.16 71.05 L0.09 68.68 L0.04 65.78 L0.01 61.82 L0.00 50.00 L0.01 38.18 L0.04 34.22 L0.09 31.32 L0.16 28.95 L0.26 26.92 L0.37 25.11 L0.51 23.49 L0.66 22.00 L0.84 20.63 L1.03 19.35 L1.25 18.15 L1.49 17.03 L1.76 15.97 L2.04 14.97 L2.35 14.02 L2.68 13.12 L3.03 12.26 L3.40 11.45 L3.80 10.67 L4.23 9.93 L4.67 9.23 L5.15 8.55 L5.65 7.91 L6.17 7.30 L6.72 6.72 L7.30 6.17 L7.91 5.65 L8.55 5.15 L9.23 4.67 L9.93 4.23 L10.67 3.80 L11.45 3.40 L12.26 3.03 L13.12 2.68 L14.02 2.35 L14.97 2.04 L15.97 1.76 L17.03 1.49 L18.15 1.25 L19.35 1.03 L20.63 0.84 L22.00 0.66 L23.49 0.51 L25.11 0.37 L26.92 0.26 L28.95 0.16 L31.32 0.09 L34.22 0.04 L38.18 0.01 L50.00 0.00 L61.82 0.01 L65.78 0.04 L68.68 0.09 L71.05 0.16 L73.08 0.26 L74.89 0.37 L76.51 0.51 L78.00 0.66 L79.37 0.84 L80.65 1.03 L81.85 1.25 L82.97 1.49 L84.03 1.76 L85.03 2.04 L85.98 2.35 L86.88 2.68 L87.74 3.03 L88.55 3.40 L89.33 3.80 L90.07 4.23 L90.77 4.67 L91.45 5.15 L92.09 5.65 L92.70 6.17 L93.28 6.72 L93.83 7.30 L94.35 7.91 L94.85 8.55 L95.33 9.23 L95.77 9.93 L96.20 10.67 L96.60 11.45 L96.97 12.26 L97.32 13.12 L97.65 14.02 L97.96 14.97 L98.24 15.97 L98.51 17.03 L98.75 18.15 L98.97 19.35 L99.16 20.63 L99.34 22.00 L99.49 23.49 L99.63 25.11 L99.74 26.92 L99.84 28.95 L99.91 31.32 L99.96 34.22 L99.99 38.18Z" fill="#3668f2"/><g transform="translate(50 50) scale(0.713) translate(-50.5 -50)"><path d="M33.7 81.5V58.5L58.4 38.5 85.6 58.5V81.5H15.4V18.5H58.4V38.5" fill="none" stroke="#fff" stroke-width="4" stroke-linejoin="round" stroke-linecap="round"/></g></svg>';

  var navHtml = items.map(function (it, i) {
    var inner = '<span class="nv-ico">' + ICON[it.icon] + '</span><span class="nimbus-label">' + it.label + "</span>";
    var common = ' class="nimbus-item" data-fx="' + it.fx + '"' + (i === start && cur >= 0 ? ' aria-current="page"' : "");
    return it.href ? "<a" + common + ' href="' + it.href + '">' + inner + "</a>"
                   : "<button" + common + ' type="button" data-view="' + it.id + '">' + inner + "</button>";
  }).join("");

  var actions = '<a class="btn btn-ghost" href="pay.html">Оплатить</a>' +
      '<a class="btn btn-main" href="login.html">' + ICON.user + "Личный кабинет</a>";

  var top = document.getElementById("top");
  top.innerHTML =
    '<div class="brand">' +
      '<button class="brand-logo" type="button" aria-label="Проиграть анимацию логотипа">' + logo + '</button>' +
      '<a class="brand-text" href="' + (area === "guest" ? "index.html" : "cabinet.html") + '" aria-label="АСВТ — ' + (area === "guest" ? "на главную" : "личный кабинет") + '">' +
        "<b>АСВТ</b><small>" + (area === "guest" ? "ваш оператор связи" : "личный кабинет") + "</small></a></div>" +
    '<nav class="nimbus-nav' + (cur < 0 ? " no-active" : "") + '" data-tone="light" aria-label="' + (area === "guest" ? "Разделы сайта" : "Разделы кабинета") + '">' + navHtml + "</nav>" +
    '<div class="top-actions">' + actions + "</div>" +
    // невидимый фильтр: даёт стеклу лёгкое «преломление» фона (работает в Chrome и Edge)
    '<svg class="svg-defs" width="0" height="0" aria-hidden="true"><filter id="nimbus-refract" x="0" y="0" width="100%" height="100%" color-interpolation-filters="sRGB">' +
      '<feTurbulence type="fractalNoise" baseFrequency="0.006 0.02" numOctaves="2" seed="7" result="noise"/><feGaussianBlur in="noise" stdDeviation="2" result="soft"/>' +
      '<feDisplacementMap in="SourceGraphic" in2="soft" scale="60" xChannelSelector="R" yChannelSelector="G"/></filter></svg>';

  // Иконка слева сверху «проявляется» стеклом: сама один раз на главной и заново по клику на иконку.
  // Клик по тексту «АСВТ / ваш оператор связи» — обычная ссылка на главную.
  var bl = top.querySelector(".brand-logo");
  var playing = false;
  function playLogo() {
    if (playing || !bl || !window.AsvtGlassLogo) return;
    if (window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    var holder = document.createElement("span");
    holder.className = "brand-anim";
    holder.setAttribute("aria-hidden", "true");
    bl.appendChild(holder);
    playing = true;
    bl.classList.add("is-animating");
    var eng = window.AsvtGlassLogo.mount(holder, { transparent: true, loop: false, onDone: function () {
      bl.classList.remove("is-animating");           // статичная иконка проявляется под анимацией…
      holder.style.opacity = "0";                    // …а анимация плавно гаснет
      setTimeout(function () { if (eng && eng.dispose) eng.dispose(); holder.remove(); playing = false; }, 500);
    } });
    if (!eng) { bl.classList.remove("is-animating"); holder.remove(); playing = false; }
  }
  if (bl) bl.addEventListener("click", playLogo);
  if (area === "guest" && body.dataset.page === "home") playLogo();

  if (area === "guest") {
    var foot = document.createElement("footer");
    foot.className = "foot";
    foot.innerHTML =
      '<div class="foot-in"><div class="foot-grid">' +
      '<div class="foot-brand"><b>АСВТ</b><p>Интернет и цифровое телевидение для дома и бизнеса.</p>' +
      '<button class="btn btn-white foot-call" type="button" data-callback>Заказать звонок</button></div>' +
      '<div><h3>Услуги</h3><ul><li><a href="internet.html">Интернет для дома</a></li><li><a href="tv.html">Цифровое ТВ</a></li><li><a href="equipment.html">Оборудование</a></li></ul></div>' +
      '<div><h3>Абонентам</h3><ul><li><a href="login.html">Личный кабинет</a></li><li><a href="pay.html">Оплата</a></li><li><a href="support.html">Поддержка</a></li><li><a href="support.html#status">Статус заявки</a></li></ul></div>' +
      '<div><h3>Компания</h3><ul><li><a href="about.html">О компании</a></li><li><a href="contacts.html">Контакты</a></li><li><a href="jobs.html">Вакансии</a></li><li>8 (000) 000-00-01</li><li>Пн–Пт, 9:00–18:00</li></ul></div>' +
      '</div><div class="foot-bottom"><span>© АСВТ</span><span>г. Примерск, ул. Примерная, 1, офис 10</span></div></div>';
    document.querySelector("main").after(foot);
  }

  var navEl = top.querySelector(".nimbus-nav");
  var nav = LiquidNav(navEl);
  /* ===== плавные переходы между страницами для гостя =====
     Обычный переход по ссылке стирает всю страницу и рисует новую — вместе с шапкой, поэтому капля «телепортировалась».
     Здесь шапка остаётся на месте: мы сами скачиваем следующую страницу (fetch), берём из неё только <main>
     и подменяем им текущий. Адрес в строке браузера меняем через history.pushState — кнопки «Назад» и «Вперёд»
     работают как обычно, и каждую страницу по-прежнему можно открыть по прямой ссылке. */
  if (area === "guest" && window.fetch && window.history && history.pushState) {
    var cache = {};     // уже скачанные страницы: адрес → обещание с текстом
    var ticket = 0;     // номер последнего перехода: если нажали ещё раз, старый ответ выбрасываем
    var navLinks = [].slice.call(navEl.querySelectorAll(".nimbus-item"));

    function load(url) {
      return cache[url] || (cache[url] = fetch(url).then(function (r) {
        if (!r.ok) throw new Error(r.status);
        return r.text();
      }).catch(function (e) { delete cache[url]; throw e; }));
    }

    // ссылка ведёт на гостевую страницу этого же сайта? (кабинет — отдельное место, туда идём обычным переходом)
    function inner(a) {
      if (!a || a.target || a.hasAttribute("download")) return null;
      var u = new URL(a.href, location.href);
      if (u.origin !== location.origin) return null;
      var here = location.pathname.replace(/[^/]*$/, "");
      if (u.pathname.indexOf(here) !== 0 || !/\.html$/.test(u.pathname) || /(cabinet|login|services|payments|payment|requests|notifications|settings|admin)\.html$/.test(u.pathname)) return null;
      return u;
    }

    function markMenu(id) {
      var i = items.findIndex(function (it) { return it.id === id; });
      navEl.classList.toggle("no-active", i < 0);
      if (i >= 0) { nav.setActive(i, true); navLinks[i].setAttribute("aria-current", "page"); }
      else navLinks.forEach(function (l) { l.removeAttribute("aria-current"); });
    }

    function go(url, push) {
      var my = ++ticket;
      var old = document.querySelector("main");
      old.classList.add("is-leaving");                       // старое содержимое гаснет…
      var wait = new Promise(function (ok) { setTimeout(ok, 260); });
      Promise.all([load(url), wait]).then(function (res) {
        if (my !== ticket) return;
        var doc = new DOMParser().parseFromString(res[0], "text/html");
        var next = doc.querySelector("main");
        if (!next || doc.body.dataset.area !== "guest") { location.href = url; return; }
        // если у новой страницы есть свои стили — подключаем
        [].forEach.call(doc.querySelectorAll('link[rel="stylesheet"]'), function (l) {
          var href = l.getAttribute("href");
          if (!document.querySelector('link[rel="stylesheet"][href="' + href + '"]')) document.head.appendChild(document.importNode(l, true));
        });
        next = document.importNode(next, true);
        next.classList.add("is-entering");                   // …новое проявляется
        old.replaceWith(next);
        document.title = doc.title;
        body.dataset.page = doc.body.dataset.page || "";
        if (push) history.pushState(null, "", url);
        markMenu(body.dataset.page);
        var hash = new URL(url, location.href).hash, anchor = hash && document.getElementById(decodeURIComponent(hash.slice(1)));
        if (anchor) anchor.scrollIntoView({ block: "start" }); else window.scrollTo(0, 0);
        onScroll();
        next.tabIndex = -1; next.focus({ preventScroll: true }); // клавиатура и чтение с экрана начинают с нового содержимого
        document.dispatchEvent(new CustomEvent("asvt:page", { detail: { page: body.dataset.page } }));
      }).catch(function () { location.href = url; });        // что-то пошло не так — открываем по-старому
    }

    document.addEventListener("click", function (e) {
      if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      var a = e.target.closest("a[href]"), u = inner(a);
      if (!u) return;
      e.preventDefault();
      if (u.pathname === location.pathname) {
        if (u.hash) return;                                  // якорь на этой же странице — пусть браузер сам прокрутит
        window.scrollTo({ top: 0, behavior: "smooth" }); return;
      }
      var i = navLinks.indexOf(a);
      if (i < 0) i = items.findIndex(function (it) { return it.href && u.pathname.slice(-it.href.length - 1) === "/" + it.href; });
      if (i >= 0) { navEl.classList.remove("no-active"); nav.setActive(i, navLinks.indexOf(a) >= 0); } // капля трогается сразу, не дожидаясь загрузки
      go(u.href, true);
    });
    // навели мышь на ссылку — заранее скачиваем страницу, чтобы переход был мгновенным
    document.addEventListener("pointerover", function (e) {
      var u = inner(e.target.closest && e.target.closest("a[href]"));
      if (u && u.pathname !== location.pathname) load(u.href).catch(function () {});
    });
    window.addEventListener("popstate", function () { go(location.href, false); });
  }

  /* появление по мере прокрутки: .todo-блоки и всё с data-reveal «проявляются», когда до них доехали.
     Если скрипт не сработал, блоки просто видны — класс прячущий вешаем только здесь. */
  function revealCheck() {          // что уже в зоне видимости — проявляем (проверка по прокрутке, без лишних зависимостей)
    [].forEach.call(document.querySelectorAll(".reveal.is-hidden"), function (el) {
      if (el.getBoundingClientRect().top < window.innerHeight * 0.92) el.classList.remove("is-hidden");
    });
  }
  function revealScan() {
    [].forEach.call(document.querySelectorAll(".todo > *, [data-reveal]"), function (el, i) {
      if (el.classList.contains("reveal")) return;
      el.classList.add("reveal");
      el.style.setProperty("--rd", (i % 4) * 0.08 + "s");
      if (el.getBoundingClientRect().top > window.innerHeight * 0.92) el.classList.add("is-hidden");   // уже видимое не прячем
    });
  }
  revealScan();
  document.addEventListener("asvt:page", revealScan);
  window.addEventListener("scroll", revealCheck, { passive: true });
  window.addEventListener("resize", revealCheck);

  function onScroll() { top.classList.toggle("is-scrolled", window.scrollY > 24); }
  window.addEventListener("scroll", onScroll, { passive: true });
  onScroll();

  window.asvtNav = nav; // кабинет через это переключает свои разделы
})();
