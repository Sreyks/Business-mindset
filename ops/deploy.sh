#!/usr/bin/env bash
# Отправляет проект на домашний сервер и перезапускает. Запускать с ноутбука из папки ASVT (из дома).
#   bash ops/deploy.sh            — только копирование + docker compose up -d --build
#   bash ops/deploy.sh seed       — ещё и заполнить базу вымышленными абонентами (стирает данные!)
set -euo pipefail
cd "$(dirname "$0")/.."
# Windows-редакторы дописывают в конец строк символ возврата каретки (hex 0d) — bash на сервере его не понимает
sed -i 's/$//' ops/*.sh ops/*.py backend/nginx/*.envsh
HOST=vlad@192.168.0.108
tar --exclude='.env' --exclude='./data' --exclude='./backups' --exclude='__pycache__' --exclude='./backend/в-разработке' \
    --exclude='./k8s/secret.yaml' -cf - . | ssh "$HOST" 'mkdir -p ~/asvt-cabinet/data ~/asvt-cabinet/backups && tar -xf - -C ~/asvt-cabinet && chmod +x ~/asvt-cabinet/backend/nginx/*.envsh ~/asvt-cabinet/ops/*.sh'
ssh "$HOST" 'cd ~/asvt-cabinet && { [ -f .env ] || python3 ops/make_env.py; } && docker compose up -d --build 2>&1 | tail -25'
if [ "${1:-}" = "seed" ]; then
  ssh "$HOST" 'cd ~/asvt-cabinet && docker compose run --rm tools python -m scripts.seed_fake --count 100 --reset'
fi
ssh "$HOST" 'cd ~/asvt-cabinet && docker compose ps'
