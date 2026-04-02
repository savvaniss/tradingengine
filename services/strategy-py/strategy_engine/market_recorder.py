from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import signal
import time
from pathlib import Path

from .market_data_recording import BinancePublicKlineClient
from .market_recorder_monitor import RecorderMetrics, start_recorder_http_server
from .market_recorder_state import load_recorder_cursor, save_recorder_cursor
from .recorded_market_data import RecordedMarketDataStore


def _parse_utc_to_ms(value: str) -> int:
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return int(dt.timestamp() * 1000)


class _GracefulStop:
    def __init__(self) -> None:
        self._stop = False

    def request_stop(self, signum: int, frame: object | None) -> None:  # noqa: ARG002
        self._stop = True

    def requested(self) -> bool:
        return self._stop


@dataclass(frozen=True)
class RecorderCycleResult:
    points_written: int
    next_start_ms: int


def record_once(
    *,
    store: RecordedMarketDataStore,
    client: BinancePublicKlineClient,
    symbol: str,
    interval: str,
    start_time_ms: int,
    request_limit: int,
    source: str,
) -> RecorderCycleResult:
    rows = client.fetch_klines(
        symbol=symbol,
        interval=interval,
        start_time_ms=start_time_ms,
        end_time_ms=None,
        limit=request_limit,
    )
    if not rows:
        return RecorderCycleResult(points_written=0, next_start_ms=start_time_ms)

    written = 0
    cursor = start_time_ms
    for row in rows:
        if row.close_time_ms < start_time_ms:
            continue
        store.append_price(
            symbol=symbol,
            timestamp_ms=row.close_time_ms,
            price=row.close_price,
            source=source,
        )
        written += 1
        cursor = max(cursor, row.close_time_ms + 1)

    return RecorderCycleResult(points_written=written, next_start_ms=cursor)


def main() -> int:
    parser = argparse.ArgumentParser(description="Continuous market data recorder")
    parser.add_argument("--data-root", type=Path, default=Path("runtime/market-data"))
    parser.add_argument("--state-file", type=Path, default=Path("runtime/market-data/recorder-state.json"))
    parser.add_argument("--symbol", default="BTCUSDT")
    parser.add_argument("--interval", default="1m")
    parser.add_argument("--source", default="binance-spot")
    parser.add_argument("--base-url", default="https://api.binance.com")
    parser.add_argument("--request-limit", type=int, default=1000)
    parser.add_argument("--poll-seconds", type=float, default=30.0)
    parser.add_argument("--health-port", type=int, default=0, help="0 disables recorder HTTP health/metrics")
    parser.add_argument(
        "--stale-threshold-seconds",
        type=float,
        default=300.0,
        help="mark recorder health degraded if no writes occur within threshold",
    )
    parser.add_argument("--retention-days", type=int, default=90)
    parser.add_argument("--retention-prune-every-cycles", type=int, default=120)
    parser.add_argument("--compact-every-cycles", type=int, default=240)
    parser.add_argument("--max-cycles", type=int, default=0, help="0 means run until signal")
    parser.add_argument(
        "--start-utc",
        default="",
        help="Optional initial cursor if state is missing, e.g. 2026-01-01T00:00:00+00:00",
    )
    args = parser.parse_args()

    store = RecordedMarketDataStore(args.data_root)
    client = BinancePublicKlineClient(base_url=args.base_url)

    cursor = load_recorder_cursor(args.state_file)
    if cursor is None:
        if args.start_utc:
            cursor = _parse_utc_to_ms(args.start_utc)
        else:
            cursor = int(time.time() * 1000) - 3_600_000

    stop = _GracefulStop()
    signal.signal(signal.SIGINT, stop.request_stop)
    signal.signal(signal.SIGTERM, stop.request_stop)

    metrics = RecorderMetrics()
    http_server = None
    if args.health_port > 0:
        http_server = start_recorder_http_server(
            port=args.health_port,
            metrics=metrics,
            is_running=lambda: not stop.requested(),
            now_epoch_s=time.time,
            stale_threshold_seconds=args.stale_threshold_seconds,
        )
        print(f"market-recorder http server listening on 127.0.0.1:{args.health_port}")

    cycles = 0
    total_written = 0

    while True:
        if stop.requested():
            break
        if args.max_cycles > 0 and cycles >= args.max_cycles:
            break

        try:
            out = record_once(
                store=store,
                client=client,
                symbol=args.symbol,
                interval=args.interval,
                start_time_ms=cursor,
                request_limit=args.request_limit,
                source=args.source,
            )
            cursor = out.next_start_ms
            save_recorder_cursor(args.state_file, cursor)
            cycles += 1
            total_written += out.points_written
            metrics.update_success(
                points_written=out.points_written,
                next_start_ms=cursor,
                now_epoch_s=time.time(),
            )

            if args.retention_days > 0 and args.retention_prune_every_cycles > 0:
                if cycles % args.retention_prune_every_cycles == 0:
                    pruned = store.prune_older_than(
                        symbol=args.symbol,
                        keep_days=args.retention_days,
                        now_epoch_s=time.time(),
                    )
                    metrics.update_maintenance(pruned_files=pruned)

            if args.compact_every_cycles > 0 and cycles % args.compact_every_cycles == 0:
                if cursor > 0:
                    day_key = datetime.fromtimestamp((cursor - 1) / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
                    dropped = store.compact_day(symbol=args.symbol, day_key=day_key)
                    metrics.update_maintenance(compacted_runs=1, dropped_points=dropped)

            print(f"recorder-cycle cycles={cycles} written={out.points_written} next_start_ms={cursor}")
        except Exception as exc:
            metrics.update_error()
            print(f"recorder-cycle error={exc}")

        if stop.requested():
            break
        time.sleep(args.poll_seconds)

    print(f"recorder-summary cycles={cycles} total_written={total_written} next_start_ms={cursor}")
    if http_server is not None:
        http_server.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())