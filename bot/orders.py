"""Order placement logic.

Ties together validation (bot.validators), request building, and the
signed HTTP client (bot.client) to place MARKET and LIMIT orders on
Binance Futures Testnet. Also supports a --dry-run mode that validates
and prints the request without contacting the API.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Dict, Optional

from bot.client import (
    BinanceAPIError,
    BinanceFuturesClient,
    BinanceNetworkError,
    BinanceResponseError,
)
from bot.validators import ValidationError, validate_order_request


@dataclass
class OrderResult:
    """Outcome of an order placement attempt.

    Attributes:
        success: Whether the order was placed successfully (always False
            for dry runs, since no order is actually placed).
        dry_run: Whether this was a dry-run (validation only).
        request_params: The exact parameters that were (or would be) sent.
        response: Parsed API response body, if a real order was placed.
        error: Human-readable error message, if the attempt failed.
    """

    success: bool
    dry_run: bool
    request_params: Dict[str, Any]
    response: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


def build_order_params(validated: Dict[str, Any]) -> Dict[str, Any]:
    """Build the Binance /fapi/v1/order request parameter set.

    Args:
        validated: Output of ``bot.validators.validate_order_request``.

    Returns:
        Dict of request parameters ready to be signed and sent. LIMIT
        orders include ``price`` and ``timeInForce=GTC``; MARKET orders
        include neither.
    """
    params: Dict[str, Any] = {
        "symbol": validated["symbol"],
        "side": validated["side"],
        "type": validated["type"],
        "quantity": validated["quantity"],
    }

    if validated["type"] == "LIMIT":
        params["price"] = validated["price"]
        params["timeInForce"] = "GTC"

    return params


def print_request_summary(params: Dict[str, Any], dry_run: bool) -> None:
    """Print a clean, human-readable summary of the outgoing request.

    Args:
        params: The order request parameters (unsigned).
        dry_run: Whether this is a dry-run (affects the header text).
    """
    header = "DRY RUN — Request Summary (no order will be placed)" if dry_run else "Order Request Summary"
    print("\n" + "=" * 60)
    print(header)
    print("=" * 60)
    print(f"  Symbol       : {params['symbol']}")
    print(f"  Side         : {params['side']}")
    print(f"  Type         : {params['type']}")
    print(f"  Quantity     : {params['quantity']}")
    if "price" in params:
        print(f"  Price        : {params['price']}")
    if "timeInForce" in params:
        print(f"  Time In Force: {params['timeInForce']}")
    print("=" * 60 + "\n")


def print_response_summary(response: Dict[str, Any]) -> None:
    """Print a clean, human-readable summary of the API response.

    Args:
        response: Parsed JSON body returned by Binance on success.
    """
    print("\n" + "-" * 60)
    print("Order Response Summary")
    print("-" * 60)
    print(f"  Order ID     : {response.get('orderId', 'N/A')}")
    print(f"  Status       : {response.get('status', 'N/A')}")
    print(f"  Executed Qty : {response.get('executedQty', 'N/A')}")
    if response.get("avgPrice") is not None:
        print(f"  Avg Price    : {response.get('avgPrice')}")
    print(f"  Symbol       : {response.get('symbol', 'N/A')}")
    print(f"  Side         : {response.get('side', 'N/A')}")
    print(f"  Type         : {response.get('type', 'N/A')}")
    print("-" * 60 + "\n")


def place_order(
    symbol: str,
    side: str,
    order_type: str,
    quantity: Any,
    price: Optional[Any],
    dry_run: bool,
    logger: logging.Logger,
    client: Optional[BinanceFuturesClient] = None,
) -> OrderResult:
    """Validate inputs and place (or simulate) an order.

    Args:
        symbol: Raw symbol string from CLI.
        side: Raw side string from CLI.
        order_type: Raw order type string from CLI.
        quantity: Raw quantity value from CLI.
        price: Raw price value from CLI, or None.
        dry_run: If True, validate and print the request but do not call
            the API.
        logger: Configured logger for structured logging.
        client: A BinanceFuturesClient instance. Required unless
            ``dry_run`` is True.

    Returns:
        An :class:`OrderResult` describing the outcome.
    """
    try:
        validated = validate_order_request(symbol, side, order_type, quantity, price)
    except ValidationError as exc:
        logger.error("Validation failed: %s", exc)
        print(f"\n[FAILED] Input validation error: {exc}\n")
        return OrderResult(success=False, dry_run=dry_run, request_params={}, error=str(exc))

    params = build_order_params(validated)
    logger.info("Validated order request: %s", params)
    print_request_summary(params, dry_run=dry_run)

    if dry_run:
        logger.info("Dry run enabled — order not sent to API.")
        print("[DRY RUN] Request validated successfully. No order was placed.\n")
        return OrderResult(success=True, dry_run=True, request_params=params)

    if client is None:
        message = "Internal error: no API client provided for a live order."
        logger.error(message)
        print(f"\n[FAILED] {message}\n")
        return OrderResult(success=False, dry_run=False, request_params=params, error=message)

    try:
        response = client.place_order(params)
    except BinanceAPIError as exc:
        logger.error("Order failed (API error): %s", exc)
        print(f"\n[FAILED] Binance API rejected the order: {exc.message or exc}\n")
        return OrderResult(success=False, dry_run=False, request_params=params, error=str(exc))
    except BinanceNetworkError as exc:
        logger.error("Order failed (network error): %s", exc)
        print(f"\n[FAILED] Network error while placing order: {exc}\n")
        return OrderResult(success=False, dry_run=False, request_params=params, error=str(exc))
    except BinanceResponseError as exc:
        logger.error("Order failed (malformed response): %s", exc)
        print(f"\n[FAILED] Received an unreadable response from Binance: {exc}\n")
        return OrderResult(success=False, dry_run=False, request_params=params, error=str(exc))

    logger.info("Order placed successfully: %s", response)
    print_response_summary(response)
    print("[SUCCESS] Order placed successfully.\n")
    return OrderResult(success=True, dry_run=False, request_params=params, response=response)
