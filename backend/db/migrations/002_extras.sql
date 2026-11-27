-- 002_extras.sql — вторая очередь: описание тарифов, уведомления, трафик по дням.

-- ALTER: добавить колонку в уже существующую таблицу tariffs (старые строки получат '')
ALTER TABLE tariffs ADD COLUMN description text NOT NULL DEFAULT '';

CREATE TABLE notifications (                -- #уведомления кабинета (создаёт worker, читает сайт)
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  contract_id bigint NOT NULL REFERENCES contracts(id) ON DELETE CASCADE,
  kind        text   NOT NULL CHECK (kind IN ('payment', 'request', 'answer', 'low_balance', 'news')),
  title       text   NOT NULL,
  body        text   NOT NULL DEFAULT '',
  created_at  timestamptz NOT NULL DEFAULT now(),
  read_at     timestamptz                    -- NULL = ещё не прочитано
);
-- ИНДЕКС: уведомления договора, свежие сверху
CREATE INDEX notifications_contract ON notifications (contract_id, created_at DESC);
-- ИНДЕКС (частичный): только непрочитанные — для счётчика «новых» (WHERE read_at IS NULL)
CREATE INDEX notifications_unread   ON notifications (contract_id) WHERE read_at IS NULL;

CREATE TABLE usage_daily (                  -- #трафик по дням (ГБ скачано/отдано) для графика «Интернет»
  contract_id bigint NOT NULL REFERENCES contracts(id) ON DELETE CASCADE,
  day         date   NOT NULL,
  down_gb     numeric(7, 2) NOT NULL CHECK (down_gb >= 0),
  up_gb       numeric(7, 2) NOT NULL CHECK (up_gb >= 0),
  PRIMARY KEY (contract_id, day)             -- одна запись на договор в день
);
