# Binance Futures Testnet Bot

A CLI application for placing **MARKET** and **LIMIT** orders on **Binance
Futures Testnet (USDT-M)** using direct, signed REST API calls (built with
the `requests` library — no `python-binance` dependency).

> ⚠️ **Testnet only.** This project is hardcoded to
> `https://testnet.binancefuture.com` and is intended for an internship
> assignment / learning exercise. It is not intended for live trading.

---

## Table of Contents

- [Architecture](#architecture)
- [Setup](#setup)
- [Binance Futures Testnet Account & API Key Steps](#binance-futures-testnet-account--api-key-steps)
- [Usage](#usage)
  - [MARKET order](#market-order)
  - [LIMIT order](#limit-order)
  - [Dry-run mode](#dry-run-mode)
  - [Custom log files](#custom-log-files)
- [Validation Rules](#validation-rules)
- [Logging](#logging)
- [Error Handling](#error-handling)
- [Assumptions](#assumptions)
- [Security Notes](#security-notes)
- [Troubleshooting](#troubleshooting)

---

## Architecture

```
binance-futures-testnet-bot/
├── cli.py                  # argparse entry point ONLY — no business logic
├── bot/
│   ├── __init__.py
│   ├── client.py            # BinanceFuturesClient: signed HTTP requests + API error handling
│   ├── orders.py             # place_order(): validation → request build → API call → summaries
│   ├── validators.py         # Pure input validation functions (no I/O)
│   └── logging_config.py     # Rotating file logger + secret-redaction filter
├── logs/                    # Rotating log files (git-ignored)
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

Design principles:

- **Separation of concerns**: `cli.py` only parses arguments and wires
  dependencies together. All validation lives in `validators.py`, all HTTP
  concerns live in `client.py`, and the order-placement workflow
  (validate → build request → call API → print summaries) lives in
  `orders.py`.
- **Testability**: `BinanceFuturesClient` is injected into
  `place_order(...)`, so the order workflow can be unit tested with a
  mocked client without any network access.
- **No secrets in logs**: request parameters are sanitized before logging,
  and the logger itself has a redaction filter as a second line of
  defense (see [Security Notes](#security-notes)).

---

## Setup

**Requirements:** Python 3.10+

1. Clone or download this repository and `cd` into it:

   ```bash
   cd binance-futures-testnet-bot
   ```

2. (Recommended) Create and activate a virtual environment:

   ```bash
   python3 -m venv venv
   source venv/bin/activate      # Windows: venv\Scripts\activate
   ```

3. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

4. Create your `.env` file from the example:

   ```bash
   cp .env.example .env
   ```

   Then edit `.env` and fill in your **testnet** API key and secret:

   ```
   BINANCE_API_KEY=your_testnet_api_key_here
   BINANCE_API_SECRET=your_testnet_api_secret_here
   ```

5. Verify everything imports correctly:

   ```bash
   python3 -c "import cli"
   ```

All commands below assume you run them **from the repository root** (the
directory containing `cli.py`), so that the `bot` package resolves
correctly.

---

## Binance Futures Testnet Account & API Key Steps

1. Go to **https://testnet.binancefuture.com**.
2. Log in using a GitHub account (the testnet uses GitHub OAuth for
   authentication — no separate registration is required).
3. Once logged in, you start with a virtual USDT-M futures balance for
   testing (the site periodically resets/grants test funds).
4. Navigate to the **API Key** management page (usually linked from your
   account/profile menu on the testnet site).
5. Generate a new API key pair. You will receive:
   - An **API Key**
   - An **API Secret** (shown only once — copy it immediately)
6. Paste both values into your local `.env` file as shown in
   [Setup](#setup). Do **not** share these values or commit `.env` to
   version control.
7. (Optional) Confirm your key works by running a `--dry-run` command
   first (no network call), then a real order with a very small quantity.

> Testnet API keys and balances are periodically wiped by Binance. If
> requests start failing with authentication errors after a period of
> inactivity, regenerate your testnet API key.

---

## Usage

Run `python3 cli.py --help` at any time to see all options.

### MARKET order

```bash
python3 cli.py \
  --symbol BTCUSDT \
  --side BUY \
  --type MARKET \
  --quantity 0.01
```

### LIMIT order

LIMIT orders require `--price` and are sent with `timeInForce=GTC`:

```bash
python3 cli.py \
  --symbol BTCUSDT \
  --side SELL \
  --type LIMIT \
  --quantity 0.01 \
  --price 50000
```

### Dry-run mode

Use `--dry-run` to validate inputs and print exactly what *would* be sent,
without making any network call or placing a real order. This works even
without a `.env` file, since no API credentials are needed:

```bash
python3 cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01 --dry-run

python3 cli.py --symbol ETHUSDT --side SELL --type LIMIT --quantity 0.5 --price 3000 --dry-run
```

### Custom log files

Use `--log-file` to direct logs to a specific file, e.g. to keep MARKET and
LIMIT order logs separate:

```bash
python3 cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01 \
  --log-file logs/market_order.log

python3 cli.py --symbol BTCUSDT --side SELL --type LIMIT --quantity 0.01 --price 50000 \
  --log-file logs/limit_order.log
```

If `--log-file` is omitted, logs go to `logs/trading_bot.log` by default.

---

## Validation Rules

All inputs are validated **before** any API call is made:

| Field      | Rule                                                                 |
|------------|-----------------------------------------------------------------------|
| `symbol`   | Uppercase alphanumeric, must end in `USDT` (e.g. `BTCUSDT`)          |
| `side`     | Must be `BUY` or `SELL` (case-insensitive on input, normalized)      |
| `type`     | Must be `MARKET` or `LIMIT` (case-insensitive on input, normalized)  |
| `quantity` | Numeric, must be greater than zero                                   |
| `price`    | **Required** and > 0 for `LIMIT`; **must not** be supplied for `MARKET` |

Any validation failure prints a clear `[FAILED]` message and exits with a
non-zero status code — no request is sent to the API.

---

## Logging

Every run logs to a rotating log file (`logs/trading_bot.log` by default,
or the path given via `--log-file`), including:

- Validated order request parameters
- Outgoing request metadata (URL, sanitized parameters)
- Raw API response status and body
- All errors (validation, HTTP, API, network, malformed JSON)

Log files rotate at 1 MB, keeping up to 5 backups.

---

## Error Handling

The bot handles and clearly reports the following failure modes:

- **Invalid CLI input** — caught by `bot/validators.py` before any network
  call.
- **Missing environment variables** — checked in `cli.py` before
  constructing the HTTP client; skipped entirely in `--dry-run` mode.
- **HTTP errors / Binance API errors** — non-2xx responses are parsed for
  Binance's `code`/`msg` fields and raised as `BinanceAPIError`.
- **Timeouts / network errors** — connection failures and timeouts raise
  `BinanceNetworkError` with a descriptive message.
- **Malformed JSON responses** — if the API response body isn't valid
  JSON, a `BinanceResponseError` is raised instead of crashing with a
  raw exception.

In every case, the CLI prints a clear `[FAILED] ...` message, logs the
full error detail, and exits with status code `1`. Successful orders print
`[SUCCESS] Order placed successfully.` and exit with status code `0`.

---

## Assumptions

- Only **USDT-M** futures symbols are supported (symbol must end in
  `USDT`); COIN-M and other product types are out of scope.
- Only `MARKET` and `LIMIT` order types are implemented, matching the
  assignment scope (no `STOP`, `TAKE_PROFIT`, etc.).
- LIMIT orders always use `timeInForce=GTC` (Good-Til-Canceled), as
  specified in the requirements.
- The bot places one order per invocation; no order book / position
  management, no order cancellation, and no WebSocket streaming are
  included.
- `recvWindow` defaults to 5000 ms; system clock drift beyond that window
  will cause Binance to reject the signed request (see
  [Troubleshooting](#troubleshooting)).
- The bot assumes a testnet account with sufficient virtual balance and
  margin type/leverage already configured to Binance's defaults for a
  fresh testnet account.

---

## Security Notes

- **Secrets are never logged.** The signature is redacted before any log
  line is written (`sanitize_params` in `bot/validators.py`), and
  `bot/logging_config.py` additionally maintains a runtime registry of the
  literal API key/secret values and scrubs any occurrence of them from
  log output as a second line of defense.
- **The API secret never leaves your machine.** It is used only locally to
  compute the HMAC SHA256 signature; only the API **key** is sent as a
  request header (`X-MBX-APIKEY`), never the secret.
- `.env` is excluded via `.gitignore` — never commit real credentials.
- Only the official testnet base URL
  (`https://testnet.binancefuture.com`) is used; it is not configurable
  via CLI arguments, to avoid accidentally pointing at a production
  endpoint.
- Treat testnet API keys with the same care as production keys where
  practical — rotate them if you suspect exposure.

---

## Troubleshooting

**`Missing required environment variable(s): BINANCE_API_KEY, BINANCE_API_SECRET`**
Create a `.env` file from `.env.example` and fill in both values, or
export them in your shell. This check is skipped when using `--dry-run`.

**`Invalid symbol '...'. Symbol must be uppercase alphanumeric and end in 'USDT'`**
Use a full USDT-M symbol such as `BTCUSDT`, not a base asset like `BTC`.

**`Binance API rejected the order: ...` with code `-1021` (timestamp / recvWindow)**
Your system clock is likely out of sync with Binance's servers. Sync your
system time (e.g. `sudo ntpdate time.google.com` on Linux, or enable
automatic time sync on your OS).

**`Binance API rejected the order: ...` with code `-2015` (invalid API key / permissions)**
Double-check you generated a **testnet** key (not a production key), that
it's pasted correctly into `.env` with no extra whitespace, and that it
hasn't expired or been reset by Binance's periodic testnet resets.

**`Network error while placing order: ...` (timeout / connection error)**
Check your internet connection and firewall/proxy settings. If you're
behind a restrictive network, ensure outbound HTTPS to
`testnet.binancefuture.com` is allowed.

**`Received an unreadable response from Binance (HTTP ...)`**
This usually indicates an upstream proxy, firewall, or WAF intercepted the
request before it reached Binance (e.g. a corporate proxy or a sandboxed
network blocking the host). Confirm the host is reachable directly, e.g.
`curl -I https://testnet.binancefuture.com`.

**Quantity/price precision errors from Binance**
Binance enforces per-symbol minimum quantity/price step sizes
(`LOT_SIZE` / `PRICE_FILTER`). This bot does not auto-round to exchange
filters; if you hit a precision error, adjust `--quantity` / `--price` to
match the symbol's allowed increments (visible via the exchange info
endpoint or the testnet UI).
