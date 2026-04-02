from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from collections.abc import Callable
import hashlib
import hmac
import json
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib import request as urllib_request

from .exchange import ExchangeAdapter, OrderAck, OrderRequest


@dataclass(frozen=True)
class BinanceCredentials:
    api_key: str
    api_secret: str


@dataclass(frozen=True)
class BinanceApiError(Exception):
    message: str

    def __str__(self) -> str:
        return self.message


class BinanceSandboxAdapter(ExchangeAdapter):
    """Thin adapter scaffold for Binance testnet integration.

    For now this adapter provides deterministic local acknowledgements while exposing
    the structure where signed HTTP calls will be integrated in the next step.
    """

    def __init__(
        self,
        base_url: str = "https://testnet.binance.vision",
        credentials: BinanceCredentials | None = None,
        dry_run: bool = True,
        timeout_seconds: int = 5,
        max_retries: int = 2,
        timestamp_supplier: Callable[[], int] | None = None,
        max_clock_drift_ms: int = 1_000,
        time_sync_ttl_ms: int = 30_000,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.credentials = credentials
        self.dry_run = dry_run
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.timestamp_supplier = timestamp_supplier
        self.max_clock_drift_ms = max_clock_drift_ms
        self.time_sync_ttl_ms = time_sync_ttl_ms
        self._seq = 0
        self._order_symbol_by_id: dict[str, str] = {}
        self._time_offset_ms = 0
        self._last_time_sync_local_ms = 0

    @staticmethod
    def _sign(secret: str, query: str) -> str:
        return hmac.new(secret.encode("utf-8"), query.encode("utf-8"), hashlib.sha256).hexdigest()

    def _now_ms(self) -> int:
        if self.timestamp_supplier is not None:
            return int(self.timestamp_supplier())
        return int(time.time() * 1000)

    def _signed_params(self, params: dict[str, str], timestamp_ms: int) -> dict[str, str]:
        if self.credentials is None:
            raise ValueError("credentials are required for signed requests")

        payload = dict(params)
        payload["recvWindow"] = payload.get("recvWindow", "5000")
        payload["timestamp"] = str(timestamp_ms)
        query = urlencode(payload)
        payload["signature"] = self._sign(self.credentials.api_secret, query)
        return payload

    def _request_public_json(self, path: str) -> dict:
        url = f"{self.base_url}{path}"
        try:
            with urllib_request.urlopen(url, timeout=self.timeout_seconds) as response:  # nosec B310
                raw = response.read().decode("utf-8")
                if not raw:
                    return {}
                parsed = json.loads(raw)
                if not isinstance(parsed, dict):
                    raise BinanceApiError("unexpected non-object response from Binance")
                return parsed
        except HTTPError as exc:
            body = exc.read().decode("utf-8", errors="ignore")
            raise BinanceApiError(f"binance http error status={exc.code} body={body}") from exc
        except URLError as exc:
            raise BinanceApiError(f"binance network error: {exc}") from exc

    def sync_time(self) -> int:
        payload = self._request_public_json("/api/v3/time")
        server_time = payload.get("serverTime")
        if not isinstance(server_time, int):
            raise BinanceApiError("binance /time did not return integer serverTime")

        local_now = self._now_ms()
        self._time_offset_ms = server_time - local_now
        self._last_time_sync_local_ms = local_now
        return server_time

    def _timestamp_for_signed_request(self) -> int:
        local_now = self._now_ms()
        should_sync = (self._last_time_sync_local_ms == 0) or (
            local_now - self._last_time_sync_local_ms >= self.time_sync_ttl_ms
        )
        if should_sync:
            self.sync_time()
            local_now = self._now_ms()

        adjusted = local_now + self._time_offset_ms
        drift = abs(adjusted - local_now)
        if drift > self.max_clock_drift_ms:
            raise BinanceApiError(
                f"clock drift exceeds limit drift_ms={drift} limit_ms={self.max_clock_drift_ms}"
            )
        return adjusted

    def _request_json(self, method: str, path: str, params: dict[str, str]) -> dict:
        if self.credentials is None:
            raise ValueError("credentials are required for live API calls")

        method_upper = method.upper()
        encoded = urlencode(params)
        url = f"{self.base_url}{path}"
        data: bytes | None = None

        if method_upper in {"GET", "DELETE"}:
            url = f"{url}?{encoded}"
        else:
            data = encoded.encode("utf-8")

        req = urllib_request.Request(
            url=url,
            data=data,
            method=method_upper,
            headers={"X-MBX-APIKEY": self.credentials.api_key},
        )

        attempts = self.max_retries + 1
        last_error: Exception | None = None
        for _ in range(attempts):
            try:
                with urllib_request.urlopen(req, timeout=self.timeout_seconds) as response:  # nosec B310
                    raw = response.read().decode("utf-8")
                    if not raw:
                        return {}
                    parsed = json.loads(raw)
                    if not isinstance(parsed, dict):
                        raise BinanceApiError("unexpected non-object response from Binance")
                    return parsed
            except HTTPError as exc:
                body = exc.read().decode("utf-8", errors="ignore")
                raise BinanceApiError(f"binance http error status={exc.code} body={body}") from exc
            except URLError as exc:
                last_error = exc

        raise BinanceApiError(f"binance network error after retries: {last_error}")

    @staticmethod
    def _map_order_status(exchange_status: str) -> str:
        mapping = {
            "NEW": "ACKNOWLEDGED",
            "PARTIALLY_FILLED": "PARTIALLY_FILLED",
            "FILLED": "FILLED",
            "CANCELED": "CANCELED",
            "REJECTED": "REJECTED",
            "EXPIRED": "CANCELED",
            "EXPIRED_IN_MATCH": "CANCELED",
        }
        return mapping.get(exchange_status, "ACKNOWLEDGED")

    def build_signed_order_payload(self, request: OrderRequest, timestamp_ms: int) -> dict[str, str]:
        params = {
            "symbol": request.symbol,
            "side": request.side,
            "type": "LIMIT",
            "timeInForce": "GTC",
            "quantity": str(request.quantity),
            "price": str(request.price),
        }
        return self._signed_params(params, timestamp_ms)

    def health_check(self) -> bool:
        url = f"{self.base_url}/api/v3/ping"
        with urllib_request.urlopen(url, timeout=3) as response:  # nosec B310
            return response.status == 200

    def submit_order(self, request: OrderRequest) -> OrderAck:
        quantity = Decimal(str(request.quantity))
        price = Decimal(str(request.price))
        if quantity <= 0:
            raise ValueError("quantity must be positive")
        if price <= 0:
            raise ValueError("price must be positive")

        self._seq += 1

        if self.dry_run:
            order_id = f"binance-testnet-{self._seq}"
            self._order_symbol_by_id[order_id] = request.symbol
            return OrderAck(order_id=order_id, status="ACKNOWLEDGED")

        payload = self.build_signed_order_payload(request, timestamp_ms=self._timestamp_for_signed_request())
        response = self._request_json("POST", "/api/v3/order", payload)

        order_id = str(response.get("orderId", f"binance-testnet-{self._seq}"))
        self._order_symbol_by_id[order_id] = request.symbol
        status = self._map_order_status(str(response.get("status", "NEW")))
        return OrderAck(order_id=order_id, status=status)

    def cancel_order(self, order_id: str) -> OrderAck:
        if self.dry_run:
            return OrderAck(order_id=order_id, status="CANCELED")

        symbol = self._order_symbol_by_id.get(order_id)
        if symbol is None:
            raise ValueError("cannot cancel unknown order_id without symbol context")

        payload = self._signed_params(
            {
                "symbol": symbol,
                "orderId": order_id,
            },
            timestamp_ms=self._timestamp_for_signed_request(),
        )
        response = self._request_json("DELETE", "/api/v3/order", payload)
        status = self._map_order_status(str(response.get("status", "CANCELED")))
        return OrderAck(order_id=order_id, status=status)

    def get_order_status(self, order_id: str) -> OrderAck:
        if self.dry_run:
            return OrderAck(order_id=order_id, status="ACKNOWLEDGED")

        symbol = self._order_symbol_by_id.get(order_id)
        if symbol is None:
            raise ValueError("cannot query unknown order_id without symbol context")

        payload = self._signed_params(
            {
                "symbol": symbol,
                "orderId": order_id,
            },
            timestamp_ms=self._timestamp_for_signed_request(),
        )
        response = self._request_json("GET", "/api/v3/order", payload)
        status = self._map_order_status(str(response.get("status", "NEW")))
        return OrderAck(order_id=order_id, status=status)
