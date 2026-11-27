/* Десктопное приложение АСВТ (Electron). Это только «окно»: внутри открывается тот же сайт-приложение /app, что и в телефоне.
   Ни своей базы, ни своей логики здесь нет — все данные идут на сервер по /api (одна база PostgreSQL на всё).
   Адрес сервера: переменная ASVT_URL, по умолчанию http://127.0.0.1:8093 (сайт на этом же компьютере). */
const { app, BrowserWindow, shell, Menu } = require("electron");
const path = require("path");

const BASE = (process.env.ASVT_URL || "http://127.0.0.1:8093").replace(/\/$/, "");
const START = BASE + "/app";
const ORIGIN = new URL(BASE).origin;

// Второй экземпляр не запускаем: повторный щелчок по значку только выводит уже открытое окно вперёд.
if (!app.requestSingleInstanceLock()) app.quit();

let win = null;

function offlinePage(reason) {
  const html = `<!doctype html><meta charset="utf-8"><title>АСВТ</title>
  <body style="margin:0;display:grid;place-items:center;height:100vh;font:17px 'Segoe UI',sans-serif;color:#0b132b;background:#fff;text-align:center">
  <div><div style="width:96px;height:96px;margin:0 auto 18px;border-radius:28px;background:#3668f2"></div>
  <h2 style="margin:0 0 8px">Нет связи с сервером АСВТ</h2>
  <p style="margin:0 0 20px;color:#46506b">${reason}<br>Запустите сайт (ops\\local_up.bat) и повторите.</p>
  <button onclick="location.href='${START}'" style="height:46px;padding:0 24px;border:0;border-radius:14px;background:#3668f2;color:#fff;font:600 16px inherit;cursor:pointer">Повторить</button></div></body>`;
  return "data:text/html;charset=utf-8," + encodeURIComponent(html);
}

function createWindow() {
  win = new BrowserWindow({
    width: 1100, height: 780, minWidth: 360, minHeight: 560,
    backgroundColor: "#ffffff", title: "АСВТ", show: false, autoHideMenuBar: true,
    icon: path.join(__dirname, "icon.png"),
    webPreferences: { contextIsolation: true, nodeIntegration: false, sandbox: true, spellcheck: false },
  });
  Menu.setApplicationMenu(null);                       // у приложения нет меню «Файл/Правка»: всё внутри страницы
  win.once("ready-to-show", () => win.show());
  win.loadURL(START);
  // Не удалось загрузить главную страницу (сервер выключен) — понятный экран вместо белого окна.
  win.webContents.on("did-fail-load", (_e, code, desc, url, isMain) => { if (isMain && code !== -3 && url.startsWith(ORIGIN)) win.loadURL(offlinePage(desc)); });
  // Чужие адреса (ссылки наружу) открываем в обычном браузере, а не внутри приложения.
  win.webContents.setWindowOpenHandler(({ url }) => { if (!url.startsWith(ORIGIN)) shell.openExternal(url); return { action: "deny" }; });
  win.webContents.on("will-navigate", (e, url) => { if (!url.startsWith(ORIGIN) && !url.startsWith("data:")) { e.preventDefault(); shell.openExternal(url); } });
  win.on("closed", () => { win = null; });
}

app.on("second-instance", () => { if (win) { if (win.isMinimized()) win.restore(); win.focus(); } });
app.whenReady().then(createWindow);
app.on("window-all-closed", () => app.quit());
