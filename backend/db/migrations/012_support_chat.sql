-- [(2) ЭТАП 2 Advanced — чат поддержки в кабинете: бот-помощник + оператор]
-- Раньше чат жил только внутри заявки, а у абонента не было самого окна «Поддержка».
-- Теперь абонент открывает чат из любого места кабинета; первое сообщение создаёт заявку (requests.via_chat) и зовёт оператора.
-- Реплики помощника хранятся в той же таблице, чтобы оператор видел всю переписку и она попадала в резервную копию базы.
ALTER TABLE requests ADD COLUMN via_chat boolean NOT NULL DEFAULT false;
CREATE INDEX requests_chat_open ON requests (contract_id) WHERE via_chat AND status IN ('new', 'in_work');

ALTER TABLE request_messages DROP CONSTRAINT request_messages_author_check;
ALTER TABLE request_messages ADD CONSTRAINT request_messages_author_check CHECK (author IN ('subscriber', 'staff', 'bot'));
