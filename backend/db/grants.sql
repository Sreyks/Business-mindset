-- grants.sql — права ролей, «минимум прав». Применяется заново при каждом migrate.
--   asvt_owner  — владелец (миграции, копии); сайт под ним НЕ ходит
--   asvt_app    — роль сайта
--   asvt_report — только чтение для отчётов, без персональных данных

-- REVOKE: сначала забрать всё, потом выдавать по списку
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM asvt_app, asvt_report;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO asvt_app, asvt_report;   -- USAGE: можно «заходить» в схему

-- GRANT SELECT: сайту только читать справочники, абонентов, договоры и VIEW
GRANT SELECT ON tariffs, services, subscribers, contracts, contract_services, faq,
                v_balance, v_ledger, v_monthly
  TO asvt_app;

-- operations: только читать и добавлять; UPDATE/DELETE не выданы (плюс триггер)
GRANT SELECT, INSERT ON operations TO asvt_app;

GRANT SELECT, INSERT, UPDATE ON requests TO asvt_app;              -- заявки: создать и сменить статус
GRANT SELECT, INSERT, DELETE ON sessions TO asvt_app;              -- сессии: войти и выйти
GRANT SELECT, UPDATE ON subscriber_accounts, staff TO asvt_app;    -- пароли: читать, считать неверные попытки
GRANT SELECT, INSERT ON audit_log TO asvt_app;                     -- журнал: только дописывать
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO asvt_app;         -- чтобы работали автономера (IDENTITY)

-- passports: таблицы сайту не даём, только две функции-«двери»
REVOKE ALL ON FUNCTION passport_reveal(bigint, smallint, text) FROM asvt_app;
GRANT EXECUTE ON FUNCTION passport_mask(bigint) TO asvt_app;

-- asvt_report: без ФИО, паспортов и паролей
GRANT SELECT ON tariffs, services, contracts, contract_services, faq, v_balance, v_monthly
  TO asvt_report;

-- 002
GRANT SELECT, INSERT ON notifications TO asvt_app;
GRANT UPDATE (read_at) ON notifications TO asvt_app;      -- UPDATE одной колонки: менять только «прочитано»
GRANT SELECT ON usage_daily TO asvt_app, asvt_report;

-- 003: регистрация — завести человека, договор и пароль
GRANT INSERT ON subscribers, contracts, subscriber_accounts TO asvt_app;

-- 004: CSV — сохранить результат и читать список
GRANT SELECT, INSERT ON csv_imports TO asvt_app;

-- 005: обращения гостей — создать и отдать оператору в работу (смена статуса и ответ)
GRANT SELECT, INSERT, UPDATE ON inquiries TO asvt_app;

-- 006: роли и права; сотрудники; управление договором
GRANT SELECT ON roles, permissions, role_permissions TO asvt_app;
GRANT INSERT ON staff TO asvt_app;                                  -- завести сотрудника (UPDATE уже выдан выше)
GRANT UPDATE (tariff_id, status) ON contracts TO asvt_app;          -- менять только тариф и статус договора, не адрес и не номер
GRANT INSERT, DELETE ON contract_services TO asvt_app;              -- подключить / отключить услугу
GRANT EXECUTE ON FUNCTION passport_verify(bigint, smallint, text, text) TO asvt_app;
GRANT INSERT, DELETE ON role_permissions TO asvt_app;                -- Глава раздаёт права ролям

-- 007: отделы и личные исключения из прав
GRANT SELECT ON departments TO asvt_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON staff_permissions TO asvt_app;
GRANT UPDATE (department) ON staff TO asvt_app;

-- 010: новый абонент без тарифа, подтверждение почты и личности
GRANT SELECT, INSERT, UPDATE, DELETE ON email_codes TO asvt_app;
GRANT UPDATE (email_verified_at, identity_verified_at, identity_method) ON subscribers TO asvt_app;

-- 011: чат по заявкам, услуги через мастера, перезвоны
GRANT SELECT, INSERT ON request_messages, request_files TO asvt_app;
GRANT UPDATE ON contract_services TO asvt_app;                -- мастер подтверждает: pending → active

-- очередь изменений (миграция 013): сайт добавляет, применяет и отменяет изменения
GRANT SELECT, INSERT, UPDATE ON pending_changes TO asvt_app;
