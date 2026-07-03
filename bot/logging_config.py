"""Rotating file logger configuration for the trading bot.

This module configures a logger that writes structured log lines to a
rotating log file. It never logs secrets: callers are responsible for
passing already-sanitized data (see :func:`bot.validators.sanitize_params`
usage in bot/client.py and bot/orders.py), and this module additionally
guards against accidental leaks by scrubbing well-known sensitive keys.

Default log file: logs/trading_bot.log
A custom path can be supplied (e.g. logs/market_order.log) via the
``--log-file`` CLI argument, which is wired through :func:`get_logger`.
"""

from __future__ import annotations

import logging
import os
import re
from logging.handlers import RotatingFileHandler
from typing import Optional

_LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

# Registry of exact secret values (API key, API secret, computed
# signatures) that must never appear in log output. Populated at runtime
# via register_secret(). This targets the *values* themselves rather than
# blanket-matching key names like "api_key", which would otherwise redact
# harmless messages (e.g. "Missing environment variable BINANCE_API_KEY").
_REGISTERED_SECRETS: set[str] = set()

# Query-string style patterns such as "signature=abcdef..." or
# "apiKey=abcdef..." are redacted as an additional safety net even if the
# literal value was never explicitly registered.
_SECRET_PARAM_PATTERN = re.compile(
    r"(?i)(signature|apikey|api_key|apisecret|api_secret)=([^&\s'\"]+)"
)


def register_secret(value: str) -> None:
    """Register a literal secret value for redaction in all future logs.

    Args:
        value: The exact secret string (e.g. API key or API secret) that
            should be scrubbed from any log message that might contain it.
    """
    if value:
        _REGISTERED_SECRETS.add(value)


class SensitiveDataFilter(logging.Filter):
    """Logging filter that redacts secret values as a defense-in-depth net.

    The primary responsibility for keeping secrets out of logs lies with
    callers sanitizing structured data before logging (see
    ``bot.validators.sanitize_params``, used in bot/client.py). This filter
    additionally scrubs:
        1. Any exact registered secret value (API key/secret) found in a
           rendered log message.
        2. Any "key=value"-style pattern for known sensitive parameter
           names (signature, apiKey, apiSecret).
    """

    def filter(self, record: logging.LogRecord) -> bool:  # noqa: A003
        message = record.getMessage()
        original = message

        for secret in _REGISTERED_SECRETS:
            if secret and secret in message:
                message = message.replace(secret, "[REDACTED]")

        message = _SECRET_PARAM_PATTERN.sub(r"\1=[REDACTED]", message)

        if message != original:
            record.msg = message
            record.args = ()
        return True


def get_logger(
    name: str = "binance_futures_bot",
    log_file: Optional[str] = None,
    level: int = logging.INFO,
) -> logging.Logger:
    """Create (or fetch) a configured rotating-file logger.

    Args:
        name: Logger name. Reusing the same name returns the same
            configured logger instance without duplicate handlers.
        log_file: Path to the log file. Defaults to ``logs/trading_bot.log``
            relative to the current working directory. Parent directories
            are created automatically.
        level: Logging level, defaults to INFO.

    Returns:
        A configured :class:`logging.Logger` instance.
    """
    if log_file is None:
        log_file = os.path.join("logs", "trading_bot.log")

    log_dir = os.path.dirname(log_file) or "."
    os.makedirs(log_dir, exist_ok=True)

    logger = logging.getLogger(name)
    logger.setLevel(level)

    # Avoid attaching duplicate handlers if get_logger() is called more
    # than once (e.g. in tests or repeated CLI invocations within the
    # same process).
    target_path = os.path.abspath(log_file)
    already_configured = any(
        isinstance(h, RotatingFileHandler)
        and getattr(h, "_bot_target_path", None) == target_path
        for h in logger.handlers
    )

    if not already_configured:
        handler = RotatingFileHandler(
            log_file, maxBytes=1_000_000, backupCount=5, encoding="utf-8"
        )
        handler._bot_target_path = target_path  # type: ignore[attr-defined]
        formatter = logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT)
        handler.setFormatter(formatter)
        handler.addFilter(SensitiveDataFilter())
        logger.addHandler(handler)

    logger.propagate = False
    return logger
