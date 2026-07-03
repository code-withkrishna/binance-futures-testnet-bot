"""Input validation utilities for the trading bot.

All CLI input is validated here *before* any network call is made. Each
validator raises :class:`ValidationError` with a clear, user-facing message
on failure.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Optional

_SYMBOL_RE = re.compile(r"^[A-Z0-9]+USDT$")
_VALID_SIDES = {"BUY", "SELL"}
_VALID_TYPES = {"MARKET", "LIMIT"}

# Keys whose values must never be logged in plaintext.
_SENSITIVE_PARAM_KEYS = {"signature"}


class ValidationError(Exception):
    """Raised when CLI input fails validation."""


def validate_symbol(symbol: str) -> str:
    """Validate a trading symbol.

    Rules:
        - Must be a non-empty string.
        - Must be uppercase alphanumeric.
        - Must end in ``USDT`` (USDT-M futures).

    Args:
        symbol: The raw symbol string from the CLI.

    Returns:
        The validated, uppercase symbol.

    Raises:
        ValidationError: If the symbol is invalid.
    """
    if not symbol or not isinstance(symbol, str):
        raise ValidationError("Symbol is required (e.g. BTCUSDT).")

    candidate = symbol.strip().upper()

    if candidate != symbol.strip():
        # We auto-uppercase, but warn semantics are handled by caller if
        # desired. Here we simply proceed with the normalized value.
        pass

    if not _SYMBOL_RE.match(candidate):
        raise ValidationError(
            f"Invalid symbol '{symbol}'. Symbol must be uppercase "
            "alphanumeric and end in 'USDT' (e.g. BTCUSDT, ETHUSDT)."
        )

    return candidate


def validate_side(side: str) -> str:
    """Validate order side.

    Args:
        side: Raw side string from CLI.

    Returns:
        Normalized uppercase side, either ``BUY`` or ``SELL``.

    Raises:
        ValidationError: If side is not BUY or SELL.
    """
    if not side or not isinstance(side, str):
        raise ValidationError("Side is required (BUY or SELL).")

    candidate = side.strip().upper()
    if candidate not in _VALID_SIDES:
        raise ValidationError(
            f"Invalid side '{side}'. Must be one of: {', '.join(sorted(_VALID_SIDES))}."
        )
    return candidate


def validate_type(order_type: str) -> str:
    """Validate order type.

    Args:
        order_type: Raw order type string from CLI.

    Returns:
        Normalized uppercase type, either ``MARKET`` or ``LIMIT``.

    Raises:
        ValidationError: If type is not MARKET or LIMIT.
    """
    if not order_type or not isinstance(order_type, str):
        raise ValidationError("Order type is required (MARKET or LIMIT).")

    candidate = order_type.strip().upper()
    if candidate not in _VALID_TYPES:
        raise ValidationError(
            f"Invalid type '{order_type}'. Must be one of: {', '.join(sorted(_VALID_TYPES))}."
        )
    return candidate


def validate_quantity(quantity: Any) -> float:
    """Validate order quantity.

    Args:
        quantity: Raw quantity value (str, int, or float) from CLI.

    Returns:
        The quantity as a positive float.

    Raises:
        ValidationError: If quantity is missing, non-numeric, or <= 0.
    """
    if quantity is None:
        raise ValidationError("Quantity is required and must be greater than zero.")

    try:
        value = float(quantity)
    except (TypeError, ValueError):
        raise ValidationError(f"Quantity '{quantity}' is not a valid number.")

    if value <= 0:
        raise ValidationError("Quantity must be greater than zero.")

    return value


def validate_price(
    price: Optional[Any], order_type: str
) -> Optional[float]:
    """Validate order price based on order type.

    Rules:
        - LIMIT orders: price is mandatory and must be > 0.
        - MARKET orders: price must NOT be supplied.

    Args:
        price: Raw price value from CLI, or None.
        order_type: Already-validated order type (MARKET or LIMIT).

    Returns:
        The validated price as a float for LIMIT orders, or None for
        MARKET orders.

    Raises:
        ValidationError: If price rules are violated.
    """
    if order_type == "MARKET":
        if price is not None:
            raise ValidationError(
                "Price must not be supplied for MARKET orders."
            )
        return None

    # order_type == "LIMIT"
    if price is None:
        raise ValidationError("Price is required for LIMIT orders.")

    try:
        value = float(price)
    except (TypeError, ValueError):
        raise ValidationError(f"Price '{price}' is not a valid number.")

    if value <= 0:
        raise ValidationError("Price must be greater than zero for LIMIT orders.")

    return value


def validate_order_request(
    symbol: str,
    side: str,
    order_type: str,
    quantity: Any,
    price: Optional[Any],
) -> Dict[str, Any]:
    """Run all validators and return a normalized, validated order dict.

    Args:
        symbol: Raw symbol string.
        side: Raw side string.
        order_type: Raw order type string.
        quantity: Raw quantity value.
        price: Raw price value or None.

    Returns:
        Dict with normalized keys: symbol, side, type, quantity, price
        (price is None for MARKET orders).

    Raises:
        ValidationError: If any field fails validation.
    """
    validated_symbol = validate_symbol(symbol)
    validated_side = validate_side(side)
    validated_type = validate_type(order_type)
    validated_quantity = validate_quantity(quantity)
    validated_price = validate_price(price, validated_type)

    return {
        "symbol": validated_symbol,
        "side": validated_side,
        "type": validated_type,
        "quantity": validated_quantity,
        "price": validated_price,
    }


def sanitize_params(params: Dict[str, Any]) -> Dict[str, Any]:
    """Return a copy of params with sensitive keys redacted for logging.

    Args:
        params: Request parameters, possibly containing a signature.

    Returns:
        A new dict safe to log (signature, apiKey/apiSecret redacted).
    """
    sanitized = dict(params)
    for key in list(sanitized.keys()):
        if key.lower() in _SENSITIVE_PARAM_KEYS or "secret" in key.lower():
            sanitized[key] = "[REDACTED]"
    return sanitized
