"""
bot/filters.py
==============
Exchange-info helper that derives the correct decimal precision for a given
Binance Futures symbol and provides rounding utilities.

Why this matters
----------------
Binance enforces strict LOT_SIZE and PRICE_FILTER rules per symbol.  Sending
a quantity or price with more decimal places than allowed triggers:

    APIError(code=-1111): Precision is over the maximum defined.

This module fetches ``exchangeInfo`` once, parses the filter specs, and
exposes a :func:`adjust_order_params` helper that silently truncates both
quantity and price to compliant values before any order is dispatched.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal
from typing import Optional

from binance import AsyncClient
from utils.logger import get_logger

log = get_logger(__name__)


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SymbolFilters:
    """Precision constraints extracted from Binance ``exchangeInfo``."""

    symbol: str
    qty_step: Decimal  # LOT_SIZE stepSize  — e.g. Decimal("0.001")
    price_step: Decimal  # PRICE_FILTER tickSize — e.g. Decimal("0.10")

    @property
    def qty_precision(self) -> int:
        """Number of decimal places allowed for quantity."""
        return max(0, -self.qty_step.as_tuple().exponent)

    @property
    def price_precision(self) -> int:
        """Number of decimal places allowed for price."""
        return max(0, -self.price_step.as_tuple().exponent)


# ---------------------------------------------------------------------------
# Core helpers
# ---------------------------------------------------------------------------


def _step_to_decimal(step: str) -> Decimal:
    """
    Normalise a Binance stepSize / tickSize string to a :class:`Decimal`.

    Binance often returns values like ``"0.10000000"`` or ``"1E-8"``.
    We normalise to a canonical form so that ``as_tuple().exponent`` works.
    """
    return Decimal(step).normalize()


def _truncate(value: float, step: Decimal) -> str:
    """
    Truncate *value* to the precision implied by *step* (always ROUND_DOWN).

    Returns a *string* so that Python's float → str conversion never
    introduces floating-point noise into the payload sent to Binance.

    Parameters
    ----------
    value:
        The raw numeric value (quantity or price).
    step:
        The stepSize / tickSize as a Decimal.

    Returns
    -------
    str
        Truncated value formatted to the correct number of decimal places.
    """
    d = Decimal(str(value))
    precision = max(0, -step.as_tuple().exponent)

    if precision == 0:
        # Integer step (e.g. step == 1)
        truncated = d.quantize(Decimal("1"), rounding=ROUND_DOWN)
    else:
        quantizer = Decimal(10) ** -precision
        truncated = d.quantize(quantizer, rounding=ROUND_DOWN)

    return str(truncated)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


async def fetch_symbol_filters(client: AsyncClient, symbol: str) -> SymbolFilters:
    """
    Query Binance Futures ``exchangeInfo`` and parse precision filters.

    Parameters
    ----------
    client:
        An authenticated :class:`binance.AsyncClient` pointed at the testnet.
    symbol:
        Trading pair, e.g. ``"BTCUSDT"``.

    Returns
    -------
    SymbolFilters
        Immutable object containing the precision rules for *symbol*.

    Raises
    ------
    ValueError
        If *symbol* is not found in the exchange info.
    """
    log.info("Fetching exchangeInfo", extra={"symbol": symbol})
    info = await client.futures_exchange_info()

    for s in info["symbols"]:
        if s["symbol"] != symbol:
            continue

        qty_step: Optional[Decimal] = None
        price_step: Optional[Decimal] = None

        for f in s["filters"]:
            if f["filterType"] == "LOT_SIZE":
                qty_step = _step_to_decimal(f["stepSize"])
            elif f["filterType"] == "PRICE_FILTER":
                price_step = _step_to_decimal(f["tickSize"])

        if qty_step is None or price_step is None:
            raise ValueError(f"Could not parse LOT_SIZE / PRICE_FILTER for {symbol}.")

        filters = SymbolFilters(
            symbol=symbol,
            qty_step=qty_step,
            price_step=price_step,
        )
        log.info(
            "Filters resolved",
            extra={
                "symbol": symbol,
                "qty_step": str(qty_step),
                "price_step": str(price_step),
            },
        )
        return filters

    raise ValueError(f"Symbol '{symbol}' not found in Binance Futures exchange info.")


def adjust_order_params(
    filters: SymbolFilters,
    quantity: float,
    price: Optional[float] = None,
) -> tuple[str, Optional[str]]:
    """
    Truncate *quantity* and *price* to exchange-compliant precision.

    Parameters
    ----------
    filters:
        The :class:`SymbolFilters` for the target symbol.
    quantity:
        Raw desired quantity.
    price:
        Raw desired price (``None`` for market orders).

    Returns
    -------
    tuple[str, Optional[str]]
        ``(adjusted_qty, adjusted_price)`` — both as strings, ready to
        pass directly to Binance API calls.
    """
    adj_qty = _truncate(quantity, filters.qty_step)
    adj_price = _truncate(price, filters.price_step) if price is not None else None

    log.debug(
        "Adjusted order params",
        extra={
            "symbol": filters.symbol,
            "raw_qty": quantity,
            "adj_qty": adj_qty,
            "raw_price": price,
            "adj_price": adj_price,
        },
    )
    return adj_qty, adj_price
