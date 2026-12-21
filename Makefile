# Comandos do projeto. Rodam no PowerShell e no Git Bash: nada de `cd`, cada ferramenta recebe a pasta.
BACKEND = uv --directory backend
FRONTEND = pnpm --dir frontend

.PHONY: install lint typecheck build test-unit test-int test-e2e gen-api dev migrate

install:
	$(BACKEND) sync
	$(FRONTEND) install

lint:
	$(BACKEND) run ruff check .
	$(BACKEND) run ruff format --check .
	$(FRONTEND) run lint

typecheck:
	$(BACKEND) run mypy app tests
	$(FRONTEND) run typecheck

build:
	$(BACKEND) lock --check
	$(FRONTEND) run build

test-unit:
	$(BACKEND) run pytest tests/unit -v

test-int:
	$(BACKEND) run pytest tests/integration -v

test-e2e:
	@echo "Sem testes e2e ainda: o Playwright entra na Fase 8 (T49)."

gen-api:
	@echo "gen-api ainda não existe: o cliente da API é configurado na T9." && exit 1

dev:
	$(BACKEND) run fastapi dev app/main.py

# Aplica as migrations no banco da DATABASE_URL (padrão: docker compose local).
migrate:
	$(BACKEND) run alembic upgrade head
