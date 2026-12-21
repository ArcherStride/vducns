# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Failures have to say what failed.

Every timeout in this stack stringifies to the empty string. Interpolated straight
into a message, that produced two real log lines seen by two different people:

    poll failed, retrying:
    background task failed:

Both tell the reader something went wrong and not one word about what — which on a
bot handling money is the difference between "a packet was late" and "your position
is unprotected".
"""

import asyncio

import httpcore
import httpx
import pytest

from src.broker.base import BrokerError
from src.errors import describe

#: Every one of these has an empty `str()`. Checked here rather than assumed,
#: because the whole fix rests on it and a library could change its mind.
WORDLESS = [
    httpx.ConnectTimeout(""),
    httpx.ReadTimeout(""),
    httpx.WriteTimeout(""),
    httpx.PoolTimeout(""),
    httpx.ConnectError(""),
    httpx.ReadError(""),
    httpx.RemoteProtocolError(""),
    httpcore.ReadTimeout(),
    asyncio.TimeoutError(),
]


@pytest.mark.parametrize("exc", WORDLESS, ids=lambda e: type(e).__name__)
def test_the_premise_holds_these_really_do_say_nothing(exc):
    assert str(exc) == "", "if this fails the fix is aimed at the wrong thing"


@pytest.mark.parametrize("exc", WORDLESS, ids=lambda e: type(e).__name__)
def test_a_wordless_failure_still_gets_words(exc):
    described = describe(exc)
    assert described, f"{type(exc).__name__} described as nothing at all"
    assert described.strip() == described


def test_the_words_are_readable_not_a_class_name():
    """"ReadTimeout" in a log is a puzzle. A sentence is an explanation."""
    assert describe(httpx.ReadTimeout("")) == "the exchange did not answer in time"
    assert describe(asyncio.TimeoutError()) == "timed out"


def test_an_exception_that_speaks_for_itself_is_left_alone():
    """The fallback must not paper over a message that was already good."""
    assert describe(BrokerError("insufficient margin")) == "insufficient margin"
    assert describe(ValueError("that is a wallet address")) == "that is a wallet address"


def test_an_unknown_wordless_exception_falls_back_to_its_name():
    """Better a class name than a blank. The list of known ones will never be
    complete, and the point is that the message is never emptier than the failure."""

    class SomethingNew(Exception):
        pass

    assert describe(SomethingNew()) == "SomethingNew"


def test_whitespace_only_counts_as_nothing():
    assert describe(ValueError("   \n ")) == "ValueError"


# --- the messages that actually reach a person -----------------------------


def test_the_poll_retry_line_is_never_empty(caplog):
    """The line the user photographed: "poll failed, retrying:" and nothing else."""
    import logging

    log = logging.getLogger("src.engine")
    with caplog.at_level(logging.WARNING):
        log.warning("poll failed, retrying: %s", describe(httpx.ReadTimeout("")))

    assert not caplog.text.rstrip().endswith("retrying:")
    assert "the exchange did not answer in time" in caplog.text


def test_the_unprotected_message_still_says_why():
    """The single most important sentence this app can produce. A timeout would
    otherwise leave it "could not be placed ()"."""
    reason = describe(httpx.ReadTimeout(""))
    message = (
        f"POSITION IS OPEN AND UNPROTECTED: the stop and target could not be "
        f"placed ({reason}). Close it by hand on Hyperliquid, or use Close position."
    )

    assert "()" not in message
    assert "did not answer in time" in message
