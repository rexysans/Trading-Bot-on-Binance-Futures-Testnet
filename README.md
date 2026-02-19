# 🤖 Binance Futures Trading Bot

> A production-ready, async Binance USDT-M Futures trading bot for the Testnet environment, built with clean architecture principles and a rich CLI experience.

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Code Style: Black](https://img.shields.io/badge/code%20style-black-000000.svg)](https://github.com/psf/black)

---

## ✨ Features

- **Auto Precision Handling** — Silently truncates quantity and price to match Binance's `LOT_SIZE` / `PRICE_FILTER` for any symbol. Zero manual configuration required — you will never see `APIError(-1111)`.
- **Async-first** — Built on `asyncio` + `python-binance`'s `AsyncClient` for non-blocking network I/O.
- **Rich CLI** — Beautiful terminal output powered by [Rich](https://github.com/Textualize/rich) — colourful tables, styled panels, and clear spinners.
- **Pydantic Validation** — All user inputs are validated against strict schemas before any network call is made.
- **Structured JSON Logging** — Every API interaction is logged as a single-line JSON record to a rotating file, ready for ingestion by any log-management system.
- **Graceful Error Handling** — `BinanceAPIException`, `ReadTimeout`, and `ConnectionError` are all caught, logged, and rendered as informative panels.

---

## 🏗️ Architecture

```
┌──────────────────────────────────────────────────────────────────────┐
│                          main.py  (CLI)                              │
│                                                                      │
│   ┌────────────┐  parse & validate  ┌─────────────────────────────┐ │
│   │  Typer CLI │ ─────────────────► │  Pydantic (MarketOrder /   │ │
│   │  commands  │                    │           LimitOrder params) │ │
│   └────────────┘                    └────────────┬────────────────┘ │
└────────────────────────────────────────────────── │ ────────────────┘
                                                    │ asyncio.run()
┌───────────────────────────────────────────────────▼────────────────┐
│                      bot/engine.py  (FuturesBot)                   │
│                                                                     │
│  ┌─────────────────────┐    ┌──────────────────────────────────┐   │
│  │  AsyncClient (init) │    │  Rich Table / Panel renderer     │   │
│  │  testnet=True       │    │  _build_order_table()            │   │
│  └────────┬────────────┘    └──────────────────────────────────┘   │
└───────────│─────────────────────────────────────────────────────────┘
            │ awaits
┌───────────▼─────────────────────────────────────────────────────────┐
│                      bot/orders.py                                  │
│                                                                     │
│   place_market_order()         place_limit_order()                  │
│         │                              │                            │
│         └──────────────┬───────────────┘                           │
│                        │ calls                                      │
└────────────────────────│────────────────────────────────────────────┘
                         │
┌────────────────────────▼────────────────────────────────────────────┐
│                      bot/filters.py                                 │
│                                                                     │
│   fetch_symbol_filters()   →   SymbolFilters(qty_step, price_step)  │
│   adjust_order_params()    →   (truncated_qty_str, truncated_px_str)│
└─────────────────────────────────────────────────────────────────────┘
            │
            │ logs every step
┌───────────▼─────────────────┐
│      utils/logger.py        │
│                             │
│  RotatingFileHandler        │
│  _JsonFormatter             │
│  → logs/trading_bot.log     │
└─────────────────────────────┘
```

---

## 📁 Project Structure

```
trading-bot/
│
├── main.py               # CLI entry point (Typer)
│
├── bot/
│   ├── __init__.py
│   ├── engine.py         # FuturesBot — AsyncClient lifecycle + Rich rendering
│   ├── filters.py        # exchangeInfo parser + auto-precision truncation
│   └── orders.py         # place_market_order, place_limit_order
│
├── utils/
│   ├── __init__.py
│   └── logger.py         # Rotating JSON file logger
│
├── logs/                 # Auto-created at runtime
│   └── trading_bot.log
│
├── .env.example          # Credential template (copy → .env)
├── .gitignore
├── requirements.txt
└── README.md
```

---

## 🚀 Setup

### Prerequisites

- Python 3.10 or newer
- A Binance **Testnet** account at [testnet.binancefuture.com](https://testnet.binancefuture.com)

### 1. Clone & install dependencies

```bash
git clone https://github.com/yourname/trading-bot.git
cd trading-bot

python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

pip install -r requirements.txt
```

### 2. Configure credentials

```bash
cp .env.example .env
```

Edit `.env` and fill in your **Testnet** API key and secret:

```ini
BINANCE_API_KEY=your_testnet_api_key_here
BINANCE_API_SECRET=your_testnet_api_secret_here
```

> **Important:** Never use your real (live) Binance keys. The bot is hard-wired to the Futures Testnet (`testnet=True`).

---

## 📟 Usage

### Global help

```bash
python main.py --help
```

```
 Usage: trading-bot [OPTIONS] COMMAND [ARGS]...

 Binance Futures Testnet Trading Bot

╭─ Commands ─────────────────────────────────────────────────────────╮
│ market   Place a market order.                                       │
│ limit    Place a limit order.                                        │
╰─────────────────────────────────────────────────────────────────────╯
```

---

### Place a Market Order

```bash
python main.py market BTCUSDT BUY 0.001
```

**Output:**

```
→ Submitting MARKET BUY order for 0.001 BTCUSDT …

╭──────────────── ✓ Order Placed Successfully ─────────────────╮
│ Field          │ Value                                        │
├────────────────┼──────────────────────────────────────────────┤
│ Symbol         │ BTCUSDT                                      │
│ Side           │ BUY                                          │
│ Type           │ MARKET                                       │
│ Status         │ FILLED                                       │
│ Order ID       │ 3462890123                                   │
│ Filled Qty     │ 0.001                                        │
│ Avg Price      │ 43210.50                                     │
│ Time in Force  │ GTC                                          │
│ Client OID     │ x-abc123                                     │
╰──────────────────────────────────────────────────────────────╯
```

---

### Place a Limit Order

```bash
python main.py limit ETHUSDT SELL 0.05 2000.0 --time-in-force GTC
```

```bash
# With reduce-only flag
python main.py limit BTCUSDT SELL 0.001 40000 --reduce-only
```

#### Limit command options

| Option | Short | Default | Description |
|---|---|---|---|
| `--time-in-force` | `-t` | `GTC` | `GTC` / `IOC` / `FOK` |
| `--reduce-only` | — | `False` | Only reduce existing position |

---

## 📝 Logging

All API interactions are written as JSON records to `logs/trading_bot.log`:

```json
{
  "timestamp": "2026-02-19T08:51:23.412000+00:00",
  "level": "INFO",
  "logger": "bot.orders",
  "module": "orders",
  "function": "place_market_order",
  "line": 104,
  "message": "Order accepted",
  "response": {
    "symbol": "BTCUSDT",
    "orderId": 3462890123,
    "status": "FILLED",
    "executedQty": "0.001",
    ...
  }
}
```

The log rotates at **10 MB** and retains **5** backup files.

---

## 🛡️ Error Handling

| Error | Behaviour |
|---|---|
| `BinanceAPIException` | Logged + Rich error panel displayed |
| `asyncio.TimeoutError` | Wrapped into `ConnectionError`, Rich panel displayed |
| `aiohttp.ClientError` | Same as above |
| Invalid CLI arguments | Pydantic `ValidationError` → Rich panel, exit code 1 |
| Missing `.env` credentials | Rich panel with setup instructions, exit code 1 |
| Quantity below step size | `ValueError` → Rich panel, exit code 1 |

---

## 🔬 How Precision Handling Works

Binance enforces per-symbol precision rules via `exchangeInfo`:

- **`LOT_SIZE.stepSize`** — Minimum quantity increment (e.g. `0.001` for BTCUSDT).
- **`PRICE_FILTER.tickSize`** — Minimum price increment (e.g. `0.10` for BTCUSDT).

Sending a request with more decimal places than allowed triggers:

```
APIError(code=-1111): Precision is over the maximum defined.
```

`bot/filters.py` eliminates this entirely by:

1. Fetching `exchangeInfo` before each order.
2. Parsing both filter values into `Decimal` objects.
3. Truncating (not rounding) the user's input using `ROUND_DOWN` to avoid over-spending.
4. Passing string-formatted values to the Binance API — bypassing Python's float-to-string noise.

---

## 🧪 Running Tests (Integration)

Because this bot targets the live Testnet API, integration testing requires valid testnet credentials:

```bash
# Verify market order flow
python main.py market BTCUSDT BUY 0.001

# Verify limit order flow (set price far from market to keep it open)
python main.py limit BTCUSDT BUY 0.001 10000
```

Check `logs/trading_bot.log` to inspect the full API request/response audit trail.

---

## 📄 License

MIT © 2026 — Built for the Internshala Quantitative Developer Assignment.
