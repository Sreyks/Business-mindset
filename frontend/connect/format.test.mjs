// Тесты подписей: запуск `node --test frontend/connect/format.test.mjs` (нужен только Node, без установки пакетов)
import test from "node:test";
import assert from "node:assert/strict";
import { sexLabel, rub, CONTRACT_STATUS, OPERATION_KIND } from "./format.js";

test("пол: в базе M/F, на экране М/Ж", () => {
  assert.equal(sexLabel("M"), "М");
  assert.equal(sexLabel("F"), "Ж");
  assert.equal(sexLabel(null), "—");
});

test("деньги: копейки превращаются в рубли", () => {
  assert.match(rub(17000), /^170\s₽$/);
  assert.match(rub(12345), /123,45\s₽$/);
  assert.match(rub(-5000), /50\s₽$/);
});

test("подписи статусов покрывают все коды базы", () => {
  assert.deepEqual(Object.keys(CONTRACT_STATUS).sort(), ["active", "closed", "paused"]);
  assert.deepEqual(Object.keys(OPERATION_KIND).sort(), ["charge", "correction", "payment", "refund"]);
});
