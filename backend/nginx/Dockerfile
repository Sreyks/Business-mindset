# [(2) ЭТАП 2 Advanced — Web UI, Redis, worker, Docker: nginx, «приёмная» сайта]
FROM nginx:1.27-alpine
COPY backend/nginx/default.conf.template backend/nginx/proxy.inc.template /etc/nginx/templates/
COPY backend/nginx/16-asvt-resolver.envsh /docker-entrypoint.d/16-asvt-resolver.envsh
COPY frontend /usr/share/nginx/html
RUN mkdir -p /usr/share/nginx/downloads   # файлы для скачивания (в Docker Compose подключаются папкой downloads/)
RUN chmod +x /docker-entrypoint.d/16-asvt-resolver.envsh
