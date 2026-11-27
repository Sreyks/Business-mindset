#!/usr/bin/env bash
# Поднимает Kubernetes-версию АСВТ3 в локальном кластере k3s (сам кластер — контейнер Docker, ничего не ставится на систему).
# Запускать из корня проекта (папка ASVT):   bash backend/k8s/up.sh        (удалить всё: bash backend/k8s/up.sh down)
#   сайт:  http://<адрес-сервера>:18080  (заголовок Host: asvt.local или просто по IP — см. ingress.yaml)
set -euo pipefail
cd "$(dirname "$0")/../.."   # корень проекта
export MSYS_NO_PATHCONV=1   # Git Bash на Windows иначе портит пути вида /k8s
C=asvt-k3s
K="docker exec $C kubectl"

if [ "${1:-}" = "down" ]; then docker rm -f "$C" >/dev/null 2>&1 && echo "Кластер удалён" || echo "Кластера нет"; exit 0; fi

[ -f .env ] || { echo "Нет .env — сначала: python ops/make_env.py"; exit 1; }
(python3 backend/k8s/secret.py || python backend/k8s/secret.py)

echo "== 1/6 образы"
docker build -q -t asvt-backend:k8s backend >/dev/null
docker build -q -f backend/nginx/Dockerfile -t asvt-web:k8s . >/dev/null

echo "== 2/6 кластер k3s"
if ! docker ps -q -f name="^$C$" | grep -q .; then
  docker rm -f "$C" >/dev/null 2>&1 || true
  # --privileged: кластеру нужны права на сеть и cgroups; лимиты по памяти и CPU, чтобы не мешать соседям по серверу
  docker run -d --name "$C" --privileged --memory 2g --cpus 1.5 --tmpfs /run --tmpfs /var/run \
    -p 127.0.0.1:16443:6443 -p 18080:80 rancher/k3s:v1.30.5-k3s1 server \
    --write-kubeconfig-mode=644 >/dev/null   # servicelb оставлен: он пробрасывает порт 80 Ingress наружу (на 18080)
fi
until $K get nodes 2>/dev/null | grep -q " Ready"; do sleep 3; done

echo "== 3/6 загрузка образов в кластер"
# Свои образы грузим из локального Docker; postgres и redis кластер скачает сам (мультиархитектурные образы через save не переносятся)
docker save asvt-backend:k8s asvt-web:k8s | docker exec -i "$C" ctr images import - >/dev/null

echo "== 4/6 пароли и SQL"
docker exec "$C" rm -rf /k8s /db        # иначе docker cp положил бы новые файлы внутрь старой папки
docker cp backend/k8s "$C":/k8s
docker cp backend/db "$C":/db
$K apply -f /k8s/namespace.yaml >/dev/null
$K apply -f /k8s/secret.yaml >/dev/null
$K -n asvt create configmap asvt-sql --from-file=/db/migrations --from-file=grants.sql=/db/grants.sql \
  --dry-run=client -o yaml | docker exec -i "$C" kubectl apply -f - >/dev/null

echo "== 5/6 приложение"
$K apply -k /k8s >/dev/null
$K -n asvt delete job migrate --ignore-not-found >/dev/null
$K apply -f /k8s/migrate-job.yaml >/dev/null

echo "== 6/6 ждём готовности"
$K -n asvt wait --for=condition=complete job/migrate --timeout=300s
$K -n asvt rollout status statefulset/db --timeout=300s
for d in redis api worker web; do $K -n asvt rollout status deployment/$d --timeout=300s; done
$K -n asvt get pods,svc,ingress,hpa
echo "Готово. Проверка:  curl -H 'Host: asvt.local' http://localhost:18080/api/ready"
