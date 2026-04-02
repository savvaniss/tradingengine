import argparse
from decimal import Decimal
from pathlib import Path
import threading
import time

from .backtesting import run_backtest, run_backtest_from_recorded_data
from .control_plane import BacktestJobManager, ControlPlaneState, start_control_plane_server
from .event_bus import NdjsonFileEventPublisher
from .event_stream import FileTopicStreamBus
from .exchange import InMemoryExchangeSimulator
from .market_feed import consume_market_prices
from .signal_execution import SignalExecutionConfig, execute_signals
from .schema_runtime import RuntimeEventValidator
from .strategy_supervisor import StrategySupervisor, make_deterministic_signal
from .telemetry import RuntimeTelemetry
from .telemetry_history import TelemetryHistoryStore
from .risk import PreTradeRiskConfig


def main() -> None:
    parser = argparse.ArgumentParser(description="Strategy engine entrypoint")
    parser.add_argument("--mode", choices=["backtest", "control-plane"], default="backtest")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8081)
    parser.add_argument("--state-file", type=Path, default=Path("runtime/control-plane/state.json"))
    parser.add_argument("--event-log", type=Path, default=Path("runtime/control-plane/events.ndjson"))
    parser.add_argument("--contracts-root", type=Path, default=None)
    parser.add_argument("--no-event-publish", action="store_true")
    parser.add_argument("--strategy-loop-interval", type=float, default=1.0)
    parser.add_argument("--no-strategy-loop", action="store_true")
    parser.add_argument("--stream-root", type=Path, default=Path("runtime/streams"))
    parser.add_argument("--market-topic", default="market-events")
    parser.add_argument("--execution-enabled", action="store_true")
    parser.add_argument("--execution-order-quantity", default="0.01")
    parser.add_argument("--execution-max-notional", default="1000")
    parser.add_argument("--execution-max-symbol-exposure", default="5000")
    parser.add_argument("--execution-max-leverage", default="3")
    parser.add_argument("--execution-max-slippage-bps", default="50")
    parser.add_argument("--telemetry-initial-cash", default="100000")
    parser.add_argument(
        "--telemetry-history-file",
        type=Path,
        default=Path("runtime/control-plane/telemetry-history.ndjson"),
    )
    parser.add_argument("--recorded-data-root", type=Path, default=Path("runtime/market-data"))
    parser.add_argument(
        "--backtest-jobs-file",
        type=Path,
        default=Path("runtime/control-plane/backtest-jobs.ndjson"),
    )
    parser.add_argument("--backtest-jobs-max-history", type=int, default=1000)
    parser.add_argument("--backtest-jobs-max-age-days", type=int, default=30)
    args = parser.parse_args()

    if args.mode == "control-plane":
        publisher = None
        if not args.no_event_publish:
            validator = None
            if args.contracts_root is not None:
                validator = RuntimeEventValidator(args.contracts_root)
            publisher = NdjsonFileEventPublisher(args.event_log, validator=validator)

        supervisor = StrategySupervisor(event_publisher=publisher)
        supervisor.register("momentum-btcusdt", "BTCUSDT", make_deterministic_signal)
        supervisor.register("meanrev-ethusdt", "ETHUSDT", make_deterministic_signal)

        execution_adapter = InMemoryExchangeSimulator()
        execution_risk = PreTradeRiskConfig(
            max_notional_per_order=Decimal(args.execution_max_notional),
            max_symbol_exposure=Decimal(args.execution_max_symbol_exposure),
            max_leverage=Decimal(args.execution_max_leverage),
            max_slippage_bps=Decimal(args.execution_max_slippage_bps),
        )
        execution_cfg = SignalExecutionConfig(
            default_order_quantity=Decimal(args.execution_order_quantity),
            default_slippage_bps=Decimal("10"),
            default_leverage_after_order=Decimal("1"),
        )

        state = ControlPlaneState.load(args.state_file, event_publisher=publisher)
        telemetry = RuntimeTelemetry(initial_cash=float(args.telemetry_initial_cash))
        history_store = TelemetryHistoryStore(args.telemetry_history_file)
        state.telemetry_provider = telemetry.snapshot
        state.telemetry_history_provider = history_store.read
        state.telemetry_analytics_provider = history_store.analytics
        state.recorded_backtest_runner = lambda symbol, start_ms, end_ms, initial_cash: {
            "symbol": symbol,
            "start_ms": start_ms,
            "end_ms": end_ms,
            "initial_cash": initial_cash,
            "result": run_backtest_from_recorded_data(
                data_root=args.recorded_data_root,
                symbol=symbol,
                start_ms=start_ms,
                end_ms=end_ms,
                initial_cash=initial_cash,
            ).__dict__,
        }
        state.recorded_backtest_jobs = BacktestJobManager(
            runner=lambda symbol, start_ms, end_ms, initial_cash: {
                "symbol": symbol,
                "start_ms": start_ms,
                "end_ms": end_ms,
                "initial_cash": initial_cash,
                "result": run_backtest_from_recorded_data(
                    data_root=args.recorded_data_root,
                    symbol=symbol,
                    start_ms=start_ms,
                    end_ms=end_ms,
                    initial_cash=initial_cash,
                ).__dict__,
            },
            history_file=args.backtest_jobs_file,
            max_history_jobs=args.backtest_jobs_max_history,
            max_history_age_days=args.backtest_jobs_max_age_days,
        )
        state.on_pause = supervisor.pause_strategy
        state.on_resume = supervisor.resume_strategy
        state.on_emergency_stop = supervisor.emergency_stop

        for strategy_id in state.paused_strategies:
            supervisor.pause_strategy(strategy_id)
        if state.emergency_stop_active:
            supervisor.emergency_stop()

        state.save()
        history_store.append(telemetry.snapshot())
        server = start_control_plane_server(state, host=args.host, port=args.port)
        print(f"strategy-py: control-plane listening on {args.host}:{args.port}")

        stop_event = threading.Event()

        def _loop() -> None:
            bus = FileTopicStreamBus(args.stream_root)
            offset = 0
            while not stop_event.is_set():
                batch = consume_market_prices(bus, topic=args.market_topic, offset=offset)
                offset = batch.next_offset
                if batch.prices_by_symbol:
                    telemetry.update_market_prices(batch.prices_by_symbol)
                    signals = supervisor.run_cycle(batch.prices_by_symbol)
                    telemetry.add_signals(len(signals))
                    if args.execution_enabled and signals:
                        outcomes = execute_signals(
                            signals=signals,
                            adapter=execution_adapter,
                            risk_config=execution_risk,
                            exchange_name="SIMULATED",
                            event_publisher=publisher,
                            config=execution_cfg,
                        )
                        attempts = len(outcomes)
                        accepted = sum(1 for item in outcomes if item.accepted)
                        blocked = attempts - accepted
                        telemetry.add_execution_outcomes(attempts, accepted, blocked)
                        for signal, outcome in zip(signals, outcomes):
                            if not outcome.accepted:
                                continue
                            side = signal.get("side")
                            symbol = signal.get("symbol")
                            features = signal.get("features", {})
                            price_raw = features.get("price") if isinstance(features, dict) else None
                            if not isinstance(side, str) or not isinstance(symbol, str):
                                continue
                            if not isinstance(price_raw, (int, float)):
                                continue
                            strategy_id = signal.get("strategy_id")
                            if not isinstance(strategy_id, str):
                                strategy_id = None
                            telemetry.record_execution_fill(
                                symbol=symbol,
                                side=side,
                                quantity=float(execution_cfg.default_order_quantity),
                                price=float(price_raw),
                                strategy_id=strategy_id,
                            )
                    history_store.append(telemetry.snapshot())
                time.sleep(args.strategy_loop_interval)

        thread = None
        if not args.no_strategy_loop:
            thread = threading.Thread(target=_loop, name="strategy-supervisor-loop", daemon=True)
            thread.start()

        try:
            server.thread.join()
        except KeyboardInterrupt:
            stop_event.set()
            server.stop()
            state.save()
            if thread is not None:
                thread.join(timeout=2)
        return

    sample_events = [
        {"timestamp": 1, "price": 100.0},
        {"timestamp": 2, "price": 102.0},
        {"timestamp": 3, "price": 101.0},
    ]
    result = run_backtest(sample_events, initial_cash=1000.0)
    print(
        "strategy-py: backtest skeleton "
        f"final_cash={result.final_cash} trades={result.trades_executed} hash={result.result_hash}"
    )


if __name__ == "__main__":
    main()
