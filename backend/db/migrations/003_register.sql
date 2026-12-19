-- 003_register.sql — самостоятельная регистрация (имя + почта + пароль).
-- У нового человека нет паспорта, даты рождения, адреса — не выдумываем, разрешаем пусто (NULL).

-- ALTER ... DROP NOT NULL: колонка перестаёт быть обязательной (CHECK на формат работает, если значение есть)
ALTER TABLE subscribers
  ALTER COLUMN sex         DROP NOT NULL,
  ALTER COLUMN birth_date  DROP NOT NULL,
  ALTER COLUMN phone       DROP NOT NULL,
  ALTER COLUMN reg_address DROP NOT NULL;

ALTER TABLE contracts ALTER COLUMN service_address DROP NOT NULL;

-- ИНДЕКС (UNIQUE): одна почта — один аккаунт, регистр букв не важен
CREATE UNIQUE INDEX subscribers_email_uq ON subscribers (lower(email));
