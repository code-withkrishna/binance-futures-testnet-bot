#!/usr/bin/env python3
"""CLI entry point for the Binance Futures Testnet trading bot.

This module is intentionally limited to argument parsing, environment
loading, and wiring together bot.client / bot.orders / bot.logging_config.
All business logic lives in the bot package.

Examples:
    MARKET order (dry run):
        python cli.py --symbol BTCUSDT --side BUY --type MARKET \\
            --quantity 0.01 --dry-run

    LIMIT order:
        python cli.py --symbol BTCUSDT --side SELL --type LIMIT \\
            --quantity 0.01 --price 50000 \\
            --log-file logs/limit_order.log
"""

from __future__ import annotations

import argparse
import os
import sys

from dotenv import load_dotenv

from bot.client import TESTNET_BASE_URL, BinanceFuturesClient
from bot.logging_config import get_logger, register_secret
from bot.orders import place_order


def build_arg_parser() -> argparse.ArgumentParser:
    """Build and return the CLI argument parser.

    Returns:
        A configured argparse.ArgumentParser instance.
    """
    parser = argparse.ArgumentParser(
        prog="cli.py",
        description=(
            "Place MARKET or LIMIT orders on Binance Futures Testnet (USDT-M) "
            "via direct signed REST API calls."
        ),
    )
    parser.add_argument(
        "--symbol",
        required=True,
        help="Trading symbol, e.g. BTCUSDT. Must end in USDT.",
    )
    parser.add_argument(
        "--side",
        required=True,
        choices=["BUY", "SELL", "buy", "sell"],
        help="Order side: BUY or SELL.",
    )
    parser.add_argument(
        "--type",
        dest="order_type",
        required=True,
        choices=["MARKET", "LIMIT", "market", "limit"],
        help="Order type: MARKET or LIMIT.",
    )
    parser.add_argument(
        "--quantity",
        required=True,
        type=float,
        help="Order quantity, must be greater than zero.",
    )
    parser.add_argument(
        "--price",
        required=False,
        type=float,
        default=None,
        help="Order price. Required (and must be > 0) for LIMIT orders. "
        "Must NOT be supplied for MARKET orders.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate and print the request without placing an actual order.",
    )
    parser.add_argument(
        "--log-file",
        required=False,
        default=None,
        help="Path to a log file, e.g. logs/market_order.log. "
        "Defaults to logs/trading_bot.log.",
    )
    return parser


def load_credentials(logger) -> tuple[str, str]:
    """Load API credentials from environment variables (.env).

    Args:
        logger: Configured logger for error reporting.

    Returns:
        Tuple of (api_key, api_secret).

    Raises:
        SystemExit: If required environment variables are missing.
    """
    load_dotenv()

    api_key = os.getenv("BINANCE_API_KEY")
    api_secret = os.getenv("BINANCE_API_SECRET")

    missing = [
        name
        for name, value in (
            ("BINANCE_API_KEY", api_key),
            ("BINANCE_API_SECRET", api_secret),
        )
        if not value
    ]
    if missing:
        message = (
            "Missing required environment variable(s): "
            f"{', '.join(missing)}. Create a .env file (see .env.example) "
            "or export them in your shell."
        )
        logger.error(message)
        print(f"\n[FAILED] {message}\n")
        raise SystemExit(1)

    # Register the exact secret values so the logging filter can scrub
    # them from any log message, even if a bug elsewhere causes them to
    # be included in a formatted string.
    register_secret(api_key)  # type: ignore[arg-type]
    register_secret(api_secret)  # type: ignore[arg-type]

    return api_key, api_secret  # type: ignore[return-value]


def main(argv: list[str] | None = None) -> int:
    """CLI entry point.

    Args:
        argv: Optional list of CLI args (used for testing). Defaults to
            sys.argv when None.

    Returns:
        Process exit code (0 on success, 1 on failure).
    """
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    logger = get_logger(log_file=args.log_file)

    side = args.side.upper()
    order_type = args.order_type.upper()

    if args.dry_run:
        # No credentials needed for a dry run; validation + printout only.
        result = place_order(
            symbol=args.symbol,
            side=side,
            order_type=order_type,
            quantity=args.quantity,
            price=args.price,
            dry_run=True,
            logger=logger,
            client=None,
        )
        return 0 if result.success else 1

    try:
        api_key, api_secret = load_credentials(logger)
    except SystemExit as exc:
        return int(exc.code) if exc.code is not None else 1

    client = BinanceFuturesClient(
        api_key=api_key,
        api_secret=api_secret,
        logger=logger,
        base_url=TESTNET_BASE_URL,
    )

    result = place_order(
        symbol=args.symbol,
        side=side,
        order_type=order_type,
        quantity=args.quantity,
        price=args.price,
        dry_run=False,
        logger=logger,
        client=client,
    )
    return 0 if result.success else 1


if __name__ == "__main__":
    sys.exit(main())
