#!/usr/bin/env bash
# Копия базы АСВТ1: pg_dump в формате -Fc (сжатый, восстанавливается pg_restore).
# Хранит 14 последних копий в папке backups/.
#   bash ops/backup.sh
# Каждую ночь в 03:15 (если захотите) — добавить строку в `crontab -e`:
#   15 3 * * * cd ~/ASVT && bash ops/backup.sh >> backups/backup.log 2>&1
set -euo pipefail                      # любая ошибка — сразу стоп, а не «тихо продолжили»
cd "$(dirname "$0")/.."
mkdir -p backups

file="backups/asvt-$(date +%F-%H%M).dump"
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$file.part"

if [ ! -s "$file.part" ]; then         # -s: файл не пустой
  echo "$(date '+%F %T') ОШИБКА: копия пустая" >&2
  rm -f "$file.part"
  exit 1
fi
mv "$file.part" "$file"                # .part → готовый файл: недоделанная копия не выглядит целой

ls -1t backups/asvt-*.dump | tail -n +15 | xargs -r rm --   # старше 14-й — удалить
echo "$(date '+%F %T') OK $file ($(du -h "$file" | cut -f1))"
