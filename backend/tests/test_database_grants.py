from pathlib import Path

import pytest


def test_application_role_cannot_decrypt_full_passports():
    backend_root = Path(__file__).resolve().parents[1]
    grants = (backend_root / "db" / "grants.sql").read_text(encoding="utf-8")
    normalized = " ".join(grants.lower().split())

    assert "grant execute on function passport_reveal" not in normalized
    assert "revoke all on function passport_reveal(bigint, smallint, text) from asvt_app" in normalized


def test_demo_http_port_is_bound_only_to_this_computer():
    project_root = Path(__file__).resolve().parents[2]
    compose_path = project_root / "docker-compose.yml"
    if not compose_path.exists():
        pytest.skip("docker-compose.yml отсутствует в backend test image")
    compose = compose_path.read_text(encoding="utf-8")
    assert '"127.0.0.1:${WEB_PORT}:80"' in compose


def test_nginx_allows_chat_attachments_with_request_overhead():
    backend_root = Path(__file__).resolve().parents[1]
    nginx = (backend_root / "nginx" / "default.conf.template").read_text(encoding="utf-8")
    assert "client_max_body_size 15m;" in nginx
