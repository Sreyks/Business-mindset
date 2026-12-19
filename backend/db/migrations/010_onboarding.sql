-- 010_onboarding.sql — новый абонент БЕЗ тарифа и счёта: сначала выбирает тариф, потом подтверждает почту и личность.
--
-- Раньше регистрация сразу выдавала договор на самом дешёвом тарифе, и в кабинете висело «пополните счёт, спишем 500 ₽».
-- Для человека, который ещё ничего не покупал, это неправда. Теперь:
--   * договор нового человека имеет статус 'new' и НЕ имеет тарифа (tariff_id пуст): денег с него не списывают;
--   * «Купить тариф» разрешено, только когда подтверждена почта и пройдена проверка личности;
--   * после покупки договор становится 'active' и получает выбранный тариф.

ALTER TABLE contracts ALTER COLUMN tariff_id DROP NOT NULL;
ALTER TABLE contracts DROP CONSTRAINT contracts_status_check;
ALTER TABLE contracts ADD CONSTRAINT contracts_status_check CHECK (status IN ('new', 'active', 'paused', 'closed'));
-- активный договор без тарифа невозможен: тариф пуст только у «нового»
ALTER TABLE contracts ADD CONSTRAINT contracts_tariff_when_connected CHECK (status = 'new' OR tariff_id IS NOT NULL);

ALTER TABLE subscribers
  ADD COLUMN email_verified_at    timestamptz,     -- когда подтвердили почту (NULL — не подтверждена)
  ADD COLUMN identity_verified_at timestamptz,     -- когда пройдена проверка личности
  ADD COLUMN identity_method      text CHECK (identity_method IN ('sber', 'gosuslugi'));   -- чем проверяли

-- Код подтверждения почты: хранится только хэш, живёт 15 минут, 5 попыток
CREATE TABLE email_codes (
  contract_id bigint PRIMARY KEY REFERENCES contracts(id) ON DELETE CASCADE,
  code_hash   text        NOT NULL,
  expires_at  timestamptz NOT NULL,
  attempts    smallint    NOT NULL DEFAULT 0,
  sent_at     timestamptz NOT NULL DEFAULT now()
);

-- Уже существующие абоненты (демо-данные) считаются подтверждёнными, иначе они «потеряют» доступ к покупкам
UPDATE subscribers SET email_verified_at = now(), identity_verified_at = now(), identity_method = 'gosuslugi';
