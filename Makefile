.PHONY: check test terraform-check terraform-lint terraform-security terraform-plan terraform-plan-dev terraform-plan-stage terraform-plan-prod terraform-drift terraform-drift-dev terraform-drift-stage terraform-drift-prod contracts-check replay-example replay-with-events compose-up compose-down worker-once worker-loop

check: terraform-check contracts-check test

contracts-check:
	@echo "Validating contracts"
	@/Users/savvaniss/dev/personal/tradingengine/.venv/bin/python scripts/validate_contracts.py

terraform-check:
	@echo "Running Terraform formatting and validation"
	@terraform -chdir=infra/terraform/environments/dev fmt -check -recursive
	@terraform -chdir=infra/terraform/environments/dev init -backend=false
	@terraform -chdir=infra/terraform/environments/dev validate

terraform-lint:
	@cd infra/terraform/environments/dev && tflint --init && tflint
	@cd infra/terraform/environments/stage && tflint --init && tflint
	@cd infra/terraform/environments/prod && tflint --init && tflint

terraform-security:
	@tfsec infra/terraform/environments/dev
	@tfsec infra/terraform/environments/stage
	@tfsec infra/terraform/environments/prod

terraform-plan: terraform-plan-dev terraform-plan-stage terraform-plan-prod

terraform-plan-dev:
	@terraform -chdir=infra/terraform/environments/dev init -backend=false
	@terraform -chdir=infra/terraform/environments/dev plan -refresh=false -lock=false -input=false -out=tfplan

terraform-plan-stage:
	@terraform -chdir=infra/terraform/environments/stage init -backend=false
	@terraform -chdir=infra/terraform/environments/stage plan -refresh=false -lock=false -input=false -out=tfplan

terraform-plan-prod:
	@terraform -chdir=infra/terraform/environments/prod init -backend=false
	@terraform -chdir=infra/terraform/environments/prod plan -refresh=false -lock=false -input=false -out=tfplan

terraform-drift: terraform-drift-dev terraform-drift-stage terraform-drift-prod

terraform-drift-dev:
	@terraform -chdir=infra/terraform/environments/dev init -input=false
	@terraform -chdir=infra/terraform/environments/dev plan -refresh-only -detailed-exitcode -lock=false -input=false -out=driftplan

terraform-drift-stage:
	@terraform -chdir=infra/terraform/environments/stage init -input=false
	@terraform -chdir=infra/terraform/environments/stage plan -refresh-only -detailed-exitcode -lock=false -input=false -out=driftplan

terraform-drift-prod:
	@terraform -chdir=infra/terraform/environments/prod init -input=false
	@terraform -chdir=infra/terraform/environments/prod plan -refresh-only -detailed-exitcode -lock=false -input=false -out=driftplan

test:
	@echo "Running Python tests"
	@pytest -q

compose-up:
	docker compose up --build

compose-down:
	docker compose down -v

replay-example:
	@/Users/savvaniss/dev/personal/tradingengine/.venv/bin/python examples/replay/generate_manifest.py
	@/Users/savvaniss/dev/personal/tradingengine/.venv/bin/python scripts/run_replay_session.py examples/replay/manifest.json --initial-cash 1000

replay-with-events:
	@/Users/savvaniss/dev/personal/tradingengine/.venv/bin/python -m pytest -q tests/integration/test_replay_to_execution.py

worker-once:
	@/Users/savvaniss/dev/personal/tradingengine/.venv/bin/python -m strategy_engine.worker --max-cycles 1 --interval-seconds 0 --contracts-root /Users/savvaniss/dev/personal/tradingengine --state-file /Users/savvaniss/dev/personal/tradingengine/runtime/reconciliation/state.json --health-port 9100

worker-loop:
	@/Users/savvaniss/dev/personal/tradingengine/.venv/bin/python -m strategy_engine.worker --interval-seconds 2 --contracts-root /Users/savvaniss/dev/personal/tradingengine --state-file /Users/savvaniss/dev/personal/tradingengine/runtime/reconciliation/state.json --health-port 9100
