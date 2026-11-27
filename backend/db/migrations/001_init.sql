-- [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL]
-- 001_init.sql — первая миграция: все таблицы кабинета. Данные вымышленные. Деньги — в КОПЕЙКАХ (bigint), не float.
-- Шпаргалка: PRIMARY KEY — номер строки | IDENTITY — номер ставит база | NOT NULL — обязательно | UNIQUE — без повторов
--            CHECK — правило значения | REFERENCES — ссылка на другую таблицу | DEFAULT — значение по умолчанию

CREATE EXTENSION IF NOT EXISTS pgcrypto;   -- расширение: шифрование паспортов

-- ── Справочники ───────────────────────────────────────────────────────────

CREATE TABLE tariffs (                      -- #тарифы: название, скорость, цена
  id          smallint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  code        text    NOT NULL UNIQUE CHECK (code ~ '^[A-Z0-9_]{3,20}$'),  -- код тарифа, напр. INET300
  name        text    NOT NULL,
  speed_mbps  integer NOT NULL CHECK (speed_mbps > 0),
  price_kop   bigint  NOT NULL CHECK (price_kop >= 0),                      -- цена в месяц, копейки
  active      boolean NOT NULL DEFAULT true                                 -- продаётся ли сейчас
);

CREATE TABLE services (                     -- #доп. услуги: название, описание, цена
  id          smallint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  code        text    NOT NULL UNIQUE CHECK (code ~ '^[A-Z0-9_]{3,20}$'),
  name        text    NOT NULL,
  description text    NOT NULL,
  price_kop   bigint  NOT NULL CHECK (price_kop >= 0),
  active      boolean NOT NULL DEFAULT true
);

-- ── Люди ──────────────────────────────────────────────────────────────────

CREATE TABLE subscribers (                  -- #абоненты: ФИО, пол, дата рождения, контакты
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  surname     text NOT NULL,
  first_name  text NOT NULL,
  patronymic  text NOT NULL DEFAULT '',
  sex         char(1) NOT NULL CHECK (sex IN ('M', 'F')),
  birth_date  date NOT NULL CHECK (birth_date > '1900-01-01'),
  phone       text NOT NULL CHECK (phone ~ '^\+7\d{10}$'),                   -- +7 и 10 цифр
  email       text NOT NULL CHECK (email ~ '^[^@\s]+@[^@\s]+\.[^@\s]+$'),   -- похоже на почту
  reg_address text NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now()
);
-- ИНДЕКС: ускоряет поиск абонента по фамилии и имени (WHERE lower(surname) = ...)
CREATE INDEX subscribers_name ON subscribers (lower(surname), lower(first_name));

CREATE TABLE passports (                    -- #паспорта: серия, номер, кем выдан (всё зашифровано)
  subscriber_id bigint PRIMARY KEY REFERENCES subscribers(id) ON DELETE CASCADE,   -- чей паспорт
  series_enc    bytea NOT NULL,             -- серия, шифр
  number_enc    bytea NOT NULL,             -- номер, шифр
  issued_by_enc bytea NOT NULL,             -- кем выдан, шифр
  dept_code_enc bytea NOT NULL,             -- код подразделения, шифр
  issued_at     date  NOT NULL,
  number_last2  char(2) NOT NULL CHECK (number_last2 ~ '^\d{2}$'),   -- две последние цифры для маски
  updated_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE contracts (                    -- #договоры: связывают человека и тариф
  id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  number          char(6) NOT NULL UNIQUE CHECK (number ~ '^\d{6}$'),     -- номер договора = логин
  subscriber_id   bigint  NOT NULL REFERENCES subscribers(id),            -- чей договор
  service_address text    NOT NULL,
  tariff_id       smallint NOT NULL REFERENCES tariffs(id),               -- какой тариф
  status          text    NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'paused', 'closed')),
  signed_at       date    NOT NULL
);
-- ИНДЕКС: быстро найти все договоры человека (JOIN subscribers ... ON subscriber_id)
CREATE INDEX contracts_subscriber ON contracts (subscriber_id);

