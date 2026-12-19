-- 004_csv_imports.sql — приём CSV: результат статистики. Баланс файл не меняет — это отчёт.

CREATE TABLE csv_imports (                  -- #загрузки CSV: кто, какой файл, сколько строк, статистика
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  staff_id    smallint REFERENCES staff(id),                -- кто загрузил
  filename    text   NOT NULL CHECK (length(filename) BETWEEN 1 AND 200),
  rows_total  integer NOT NULL CHECK (rows_total >= 0),     -- всего строк в файле
  rows_ok     integer NOT NULL CHECK (rows_ok >= 0),        -- принято
  rows_bad    integer NOT NULL CHECK (rows_bad >= 0),       -- с ошибкой
  total_kop   bigint  NOT NULL DEFAULT 0,                   -- сумма принятых, копейки
  stats       jsonb   NOT NULL,                             -- вся статистика целиком (JSON)
  created_at  timestamptz NOT NULL DEFAULT now(),
  CHECK (rows_ok + rows_bad = rows_total)                   -- принятые + ошибочные = все
);
-- ИНДЕКС: последние загрузки сверху (ORDER BY created_at DESC)
CREATE INDEX csv_imports_created ON csv_imports (created_at DESC);
