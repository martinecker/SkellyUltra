"""Long-polling a BLE session's notifications (/ble/notifications).

Buffered notifications come back at once and only once; with nothing
buffered the poll waits for a notification, a dropped link or its timeout.
"""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from custom_components.skelly_ultra.skelly_ultra_srv.ble_session_manager import (
    BLESessionManager,
)

from .test_srv_sessions import add_session

SENDER = "0000ae02-0000-1000-8000-00805f9b34fb"


@pytest.fixture
def manager() -> BLESessionManager:
    manager = BLESessionManager()
    add_session(manager, "sess-a")
    return manager


def session(manager: BLESessionManager):
    return manager._sessions["sess-a"]


async def test_buffered_notifications_come_back_once(manager) -> None:
    session(manager).buffer_notification(SENDER, b"\xbb\x01")
    session(manager).buffer_notification(SENDER, b"\xbb\x02")

    first = await manager.get_notifications("sess-a", since=0, timeout=1)
    second = await manager.get_notifications("sess-a", since=2, timeout=0.05)

    assert [n["data"] for n in first["notifications"]] == ["BB01", "BB02"]
    assert first["notifications"][0] == {
        "sequence": 1,
        "timestamp": first["notifications"][0]["timestamp"],
        "sender": SENDER,
        "data": "BB01",
    }
    assert first["next_sequence"] == 3
    assert first["has_more"] is False
    assert second == {"notifications": [], "next_sequence": 2, "has_more": False}


async def test_long_poll_returns_a_notification_that_arrives(manager) -> None:
    poll = asyncio.create_task(manager.get_notifications("sess-a", 0, timeout=5))
    await asyncio.sleep(0.01)
    assert not poll.done()

    session(manager).buffer_notification(SENDER, b"\x01")
    session(manager).buffer_notification(SENDER, b"\x02")
    result = await poll

    assert [n["sequence"] for n in result["notifications"]] == [1, 2]
    assert result["next_sequence"] == 3


async def test_long_poll_timeout_echoes_since(manager) -> None:
    result = await manager.get_notifications("sess-a", since=7, timeout=0.05)

    assert result == {"notifications": [], "next_sequence": 7, "has_more": False}
    assert session(manager).notification_buffer.empty()


async def test_link_dropping_during_the_poll_ends_it(manager) -> None:
    poll = asyncio.create_task(manager.get_notifications("sess-a", 0, timeout=5))
    await asyncio.sleep(0.01)

    session(manager).mark_disconnected()

    with pytest.raises(RuntimeError, match="disconnected"):
        async with asyncio.timeout(1):
            await poll


async def test_dropped_link_fails_at_once(manager) -> None:
    session(manager).buffer_notification(SENDER, b"\x01")
    session(manager).mark_disconnected()

    with pytest.raises(RuntimeError, match="disconnected"):
        await manager.get_notifications("sess-a", 0, timeout=5)


async def test_unknown_session_is_a_value_error(manager) -> None:
    with pytest.raises(ValueError, match="Invalid session_id"):
        await manager.get_notifications("sess-x", 0, timeout=1)


async def test_no_tasks_left_after_a_poll(manager) -> None:
    others = asyncio.all_tasks() - {asyncio.current_task()}

    await manager.get_notifications("sess-a", 0, timeout=0.01)
    await asyncio.sleep(0)

    assert asyncio.all_tasks() - {asyncio.current_task()} == others


async def test_notification_and_drop_together_returns_the_notification(
    manager,
) -> None:
    poll = asyncio.create_task(manager.get_notifications("sess-a", 0, timeout=5))
    await asyncio.sleep(0.01)

    session(manager).buffer_notification(SENDER, b"\x01")
    session(manager).mark_disconnected()
    result = await poll

    assert [n["data"] for n in result["notifications"]] == ["01"]


async def test_timeout_reports_a_notification_that_just_missed_it(
    manager, monkeypatch
) -> None:
    real_wait = asyncio.wait

    async def wait_then_buffer(*args, **kwargs):
        done = await real_wait(*args, **kwargs)
        # Arrives after the wait timed out, before the poll answers
        session(manager).buffer_notification(SENDER, b"\x01")
        return done

    monkeypatch.setattr(asyncio, "wait", wait_then_buffer)
    result = await manager.get_notifications("sess-a", since=4, timeout=0.01)
    monkeypatch.undo()

    assert result == {"notifications": [], "next_sequence": 4, "has_more": True}
    following = await manager.get_notifications("sess-a", since=4, timeout=1)
    assert [n["data"] for n in following["notifications"]] == ["01"]


async def test_cancelled_poll_keeps_the_notification_it_took(manager) -> None:
    poll = asyncio.create_task(manager.get_notifications("sess-a", 0, timeout=5))
    await asyncio.sleep(0.01)

    # The notification and the client giving up land in the same moment
    session(manager).buffer_notification(SENDER, b"\x01")
    poll.cancel()
    with pytest.raises(asyncio.CancelledError):
        await poll
    session(manager).buffer_notification(SENDER, b"\x02")

    result = await manager.get_notifications("sess-a", 0, timeout=1)

    assert [n["data"] for n in result["notifications"]] == ["01", "02"]
    assert result["next_sequence"] == 3


@pytest.mark.parametrize("arrives", [True, False])
async def test_poll_counts_as_activity(manager, arrives) -> None:
    stale = datetime.now(UTC) - timedelta(minutes=5)
    session(manager).last_activity = stale
    poll = asyncio.create_task(manager.get_notifications("sess-a", 0, timeout=0.05))
    await asyncio.sleep(0.01)
    # A notification alone doesn't count as activity
    session(manager).last_activity = stale
    if arrives:
        session(manager).buffer_notification(SENDER, b"\x01")

    await poll

    assert session(manager).last_activity > stale