CREATE TABLE contract_services (            -- #услуги договора: какой договор какие услуги подключил
  contract_id bigint   NOT NULL REFERENCES contracts(id) ON DELETE CASCADE,
  service_id  smallint NOT NULL REFERENCES services(id),
  since       date     NOT NULL,            -- с какой даты
  PRIMARY KEY (contract_id, service_id)     -- пара «договор + услуга» не повторяется
);

CREATE TABLE staff (                        -- #сотрудники: операторы и администраторы
  id              smallint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  login           text NOT NULL UNIQUE CHECK (login ~ '^[a-z][a-z0-9_.-]{2,30}$'),
  full_name       text NOT NULL,
  role            text NOT NULL CHECK (role IN ('operator', 'admin')),
  pass_hash       text NOT NULL,                 -- хэш пароля (argon2), не сам пароль
  failed_attempts integer NOT NULL DEFAULT 0,    -- неверные попытки входа
  locked_until    timestamptz,                   -- до какого времени заблокирован
  active          boolean NOT NULL DEFAULT true,
  created_at      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE subscriber_accounts (          -- #пароли абонентов: вход в кабинет
  contract_id     bigint PRIMARY KEY REFERENCES contracts(id) ON DELETE CASCADE,
  pass_hash       text NOT NULL,                 -- хэш пароля
  failed_attempts integer NOT NULL DEFAULT 0,
  locked_until    timestamptz,
  last_login_at   timestamptz
);

-- ── Деньги: история операций, баланс = сумма всех строк договора ─────────

CREATE TABLE operations (                   -- #операции: платежи и списания (история денег)
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  contract_id bigint NOT NULL REFERENCES contracts(id),     -- по какому договору
  happened_at timestamptz NOT NULL DEFAULT now(),
  kind        text   NOT NULL CHECK (kind IN ('payment', 'charge', 'correction', 'refund')),
  amount_kop  bigint NOT NULL CHECK (amount_kop <> 0),      -- сумма со знаком: + пришло, − ушло
  title       text   NOT NULL,
  staff_id    smallint REFERENCES staff(id),                -- кто провёл вручную (NULL — система)
  comment     text,
  CHECK (kind <> 'payment' OR amount_kop > 0),   -- платёж только плюс
  CHECK (kind <> 'charge'  OR amount_kop < 0),   -- списание только минус
  CHECK (kind <> 'refund'  OR amount_kop < 0)    -- возврат только минус
);
-- ИНДЕКС: быстро достать операции одного договора по времени (v_balance, v_ledger, история в кабинете)
CREATE INDEX operations_contract_time ON operations (contract_id, happened_at, id);

-- ФУНКЦИЯ-СТОРОЖ: просто бросает ошибку; её вызывают триггеры ниже
CREATE FUNCTION operations_forbid_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'Операции нельзя менять или удалять — добавьте исправляющую операцию (correction)';
END $$;

-- ТРИГГЕР: перед UPDATE или DELETE строки в operations — запускает сторожа (запрет)
CREATE TRIGGER operations_no_update_delete
  BEFORE UPDATE OR DELETE ON operations
  FOR EACH ROW EXECUTE FUNCTION operations_forbid_change();
-- ТРИГГЕР: то же для полной очистки таблицы (TRUNCATE)
CREATE TRIGGER operations_no_truncate
  BEFORE TRUNCATE ON operations
  FOR EACH STATEMENT EXECUTE FUNCTION operations_forbid_change();

-- ── Заявки, вопросы, журнал, сессии ──────────────────────────────────────

CREATE TABLE requests (                     -- #заявки абонентов: вопрос, смена тарифа, мастер
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  contract_id bigint NOT NULL REFERENCES contracts(id),
  kind        text NOT NULL CHECK (kind IN ('question', 'tariff_change', 'pause', 'master')),
  body        text NOT NULL CHECK (length(body) BETWEEN 3 AND 2000),   -- текст заявки
  status      text NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'in_work', 'done', 'rejected')),
  answer      text,                          -- ответ оператора
  staff_id    smallint REFERENCES staff(id), -- кто ответил
  created_at  timestamptz NOT NULL DEFAULT now(),
  answered_at timestamptz
);
-- ИНДЕКС: список заявок по статусу (админка: «открытые»)
CREATE INDEX requests_status ON requests (status, created_at);
-- ИНДЕКС: заявки одного договора (кабинет абонента)
CREATE INDEX requests_contract ON requests (contract_id, created_at);

