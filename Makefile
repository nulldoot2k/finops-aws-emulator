.PHONY: security test up down logs

security:
	./scripts/security-check.sh

test:
	python3 -m pytest -q

up:
	docker compose up --build

down:
	docker compose down

logs:
	docker compose logs -f --tail=100

