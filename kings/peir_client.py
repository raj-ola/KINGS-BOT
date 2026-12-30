"""Bounded KINGS publisher for the PEIR intake contract.

This module sends already-created KINGS signal and lifecycle envelopes. It
does not generate signals, read credentials from exchange providers, or place
orders. PEIR remains a separate service, validates the complete contract at its
authenticated boundary, and owns any configured provider execution.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import random
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping
from urllib.parse import urlsplit


MAX_REQUEST_BYTES = 64 * 1024
MAX_RESPONSE_BYTES = 256 * 1024
RETRYABLE_STATUS_CODES = frozenset({408, 429, 500, 502, 503, 504})

SIGNAL_REQUIRED_KEYS = frozenset({
    "contract_version", "source_bot", "signal_id", "event_id", "symbol",
    "side", "status", "entry_price", "stop_price", "targets",
    "observed_at", "strategy_version",
})
SIGNAL_ALLOWED_KEYS = SIGNAL_REQUIRED_KEYS | frozenset({"quantity", "notional", "metadata"})
FORBIDDEN_SIGNAL_KEYS = frozenset({
    "order", "exchange_order", "live_order", "place_order", "cancel_order",
    "modify_order", "api_key", "secret", "broker", "exchange_route",
    "account_id", "live_order_id", "credentials",
})
LIFECYCLE_REQUIRED_KEYS = frozenset({
    "contract_version", "source_bot", "snapshot_id", "observed_at", "signals",
})
EDGE_REQUIRED_KEYS = frozenset({
    "snapshot_id", "edge_id", "edge_version", "measured_at", "sample_count",
    "closed_trades", "realized_pnl", "unrealized_pnl", "win_rate",
    "max_drawdown", "profit_factor", "status", "deployment_status", "source",
})
EDGE_ALLOWED_KEYS = EDGE_REQUIRED_KEYS | frozenset({
    "strategy_ref", "git_repo", "git_ref", "git_commit", "artifact_digest",
    "period_start", "period_end", "rollback_ref", "notes",
})


class PeirClientError(Exception):
    """Base class for safe, non-secret publisher errors."""


class PeirClientConfigError(PeirClientError):
    """Publisher configuration is invalid or unavailable."""


class PeirClientPayloadError(PeirClientError):
    """The caller supplied an envelope outside the PEIR boundary."""


class PeirClientTransportError(PeirClientError):
    """The PEIR endpoint could not be reached after bounded retries."""


class PeirClientHTTPError(PeirClientError):
    """PEIR returned a non-success response."""

    def __init__(self, status: int, error_code: str, attempts: int):
        self.status = status
        self.error_code = error_code
        self.attempts = attempts
        super().__init__(f"peir.http.{status}:{error_code}")


@dataclass(frozen=True)
class PeirClientResult:
    status: int
    body: Mapping[str, Any]
    attempts: int


@dataclass(frozen=True)
class _TransportResponse:
    status: int
    body: bytes


Transport = Callable[[str, str, bytes, Mapping[str, str], float], _TransportResponse]


def _bounded_json_error(body: bytes, status: int) -> str:
    try:
        parsed = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return f"http_{status}"
    if isinstance(parsed, dict) and isinstance(parsed.get("error"), str):
        return parsed["error"][:128]
    return f"http_{status}"


def _urllib_transport(
    method: str,
    url: str,
    body: bytes,
    headers: Mapping[str, str],
    timeout: float,
) -> _TransportResponse:
    request = urllib.request.Request(
        url,
        data=body if method != "GET" else None,
        headers=dict(headers),
        method=method,
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # nosec B310
            raw = response.read(MAX_RESPONSE_BYTES + 1)
            if len(raw) > MAX_RESPONSE_BYTES:
                raise PeirClientTransportError("response.body_too_large")
            return _TransportResponse(response.status, raw)
    except urllib.error.HTTPError as exc:
        raw = exc.read(MAX_RESPONSE_BYTES + 1)
        if len(raw) > MAX_RESPONSE_BYTES:
            raise PeirClientTransportError("response.body_too_large") from exc
        return _TransportResponse(exc.code, raw)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise PeirClientTransportError(
            f"transport.{type(exc).__name__}"
        ) from exc


class PeirClient:
    """Send bounded, authenticated KINGS envelopes to PEIR."""

    def __init__(
        self,
        base_url: str,
        secret: str,
        *,
        timeout_seconds: float = 3.0,
        max_retries: int = 2,
        backoff_seconds: float = 0.1,
        jitter_seconds: float = 0.05,
        transport: Transport | None = None,
        sleeper: Callable[[float], None] = time.sleep,
        random_fn: Callable[[], float] = random.random,
    ):
        parsed = urlsplit(base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise PeirClientConfigError("base_url_invalid")
        if parsed.query or parsed.fragment or parsed.path not in {"", "/"}:
            raise PeirClientConfigError("base_url_must_be_origin_only")
        if not isinstance(secret, str) or not secret.strip() or len(secret.encode("utf-8")) < 32:
            raise PeirClientConfigError("secret_invalid")
        if timeout_seconds <= 0 or timeout_seconds > 30:
            raise PeirClientConfigError("timeout_invalid")
        if not isinstance(max_retries, int) or not 0 <= max_retries <= 3:
            raise PeirClientConfigError("retry_budget_invalid")
        if backoff_seconds < 0 or jitter_seconds < 0:
            raise PeirClientConfigError("backoff_invalid")
        self.base_url = f"{parsed.scheme}://{parsed.netloc}"
        self._secret = secret
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds
        self.jitter_seconds = jitter_seconds
        self._transport = transport or _urllib_transport
        self._sleep = sleeper
        self._random = random_fn

    @classmethod
    def from_secret_file(cls, base_url: str, secret_file: str, **kwargs):
        if not isinstance(secret_file, str) or not secret_file.strip():
            raise PeirClientConfigError("secret_file_missing")
        try:
            secret = Path(secret_file).read_text(encoding="utf-8").strip()
        except (OSError, UnicodeError) as exc:
            raise PeirClientConfigError("secret_file_unavailable") from exc
        return cls(base_url, secret, **kwargs)

    def _signature(self, method: str, target: str, timestamp: str, nonce: str, body: bytes) -> str:
        digest = hashlib.sha256(body).hexdigest()
        canonical = "\n".join((
            "peir.hmac.v2", method.upper(), target, "KINGS",
            timestamp, nonce, digest,
        )).encode("utf-8")
        return hmac.new(
            self._secret.encode("utf-8"), canonical, hashlib.sha256
        ).hexdigest()

    def _wait(self, attempt: int) -> None:
        delay = min(self.backoff_seconds * (2 ** (attempt - 1)), 2.0)
        delay += self.jitter_seconds * self._random()
        if delay:
            self._sleep(delay)

    def _request(self, method: str, target: str, body: bytes, *, idempotency_key: str) -> PeirClientResult:
        if len(body) > MAX_REQUEST_BYTES:
            raise PeirClientPayloadError("request.body_too_large")
        request_id = str(uuid.uuid4())
        url = f"{self.base_url}{target}"
        attempts = 0
        last_transport: PeirClientTransportError | None = None
        while attempts <= self.max_retries:
            attempts += 1
            timestamp = str(int(time.time()))
            nonce = str(uuid.uuid4())
            headers = {
                "Accept": "application/json",
                "Content-Type": "application/json",
                "X-PEIR-Bot": "KINGS",
                "X-PEIR-Timestamp": timestamp,
                "X-PEIR-Nonce": nonce,
                "X-PEIR-Signature": self._signature(
                    method, target, timestamp, nonce, body
                ),
                "X-Request-ID": request_id,
                "Idempotency-Key": idempotency_key,
            }
            try:
                response = self._transport(
                    method, url, body, headers, self.timeout_seconds
                )
            except PeirClientTransportError as exc:
                last_transport = exc
                if attempts > self.max_retries:
                    raise PeirClientTransportError(
                        f"transport.exhausted:{attempts}"
                    ) from exc
                self._wait(attempts)
                continue
            if response.status in RETRYABLE_STATUS_CODES and attempts <= self.max_retries:
                self._wait(attempts)
                continue
            if not 200 <= response.status < 300:
                raise PeirClientHTTPError(
                    response.status,
                    _bounded_json_error(response.body, response.status),
                    attempts,
                )
            try:
                payload = json.loads(response.body.decode("utf-8")) if response.body else {}
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise PeirClientTransportError("response.invalid_json") from exc
            if not isinstance(payload, dict):
                raise PeirClientTransportError("response.invalid_object")
            return PeirClientResult(response.status, payload, attempts)
        if last_transport is not None:
            raise PeirClientTransportError(
                f"transport.exhausted:{attempts}"
            ) from last_transport
        raise PeirClientTransportError("transport.exhausted")

    def probe(self) -> PeirClientResult:
        """Verify the PEIR origin before publishing any bot envelope."""
        return self._request(
            "GET", "/health", b"", idempotency_key="KINGS:peir-health-probe")

    @staticmethod
    def _canonical_payload(payload: Mapping[str, Any]) -> bytes:
        return json.dumps(
            payload, sort_keys=True, separators=(",", ":"),
            ensure_ascii=True, default=str,
        ).encode("utf-8")

    @staticmethod
    def _validate_signal(payload: Mapping[str, Any]) -> None:
        if not isinstance(payload, dict):
            raise PeirClientPayloadError("signal.must_be_object")
        if FORBIDDEN_SIGNAL_KEYS.intersection(payload):
            raise PeirClientPayloadError("signal.live_fields_forbidden")
        if set(payload).difference(SIGNAL_ALLOWED_KEYS):
            raise PeirClientPayloadError("signal.unknown_field")
        if SIGNAL_REQUIRED_KEYS.difference(payload):
            raise PeirClientPayloadError("signal.missing_field")
        if payload.get("source_bot") != "KINGS":
            raise PeirClientPayloadError("signal.source_identity_mismatch")
        if not isinstance(payload.get("targets"), list) or not 1 <= len(payload["targets"]) <= 8:
            raise PeirClientPayloadError("signal.targets_invalid")

    @staticmethod
    def _validate_lifecycle(payload: Mapping[str, Any]) -> None:
        if not isinstance(payload, dict):
            raise PeirClientPayloadError("lifecycle.must_be_object")
        if set(payload) != LIFECYCLE_REQUIRED_KEYS:
            raise PeirClientPayloadError("lifecycle.fields_invalid")
        if payload.get("source_bot") != "KINGS":
            raise PeirClientPayloadError("lifecycle.source_identity_mismatch")
        if not isinstance(payload.get("signals"), list) or len(payload["signals"]) > 128:
            raise PeirClientPayloadError("lifecycle.signals_invalid")

    @staticmethod
    def _validate_edge(payload: Mapping[str, Any]) -> None:
        if not isinstance(payload, dict):
            raise PeirClientPayloadError("edge.must_be_object")
        if set(payload).difference(EDGE_ALLOWED_KEYS):
            raise PeirClientPayloadError("edge.unknown_field")
        if EDGE_REQUIRED_KEYS.difference(payload):
            raise PeirClientPayloadError("edge.missing_field")
        if any(not isinstance(payload.get(key), str) or not payload[key]
               for key in ("snapshot_id", "edge_id", "edge_version", "measured_at",
                           "status", "deployment_status", "source")):
            raise PeirClientPayloadError("edge.identity_or_status_invalid")
        for key in ("sample_count", "closed_trades"):
            value = payload.get(key)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise PeirClientPayloadError("edge.count_invalid")
        if payload.get("source") != "BOT_ATTESTED":
            raise PeirClientPayloadError("edge.source_invalid")
        if payload.get("deployment_status") not in {
                "DEPLOYED", "PAPER", "NOT_DEPLOYED", "ROLLBACK_READY", "UNKNOWN"}:
            raise PeirClientPayloadError("edge.deployment_status_invalid")
        if payload.get("status") not in {"VERIFIED", "NOT_VERIFIED", "DEGRADED", "FAILED"}:
            raise PeirClientPayloadError("edge.status_invalid")

    def send_signal(self, payload: Mapping[str, Any]) -> PeirClientResult:
        self._validate_signal(payload)
        body = self._canonical_payload(payload)
        idempotency_key = hashlib.sha256(
            f"KINGS:{payload['signal_id']}".encode("utf-8")
        ).hexdigest()
        return self._request(
            "POST", "/v1/signals", body, idempotency_key=idempotency_key
        )

    def send_lifecycle(self, payload: Mapping[str, Any]) -> PeirClientResult:
        self._validate_lifecycle(payload)
        body = self._canonical_payload(payload)
        idempotency_key = hashlib.sha256(
            f"KINGS:lifecycle:{payload['snapshot_id']}".encode("utf-8")
        ).hexdigest()
        return self._request(
            "POST", "/v1/lifecycle", body, idempotency_key=idempotency_key
        )

    def send_edge_performance(self, payload: Mapping[str, Any]) -> PeirClientResult:
        """Publish one bot-attested KINGS edge snapshot to PEIR."""
        self._validate_edge(payload)
        body = self._canonical_payload(payload)
        idempotency_key = hashlib.sha256(
            f"KINGS:edge:{payload['snapshot_id']}".encode("utf-8")
        ).hexdigest()
        return self._request(
            "POST", "/v1/edge-performance", body, idempotency_key=idempotency_key
        )
