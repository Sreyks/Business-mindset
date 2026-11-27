-- 008_no_shifts.sql — ночных смен в компании нет: все работают одним графиком с 08:00 до 20:00.
-- Колонку «смена», добавленную в 007, убираем, чтобы в базе не было выдуманных данных.
ALTER TABLE staff DROP COLUMN shift;
UPDATE staff SET title = replace(title, ' (ночная смена)', '') WHERE title LIKE '%(ночная смена)%';
