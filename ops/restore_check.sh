#!/usr/bin/env bash
# «Копия, которую ни разу не восстанавливали, — не копия».
# Восстанавливает последнюю копию во временную базу asvt_check и сверяет с рабочей:
# число операций и их сумму. Потом временную базу удаляет.
#   bash ops/restore_check.sh
set -euo pipefail
cd "$(dirname "$0")/.."

last=$(ls -1t backups/asvt-*.dump 2>/dev/null | head -1 || true)
[ -n "$last" ] || { echo "Копий нет — сначала: bash ops/backup.sh"; exit 1; }
echo "Проверяю $last"

psql_db() { docker compose exec -T db sh -c "psql -U \"\$POSTGRES_USER\" -d $1 -tAc \"$2\""; }

psql_db postgres "DROP DATABASE IF EXISTS asvt_check" >/dev/null
psql_db postgres "CREATE DATABASE asvt_check" >/dev/null
docker compose exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d asvt_check --no-owner' < "$last"

q="SELECT count(*) || ' операций, сумма ' || COALESCE(sum(amount_kop),0) FROM operations"
live=$(psql_db asvt "$q")
copy=$(psql_db asvt_check "$q")
psql_db postgres "DROP DATABASE asvt_check" >/dev/null

echo "Рабочая база: $live"
echo "Из копии:     $copy"
if [ "$live" = "$copy" ]; then echo "OK — копия восстанавливается и совпадает"; else
  echo "Отличается — это нормально, только если после копии были новые операции"; fi
