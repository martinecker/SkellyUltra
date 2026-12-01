"""BLE sessions whose link dropped are removed soon after.

HA doesn't close such a session, it just connects a new one. The dead one
stayed listed until the idle cleanup (two sessions to one Skelly in
/ble/sessions, so requests without a session_id failed), and closing it
logged bleak's "Service Discovery has not been performed yet" traceback, as
stop_notify needs services that a dropped link no longer has.
"""

import asyncio

import pytest

from custom_components.skelly_ultra.skelly_ultra_srv import ble_session_manager
from custom_components.skelly_ultra.skelly_ultra_srv.ble_session_manager import (
    BLESessionManager,
)

from .test_srv_playback_reconnect import (
    ADDRESS,
    FakeScanner,
    bluez_objects,
    use_bluez_objects,
)
from .test_srv_sessions import FakeClient, add_session


class DroppingClient(FakeClient):
    """FakeClient whose link can drop, like bleak's on Connected=false."""

    def __init__(self, device=None, disconnected_callback=None, **kwargs) -> None:
        super().__init__(device, **kwargs)
        self.disconnected_callback = disconnected_callback

    def drop(self) -> None:
        self._backend._is_connected = False
        self._backend._cleanup_all()
        self.disconnected_callback(self)

    async def stop_notify(self, uuid) -> None:
        self.calls.append("stop_notify")
        if not self.is_connected:
            raise RuntimeError("Service Discovery has not been performed yet")


@pytest.fixture
def manager(monkeypatch):
    FakeScanner.created = []
    monkeypatch.setattr(ble_session_manager, "BleakClient", DroppingClient)
    monkeypatch.setattr(ble_session_manager, "BleakScanner", FakeScanner)
    monkeypatch.setattr(ble_session_manager, "DROPPED_SESSION_GRACE", 0.01)
    use_bluez_objects(monkeypatch, bluez_objects("hci0"))
    manager = BLESessionManager()
    manager._scanners = {"hci0": object()}

    async def no_stale_link(address: str) -> bool:
        return False

    manager._disconnect_stale_bluez_link = no_stale_link
    return manager


async def connect(manager: BLESessionManager) -> str:
    # Through the device's BlueZ object, as while audio plays: no scan needed
    await manager.pause_scanning()
    try:
        session_id, _address, _mtu = await manager.create_session(
            ADDRESS, "", timeout=1
        )
    finally:
        await manager.resume_scanning()
    return session_id


async def settle(manager: BLESessionManager) -> None:
    await asyncio.gather(*manager._dropped_session_tasks)


async def test_dropped_session_is_removed(manager) -> None:
    session_id = await connect(manager)
    client = manager._sessions[session_id].client

    client.drop()
    # Still listed for a moment, so a request on its way hears "disconnected"
    assert session_id in manager._sessions
    with pytest.raises(RuntimeError, match="disconnected"):
        await manager.get_notifications(session_id, 0, timeout=1)
    await settle(manager)

    assert manager._sessions == {}
    # Only its D-Bus connection is closed: no stop_notify on a dead link
    assert client.calls == ["connect", "start_notify", "disconnect"]


async def test_new_session_is_kept_when_the_old_one_goes(manager) -> None:
    old_id = await connect(manager)
    old = manager._sessions[old_id].client
    old.drop()
    # HA connects again before the old session is removed
    new_id = await connect(manager)
    await settle(manager)

    assert list(manager._sessions) == [new_id]
    assert manager._sessions[new_id].is_connected
    assert manager._sessions[new_id].client.calls == ["connect", "start_notify"]


async def test_session_closed_meanwhile_is_left_alone(manager) -> None:
    session_id = await connect(manager)
    client = manager._sessions[session_id].client
    client.drop()

    await manager.disconnect_session(session_id)
    calls = list(client.calls)
    await settle(manager)

    assert manager._sessions == {}
    assert client.calls == calls


async def test_deliberate_close_schedules_no_removal(manager) -> None:
    session_id = await connect(manager)
    client = manager._sessions[session_id].client

    await manager.disconnect_session(session_id)
    # bleak reports the link it just took down
    client.drop()

    assert not manager._dropped_session_tasks


async def test_session_whose_link_is_still_up_is_kept(manager) -> None:
    session_id = await connect(manager)
    session = manager._sessions[session_id]
    # A failed write marks the session disconnected while the link stays up
    session.mark_disconnected()
    task = asyncio.create_task(manager._remove_dropped_session(session))
    await task

    assert session_id in manager._sessions
    assert "disconnect" not in session.client.calls


async def test_stop_ends_pending_removals(manager) -> None:
    session_id = await connect(manager)
    manager._sessions[session_id].client.drop()
    pending = set(manager._dropped_session_tasks)
    assert pending

    await manager.stop()

    assert all(task.done() for task in pending)
    assert manager._sessions == {}


async def test_closing_a_dropped_session_skips_stop_notify() -> None:
    manager = BLESessionManager()
    session = add_session(manager, "sess-dead")
    session.client._backend._is_connected = False
    session.mark_disconnected()

    await manager.disconnect_session("sess-dead")

    assert session.client.calls == ["disconnect"]


async def test_releasing_a_dropped_session_skips_stop_notify() -> None:
    manager = BLESessionManager()
    old = add_session(manager, "sess-old")
    add_session(manager, "sess-new")
    old.client._backend._is_connected = False

    await manager.disconnect_session("sess-old")

    assert old.client.calls == []
    assert list(manager._sessions) == ["sess-new"]
