-- 007_departments_overrides.sql — отделы, смены и личные исключения из прав роли.
-- Роль даёт набор прав «по умолчанию». Но в жизни бывает: оператору ночной смены нужно ещё и проводить платежи,
-- а стажёру-оператору временно нельзя сбрасывать пароли. Для этого — личные исключения: allow=true добавляет право,
-- allow=false отнимает его у конкретного человека, роль при этом не трогаем.

CREATE TABLE departments (                   -- #отделы компании
  code text PRIMARY KEY CHECK (code ~ '^[a-z_]{3,20}$'),
  name text NOT NULL
);
INSERT INTO departments (code, name) VALUES
  ('management', 'Руководство'), ('callcenter', 'Колл-центр'), ('billing', 'Биллинг'),
  ('sales', 'Продажи'), ('support', 'Техподдержка'), ('dev', 'Разработка');

ALTER TABLE staff ADD COLUMN department text REFERENCES departments(code),
                  ADD COLUMN shift text CHECK (shift IN ('day', 'night'));   -- смена: только для показа и планирования

-- Отдел по умолчанию берём из роли; ночные смены — по должности
UPDATE staff SET department = CASE role
    WHEN 'owner' THEN 'management' WHEN 'admin' THEN 'management' WHEN 'dev' THEN 'dev'
    WHEN 'billing' THEN 'billing' WHEN 'operator' THEN 'callcenter' WHEN 'sales' THEN 'sales' WHEN 'tech' THEN 'support' END;
UPDATE staff SET shift = CASE WHEN title ILIKE '%ночная смена%' THEN 'night' ELSE 'day' END WHERE role IN ('operator', 'tech');

CREATE TABLE staff_permissions (             -- #личные исключения из прав роли
  staff_id   smallint NOT NULL REFERENCES staff(id) ON DELETE CASCADE,
  perm_code  text NOT NULL REFERENCES permissions(code) ON DELETE CASCADE,
  allow      boolean NOT NULL,               -- true — добавлено, false — отнято
  set_by     smallint REFERENCES staff(id),
  set_at     timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (staff_id, perm_code)
);
