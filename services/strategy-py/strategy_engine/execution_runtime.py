from __future__ import annotations

from dataclasses import dataclass

from .event_bus import EventPublisher
from .exchange import ExchangeAdapter
from .execution_pipeline import ExecutionInput, ExecutionOutcome, submit_with_risk_gate
from .reconciliation_worker import ReconcileBatchOutcome, TERMINAL_STATUSES, OrderReconciliationWorker
from .risk import PreTradeRiskConfig


@dataclass(frozen=True)
class RuntimeCycleSummary:
    cycles: int
    total_polled: int
    total_emitted: int
    remaining_open_count: int


class ExecutionRuntime:
    def __init__(
        self,
        adapter: ExchangeAdapter,
        risk_config: PreTradeRiskConfig,
        event_publisher: EventPublisher | None = None,
        exchange_name: str = "SIMULATED",
    ) -> None:
        self.adapter = adapter
        self.risk_config = risk_config
        self.event_publisher = event_publisher
        self.exchange_name = exchange_name
        self.worker = OrderReconciliationWorker()

    def submit(self, values: ExecutionInput) -> ExecutionOutcome:
        out = submit_with_risk_gate(
            self.adapter,
            self.risk_config,
            values,
            exchange_name=self.exchange_name,
            event_publisher=self.event_publisher,
        )

        if out.accepted and out.order_ack is not None and out.order_ack.status not in TERMINAL_STATUSES:
            self.worker.track(
                order_id=out.order_ack.order_id,
                symbol=values.symbol,
                initial_status=out.order_ack.status,
            )
        return out

    def reconcile_once(self) -> ReconcileBatchOutcome:
        return self.worker.reconcile_once(
            self.adapter,
            exchange_name=self.exchange_name,
            event_publisher=self.event_publisher,
        )

    def reconcile_until_stable(self, max_cycles: int = 3) -> RuntimeCycleSummary:
        if max_cycles < 1:
            raise ValueError("max_cycles must be >= 1")

        total_polled = 0
        total_emitted = 0
        cycles = 0

        for _ in range(max_cycles):
            out = self.reconcile_once()
            cycles += 1
            total_polled += out.polled_count
            total_emitted += out.emitted_count

            if out.remaining_open_count == 0:
                break
            if out.emitted_count == 0:
                break

        return RuntimeCycleSummary(
            cycles=cycles,
            total_polled=total_polled,
            total_emitted=total_emitted,
            remaining_open_count=len(self.worker.tracked_order_ids()),
        )