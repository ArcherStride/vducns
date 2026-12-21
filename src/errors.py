# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""The failures this app expects, so its handlers can be narrow.

A bare `except Exception` around a network call also swallows the `KeyError` or
`AttributeError` that means a real bug, and reports it to the user as "price feed
unavailable". Listing what can genuinely go wrong lets the expected cases be handled
quietly and lets the unexpected ones surface.
"""

from __future__ import annotations

import asyncio

import httpx

from .broker.base import BrokerError
from .data.hl_info import HyperliquidInfoError

#: Reaching Hyperliquid failed, or it answered with something unusable.
FEED_ERRORS: tuple[type[BaseException], ...] = (
    httpx.HTTPError,  # timeouts, connection failures, non-2xx responses
    HyperliquidInfoError,
    OSError,  # socket-level: DNS, refused connections
    asyncio.TimeoutError,
)

#: Everything above, plus a venue refusing an order.
TRADING_ERRORS: tuple[type[BaseException], ...] = (*FEED_ERRORS, BrokerError)

#: Exceptions that carry no message of their own, in words a person can read.
#: Their class names are accurate but tell a trader nothing, and "ReadTimeout" in a
#: log is a puzzle where "the exchange did not answer in time" is an explanation.
_WORDLESS = {
    "ConnectTimeout": "timed out connecting to the exchange",
    "ReadTimeout": "the exchange did not answer in time",
    "WriteTimeout": "timed out sending to the exchange",
    "PoolTimeout": "timed out waiting for a free connection",
    "TimeoutError": "timed out",
    "ConnectError": "could not reach the exchange",
    "ReadError": "the connection dropped while reading",
    "RemoteProtocolError": "the exchange closed the connection early",
}


def describe(exc: BaseException) -> str:
    """A failure in words, for a message someone is going to read.

    Every timeout in this stack — httpx's, httpcore's, asyncio's — stringifies to
    the empty string. Interpolated straight into a message that produced
    `poll failed, retrying: ` and `background task failed: `: a warning that
    something went wrong and not one word about what. Both were seen in real logs,
    and the second appeared forty-five times in a row.

    Falls back to plain words where they exist and the class name where they do not,
    so the message is never emptier than the exception.
    """
    text = str(exc).strip()
    if text:
        return text
    return _WORDLESS.get(type(exc).__name__, type(exc).__name__)
