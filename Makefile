SHELL := /bin/bash
APPS := user product cart inventory order gateway payment search shipping
.PHONY: setup up seed stop down test check browser integration e2e recovery replay load bench-db bench-net proto logs status
setup:
	python3 scripts/setup/env.py
	docker compose config -q
up: setup
	docker compose up -d --build --wait --wait-timeout 300
	$(MAKE) seed
seed:
	docker compose exec -T gateway python - < scripts/seed/catalog.py
stop:
	docker compose stop nginx $(APPS) prometheus collector grafana jaeger
down: backup
	docker compose down
status:
	docker compose ps
logs:
	docker compose logs -f --tail 40
check:
	docker run --rm -v "$$PWD:/src" -w /src --user "$$(id -u):$$(id -g)" commerce-lab/gateway:1.0 sh -ec 'ruff format --check .; ruff check .; mypy shared; for s in services/*; do mypy "$$s/core" --follow-imports=silent; done'
test:
	@set -e; for s in $(APPS); do echo "$$s"; docker compose exec -T "$$s" pytest -q; done
integration:
	@set -e; for t in catalog order; do docker compose exec -T gateway python -c "$$(cat tests/integration/$$t.py)"$$'\n'"test_$$t()"; done
	docker compose exec -T gateway python - < tests/integration/assets.py
	docker compose exec -T gateway python - < tests/integration/databases.py
e2e:
	docker compose exec -T -e FULL=1 gateway python - < tests/e2e/checkout.py
browser:
	docker compose run --build --rm browser
recovery:
	sh tests/failure/restart.sh
replay:
	sh scripts/setup/replay.sh
load:
	docker compose run --rm k6
bench-net:
	docker compose exec -T gateway python - < scripts/benchmark/network.py
	docker compose exec -T gateway python - < scripts/benchmark/async_write.py
bench-db:
	@set -e; trap 'docker compose -f compose.bench.yaml down -v' EXIT; docker compose -f compose.bench.yaml run --rm -e ROWS=$${ROWS:-1000} -e ROUNDS=$${ROUNDS:-30} runner
proto:
	mkdir -p generated
	docker run --rm --user "$$(id -u):$$(id -g)" -v "$$PWD:/src" -w /src commerce-lab/gateway:1.0 python -m grpc_tools.protoc -Icontracts/proto --python_out=generated --grpc_python_out=generated contracts/proto/inventory.proto

.PHONY: messages
messages:
	docker compose exec -T search python - < tests/failure/messages.py
	sh tests/failure/outbox.sh

.PHONY: backup restore
backup:
	bash scripts/setup/snapshot.sh export
restore:
	bash scripts/setup/snapshot.sh import
	$(MAKE) replay

.PHONY: race
race:
	@set -e; for mode in orchestration choreography; do docker compose exec -T -e MODE=$$mode gateway python - < tests/failure/race.py; done
