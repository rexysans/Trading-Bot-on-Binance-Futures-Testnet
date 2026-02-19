"""
bot/orders.py
=============
High-level order placement functions for Binance USDT-M Futures (Testnet).

Each function:
  1. Fetches exchange precision filters via :mod:`bot.filters`.
  2. Truncates quantity / price to compliant values (no more -1111 errors).
  3. Dispatches the order through the ``AsyncClient``.
  4. Logs the full raw API response as structured JSON.
  5. Returns the raw response dict for the caller to render.

Error handling strategy
-----------------------
``BinanceAPIException``  →  logged + re-raised so the CLI can display a
                            rich error panel.
``asyncio.TimeoutError`` /
``aiohttp.ClientError``  →  wrapped into a ``ConnectionError`` with a
                            descriptive message.
"""

from __future__ import annotations

import asyncio
from typing import Any

import aiohttp
from binance import AsyncClient
from binance.exceptions import BinanceAPIException

from bot.filters import SymbolFilters, adjust_order_params, fetch_symbol_filters
from utils.logger import get_logger

log = get_logger(__name__)


# ---------------------------------------------------------------------------
# Internal dispatch helper
# ---------------------------------------------------------------------------


async def _send_order(
    client: AsyncClient,
    symbol: str,
    side: str,
    order_type: str,
    quantity: str,
    *,
    price: str | None = None,
    time_in_force: str | None = None,
    reduce_only: bool = False,
) -> dict[str, Any]:
    """
    Build and send a Futures order, returning the raw API response.

    All parameters except *client* and *reduce_only* are strings because
    Binance expects pre-formatted decimals — see :mod:`bot.filters`.
    """
    params: dict[str, Any] = {
        "symbol": symbol,
        "side": side,
        "type": order_type,
        "quantity": quantity,
        "reduceOnly": str(reduce_only).upper(),
    }

    if price is not None:
        params["price"] = price
    if time_in_force is not None:
        params["timeInForce"] = time_in_force

    log.info("Dispatching order", extra={"params": params})

    try:
        response: dict[str, Any] = await client.futures_create_order(**params)
    except BinanceAPIException as exc:
        log.error(
            "BinanceAPIException",
            extra={"code": exc.code, "api_message": exc.message, "params": params},
        )
        raise
    except (asyncio.TimeoutError, aiohttp.ClientError) as exc:
        log.error("Network error during order dispatch", extra={"error": str(exc)})
        raise ConnectionError(f"Network error while placing order: {exc}") from exc

    log.info("Order accepted", extra={"response": response})
    return response


# ---------------------------------------------------------------------------
# Public order functions
# ---------------------------------------------------------------------------


async def place_market_order(
    client: AsyncClient,
    symbol: str,
    side: str,
    quantity: float,
    *,
    reduce_only: bool = False,
) -> dict[str, Any]:
    """
    Place a **market** order on Binance USDT-M Futures.

    The function auto-fetches the LOT_SIZE filter and truncates *quantity*
    before dispatching so the request never fails with precision errors.

    Parameters
    ----------
    client:
        Authenticated ``AsyncClient`` (testnet).
    symbol:
        Trading pair, e.g. ``"BTCUSDT"``.
    side:
        ``"BUY"`` or ``"SELL"``.
    quantity:
        Desired contract quantity (float; will be precision-adjusted).
    reduce_only:
        If ``True``, the order can only reduce an existing position.

    Returns
    -------
    dict[str, Any]
        Raw Binance API response payload.

    Raises
    ------
    BinanceAPIException
        On any exchange-level rejection.
    ConnectionError
        On network / timeout failures.
    """
    filters: SymbolFilters = await fetch_symbol_filters(client, symbol)
    adj_qty, _ = adjust_order_params(filters, quantity)

    log.info(
        "Placing MARKET order",
        extra={
            "symbol": symbol,
            "side": side,
            "quantity": adj_qty,
            "reduce_only": reduce_only,
        },
    )

    return await _send_order(
        client,
        symbol,
        side,
        "MARKET",
        adj_qty,
        reduce_only=reduce_only,
    )


async def place_limit_order(
    client: AsyncClient,
    symbol: str,
    side: str,
    quantity: float,
    price: float,
    *,
    time_in_force: str = "GTC",
    reduce_only: bool = False,
) -> dict[str, Any]:
    """
    Place a **limit** order on Binance USDT-M Futures.

    Both *quantity* and *price* are auto-truncated to the exchange-mandated
    precision before the request is sent.

    Parameters
    ----------
    client:
        Authenticated ``AsyncClient`` (testnet).
    symbol:
        Trading pair, e.g. ``"ETHUSDT"``.
    side:
        ``"BUY"`` or ``"SELL"``.
    quantity:
        Desired contract quantity (float; will be precision-adjusted).
    price:
        Desired limit price (float; will be precision-adjusted).
    time_in_force:
        ``"GTC"`` (default), ``"IOC"``, or ``"FOK"``.
    reduce_only:
        If ``True``, the order can only reduce an existing position.

    Returns
    -------
    dict[str, Any]
        Raw Binance API response payload.

    Raises
    ------
    BinanceAPIException
        On any exchange-level rejection.
    ConnectionError
        On network / timeout failures.
    ValueError
        If the post-adjustment quantity is zero.
    """
    filters: SymbolFilters = await fetch_symbol_filters(client, symbol)
    adj_qty, adj_price = adjust_order_params(filters, quantity, price)

    if float(adj_qty) == 0:
        raise ValueError(
            f"Quantity {quantity} is below the minimum step size "
            f"({filters.qty_step}) for {symbol}."
        )

    log.info(
        "Placing LIMIT order",
        extra={
            "symbol": symbol,
            "side": side,
            "quantity": adj_qty,
            "price": adj_price,
            "time_in_force": time_in_force,
            "reduce_only": reduce_only,
        },
    )

    return await _send_order(
        client,
        symbol,
        side,
        "LIMIT",
        adj_qty,
        price=adj_price,
        time_in_force=time_in_force,
        reduce_only=reduce_only,
    )
