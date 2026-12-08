from pathlib import Path


CONFIG = Path(__file__).parents[1] / "infra" / "reverse-proxy" / "nginx.conf"


def test_reverse_proxy_routes_local_domain_to_api():
    config = CONFIG.read_text()

    assert "server_name finops.localhost;" in config
    assert "proxy_pass http://127.0.0.1:8080;" in config
    assert "proxy_set_header X-Forwarded-Proto $scheme;" in config
