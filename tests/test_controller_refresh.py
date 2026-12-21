# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""What the dashboard does while Hyperliquid is having a bad day.

From a real log: the exchange returned 502 for two minutes and the app produced 119
`background task failed` tracebacks and a red banner every second. The refresh timer
fires once a second, the account read was outside the guard that caught feed
failures, and in Live that read is a network call.

Paper hid it completely — both reads are local there and cannot fail — so it took
someone else running Live through an outage to surface.
"""

import httpx
import pytest

from src.broker.base import ManagedPosition
from src.config import AppSettings
from src.core.models import AccountState, Position, Side, TradingMode
from src.db import connect
from src.ui.controller import BotController, Snapshot

HELD = ManagedPosition(
    position=Position(
        coin="BTC", size=0.02, entry_price=72_000.0, liquidation_price=85_000.0,
        unrealized_pnl=1.5, margin_used=348.0, leverage=5,
    ),
    stop_price=72_600.0,
    take_profit_price=71_100.0,
    entry_time_ms=1_700_000_000_000,
)


def bad_gateway() -> httpx.HTTPStatusError:
    request = httpx.Request("POST", "https://api.hyperliquid.xyz/info")
    return httpx.HTTPStatusError(
        "Server error '502 Bad Gateway'", request=request,
        response=httpx.Response(502, request=request),
    )


class FakeEngine:
    is_running = False
    last_mark = 72_000.0

    async def poll(self):
        return []


class FakeBroker:
    """`failing` flips mid-test to model the exchange going down and coming back."""

    mode = TradingMode.LIVE
    balance = 985.19

    def __init__(self):
        self.failing = False

    async def account_state(self):
        if self.failing:
            raise bad_gateway()
        return AccountState(
            account_value=985.19, withdrawable=637.0, total_margin_used=348.0
        )

    async def managed_position(self):
        if self.failing:
            raise bad_gateway()
        return HELD


class FakeSession:
    def __init__(self):
        self.engine = FakeEngine()
        self.broker = FakeBroker()
        self.fell_back_to_paper = None


@pytest.fixture
def controller():
    conn = connect(":memory:")
    control = BotController(conn, AppSettings(trading_mode=TradingMode.LIVE))
    control.session = FakeSession()
    yield control
    conn.close()


def latest(control: BotController) -> Snapshot:
    seen: list[Snapshot] = []
    control.updated.connect(seen.append)
    return seen


async def test_an_exchange_outage_does_not_escape_the_refresh(controller):
    """The whole bug in one line. Escaping meant the task failed, which meant a
    logged traceback and a red banner - once a second, for as long as it lasted."""
    seen = latest(controller)
    controller.session.broker.failing = True

    await controller.refresh()  # must not raise

    assert len(seen) == 1, "a failed read must still emit a snapshot"
    assert seen[0].connected is False
    assert "Price feed unavailable" in seen[0].error


async def test_an_outage_does_not_report_the_position_as_gone(controller):
    """A dashboard reading 0.00 USDC and Flat during an outage says the position
    closed. It is the one thing it must not say when it does not know."""
    seen = latest(controller)
    await controller.refresh()  # a good read first, to have something to hold
    assert seen[0].equity == pytest.approx(985.19)
    assert seen[0].position is HELD

    controller.session.broker.failing = True
    await controller.refresh()

    stale = seen[1]
    assert stale.connected is False  # the screen says it is not current
    assert stale.equity == pytest.approx(985.19)  # but it does not say zero
    assert stale.balance == pytest.approx(985.19)
    assert stale.margin_used == pytest.approx(348.0)
    assert stale.position is HELD


async def test_recovery_clears_the_error(controller):
    seen = latest(controller)
    controller.session.broker.failing = True
    await controller.refresh()
    assert seen[-1].error

    controller.session.broker.failing = False
    await controller.refresh()

    assert seen[-1].connected is True
    assert seen[-1].error is None


async def test_the_first_read_failing_shows_zeros_rather_than_inventing_a_balance(
    controller,
):
    """Nothing has been read yet, so there is nothing to carry. Zero is honest here
    in a way it is not once a real balance is known."""
    seen = latest(controller)
    controller.session.broker.failing = True

    await controller.refresh()

    assert seen[0].equity == 0.0
    assert seen[0].position is None
    assert seen[0].connected is False
