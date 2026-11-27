# [(2) ЭТАП 2 Advanced — Web UI, Redis, worker, Docker: образ для Docker]
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /srv

# DEV=1 добавляет pytest и линтер (нужно только сервису tools); рабочий образ их не содержит
ARG DEV=0
COPY requirements.txt requirements-dev.txt ./
RUN pip install --no-cache-dir -r $([ "$DEV" = "1" ] && echo requirements-dev.txt || echo requirements.txt)

COPY . .

RUN useradd --uid 1000 --create-home app && chown -R app /srv
USER app

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
