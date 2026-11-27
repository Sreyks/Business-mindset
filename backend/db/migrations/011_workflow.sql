-- 011_workflow.sql — рабочий процесс сотрудников: кто взял заявку, чат с вложениями, услуги через мастера, перезвоны.
--
-- 1) «Кто взял в работу»: у заявки появляется taken_by (сотрудник) и taken_at. Закрыть заявку можно только с ответом.
-- 2) ЧАТ по заявке: сообщения абонента и сотрудников + вложения (фото, PDF, документы). Файлы лежат в самой базе (bytea, до 3 МБ):
--    база одна, бэкап один, отдельного хранилища не нужно. Экран показывает последние 10 сообщений, старые подгружаются кнопкой.
-- 3) УСЛУГИ ЧЕРЕЗ МАСТЕРА: «внешний IP», роутер и приставка требуют выезда или настройки. Оператор не включает их сам:
--    он создаёт заказ (status = 'pending') и он уходит мастеру. Услуга станет действующей, только когда мастер нажмёт «Подтвердить».
--    Пока ждём, абонент видит «ожидает мастера» с именем и телефоном мастера. Плата за услугу начинается с момента подтверждения.
-- 4) ПЕРЕЗВОНЫ: у обращения «перезвоните» считаем попытки дозвона.
-- 5) ПАСПОРТ: полный просмотр паспорта убран совсем (право passport.view удалено). Видны только две последние цифры.

-- 1. кто взял заявку
ALTER TABLE requests ADD COLUMN taken_by smallint REFERENCES staff(id), ADD COLUMN taken_at timestamptz;
CREATE INDEX requests_closed_at ON requests (answered_at) WHERE status IN ('done', 'rejected');

-- рабочий телефон сотрудника (мастер звонит абоненту, абонент видит номер мастера)
ALTER TABLE staff ADD COLUMN phone text CHECK (phone IS NULL OR phone ~ '^\+7\d{10}$');

-- 2. чат
CREATE TABLE request_messages (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  request_id  bigint NOT NULL REFERENCES requests(id) ON DELETE CASCADE,
  author      text   NOT NULL CHECK (author IN ('subscriber', 'staff')),
  staff_id    smallint REFERENCES staff(id),
  body        text   NOT NULL DEFAULT '' CHECK (length(body) <= 2000),
  created_at  timestamptz NOT NULL DEFAULT now(),
  CHECK ((author = 'staff') = (staff_id IS NOT NULL))          -- у сотрудника есть staff_id, у абонента нет
);
CREATE INDEX request_messages_req ON request_messages (request_id, id DESC);   -- «последние 10» читаются по этому индексу

CREATE TABLE request_files (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  message_id  bigint NOT NULL REFERENCES request_messages(id) ON DELETE CASCADE,
  name        text   NOT NULL CHECK (length(name) BETWEEN 1 AND 120),
  mime        text   NOT NULL,
  size        integer NOT NULL CHECK (size BETWEEN 1 AND 3145728),
  data        bytea  NOT NULL
);
CREATE INDEX request_files_msg ON request_files (message_id);

-- 3. услуги через мастера
ALTER TABLE services ADD COLUMN needs_master boolean NOT NULL DEFAULT false;      -- нужна ли подтверждающая работа мастера
UPDATE services SET needs_master = true WHERE code IN ('STATIC_IP', 'ROUTER', 'TVBOX');

ALTER TABLE contract_services
  ADD COLUMN status       text NOT NULL DEFAULT 'active' CHECK (status IN ('pending', 'active')),
  ADD COLUMN assigned_to  smallint REFERENCES staff(id),        -- мастер, которому отправлен заказ
  ADD COLUMN requested_by smallint REFERENCES staff(id),        -- кто из сотрудников оформил
  ADD COLUMN requested_at timestamptz NOT NULL DEFAULT now(),
  ADD COLUMN confirmed_by smallint REFERENCES staff(id),
  ADD COLUMN confirmed_at timestamptz;
CREATE INDEX contract_services_pending ON contract_services (assigned_to) WHERE status = 'pending';

INSERT INTO permissions (code, grp, description) VALUES
  ('services.confirm', 'Договор', 'Подтверждать подключение услуг, которые отправлены мастеру (только свои заказы)');
INSERT INTO role_permissions (role_code, perm_code) SELECT r.code, 'services.confirm' FROM roles r WHERE r.code IN ('tech', 'admin', 'owner', 'root');

-- 4. перезвоны
ALTER TABLE inquiries ADD COLUMN attempts smallint NOT NULL DEFAULT 0, ADD COLUMN last_attempt_at timestamptz;

-- 5. паспорт целиком больше никому не показывается
DELETE FROM staff_permissions WHERE perm_code = 'passport.view';
DELETE FROM role_permissions  WHERE perm_code = 'passport.view';
DELETE FROM permissions       WHERE code = 'passport.view';
