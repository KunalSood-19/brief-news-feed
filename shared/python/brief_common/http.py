"""Bounded, retrying internal HTTP client with a simple circuit breaker."""
from __future__ import annotations

import random
import threading
import time
from typing import Any

import httpx

from .context import get_correlation_id, get_request_id
from .errors import AppError, DependencyUnavailable
from .logging import get_logger

logger = get_logger("brief.http")


class ServiceClient:
    def __init__(
        self,
        name: str,
        base_url: str,
        internal_token: str,
        *,
        timeout_seconds: float = 5.0,
        max_attempts: int = 2,
        failure_threshold: int = 5,
        cooldown_seconds: float = 30.0,
    ) -> None:
        self.name = name
        self.base_url = base_url.rstrip("/")
        self._token = internal_token
        self._max_attempts = max_attempts
        self._failure_threshold = failure_threshold
        self._cooldown = cooldown_seconds
        self._failures = 0
        self._open_until = 0.0
        self._lock = threading.Lock()
        self._client = httpx.Client(
            base_url=self.base_url,
            timeout=httpx.Timeout(timeout_seconds, connect=min(2.0, timeout_seconds)),
            follow_redirects=False,
        )

    def close(self) -> None:
        self._client.close()

    def _is_open(self) -> bool:
        with self._lock:
            return time.monotonic() < self._open_until

    def _record_success(self) -> None:
        with self._lock:
            self._failures = 0
            self._open_until = 0.0

    def _record_failure(self) -> None:
        with self._lock:
            self._failures += 1
            if self._failures >= self._failure_threshold:
                self._open_until = time.monotonic() + self._cooldown
                logger.warning("circuit_breaker_open", extra={"dependency": self.name})

    def _headers(self) -> dict[str, str]:
        return {
            "X-Internal-Token": self._token,
            "X-Request-ID": get_request_id(),
            "X-Correlation-ID": get_correlation_id(),
            "Accept": "application/json",
        }

    def request(
        self,
        method: str,
        path: str,
        *,
        json: Any | None = None,
        params: dict[str, Any] | None = None,
        allow_404: bool = False,
        retry_safe: bool | None = None,
    ) -> httpx.Response | None:
        if self._is_open():
            raise DependencyUnavailable(self.name)

        if retry_safe is None:
            retry_safe = method.upper() in {"GET", "HEAD", "PUT", "DELETE"}
        attempts = self._max_attempts if retry_safe else 1

        for attempt in range(1, attempts + 1):
            try:
                response = self._client.request(
                    method,
                    path,
                    json=json,
                    params=params,
                    headers=self._headers(),
                )
            except httpx.HTTPError as exc:
                self._record_failure()
                logger.warning(
                    "upstream_transport_error",
                    extra={"dependency": self.name, "path": path, "attempt": attempt},
                )
                if attempt < attempts:
                    time.sleep(min(0.25 * (2 ** (attempt - 1)) + random.random() * 0.1, 2.0))
                    continue
                raise DependencyUnavailable(self.name) from exc

            if response.status_code >= 500:
                self._record_failure()
                if attempt < attempts:
                    time.sleep(min(0.25 * (2 ** (attempt - 1)) + random.random() * 0.1, 2.0))
                    continue
                raise DependencyUnavailable(self.name)

            self._record_success()

            if response.status_code == 404 and allow_404:
                return None
            if response.status_code >= 400:
                self._raise_upstream(response)
            return response
        raise DependencyUnavailable(self.name)

    def _raise_upstream(self, response: httpx.Response) -> None:
        code = "UPSTREAM_ERROR"
        message = "An internal service rejected the request."
        details: Any | None = None
        try:
            body = response.json()
            if isinstance(body, dict) and isinstance(body.get("error"), dict):
                code = str(body["error"].get("code", code))
                message = str(body["error"].get("message", message))
                details = body["error"].get("details")
        except ValueError:
            pass
        status = response.status_code if response.status_code in {400, 401, 403, 404, 409, 422} else 502
        raise AppError(code, message, status, details)

    def get_json(self, path: str, *, params: dict[str, Any] | None = None, allow_404: bool = False) -> Any:
        response = self.request("GET", path, params=params, allow_404=allow_404)
        if response is None:
            return None
        if response.status_code == 204:
            return None
        return response.json()

    def post_json(self, path: str, payload: Any, *, retry_safe: bool = False) -> Any:
        response = self.request("POST", path, json=payload, retry_safe=retry_safe)
        if response is None or response.status_code == 204:
            return None
        return response.json()

    def put_json(self, path: str, payload: Any | None = None) -> Any:
        response = self.request("PUT", path, json=payload, retry_safe=True)
        if response is None or response.status_code == 204:
            return None
        return response.json()

    def patch_json(self, path: str, payload: Any) -> Any:
        response = self.request("PATCH", path, json=payload, retry_safe=False)
        if response is None or response.status_code == 204:
            return None
        return response.json()

    def delete(self, path: str) -> Any:
        response = self.request("DELETE", path, retry_safe=True)
        if response is None or response.status_code == 204:
            return None
        return response.json()
