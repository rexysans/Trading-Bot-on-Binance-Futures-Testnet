"""
main.py
=======
Command-line entry point for the Binance Futures Trading Bot.

CLI Design
----------
Uses **Typer** for ergonomic argument parsing with automatic ``--help``
generation, and **Pydantic** for runtime validation of user inputs before
any network call is made.

Commands
--------
market
    Place a market order.

limit
    Place a limit order.

Example
-------
::

    python main.py market BTCUSDT BUY 0.001

    python main.py limit ETHUSDT SELL 0.05 2000.0 --time-in-force IOC
"""

from __future__ import annotations

import asyncio
import os
import sys
from enum import Enum
from typing import Annotated, Optional

import typer
from dotenv import load_dotenv
from pydantic import BaseModel, Field, field_validator, model_validator
from rich.console import Console
from rich.panel import Panel

from bot.engine import FuturesBot
from utils.logger import get_logger

# ---------------------------------------------------------------------------
# Bootstrap
# ---------------------------------------------------------------------------

load_dotenv()  # Reads .env from the current working directory.

log = get_logger("main")
console = Console()

err_console = Console(stderr=True)

app = typer.Typer(
    name="trading-bot",
    help=(
        "Binance Futures Testnet Trading Bot\n\n"
        "A production-ready CLI for placing USDT-M Futures orders with "
        "automatic precision handling."
    ),
    add_completion=False,
    pretty_exceptions_show_locals=False,  # Avoid leaking secrets in tracebacks.
)


# ---------------------------------------------------------------------------
# Enums — validated at parse time by Typer
# ---------------------------------------------------------------------------


class Side(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class TimeInForce(str, Enum):
    GTC = "GTC"
    IOC = "IOC"
    FOK = "FOK"


# ---------------------------------------------------------------------------
# Pydantic models — validated at runtime before hitting the network
# ---------------------------------------------------------------------------


class MarketOrderParams(BaseModel):
    """Validation schema for a market order."""

    symbol: str = Field(..., min_length=3, max_length=20)
    side: str
    quantity: float = Field(..., gt=0)

    @field_validator("symbol")
    @classmethod
    def symbol_to_upper(cls, v: str) -> str:
        return v.strip().upper()

    @field_validator("side")
    @classmethod
    def side_to_upper(cls, v: str) -> str:
        upper = v.strip().upper()
        if upper not in {"BUY", "SELL"}:
            raise ValueError("side must be 'BUY' or 'SELL'")
        return upper


class LimitOrderParams(MarketOrderParams):
    """Validation schema for a limit order (extends market params)."""

    price: float = Field(..., gt=0)
    time_in_force: str = "GTC"

    @field_validator("time_in_force")
    @classmethod
    def tif_to_upper(cls, v: str) -> str:
        upper = v.strip().upper()
        if upper not in {"GTC", "IOC", "FOK"}:
            raise ValueError("time_in_force must be one of GTC, IOC, FOK")
        return upper


# ---------------------------------------------------------------------------
# Credential loader
# ---------------------------------------------------------------------------


def _load_credentials() -> tuple[str, str]:
    """
    Read API credentials from environment variables.

    Returns
    -------
    tuple[str, str]
        ``(api_key, api_secret)``

    Raises
    ------
    SystemExit
        If either variable is missing or empty.
    """
    api_key = os.getenv("BINANCE_API_KEY", "").strip()
    api_secret = os.getenv("BINANCE_API_SECRET", "").strip()

    if not api_key or not api_secret:
        err_console.print(
            Panel(
                "[red]BINANCE_API_KEY[/red] and [red]BINANCE_API_SECRET[/red] "
                "must be set in your [bold].env[/bold] file.\n\n"
                "Copy [dim].env.example[/dim] → [dim].env[/dim] and fill in "
                "your Testnet credentials from "
                "[link=https://testnet.binancefuture.com]"
                "testnet.binancefuture.com[/link].",
                title="[red]Missing Credentials[/red]",
                border_style="red",
            ),
        )
        raise SystemExit(1)

    return api_key, api_secret


# ---------------------------------------------------------------------------
# CLI Commands
# ---------------------------------------------------------------------------


@app.command(name="market", help="Place a [bold]market[/bold] order.")
def cmd_market(
    symbol: Annotated[
        str,
        typer.Argument(help="Trading pair, e.g. [cyan]BTCUSDT[/cyan]"),
    ],
    side: Annotated[
        Side,
        typer.Argument(help="Order direction: [green]BUY[/green] or [red]SELL[/red]"),
    ],
    quantity: Annotated[
        float,
        typer.Argument(help="Contract quantity (will be precision-adjusted)"),
    ],
    reduce_only: Annotated[
        bool,
        typer.Option("--reduce-only", help="Only reduce an existing position"),
    ] = False,
) -> None:
    """Place a Binance Futures [bold]market[/bold] order."""

    # ---------- Pydantic validation ----------
    try:
        params = MarketOrderParams(symbol=symbol, side=side.value, quantity=quantity)
    except Exception as exc:  # pydantic.ValidationError
        err_console.print(
            Panel(f"[red]Validation error:[/red] {exc}", border_style="red"),
        )
        raise SystemExit(1) from exc

    # ---------- Execute ----------
    api_key, api_secret = _load_credentials()

    async def _run() -> None:
        async with FuturesBot(api_key, api_secret) as bot:
            await bot.market_order(
                params.symbol,
                params.side,
                params.quantity,
                reduce_only=reduce_only,
            )

    log.info(
        "market command invoked",
        extra={"symbol": params.symbol, "side": params.side, "qty": params.quantity},
    )
    asyncio.run(_run())


@app.command(name="limit", help="Place a [bold]limit[/bold] order.")
def cmd_limit(
    symbol: Annotated[
        str,
        typer.Argument(help="Trading pair, e.g. [cyan]ETHUSDT[/cyan]"),
    ],
    side: Annotated[
        Side,
        typer.Argument(help="Order direction: [green]BUY[/green] or [red]SELL[/red]"),
    ],
    quantity: Annotated[
        float,
        typer.Argument(help="Contract quantity (will be precision-adjusted)"),
    ],
    price: Annotated[
        float,
        typer.Argument(help="Limit price (will be precision-adjusted)"),
    ],
    time_in_force: Annotated[
        TimeInForce,
        typer.Option("--time-in-force", "-t", help="GTC | IOC | FOK"),
    ] = TimeInForce.GTC,
    reduce_only: Annotated[
        bool,
        typer.Option("--reduce-only", help="Only reduce an existing position"),
    ] = False,
) -> None:
    """Place a Binance Futures [bold]limit[/bold] order."""

    # ---------- Pydantic validation ----------
    try:
        params = LimitOrderParams(
            symbol=symbol,
            side=side.value,
            quantity=quantity,
            price=price,
            time_in_force=time_in_force.value,
        )
    except Exception as exc:
        err_console.print(
            Panel(f"[red]Validation error:[/red] {exc}", border_style="red"),
        )
        raise SystemExit(1) from exc

    # ---------- Execute ----------
    api_key, api_secret = _load_credentials()

    async def _run() -> None:
        async with FuturesBot(api_key, api_secret) as bot:
            await bot.limit_order(
                params.symbol,
                params.side,
                params.quantity,
                params.price,
                time_in_force=params.time_in_force,
                reduce_only=reduce_only,
            )

    log.info(
        "limit command invoked",
        extra={
            "symbol": params.symbol,
            "side": params.side,
            "qty": params.quantity,
            "price": params.price,
            "tif": params.time_in_force,
        },
    )
    asyncio.run(_run())


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    app()