CREATE TABLE faq (                          -- #вопросы и ответы (справка), с поиском
  id        smallint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  category  text NOT NULL CHECK (category IN ('оплата', 'интернет', 'тариф', 'мастер', 'вход', 'договор')),
  question  text NOT NULL,
  answer    text NOT NULL,
  keywords  text NOT NULL DEFAULT '',
  sort      integer NOT NULL DEFAULT 100,
  active    boolean NOT NULL DEFAULT true,
  -- search: готовая колонка для русского полнотекстового поиска (считает сама база)
  search    tsvector GENERATED ALWAYS AS
            (to_tsvector('russian', question || ' ' || answer || ' ' || keywords)) STORED
);
-- ИНДЕКС (GIN): быстрый полнотекстовый поиск по справке
CREATE INDEX faq_search ON faq USING gin (search);

CREATE TABLE audit_log (                    -- #журнал действий сотрудников (кто, когда, что делал)
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  at          timestamptz NOT NULL DEFAULT now(),
  staff_id    smallint REFERENCES staff(id),
  contract_id bigint REFERENCES contracts(id),
  action      text NOT NULL,
  details     text
);
-- ИНДЕКС: свежие записи журнала сверху (ORDER BY at DESC)
CREATE INDEX audit_at ON audit_log (at DESC);

CREATE TABLE sessions (                     -- #сессии: кто сейчас вошёл (храним хэш токена, не сам токен)
  token_hash  char(64) PRIMARY KEY,
  contract_id bigint   REFERENCES contracts(id) ON DELETE CASCADE,   -- абонент…
  staff_id    smallint REFERENCES staff(id) ON DELETE CASCADE,       -- …или сотрудник
  created_at  timestamptz NOT NULL DEFAULT now(),
  expires_at  timestamptz NOT NULL,
  CHECK ((contract_id IS NULL) <> (staff_id IS NULL))                -- ровно что-то одно из двух
);

-- ── VIEW: сохранённые запросы (в Python пишем просто SELECT ... FROM v_...) ──

-- v_balance: баланс договора = сумма его операций
CREATE VIEW v_balance AS
SELECT c.id AS contract_id,                                -- SELECT: какие колонки показать
       c.number,
       COALESCE(sum(o.amount_kop), 0)::bigint AS balance_kop,   -- sum: сложить суммы; COALESCE: нет операций — 0
       count(o.id) AS operations                           -- сколько всего операций
FROM contracts c
LEFT JOIN operations o ON o.contract_id = c.id             -- JOIN: приклеить операции к договору (даже если их нет)
GROUP BY c.id, c.number;                                   -- GROUP BY: считать отдельно по каждому договору

-- v_ledger: каждая операция + баланс ПОСЛЕ неё («выписка по счёту»)
CREATE VIEW v_ledger AS
SELECT o.id, o.contract_id, o.happened_at, o.kind, o.amount_kop, o.title, o.staff_id, o.comment,
       sum(o.amount_kop) OVER (PARTITION BY o.contract_id ORDER BY o.happened_at, o.id)::bigint
         AS balance_after_kop        -- OVER: бегущая сумма по каждому договору, в порядке времени; строки остаются
FROM operations o;

-- v_monthly: сколько пришло и ушло по месяцам (для графика)
CREATE VIEW v_monthly AS
SELECT contract_id,
       date_trunc('month', happened_at)::date AS month,                          -- обрезать дату до месяца
       COALESCE(sum(amount_kop) FILTER (WHERE amount_kop > 0), 0)::bigint  AS income_kop,   -- FILTER: только приходы
       COALESCE(-sum(amount_kop) FILTER (WHERE amount_kop < 0), 0)::bigint AS spent_kop     -- только расходы
FROM operations
GROUP BY contract_id, date_trunc('month', happened_at);                          -- по договору и месяцу

-- ── Функции для паспортов (SECURITY DEFINER: работают с правами владельца базы) ──

