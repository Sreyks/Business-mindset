# [(3) ЭТАП 3 Challenge — Kubernetes: запуск в кластере]
import os
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent      # backend/k8s
ROOT = HERE.parent.parent                           # корень проекта (там .env)
KEYS = ["POSTGRES_DB", "OWNER_USER", "OWNER_PASSWORD", "APP_USER", "APP_PASSWORD",
        "REPORT_USER", "REPORT_PASSWORD", "REDIS_PASSWORD", "PASSPORT_KEY"]

env = {}
for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
    if line.strip() and not line.startswith("#") and "=" in line:
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip()
missing = [k for k in KEYS if not env.get(k)]
if missing:
    sys.exit(f"В .env нет: {', '.join(missing)}")

out = HERE / "secret.yaml"   # в git не попадает (.gitignore)
body = "".join(f'  {k}: "{env[k]}"\n' for k in KEYS)
fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
with os.fdopen(fd, "w") as f:
    f.write("apiVersion: v1\nkind: Secret\nmetadata:\n  name: asvt-secrets\n  namespace: asvt\ntype: Opaque\nstringData:\n" + body)
print(f"Создан {out} (права 600)")
