"""
bot/engine.py
=============
``FuturesBot`` — the central orchestrator for all trading operations.

Responsibilities
----------------
* Owns the ``AsyncClient`` lifecycle (create → use → close).
* Routes CLI commands to the appropriate order function.
* Renders Rich output tables after each operation.
* Provides a clean ``async with FuturesBot(...) as bot:`` context-manager
  interface so resources are always released, even on exceptions.

Design notes
------------
* The class is intentionally thin — it delegates the heavy lifting to
  :mod:`bot.orders` and :mod:`bot.filters`.
* All Binance calls are ``await``-ed inside a single ``asyncio`` event loop
  managed by :func:`asyncio.run` in ``main.py``.
"""

from __future__ import annotations

import os
from typing import Any, Optional

from binance import AsyncClient
from binance.exceptions import BinanceAPIException
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich import box

from bot.orders import place_limit_order, place_market_order
from utils.logger import get_logger

log = get_logger(__name__)
console = Console()
err_console = Console(stderr=True)


# ---------------------------------------------------------------------------
# Rich rendering helpers
# ---------------------------------------------------------------------------


def _build_order_table(response: dict[str, Any]) -> Table:
    """
    Construct a :class:`rich.table.Table` summarising an order response.

    Parameters
    ----------
    response:
        Raw dict returned by a Binance Futures order endpoint.

    Returns
    -------
    rich.table.Table
        Formatted table ready for ``console.print``.
    """
    table = Table(
        title="[bold green]✓ Order Placed Successfully[/bold green]",
        box=box.ROUNDED,
        border_style="green",
        header_style="bold cyan",
        show_lines=True,
    )

    table.add_column("Field", style="bold white", no_wrap=True)
    table.add_column("Value", style="bright_yellow")

    fields: list[tuple[str, str]] = [
        ("Symbol", response.get("symbol", "—")),
        ("Side", response.get("side", "—")),
        ("Type", response.get("type", "—")),
        ("Status", response.get("status", "—")),
        ("Order ID", str(response.get("orderId", "—"))),
        ("Filled Qty", str(response.get("executedQty", "0"))),
        ("Avg Price", str(response.get("avgPrice", "0"))),
        ("Time in Force", response.get("timeInForce", "—")),
        ("Client OID", response.get("clientOrderId", "—")),
    ]

    for field, value in fields:
        table.add_row(field, value)

    return table


def _render_error(exc: Exception) -> None:
    """Print a styled error panel to *stderr* via Rich."""
    err_console.print(
        Panel(
            f"[bold red]Error:[/bold red] {exc}",
            title="[red]✗ Order Failed[/red]",
            border_style="red",
        ),
    )


# ---------------------------------------------------------------------------
# FuturesBot
# ---------------------------------------------------------------------------


class FuturesBot:
    """
    Async context-manager that encapsulates an authenticated Binance Futures
    ``AsyncClient`` and exposes high-level order methods.

    Usage
    -----
    >>> async with FuturesBot(api_key="...", api_secret="...") as bot:
    ...     await bot.market_order("BTCUSDT", "BUY", 0.001)

    Parameters
    ----------
    api_key:
        Binance Testnet API key.
    api_secret:
        Binance Testnet API secret.
    """

    def __init__(self, api_key: str, api_secret: str) -> None:
        self._api_key = api_key
        self._api_secret = api_secret
        self._client: Optional[AsyncClient] = None

    # ------------------------------------------------------------------
    # Context manager protocol
    # ------------------------------------------------------------------

    async def __aenter__(self) -> "FuturesBot":
        log.info("Initialising AsyncClient (testnet=True)")
        self._client = await AsyncClient.create(
            api_key=self._api_key,
            api_secret=self._api_secret,
            testnet=True,
        )
        log.info("AsyncClient created successfully")
        return self

    async def __aexit__(self, *_: Any) -> None:
        if self._client is not None:
            await self._client.close_connection()
            log.info("AsyncClient connection closed")

    # ------------------------------------------------------------------
    # Internal guard
    # ------------------------------------------------------------------

    @property
    def client(self) -> AsyncClient:
        """Return the active client or raise if not initialised."""
        if self._client is None:
            raise RuntimeError("FuturesBot must be used as an async context manager.")
        return self._client

    # ------------------------------------------------------------------
    # Public order methods
    # ------------------------------------------------------------------

    async def market_order(
        self,
        symbol: str,
        side: str,
        quantity: float,
        *,
        reduce_only: bool = False,
    ) -> None:
        """
        Place a market order and print a Rich result table.

        Parameters
        ----------
        symbol:
            Trading pair, e.g. ``"BTCUSDT"``.
        side:
            ``"BUY"`` or ``"SELL"``.
        quantity:
            Desired quantity (float; auto-precision-adjusted).
        reduce_only:
            Restrict the order to position reduction only.
        """
        console.print(
            f"\n[bold cyan]→ Submitting MARKET {side} order for "
            f"[white]{quantity}[/white] [white]{symbol}[/white] …[/bold cyan]"
        )
        try:
            response = await place_market_order(
                self.client, symbol, side, quantity, reduce_only=reduce_only
            )
            console.print(_build_order_table(response))
        except BinanceAPIException as exc:
            _render_error(exc)
            raise SystemExit(1) from exc
        except (ConnectionError, ValueError) as exc:
            _render_error(exc)
            raise SystemExit(1) from exc

    async def limit_order(
        self,
        symbol: str,
        side: str,
        quantity: float,
        price: float,
        *,
        time_in_force: str = "GTC",
        reduce_only: bool = False,
    ) -> None:
        """
        Place a limit order and print a Rich result table.

        Parameters
        ----------
        symbol:
            Trading pair, e.g. ``"ETHUSDT"``.
        side:
            ``"BUY"`` or ``"SELL"``.
        quantity:
            Desired quantity (float; auto-precision-adjusted).
        price:
            Limit price (float; auto-precision-adjusted).
        time_in_force:
            ``"GTC"`` (Good Till Cancel), ``"IOC"``, or ``"FOK"``.
        reduce_only:
            Restrict the order to position reduction only.
        """
        console.print(
            f"\n[bold cyan]→ Submitting LIMIT {side} order for "
            f"[white]{quantity}[/white] [white]{symbol}[/white] "
            f"@ [white]{price}[/white] …[/bold cyan]"
        )
        try:
            response = await place_limit_order(
                self.client,
                symbol,
                side,
                quantity,
                price,
                time_in_force=time_in_force,
                reduce_only=reduce_only,
            )
            console.print(_build_order_table(response))
        except BinanceAPIException as exc:
            _render_error(exc)
            raise SystemExit(1) from exc
        except (ConnectionError, ValueError) as exc:
            _render_error(exc)
            raise SystemExit(1) from exc
