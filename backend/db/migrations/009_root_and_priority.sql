-- 009_root_and_priority.sql — (1) роль «Разработчик системы» с полным доступом, (2) уровни срочности заявок и обращений.
--
-- (1) РАЗРАБОТЧИК СИСТЕМЫ (root). Самый главный логин: ранг 200 — выше Главы компании (100). Имеет ВСЕ права, включая те, что
--     появятся позже (см. security.perms_of: для root берутся все строки таблицы permissions), может создавать и менять любых
--     сотрудников, раздавать права ролям, сбрасывать пароли. Такой человек один (уникальный индекс, как у Главы).
--     Прежняя роль «Разработчик» (dev, ранг 60) — это наблюдатель за системой; переименована, чтобы не путать.
-- (2) УРОВНИ СРОЧНОСТИ. У каждой заявки абонента и обращения гостя есть уровень: green (обычное), orange (сбой, надо быстро),
--     red (авария, деньги, безопасность — немедленно) и срок ответа due_at. Уровень ставит система по простым правилам
--     (app/triage.py) в момент создания, а сотрудник может поменять его вручную (priority_by — кто поменял).

ALTER TABLE roles DROP CONSTRAINT roles_rank_check;
ALTER TABLE roles ADD CONSTRAINT roles_rank_check CHECK (rank BETWEEN 1 AND 200);

INSERT INTO roles (code, name, description, rank) VALUES
  ('root', 'Разработчик системы', 'Создатель и главный по системе: все права (и будущие тоже), управляет всеми сотрудниками, включая Главу. Такой человек один.', 200);
UPDATE roles SET name = 'Разработчик (наблюдатель)',
       description = 'Следит за работой системы: журнал, метрики, статистика. Паспортов и денег не видит, ничего не меняет.'
 WHERE code = 'dev';

CREATE UNIQUE INDEX staff_one_root ON staff (role) WHERE role = 'root';

INSERT INTO permissions (code, grp, description) VALUES
  ('requests.priority', 'Обращения', 'Менять уровень срочности заявки или обращения (зелёный / оранжевый / красный)');
INSERT INTO role_permissions (role_code, perm_code)
  SELECT r.code, 'requests.priority' FROM roles r WHERE r.code IN ('owner', 'admin', 'operator', 'tech');
INSERT INTO role_permissions (role_code, perm_code) SELECT 'root', p.code FROM permissions p;

-- Уровни срочности
ALTER TABLE requests
  ADD COLUMN priority        text NOT NULL DEFAULT 'green' CHECK (priority IN ('green', 'orange', 'red')),
  ADD COLUMN priority_reason text,                              -- почему такой уровень («слово «авария»», «изменил сотрудник»)
  ADD COLUMN priority_by     smallint REFERENCES staff(id),     -- кто поменял вручную (NULL — решила система)
  ADD COLUMN due_at          timestamptz;                       -- до какого времени надо ответить
ALTER TABLE inquiries
  ADD COLUMN priority        text NOT NULL DEFAULT 'green' CHECK (priority IN ('green', 'orange', 'red')),
  ADD COLUMN priority_reason text,
  ADD COLUMN priority_by     smallint REFERENCES staff(id),
  ADD COLUMN due_at          timestamptz;

-- ИНДЕКСЫ: очередь оператора — только открытые, сначала красные
CREATE INDEX requests_open_priority  ON requests  (priority, created_at) WHERE status IN ('new', 'in_work');
CREATE INDEX inquiries_open_priority ON inquiries (priority, created_at) WHERE status IN ('new', 'in_work');
