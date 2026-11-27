-- [(2) ЭТАП 2 Advanced — очередь изменений и замок на баланс]
-- 1) Изменения тарифа, услуг и статуса договора не применяются мгновенно: они ждут (по умолчанию 5 минут), оператор может отменить,
--    абонент получает уведомление «принято» и потом «применено». Так случайная или злая правка не бьёт сразу.
-- 2) Баланс меняет ТОЛЬКО Разработчик системы (root). Замок стоит в трёх местах: в таблице прав, в коде адреса и здесь — триггером базы,
--    чтобы даже ошибка в коде сайта не позволила провести операцию от имени другого сотрудника.
CREATE TABLE pending_changes (
  id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  contract_id  bigint NOT NULL REFERENCES contracts(id),
  kind         text   NOT NULL CHECK (kind IN ('tariff', 'status', 'service')),
  payload      jsonb  NOT NULL,                                 -- что менять: {"code": "INET300"}, {"status": "paused"}, {"code": "TV_BASE", "on": true}
  summary      text   NOT NULL CHECK (length(summary) <= 300),  -- человеческими словами: для экрана и уведомления
  requested_by smallint REFERENCES staff(id),
  requested_at timestamptz NOT NULL DEFAULT now(),
  apply_at     timestamptz NOT NULL,                            -- когда применить
  status       text   NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'applied', 'cancelled', 'failed')),
  done_at      timestamptz,
  note         text
);
CREATE INDEX pending_changes_due ON pending_changes (apply_at) WHERE status = 'pending';
CREATE INDEX pending_changes_contract ON pending_changes (contract_id, status);

-- замок на баланс: права на ручные операции есть только у root
DELETE FROM role_permissions  WHERE perm_code IN ('operations.add', 'operations.refund') AND role_code <> 'root';
DELETE FROM staff_permissions WHERE perm_code IN ('operations.add', 'operations.refund');
INSERT INTO role_permissions (role_code, perm_code) SELECT 'root', p FROM (VALUES ('operations.add'), ('operations.refund')) v(p) ON CONFLICT DO NOTHING;

CREATE FUNCTION operations_only_root() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  -- сайт (роль asvt_app) не может записать операцию «от имени» сотрудника, если он не root;
  -- автоматические списания и платежи самих абонентов идут без staff_id, их это не касается
  IF NEW.staff_id IS NOT NULL AND current_user = 'asvt_app'
     AND NOT EXISTS (SELECT 1 FROM staff WHERE id = NEW.staff_id AND role = 'root') THEN
    RAISE EXCEPTION 'Баланс может менять только Разработчик системы' USING ERRCODE = '42501';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER operations_only_root BEFORE INSERT ON operations FOR EACH ROW EXECUTE FUNCTION operations_only_root();
