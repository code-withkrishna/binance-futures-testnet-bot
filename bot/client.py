"""Signed HTTP client for the Binance Futures (USDT-M) Testnet REST API.

This module implements request signing (HMAC SHA256) and a thin HTTP
wrapper around the ``requests`` library. It intentionally avoids the
``python-binance`` package per the assignment requirements and talks
directly to the Binance Futures Testnet REST API.

Base URL (testnet only): https://testnet.binancefuture.com
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import time
from typing import Any, Dict, Optional
from urllib.parse import urlencode

import requests

from bot.validators import sanitize_params

TESTNET_BASE_URL = "https://testnet.binancefuture.com"
ORDER_ENDPOINT = "/fapi/v1/order"

DEFAULT_TIMEOUT_SECONDS = 10
DEFAULT_RECV_WINDOW_MS = 5000


class BinanceAPIError(Exception):
    """Raised when the Binance API returns a structured error response.

    Attributes:
        status_code: HTTP status code returned by the API.
        code: Binance-specific error code (e.g. -1121), if available.
        message: Human-readable error message from Binance, if available.
    """

    def __init__(
        self,
        status_code: int,
        code: Optional[int] = None,
        message: str = "",
    ) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        super().__init__(
            f"Binance API error (HTTP {status_code}, code={code}): {message}"
        )


class BinanceNetworkError(Exception):
    """Raised for connection failures, timeouts, or DNS errors."""


class BinanceResponseError(Exception):
    """Raised when the API response body cannot be parsed as JSON."""


class BinanceFuturesClient:
    """Minimal signed REST client for Binance Futures Testnet.

    This client only implements what is needed for placing orders. It
    handles:
        - HMAC SHA256 request signing.
        - Attaching the API key header.
        - Timeout and network error handling.
        - Structured Binance API error parsing.
        - Malformed JSON response handling.

    Secrets (API key/secret, and the computed signature) are never logged.
    """

    def __init__(
        self,
        api_key: str,
        api_secret: str,
        logger: logging.Logger,
        base_url: str = TESTNET_BASE_URL,
        timeout: int = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        """Initialize the client.

        Args:
            api_key: Binance Futures Testnet API key.
            api_secret: Binance Futures Testnet API secret, used only to
                compute the HMAC SHA256 signature locally. Never sent as
                a header or logged.
            logger: A configured logger (see bot.logging_config.get_logger).
            base_url: API base URL. Defaults to the official testnet URL.
                Callers should never point this at the production URL.
            timeout: Per-request timeout in seconds.
        """
        if not api_key or not api_secret:
            raise ValueError("api_key and api_secret must both be non-empty.")

        self._api_key = api_key
        self._api_secret = api_secret
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._logger = logger
        self._session = requests.Session()

    def _sign(self, params: Dict[str, Any]) -> str:
        """Compute the HMAC SHA256 signature for a set of query params.

        Args:
            params: Ordered mapping of request parameters (excluding the
                signature itself).

        Returns:
            Hex-encoded HMAC SHA256 signature string.
        """
        query_string = urlencode(params, doseq=True)
        signature = hmac.new(
            self._api_secret.encode("utf-8"),
            query_string.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        return signature

    def _build_signed_params(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Attach timestamp, recvWindow, and signature to request params."""
        signed = dict(params)
        signed["timestamp"] = int(time.time() * 1000)
        signed.setdefault("recvWindow", DEFAULT_RECV_WINDOW_MS)
        signed["signature"] = self._sign(signed)
        return signed

    def place_order(self, order_params: Dict[str, Any]) -> Dict[str, Any]:
        """Send a signed POST request to /fapi/v1/order.

        Args:
            order_params: Order parameters such as symbol, side, type,
                quantity, price, timeInForce (unsigned, unsanitized).

        Returns:
            Parsed JSON response body from Binance on success.

        Raises:
            BinanceAPIError: If Binance returns a non-2xx response with a
                structured error body.
            BinanceNetworkError: On timeout or connection failure.
            BinanceResponseError: If the response body is not valid JSON.
        """
        url = f"{self._base_url}{ORDER_ENDPOINT}"
        signed_params = self._build_signed_params(order_params)
        headers = {"X-MBX-APIKEY": self._api_key}

        sanitized_for_log = sanitize_params(signed_params)
        self._logger.info(
            "Sending POST %s | params=%s", url, json.dumps(sanitized_for_log)
        )

        try:
            response = self._session.post(
                url,
                headers=headers,
                params=signed_params,
                timeout=self._timeout,
            )
        except requests.exceptions.Timeout as exc:
            self._logger.error("Request timed out: %s", exc)
            raise BinanceNetworkError(
                f"Request to Binance Futures Testnet timed out after {self._timeout}s."
            ) from exc
        except requests.exceptions.ConnectionError as exc:
            self._logger.error("Connection error: %s", exc)
            raise BinanceNetworkError(
                f"Could not connect to Binance Futures Testnet: {exc}"
            ) from exc
        except requests.exceptions.RequestException as exc:
            self._logger.error("Unexpected network error: %s", exc)
            raise BinanceNetworkError(f"Network error while contacting API: {exc}") from exc

        self._logger.info(
            "Received response | status=%s | body=%s",
            response.status_code,
            response.text[:2000],
        )

        try:
            body = response.json()
        except (json.JSONDecodeError, ValueError) as exc:
            self._logger.error(
                "Malformed JSON response (status=%s): %s",
                response.status_code,
                exc,
            )
            raise BinanceResponseError(
                f"Received malformed JSON from API (HTTP {response.status_code})."
            ) from exc

        if not response.ok:
            code = body.get("code") if isinstance(body, dict) else None
            message = body.get("msg", "") if isinstance(body, dict) else str(body)
            self._logger.error(
                "Binance API error | status=%s | code=%s | msg=%s",
                response.status_code,
                code,
                message,
            )
            raise BinanceAPIError(
                status_code=response.status_code, code=code, message=message
            )

        return body
