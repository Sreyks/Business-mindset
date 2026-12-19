-- история изменений договора удаляется вместе с договором (нужно тестам и очистке демо-данных)
ALTER TABLE pending_changes DROP CONSTRAINT pending_changes_contract_id_fkey;
ALTER TABLE pending_changes ADD CONSTRAINT pending_changes_contract_id_fkey FOREIGN KEY (contract_id) REFERENCES contracts(id) ON DELETE CASCADE;
