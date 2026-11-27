-- 006_roles.sql — роли и права сотрудников (RBAC: role-based access control).
-- Идея как в настоящей компании: один «Глава» (owner) → администраторы → отделы (колл-центр, биллинг,
-- техподдержка, продажи, разработка). У каждой роли свой набор прав, а «ранг» роли решает, кем она может управлять:
-- сотрудник создаёт и меняет только тех, чей ранг НИЖЕ его собственного.

CREATE TABLE roles (                         -- #роли сотрудников
  code        text PRIMARY KEY CHECK (code ~ '^[a-z_]{3,20}$'),
  name        text NOT NULL,                 -- как называется на экране
  description text NOT NULL,
  rank        smallint NOT NULL UNIQUE CHECK (rank BETWEEN 1 AND 100)   -- чем больше, тем главнее
);

CREATE TABLE permissions (                   -- #права: что вообще можно делать в системе
  code        text PRIMARY KEY CHECK (code ~ '^[a-z_]+\.[a-z_]+$'),
  grp         text NOT NULL,                 -- раздел для показа (Абоненты, Деньги, …)
  description text NOT NULL
);

CREATE TABLE role_permissions (              -- #какая роль какие права имеет
  role_code text NOT NULL REFERENCES roles(code) ON DELETE CASCADE,
  perm_code text NOT NULL REFERENCES permissions(code) ON DELETE CASCADE,
  PRIMARY KEY (role_code, perm_code)
);

INSERT INTO roles (code, name, description, rank) VALUES
  ('owner',    'Глава компании',            'Владелец системы: все права, назначает администраторов. Такой человек один.', 100),
  ('admin',    'Администратор',             'Управляет сотрудниками отделов, договорами и деньгами. Создавать администраторов не может.', 80),
  ('dev',      'Разработчик',               'Следит за работой системы: журнал, метрики, статистика. Паспортов и денег не видит.', 60),
  ('billing',  'Специалист биллинга',       'Платежи, возвраты, корректировки, загрузка CSV. Без паспортов и смены тарифов.', 50),
  ('operator', 'Оператор колл-центра',      'Отвечает абонентам: заявки, обращения, тариф и услуги, сброс пароля по паспорту (последние цифры).', 30),
  ('sales',    'Менеджер по продажам',      'Обращения новых клиентов, подбор и смена тарифа, подключение услуг.', 25),
  ('tech',     'Специалист техподдержки',   'Заявки на мастера и вопросы по связи, приостановка договора. Контактов и денег не видит.', 20);

INSERT INTO permissions (code, grp, description) VALUES
  ('stats.view',         'Обзор',     'Смотреть сводку: число абонентов, должников, заявок'),
  ('subscribers.view',   'Абоненты',  'Открывать список абонентов и карточку договора'),
  ('subscribers.contacts','Абоненты', 'Видеть телефон, почту и адрес абонента'),
  ('passport.verify',    'Абоненты',  'Проверить паспорт по последним 4 цифрам (сам паспорт не показывается)'),
  ('passport.view',      'Абоненты',  'Просмотреть паспорт целиком (каждый просмотр пишется в журнал)'),
  ('operations.view',    'Деньги',    'Видеть историю платежей и списаний'),
  ('operations.add',     'Деньги',    'Провести платёж или корректировку'),
  ('operations.refund',  'Деньги',    'Провести возврат средств'),
  ('csv.import',         'Деньги',    'Загружать CSV с платежами'),
  ('tariff.change',      'Договор',   'Менять тариф абонента'),
  ('services.manage',    'Договор',   'Подключать и отключать услуги'),
  ('contract.status',    'Договор',   'Приостанавливать и возобновлять договор'),
  ('password.reset',     'Договор',   'Сбросить пароль абонента (после проверки паспорта)'),
  ('requests.handle',    'Обращения', 'Отвечать на заявки абонентов'),
  ('inquiries.handle',   'Обращения', 'Разбирать обращения гостей'),
  ('audit.view',         'Контроль',  'Читать журнал действий сотрудников'),
  ('staff.view',         'Контроль',  'Смотреть список сотрудников и роли'),
  ('staff.manage',       'Контроль',  'Создавать сотрудников, менять роли, блокировать, сбрасывать пароли (только тем, кто ниже по рангу)'),
  ('system.metrics',     'Контроль',  'Смотреть метрики работы системы');

-- Глава и администратор: все права (у администратора staff.manage ограничен рангом)
INSERT INTO role_permissions SELECT r.code, p.code FROM roles r, permissions p WHERE r.code IN ('owner', 'admin');

INSERT INTO role_permissions (role_code, perm_code) VALUES
  ('dev', 'stats.view'), ('dev', 'subscribers.view'), ('dev', 'audit.view'), ('dev', 'staff.view'), ('dev', 'system.metrics'),
  ('billing', 'stats.view'), ('billing', 'subscribers.view'), ('billing', 'subscribers.contacts'), ('billing', 'operations.view'),
  ('billing', 'operations.add'), ('billing', 'operations.refund'), ('billing', 'csv.import'),
  ('operator', 'stats.view'), ('operator', 'subscribers.view'), ('operator', 'subscribers.contacts'), ('operator', 'passport.verify'),
  ('operator', 'operations.view'), ('operator', 'tariff.change'), ('operator', 'services.manage'), ('operator', 'contract.status'),
  ('operator', 'password.reset'), ('operator', 'requests.handle'), ('operator', 'inquiries.handle'),
  ('sales', 'stats.view'), ('sales', 'subscribers.view'), ('sales', 'subscribers.contacts'), ('sales', 'tariff.change'),
  ('sales', 'services.manage'), ('sales', 'inquiries.handle'),
  ('tech', 'subscribers.view'), ('tech', 'requests.handle'), ('tech', 'services.manage'), ('tech', 'contract.status');

-- Сотрудники теперь ссылаются на роль (раньше было жёсткое «operator или admin»)
ALTER TABLE staff DROP CONSTRAINT staff_role_check;
ALTER TABLE staff ADD CONSTRAINT staff_role_fk FOREIGN KEY (role) REFERENCES roles(code);
ALTER TABLE staff ADD COLUMN title      text,                              -- должность («Старший оператор»)
                  ADD COLUMN created_by smallint REFERENCES staff(id);     -- кто завёл учётную запись
-- Глава один: частичный уникальный индекс (учитывает только строки, где role = 'owner')
CREATE UNIQUE INDEX staff_one_owner ON staff (role) WHERE role = 'owner';

-- Проверка паспорта по последним 4 цифрам: сам паспорт не раскрывается, результат (да/нет) пишется в журнал
CREATE FUNCTION passport_verify(p_contract bigint, p_staff smallint, p_tail text, p_key text)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE ok boolean;
BEGIN
  IF NOT EXISTS (SELECT 1 FROM staff s WHERE s.id = p_staff AND s.active) THEN
    RAISE EXCEPTION 'Нет доступа к паспортным данным';
  END IF;
  SELECT right(pgp_sym_decrypt(p.number_enc, p_key), 4) = p_tail INTO ok
    FROM passports p JOIN contracts c ON c.subscriber_id = p.subscriber_id WHERE c.id = p_contract;
  INSERT INTO audit_log (staff_id, contract_id, action, details)
  VALUES (p_staff, p_contract, 'passport_verify',
          CASE WHEN COALESCE(ok, false) THEN 'Паспорт подтверждён по последним 4 цифрам' ELSE 'Паспорт НЕ совпал' END);
  RETURN COALESCE(ok, false);
END $$;
REVOKE ALL ON FUNCTION passport_verify(bigint, smallint, text, text) FROM PUBLIC;
