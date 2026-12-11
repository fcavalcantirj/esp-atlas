"""Reusable server-only Python ASGI adapter for the browtux HTTP decision service.

Forwards only pseudonymous metadata (site, method, pathname, HMAC client ID) to the
Go decision service. Visitor bodies, query strings, cookies, raw IPs, and auth headers
stay local. No forwarding header (X-Forwarded-For, etc.) is trusted for identity.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
import re
import sys
import time
from typing import Any, Awaitable, Callable, Mapping
from urllib.parse import quote, unquote, urlparse

try:
    import httpx
except ImportError:  # pragma: no cover - httpx is optional when custom transport is injected
    httpx = None  # type: ignore[assignment]

SITE_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")
REASON_RE = re.compile(r"^[a-z_]{1,64}$")
BYPASS_RE = re.compile(r"^[\x21-\x7e]{1,4096}$")
CORRELATION_ID_RE = re.compile(r"^[a-zA-Z0-9._-]{1,64}$")
BOUNDED_INT_RE = re.compile(r"^\d{1,6}$")
SSR_PROOF_RE = re.compile(r"^(\d{10,12})\.([a-f0-9]{64})$")

DEFAULT_TIMEOUT_MS = 1500
MAX_DECISION_BYTES = 8192
MAX_LOG_PATH_LEN = 128
INTERNAL_SSR_SKEW_SECONDS = 30
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1", "[::1]", "localhost"})


def _normalize_host(raw_host: str) -> str:
    """Return lowercase hostname without optional :port suffix (matches Node URL.hostname)."""
    cleaned = raw_host.strip().lower()
    if not cleaned:
        return "unknown"
    if cleaned.startswith("["):
        end = cleaned.find("]")
        return cleaned[: end + 1] if end != -1 else cleaned
    return cleaned.split(":", 1)[0]


def _extract_request_path(scope: Mapping[str, Any]) -> str:
    """Return the raw percent-encoded request path matching Node URL.pathname semantics."""
    raw_path = scope.get("raw_path")
    if isinstance(raw_path, (bytes, bytearray)) and raw_path:
        decoded = raw_path.decode("latin-1")
        path_only = decoded.split("?", 1)[0].split("#", 1)[0]
        if path_only.startswith("/"):
            return path_only
    fallback = str(scope.get("path") or "/")
    if not fallback.startswith("/"):
        fallback = "/" + fallback
    return quote(fallback, safe="/:@!$&'()*+,;=-._~")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def resolve_mode(raw: str | None) -> str:
    value = (raw or "").strip()
    if value in ("", "observe"):
        return "observe"
    if value == "enforce":
        return "enforce"
    raise ValueError("Invalid BROWTUX_MODE")


def resolve_timeout_ms(raw: str | None) -> int:
    value = (raw or "").strip()
    if value == "":
        return DEFAULT_TIMEOUT_MS
    if not re.fullmatch(r"\d+", value):
        raise ValueError("Invalid BROWTUX_TIMEOUT_MS")
    parsed = int(value, 10)
    if parsed < 100 or parsed > 5000:
        raise ValueError("Invalid BROWTUX_TIMEOUT_MS")
    return parsed


def sanitize_correlation_id(raw: str | None) -> str | None:
    if not isinstance(raw, str):
        return None
    trimmed = raw.strip()
    return trimmed if CORRELATION_ID_RE.fullmatch(trimmed) else None


def parse_bounded_int(raw: str | None, maximum: int) -> int | None:
    if not isinstance(raw, str):
        return None
    trimmed = raw.strip()
    if not BOUNDED_INT_RE.fullmatch(trimmed):
        return None
    value = int(trimmed, 10)
    return value if 0 <= value <= maximum else None


def client_id(key: str, site: str, identity: str) -> str:
    msg = f"browtux-client-v1\n{site}\n{identity}".encode("utf-8")
    return hmac.new(key.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def create_internal_ssr_proof(
    *,
    key: str,
    site: str,
    host: str,
    method: str,
    path: str,
    now_epoch: int | None = None,
) -> str:
    ts = int(time.time()) if now_epoch is None else int(now_epoch)
    normalized_host = host.strip().lower()
    normalized_method = method.strip().upper()
    payload = f"browtux-internal-ssr-v1\n{site}\n{normalized_host}\n{normalized_method}\n{path}\n{ts}".encode("utf-8")
    sig = hmac.new(key.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    return f"{ts}.{sig}"


def verify_internal_ssr_proof(
    header_value: str | None,
    *,
    key: str,
    site: str,
    expected_host: str,
    actual_host: str,
    method: str,
    path: str,
    now_epoch: int | None = None,
) -> bool:
    if not header_value or not key or len(key) < 32 or not SITE_RE.fullmatch(site):
        return False
    normalized_expected = expected_host.strip().lower()
    normalized_actual = actual_host.strip().lower()
    if not normalized_expected or normalized_actual != normalized_expected:
        return False
    normalized_method = method.strip().upper()
    if normalized_method not in ("GET", "HEAD"):
        return False
    match = SSR_PROOF_RE.fullmatch(header_value.strip())
    if not match:
        return False
    ts = int(match.group(1), 10)
    provided_sig = match.group(2)
    now = int(time.time()) if now_epoch is None else int(now_epoch)
    if abs(now - ts) > INTERNAL_SSR_SKEW_SECONDS:
        return False
    expected = create_internal_ssr_proof(
        key=key,
        site=site,
        host=normalized_expected,
        method=normalized_method,
        path=path,
        now_epoch=ts,
    ).split(".", 1)[1]
    return hmac.compare_digest(provided_sig, expected)


def _unavailable_decision(mode: str) -> dict[str, Any]:
    fail_closed = mode != "observe"
    return {
        "mode": "observe" if mode == "observe" else "enforce",
        "action": "unavailable" if fail_closed else "allow",
        "would_block": False,
        "status": 503 if fail_closed else 200,
        "reasons": ["decision_unavailable"],
        "stats": {"requests": 0, "distinct_paths": 0},
        "retry_after": 1 if fail_closed else 0,
    }


def _validate_decision(raw: Any, expected_mode: str) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("Invalid decision")
    if raw.get("mode") != expected_mode:
        raise ValueError("Invalid decision")
    action = raw.get("action")
    if action not in ("allow", "block", "unavailable"):
        raise ValueError("Invalid decision")
    would_block = raw.get("would_block")
    if not isinstance(would_block, bool):
        raise ValueError("Invalid decision")
    reasons = raw.get("reasons")
    if (
        not isinstance(reasons, list)
        or len(reasons) > 16
        or not all(isinstance(r, str) and REASON_RE.fullmatch(r) for r in reasons)
    ):
        raise ValueError("Invalid decision")
    stats = raw.get("stats")
    if not isinstance(stats, dict):
        raise ValueError("Invalid decision")
    reqs = stats.get("requests")
    distinct = stats.get("distinct_paths")
    if (
        isinstance(reqs, bool)
        or not isinstance(reqs, int)
        or reqs < 0
        or reqs > 4096
        or isinstance(distinct, bool)
        or not isinstance(distinct, int)
        or distinct < 0
        or distinct > reqs
    ):
        raise ValueError("Invalid decision")
    retry_after = raw.get("retry_after", 0)
    if retry_after is None:
        retry_after = 0
    if isinstance(retry_after, bool) or not isinstance(retry_after, int) or retry_after < 0 or retry_after > 86400:
        raise ValueError("Invalid decision")
    status = raw.get("status")
    if isinstance(status, bool) or not isinstance(status, int):
        raise ValueError("Invalid decision")
    if action == "allow" and status != 200:
        raise ValueError("Invalid decision")
    if action == "block" and (not would_block or status not in (403, 429)):
        raise ValueError("Invalid decision")
    if action == "unavailable" and status != 503:
        raise ValueError("Invalid decision")
    if expected_mode == "observe" and action != "allow":
        raise ValueError("Invalid decision")
    return {
        "mode": expected_mode,
        "action": action,
        "would_block": would_block,
        "status": status,
        "reasons": list(reasons),
        "stats": {"requests": reqs, "distinct_paths": distinct},
        "retry_after": retry_after,
    }


def _default_log(record: dict[str, Any]) -> None:
    try:
        sys.stdout.write(json.dumps(record, separators=(",", ":")) + "\n")
        sys.stdout.flush()
    except Exception:
        pass


TransportCallable = Callable[[str, dict[str, str], bytes, float], Awaitable[tuple[int, Mapping[str, str], bytes]]]


class BrowtuxGuard:
    """Server-only async browtux decision client for Python ASGI runtimes."""

    def __init__(
        self,
        env: Mapping[str, str] | None = None,
        *,
        transport: TransportCallable | None = None,
        log: Callable[[dict[str, Any]], None] | None = None,
        now_fn: Callable[[], int] | None = None,
    ) -> None:
        source = os.environ if env is None else env
        self._log = _default_log if log is None else log
        self._transport = transport
        self._now_fn = (lambda: int(time.time())) if now_fn is None else now_fn
        self._site_label = (source.get("BROWTUX_SITE") or "").strip() or "unconfigured"
        self._expected_ssr_host = (source.get("VERCEL_URL") or "").strip().lower()
        self._client: Any = None
        self._config_error = False
        self._endpoint = ""
        self._endpoint_origin = ""
        self._endpoint_path = ""
        self._site = ""
        self._key = ""
        self._timeout_s = DEFAULT_TIMEOUT_MS / 1000.0
        self._bypass: str | None = None

        try:
            self._mode = resolve_mode(source.get("BROWTUX_MODE"))
        except ValueError:
            self._mode = "invalid"
            self._config_error = True
            return

        try:
            endpoint = (source.get("BROWTUX_ENDPOINT") or "").strip()
            site = (source.get("BROWTUX_SITE") or "").strip()
            key = source.get("BROWTUX_KEY") or ""
            timeout_ms = resolve_timeout_ms(source.get("BROWTUX_TIMEOUT_MS"))
            bypass_raw = (source.get("BROWTUX_VERCEL_BYPASS") or "").strip()
            allow_loopback = source.get("BROWTUX_ALLOW_LOOPBACK_HTTP") == "1"

            parsed = urlparse(endpoint)
            host = (parsed.hostname or "").lower()
            is_local = host in LOOPBACK_HOSTS
            if (
                not parsed.netloc
                or (parsed.scheme != "https" and not (allow_loopback and is_local and parsed.scheme == "http"))
                or parsed.username is not None
                or parsed.password is not None
                or parsed.query
                or parsed.fragment
                or not SITE_RE.fullmatch(site)
                or len(key) < 32
                or (bypass_raw != "" and not BYPASS_RE.fullmatch(bypass_raw))
            ):
                raise ValueError("Invalid web protection configuration")

            self._endpoint = endpoint
            self._endpoint_origin = f"{parsed.scheme}://{parsed.netloc}".lower()
            self._endpoint_path = parsed.path or "/"
            self._site = site
            self._key = key
            self._timeout_s = timeout_ms / 1000.0
            self._bypass = bypass_raw or None
        except ValueError:
            self._config_error = True

    def _get_http_client(self) -> Any:
        if self._client is None:
            if httpx is None:
                raise RuntimeError("httpx unavailable")
            limits = httpx.Limits(max_keepalive_connections=16, max_connections=32, keepalive_expiry=60.0)
            self._client = httpx.AsyncClient(
                follow_redirects=False,
                limits=limits,
                timeout=self._timeout_s,
            )
        return self._client

    def _emit_decision(
        self,
        *,
        method: str,
        path: str,
        host: str,
        decision: dict[str, Any],
        guard_ms: int,
        store_ms: int | None,
        store_ops: int | None,
        correlation_id: str | None,
        config_error: bool = False,
    ) -> None:
        try:
            record: dict[str, Any] = {
                "event": "browtux_decision",
                "ts": _utc_now_iso(),
                "site": self._site_label,
                "mode": self._mode,
                "action": decision["action"],
                "would_block": decision["would_block"],
                "status": decision["status"],
                "reasons": decision["reasons"],
                "requests": decision["stats"]["requests"],
                "distinct_paths": decision["stats"]["distinct_paths"],
                "method": method,
                "path": path[:MAX_LOG_PATH_LEN],
                "host": host.lower(),
                "guard_ms": guard_ms,
                "guard_layer": "asgi",
            }
            if store_ms is not None:
                record["store_ms"] = store_ms
            if store_ops is not None:
                record["store_ops"] = store_ops
            if config_error:
                record["config_error"] = True
            if correlation_id:
                record["correlation_id"] = correlation_id
            self._log(record)
        except Exception:
            pass

    def _emit_internal_ssr(self, *, method: str, path: str, host: str, correlation_id: str | None) -> None:
        try:
            record: dict[str, Any] = {
                "event": "browtux_internal_ssr_verified",
                "ts": _utc_now_iso(),
                "site": self._site_label,
                "method": method,
                "path": path[:MAX_LOG_PATH_LEN],
                "host": host.lower(),
                "guard_layer": "asgi",
            }
            if correlation_id:
                record["correlation_id"] = correlation_id
            self._log(record)
        except Exception:
            pass

    async def inspect(
        self,
        *,
        method: str,
        path: str,
        host: str,
        scheme: str,
        headers: Mapping[str, str],
    ) -> tuple[dict[str, Any], tuple[int, dict[str, str], bytes] | None]:
        """Inspect one HTTP request. Returns (decision, optional_block_response)."""
        normalized_headers = {k.lower(): v for k, v in headers.items()}
        correlation_id = sanitize_correlation_id(normalized_headers.get("x-browtux-correlation-id"))
        raw_host = host.strip().lower()
        clean_host = _normalize_host(raw_host)

        # Verify cryptographic internal SSR self-fetch proof before spending a redundant guard/store call.
        # Forged, expired, wrong-host, or non-GET/HEAD headers are ignored and go through normal inspection.
        if not self._config_error and self._expected_ssr_host:
            ssr_header = normalized_headers.get("x-browtux-internal-ssr")
            if verify_internal_ssr_proof(
                ssr_header,
                key=self._key,
                site=self._site,
                expected_host=self._expected_ssr_host,
                actual_host=clean_host,
                method=method,
                path=path,
                now_epoch=self._now_fn(),
            ):
                self._emit_internal_ssr(method=method, path=path, host=clean_host, correlation_id=correlation_id)
                decision = {
                    "mode": self._mode,
                    "action": "allow",
                    "would_block": False,
                    "status": 200,
                    "reasons": ["internal_ssr_verified"],
                    "stats": {"requests": 0, "distinct_paths": 0},
                    "retry_after": 0,
                }
                return decision, None

        if self._config_error:
            decision = _unavailable_decision(self._mode)
            self._emit_decision(
                method=method,
                path=path,
                host=clean_host,
                decision=decision,
                guard_ms=0,
                store_ms=None,
                store_ops=None,
                correlation_id=correlation_id,
                config_error=True,
            )
            return decision, _block_response(decision)

        started = time.perf_counter()
        store_ms: int | None = None
        store_ops: int | None = None
        try:
            req_origin = f"{scheme}://{raw_host}".lower()
            if req_origin == self._endpoint_origin and path == self._endpoint_path:
                raise ValueError("Recursive decision request")

            # Platform-trusted IP only (Vercel sets x-real-ip); never trust X-Forwarded-For.
            identity = (normalized_headers.get("x-real-ip") or "").strip()
            if not identity or len(identity) > 512:
                raise ValueError("Identity unavailable")

            req_headers = {
                "authorization": f"Bearer {self._key}",
                "content-type": "application/json",
            }
            if self._bypass is not None:
                req_headers["x-vercel-protection-bypass"] = self._bypass
            payload = json.dumps(
                {
                    "site": self._site,
                    "client": client_id(self._key, self._site, identity),
                    "method": method,
                    "path": path,
                },
                separators=(",", ":"),
            ).encode("utf-8")

            if self._transport is not None:
                status_code, resp_headers, raw_body = await self._transport(
                    self._endpoint, req_headers, payload, self._timeout_s
                )
            else:
                client = self._get_http_client()
                async with client.stream(
                    "POST",
                    self._endpoint,
                    headers=req_headers,
                    content=payload,
                    timeout=self._timeout_s,
                ) as resp:
                    status_code = resp.status_code
                    resp_headers = resp.headers
                    chunks: list[bytes] = []
                    total = 0
                    async for chunk in resp.aiter_bytes():
                        total += len(chunk)
                        if total > MAX_DECISION_BYTES:
                            raise ValueError("Oversized decision")
                        chunks.append(chunk)
                    raw_body = b"".join(chunks)

            if status_code != 200 or len(raw_body) > MAX_DECISION_BYTES:
                raise ValueError("Decision unavailable")
            lower_resp_headers = {k.lower(): v for k, v in resp_headers.items()}
            store_ms = parse_bounded_int(lower_resp_headers.get("x-browtux-store-ms"), 60000)
            store_ops = parse_bounded_int(lower_resp_headers.get("x-browtux-store-ops"), 16)
            decision = _validate_decision(json.loads(raw_body.decode("utf-8")), self._mode)
        except Exception:
            decision = _unavailable_decision(self._mode)
            store_ms = None
            store_ops = None

        guard_ms = max(0, round((time.perf_counter() - started) * 1000))
        self._emit_decision(
            method=method,
            path=path,
            host=clean_host,
            decision=decision,
            guard_ms=guard_ms,
            store_ms=store_ms,
            store_ops=store_ops,
            correlation_id=correlation_id,
        )
        return decision, _block_response(decision)


def _block_response(decision: dict[str, Any]) -> tuple[int, dict[str, str], bytes] | None:
    if decision["action"] == "allow":
        return None
    headers = {
        "content-type": "application/json",
        "cache-control": "no-store",
    }
    if decision.get("retry_after"):
        headers["retry-after"] = str(decision["retry_after"])
    return int(decision["status"]), headers, b'{"error":"request_not_accepted"}'


_READ_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
_BAD_ESCAPE = re.compile(r"%(?![0-9A-Fa-f]{2})")


def is_state_changing_request(method: str, path: str) -> bool:
    """Whether this request may reach the decision service (2026-12-11): any method but GET/HEAD/OPTIONS, and every
    /api/newsletter* request after percent-decoding and lowercasing (an undecodable path is never guessed safe).
    A check costs the decision service's Redis one EVAL plus every redis.call inside it (Upstash billing), about
    eleven commands; guarding every read in observe mode spent a shared free store in days. Mirrors
    lib/browtux.ts isStateChangingRequest."""
    if str(method or "").strip().upper() not in _READ_METHODS:
        return True
    raw = str(path or "")
    if _BAD_ESCAPE.search(raw):                    # decodeURIComponent throws on these: never guessed safe
        return True
    try:
        decoded = unquote(raw, errors="strict").lower()
    except UnicodeDecodeError:
        return True
    return decoded == "/api/newsletter" or decoded.startswith("/api/newsletter/")


class BrowtuxASGIMiddleware:
    """ASGI wrapper that enforces browtux decisions before the inner application runs. Only state-changing requests
    are inspected (is_state_changing_request): a read of the public API never calls the decision service."""

    def __init__(self, app: Any, guard: BrowtuxGuard | None = None) -> None:
        self._app = app
        self._guard = BrowtuxGuard() if guard is None else guard

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self._app(scope, receive, send)
            return

        headers: dict[str, str] = {}
        for raw_name, raw_value in scope.get("headers") or ():
            name = raw_name.decode("latin-1").lower()
            if name not in headers:
                headers[name] = raw_value.decode("latin-1")

        host = headers.get("host") or (scope.get("server")[0] if scope.get("server") else "unknown")
        scheme = str(scope.get("scheme") or "https")
        method = str(scope.get("method") or "GET").upper()
        path = _extract_request_path(scope)
        if not is_state_changing_request(method, path):
            await self._app(scope, receive, send)
            return

        _, blocked = await self._guard.inspect(
            method=method,
            path=path,
            host=host,
            scheme=scheme,
            headers=headers,
        )
        if blocked is not None:
            status, resp_headers, body = blocked
            raw_headers = [(k.encode("latin-1"), v.encode("latin-1")) for k, v in resp_headers.items()]
            await send({"type": "http.response.start", "status": status, "headers": raw_headers})
            await send({"type": "http.response.body", "body": body})
            return

        await self._app(scope, receive, send)
