-- 005_inquiries.sql — обращения гостей: заявки на подключение, вопросы с главной, «проверка адреса».
-- Отличие от requests: у гостя ещё нет договора, поэтому ссылки на contracts здесь нет.
-- Когда гость становится абонентом, оператор видит обращение и связывает вручную (по телефону).

CREATE TABLE inquiries (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  kind        text NOT NULL CHECK (kind IN ('connect', 'address', 'contact', 'callback')),
                                                 -- connect — подключить тариф, address — проверка адреса,
                                                 -- contact — вопрос со страницы «Контакты», callback — перезвоните
  name        text NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 120),
  phone       text CHECK (phone IS NULL OR phone ~ '^\+?[0-9]{10,15}$'),   -- только цифры и необязательный +
  email       text CHECK (email IS NULL OR (length(email) <= 254 AND email LIKE '%_@_%')),
  body        text NOT NULL CHECK (length(btrim(body)) BETWEEN 2 AND 2000),
  status      text NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'in_work', 'done', 'rejected')),
  answer      text CHECK (answer IS NULL OR length(answer) <= 2000),
  staff_id    smallint REFERENCES staff(id),     -- кто обработал
  created_at  timestamptz NOT NULL DEFAULT now(),
  answered_at timestamptz,
  CHECK (phone IS NOT NULL OR email IS NOT NULL)                    -- как-то связаться с человеком нужно
);

-- ИНДЕКСЫ: список «открытых» для оператора и свежие сверху
CREATE INDEX inquiries_status_created ON inquiries (status, created_at DESC);
