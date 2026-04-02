from __future__ import annotations

import argparse
from decimal import Decimal
import os
from pathlib import Path
import signal

from .event_bus import EventPublisher, NdjsonFileEventPublisher
from .exchange import ExchangeAdapter, InMemoryExchangeSimulator
from .execution_pipeline import ExecutionInput
from .execution_runtime import ExecutionRuntime
from .exchanges_binance import BinanceCredentials, BinanceSandboxAdapter
from .reconciliation_loop import run_reconciliation_loop
from .reconciliation_worker import ReconcileBatchOutcome
from .risk import PreTradeRiskConfig
from .schema_runtime import RuntimeEventValidator
from .worker_monitor import WorkerMetrics, start_worker_http_server
from .worker_state import load_worker_state, save_worker_state


class _GracefulStop:
    def __init__(self) -> None:
        self._stop = False

    def request_stop(self, signum: int, frame: object | None) -> None:  # noqa: ARG002
        self._stop = True

    def requested(self) -> bool:
        return self._stop


def _build_adapter(args: argparse.Namespace) -> tuple[ExchangeAdapter, str]:
    if args.adapter == "simulated":
        return InMemoryExchangeSimulator(), "SIMULATED"

    api_key = args.binance_api_key or os.getenv("BINANCE_API_KEY", "")
    api_secret = args.binance_api_secret or os.getenv("BINANCE_API_SECRET", "")
    if not api_key or not api_secret:
        raise ValueError("binance adapter requires API credentials via args or BINANCE_API_* env vars")

    adapter = BinanceSandboxAdapter(
        credentials=BinanceCredentials(api_key=api_key, api_secret=api_secret),
        base_url=args.binance_base_url,
        dry_run=not args.binance_live,
    )
    return adapter, "BINANCE"


def _build_publisher(
    event_log: Path,
    contracts_root: Path | None,
) -> EventPublisher:
    validator = None
    if contracts_root is not None:
        validator = RuntimeEventValidator(contracts_root)
    return NdjsonFileEventPublisher(event_log, validator=validator)


def _risk_config() -> PreTradeRiskConfig:
    return PreTradeRiskConfig(
        max_notional_per_order=Decimal("1000"),
        max_symbol_exposure=Decimal("5000"),
        max_leverage=Decimal("3"),
        max_slippage_bps=Decimal("50"),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Run reconciliation worker loop")
    parser.add_argument("--interval-seconds", type=float, default=2.0)
    parser.add_argument("--max-cycles", type=int, default=0, help="0 means run until signal")
    parser.add_argument("--event-log", type=Path, default=Path("runtime/reconciliation/events.ndjson"))
    parser.add_argument("--state-file", type=Path, default=Path("runtime/reconciliation/state.json"))
    parser.add_argument("--health-port", type=int, default=0, help="0 disables HTTP health/metrics endpoint")
    parser.add_argument("--adapter", choices=["simulated", "binance-testnet"], default="simulated")
    parser.add_argument("--binance-api-key", default="")
    parser.add_argument("--binance-api-secret", default="")
    parser.add_argument("--binance-base-url", default="https://testnet.binance.vision")
    parser.add_argument("--binance-live", action="store_true", help="Enable real testnet order/status calls")
    parser.add_argument("--seed-symbol", default="")
    parser.add_argument("--seed-side", default="BUY")
    parser.add_argument("--seed-quantity", default="0.01")
    parser.add_argument("--seed-price", default="100")
    parser.add_argument(
        "--contracts-root",
        type=Path,
        default=None,
        help="Repository root path for runtime schema validation",
    )
    parser.add_argument(
        "--no-schema-validation",
        action="store_true",
        help="Disable runtime schema validation during publishing",
    )
    args = parser.parse_args()

    contracts_root = args.contracts_root
    if args.no_schema_validation:
        contracts_root = None

    if contracts_root is not None and not (contracts_root / "contracts" / "events").exists():
        print(f"contracts root invalid: {contracts_root}")
        return 2

    publisher: EventPublisher
    try:
        publisher = _build_publisher(args.event_log, contracts_root)
    except Exception as exc:
        print(f"failed to initialize publisher: {exc}")
        return 2

    try:
        adapter, exchange_name = _build_adapter(args)
    except Exception as exc:
        print(f"failed to initialize adapter: {exc}")
        return 2

    runtime = ExecutionRuntime(
        adapter=adapter,
        risk_config=_risk_config(),
        event_publisher=publisher,
        exchange_name=exchange_name,
    )

    try:
        loaded = load_worker_state(args.state_file, runtime.worker)
        if loaded > 0:
            print(f"loaded worker state tracked_orders={loaded}")
    except Exception as exc:
        print(f"failed to load worker state: {exc}")
        return 2

    if args.seed_symbol:
        seeded = runtime.submit(
            ExecutionInput(
                symbol=args.seed_symbol,
                side=args.seed_side,
                quantity=Decimal(args.seed_quantity),
                price=Decimal(args.seed_price),
                symbol_exposure_after_order=Decimal("1000"),
                leverage_after_order=Decimal("1"),
                slippage_bps=Decimal("10"),
            )
        )
        print(f"seed submit accepted={seeded.accepted} reason={seeded.reason}")
        save_worker_state(args.state_file, runtime.worker)

    stop = _GracefulStop()
    signal.signal(signal.SIGINT, stop.request_stop)
    signal.signal(signal.SIGTERM, stop.request_stop)

    metrics = WorkerMetrics()
    http_server = None
    if args.health_port > 0:
        try:
            http_server = start_worker_http_server(
                port=args.health_port,
                metrics=metrics,
                is_running=lambda: not stop.requested(),
            )
            print(f"worker http server listening on 127.0.0.1:{args.health_port}")
        except Exception as exc:
            print(f"failed to start worker http server: {exc}")
            return 2

    max_cycles = None if args.max_cycles == 0 else args.max_cycles

    def _reconcile_once() -> ReconcileBatchOutcome:
        out = runtime.reconcile_once()
        metrics.update(out)
        save_worker_state(args.state_file, runtime.worker)
        print(
            f"cycle: polled={out.polled_count} emitted={out.emitted_count} remaining={out.remaining_open_count}"
        )
        return out

    summary = run_reconciliation_loop(
        reconcile_once=_reconcile_once,
        interval_seconds=args.interval_seconds,
        max_cycles=max_cycles,
        stop_requested=stop.requested,
    )

    print(
        "worker-summary "
        f"cycles={summary.cycles} total_polled={summary.total_polled} "
        f"total_emitted={summary.total_emitted} remaining={summary.last_remaining_open_count} "
        f"stopped_by_signal={summary.stopped_by_signal}"
    )

    save_worker_state(args.state_file, runtime.worker)
    if http_server is not None:
        http_server.stop()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())