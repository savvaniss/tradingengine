from decimal import Decimal
import json
from urllib.error import URLError

import pytest

from strategy_engine.exchange import OrderRequest
from strategy_engine.exchanges_binance import BinanceApiError, BinanceCredentials, BinanceSandboxAdapter
from strategy_engine import exchanges_binance as binance_module


class _FakeResponse:
    def __init__(self, payload: dict) -> None:
        self._payload = payload
        self.status = 200

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def read(self) -> bytes:
        return json.dumps(self._payload).encode("utf-8")


def test_binance_adapter_submit_and_cancel() -> None:
    adapter = BinanceSandboxAdapter()
    ack = adapter.submit_order(
        OrderRequest(
            symbol="BTCUSDT",
            side="BUY",
            quantity=Decimal("0.01"),
            price=Decimal("50000"),
        )
    )
    assert ack.status == "ACKNOWLEDGED"

    canceled = adapter.cancel_order(ack.order_id)
    assert canceled.status == "CANCELED"


def test_binance_signed_payload_contains_signature() -> None:
    adapter = BinanceSandboxAdapter(
        credentials=BinanceCredentials(api_key="key", api_secret="secret"),
        dry_run=True,
    )
    payload = adapter.build_signed_order_payload(
        OrderRequest(
            symbol="BTCUSDT",
            side="BUY",
            quantity=Decimal("0.01"),
            price=Decimal("50000"),
        ),
        timestamp_ms=1700000000000,
    )

    assert "signature" in payload
    assert len(payload["signature"]) == 64


def test_binance_live_submit_cancel_and_status(monkeypatch) -> None:
    calls: list[tuple[str, str, str]] = []

    def fake_urlopen(req, timeout=0):  # type: ignore[no-untyped-def]
        if isinstance(req, str):
            if req.endswith("/api/v3/time"):
                return _FakeResponse({"serverTime": 1700000000000})
            raise AssertionError(f"unexpected string url call {req}")

        method = req.get_method()
        url = req.full_url
        body = ""
        if req.data is not None:
            body = req.data.decode("utf-8")
        calls.append((method, url, body))

        if method == "POST" and url.endswith("/api/v3/order"):
            return _FakeResponse({"orderId": 12345, "status": "NEW"})
        if method == "GET" and "/api/v3/order?" in url:
            return _FakeResponse({"orderId": 12345, "status": "FILLED"})
        if method == "DELETE" and "/api/v3/order?" in url:
            return _FakeResponse({"orderId": 12345, "status": "CANCELED"})
        raise AssertionError(f"unexpected call method={method} url={url}")

    monkeypatch.setattr(binance_module.urllib_request, "urlopen", fake_urlopen)

    adapter = BinanceSandboxAdapter(
        credentials=BinanceCredentials(api_key="key", api_secret="secret"),
        dry_run=False,
        timestamp_supplier=lambda: 1700000000000,
    )

    ack = adapter.submit_order(
        OrderRequest(
            symbol="BTCUSDT",
            side="BUY",
            quantity=Decimal("0.01"),
            price=Decimal("50000"),
        )
    )
    assert ack.order_id == "12345"
    assert ack.status == "ACKNOWLEDGED"

    status = adapter.get_order_status(ack.order_id)
    assert status.status == "FILLED"

    canceled = adapter.cancel_order(ack.order_id)
    assert canceled.status == "CANCELED"

    assert len(calls) == 3
    assert calls[0][0] == "POST"
    assert "signature=" in calls[0][2]
    assert calls[1][0] == "GET"
    assert "signature=" in calls[1][1]
    assert calls[2][0] == "DELETE"
    assert "signature=" in calls[2][1]


def test_binance_live_submit_retries_transient_network_error(monkeypatch) -> None:
    state = {"attempts": 0}

    def flaky_urlopen(req, timeout=0):  # type: ignore[no-untyped-def]
        if isinstance(req, str) and req.endswith("/api/v3/time"):
            return _FakeResponse({"serverTime": 1700000000000})
        state["attempts"] += 1
        if state["attempts"] == 1:
            raise URLError("temporary")
        return _FakeResponse({"orderId": 789, "status": "NEW"})

    monkeypatch.setattr(binance_module.urllib_request, "urlopen", flaky_urlopen)

    adapter = BinanceSandboxAdapter(
        credentials=BinanceCredentials(api_key="key", api_secret="secret"),
        dry_run=False,
        max_retries=1,
        timestamp_supplier=lambda: 1700000000000,
    )

    ack = adapter.submit_order(
        OrderRequest(
            symbol="ETHUSDT",
            side="BUY",
            quantity=Decimal("0.1"),
            price=Decimal("3000"),
        )
    )

    assert ack.order_id == "789"
    assert ack.status == "ACKNOWLEDGED"
    assert state["attempts"] == 2


def test_binance_live_submit_blocks_when_clock_drift_exceeds_limit(monkeypatch) -> None:
    def fake_urlopen(req, timeout=0):  # type: ignore[no-untyped-def]
        if isinstance(req, str) and req.endswith("/api/v3/time"):
            return _FakeResponse({"serverTime": 1700000020000})
        raise AssertionError("order endpoint should not be called when drift guard triggers")

    monkeypatch.setattr(binance_module.urllib_request, "urlopen", fake_urlopen)

    adapter = BinanceSandboxAdapter(
        credentials=BinanceCredentials(api_key="key", api_secret="secret"),
        dry_run=False,
        max_clock_drift_ms=1_000,
        timestamp_supplier=lambda: 1700000000000,
    )

    with pytest.raises(BinanceApiError, match="clock drift exceeds limit"):
        adapter.submit_order(
            OrderRequest(
                symbol="BTCUSDT",
                side="BUY",
                quantity=Decimal("0.01"),
                price=Decimal("50000"),
            )
        )