-- passport_put: записать паспорт (зашифровать ключом p_key)
CREATE FUNCTION passport_put(p_subscriber bigint, p_series text, p_number text, p_issued_by text,
                             p_issued_at date, p_dept_code text, p_key text)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
  IF p_series IS NULL OR p_series !~ '^\d{4}$' THEN                    -- проверка: серия — 4 цифры
    RAISE EXCEPTION 'Серия паспорта — ровно 4 цифры' USING ERRCODE = 'check_violation';
  END IF;
  IF p_number IS NULL OR p_number !~ '^\d{6}$' THEN                    -- проверка: номер — 6 цифр
    RAISE EXCEPTION 'Номер паспорта — ровно 6 цифр' USING ERRCODE = 'check_violation';
  END IF;
  IF p_dept_code IS NULL OR p_dept_code !~ '^\d{3}-\d{3}$' THEN        -- проверка: код 000-000
    RAISE EXCEPTION 'Код подразделения — в виде 000-000' USING ERRCODE = 'check_violation';
  END IF;
  IF length(coalesce(p_key, '')) < 16 THEN                             -- проверка: ключ не короче 16
    RAISE EXCEPTION 'Ключ шифрования не задан или слишком короткий';
  END IF;

  INSERT INTO passports (subscriber_id, series_enc, number_enc, issued_by_enc, dept_code_enc,
                         issued_at, number_last2)
  VALUES (p_subscriber,
          pgp_sym_encrypt(p_series, p_key),          -- pgp_sym_encrypt: зашифровать
          pgp_sym_encrypt(p_number, p_key),
          pgp_sym_encrypt(p_issued_by, p_key),
          pgp_sym_encrypt(p_dept_code, p_key),
          p_issued_at,
          right(p_number, 2))                        -- две последние цифры — для маски
  ON CONFLICT (subscriber_id) DO UPDATE              -- паспорт уже есть — обновить
    SET series_enc = EXCLUDED.series_enc, number_enc = EXCLUDED.number_enc,
        issued_by_enc = EXCLUDED.issued_by_enc, dept_code_enc = EXCLUDED.dept_code_enc,
        issued_at = EXCLUDED.issued_at, number_last2 = EXCLUDED.number_last2, updated_at = now();
END $$;

-- passport_reveal: показать паспорт ТОЛЬКО сотруднику и с записью в журнал
CREATE FUNCTION passport_reveal(p_contract bigint, p_staff smallint, p_key text)
RETURNS TABLE (series text, number text, issued_by text, issued_at date, dept_code text)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
#variable_conflict use_column
BEGIN
  IF NOT EXISTS (SELECT 1 FROM staff s WHERE s.id = p_staff AND s.active) THEN   -- есть ли такой активный сотрудник
    RAISE EXCEPTION 'Нет доступа к паспортным данным';
  END IF;
  INSERT INTO audit_log (staff_id, contract_id, action, details)                  -- записать в журнал: кто смотрел
  VALUES (p_staff, p_contract, 'passport_view', 'Просмотр паспорта абонента');

  RETURN QUERY
  SELECT pgp_sym_decrypt(p.series_enc, p_key),       -- pgp_sym_decrypt: расшифровать
         pgp_sym_decrypt(p.number_enc, p_key),
         pgp_sym_decrypt(p.issued_by_enc, p_key),
         p.issued_at,
         pgp_sym_decrypt(p.dept_code_enc, p_key)
  FROM passports p
  JOIN contracts c ON c.subscriber_id = p.subscriber_id    -- JOIN: от договора к паспорту человека
  WHERE c.id = p_contract;
END $$;

-- passport_mask: маска для самого абонента («•• •• ••••12»), без ключа
CREATE FUNCTION passport_mask(p_subscriber bigint)
RETURNS text LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  SELECT '•• •• ••••' || number_last2 FROM passports WHERE subscriber_id = p_subscriber
$$;

-- закрыть функции для всех; нужным ролям их открывает grants.sql
REVOKE ALL ON FUNCTION passport_put(bigint, text, text, text, date, text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION passport_reveal(bigint, smallint, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION passport_mask(bigint) FROM PUBLIC;
