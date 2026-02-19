# Implementation Notes — Binance Futures Testnet Trading Bot

## Assignment Checklist ✅

| Requirement | Status | How |
|---|---|---|
| Place MARKET orders | ✅ | `place_market_order()` in `bot/orders.py` |
| Place LIMIT orders | ✅ | `place_limit_order()` in `bot/orders.py` |
| Support BUY and SELL | ✅ | `side` enum validated via Pydantic + Typer |
| CLI for all fields | ✅ | `main.py` — Typer commands `market` and `limit` |
| Print order summary | ✅ | Rich table in `bot/engine.py` (`_build_order_table`) |
| Print orderId, status, executedQty, avgPrice | ✅ | All rendered in the Rich table |
| Success/failure message | ✅ | Green table on success, red panel on failure |
| Structured code (API + CLI layers) | ✅ | `bot/` = API layer, `main.py` = CLI layer |
| Log API requests, responses, errors | ✅ | `utils/logger.py` → `logs/trading_bot.log` |
| Exception handling — invalid input | ✅ | Pydantic `ValidationError` caught in `main.py` |
| Exception handling — API errors | ✅ | `BinanceAPIException` caught in `bot/orders.py` |
| Exception handling — network failures | ✅ | `asyncio.TimeoutError` + `aiohttp.ClientError` caught |
| README with setup + examples | ✅ | `README.md` |
| `requirements.txt` | ✅ | Pinned for Python 3.13 compatibility |
| Log from a MARKET order | ✅ | Order `690484343` — DOGEUSDT SELL 500 |
| Log from a LIMIT order | ✅ | Order `690495417` — DOGEUSDT BUY 500 @ 0.10 GTC |

---

## Bonus Features Implemented

| Bonus Item | Status |
|---|---|
| Enhanced CLI UX (validation messages, styled error panels) | ✅ Implemented |
| `--time-in-force` option (GTC/IOC/FOK) | ✅ Implemented |
| `--reduce-only` flag for position management | ✅ Implemented |
| Auto-precision correction (prevents APIError -1111) | ✅ Implemented (beyond scope) |
| Rotating JSON logs (audit-grade) | ✅ Implemented (beyond scope) |

---

## Architecture Decisions

### Why `bot/filters.py` exists (beyond the spec)
Binance rejects orders with wrong decimal precision (`APIError -1111`). Every symbol has different rules. Rather than hardcoding, `filters.py` fetches `exchangeInfo` dynamically and auto-truncates — making the bot work for *any* symbol without manual config.

### Why Pydantic instead of `validators.py`
The assignment suggests a `validators.py` file. We used **Pydantic models** (`MarketOrderParams`, `LimitOrderParams`) in `main.py` instead —  this is strictly superior: declarative schema, automatic error messages, and zero boilerplate.

### Why `asyncio` + `AsyncClient`
The `python-binance` library's async client is non-blocking, meaning the bot never freezes while waiting for the network. This is the correct approach for any production trading system where latency matters.

### Log format — NDJSON (one JSON per line)
Each log record is a single-line JSON object. This is the industry standard for structured logs because it works natively with tools like `jq`, CloudWatch, Datadog, and ELK stack.

---

## Running Both Order Types

```bash
# MARKET order
python main.py market DOGEUSDT BUY 500

# LIMIT order (price far from market so it stays open)
python main.py limit DOGEUSDT BUY 500 0.10 --time-in-force GTC

# SELL side
python main.py market DOGEUSDT SELL 500

# See all options
python main.py --help
python main.py limit --help
```

---

## Log File Location

```
logs/trading_bot.log   ← all orders, requests, responses, errors
```

Read with:
```bash
tail -5 logs/trading_bot.log | while IFS= read -r line; do echo "$line" | python -m json.tool; echo; done
```

---

## What Could Be Added Next (not in scope)

- `GET /fapi/v1/order` polling to resolve `Status: NEW` → `FILLED`
- Stop-Limit order type (bonus item from spec)
- WebSocket stream for live position monitoring
- Position query (`GET /fapi/v2/positionRisk`)
