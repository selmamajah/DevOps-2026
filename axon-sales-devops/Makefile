.PHONY: init up full obs logging down logs test scan evidence retention

COMPOSE := ./scripts/compose.sh

init:
	./scripts/bootstrap.sh

up:
	$(COMPOSE) up -d --build

full:
	$(COMPOSE) --all up -d --build

dev:
	$(COMPOSE) --dev up -d --build

obs:
	$(COMPOSE) --obs up -d

logging:
	$(COMPOSE) --logging up -d

down:
	$(COMPOSE) --all down

logs:
	$(COMPOSE) logs -f --tail=100

test:
	$(COMPOSE) --dev up -d db >/dev/null
	set -a && . ./.env && set +a && DB_HOST=127.0.0.1 DB_PORT=3307 .venv/bin/pytest -q

scan:
	./scripts/ci.sh --scan-only

evidence:
	./scripts/collect-evidence.sh

retention:
	@echo "Retensi log otomatis oleh Loki (168h): observability/loki/loki-config.yaml"
