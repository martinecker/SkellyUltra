"""The REST server pairs a Skelly again when it forgot the pairing.

A Skelly that loses its pairing (e.g. after a reset) rejects the link key
BlueZ still has for it: Connect() fails with br-connection-key-missing, and
since BlueZ still lists it as paired, pairing never ran again.
"""

from typing import Any

from dbus_next.errors import DBusError
import pytest

from custom_components.skelly_ultra.skelly_ultra_srv import server as server_module
from custom_components.skelly_ultra.skelly_ultra_srv.bluetooth_manager import (
    BluetoothManager,
    StaleBondError,
)

MAC = "1E:59:33:E7:93:88"
HCI0 = "/org/bluez/hci0"


class FakeDevice:
    def __init__(self, error: str | None) -> None:
        self.error = error

    async def call_connect(self) -> None:
        if self.error:
            raise DBusError("org.bluez.Error.Failed", self.error)


class FakeProps:
    """Device1 properties; the link is up for a moment after the failure."""

    def __init__(self) -> None:
        self.values = {"Paired": True, "Connected": False, "Trusted": True}

    async def call_get(self, interface: str, name: str) -> Any:
        return self.values[name]


def make_manager(monkeypatch, error: str | None) -> BluetoothManager:
    manager = BluetoothManager(allow_scanner=False)

    async def nothing(*args, **kwargs) -> None:
        return None

    async def not_connected(*args) -> bool:
        return False

    async def interfaces(normalized_mac: str):
        return [HCI0], {HCI0: (FakeDevice(error), FakeProps())}

    async def no_node(mac: str) -> None:
        return None

    monkeypatch.setattr(manager, "_async_refresh_adapters", nothing)
    monkeypatch.setattr(manager, "_async_ensure_adapter_powered", nothing)
    monkeypatch.setattr(manager, "_async_get_device_adapter_path", nothing)
    monkeypatch.setattr(manager, "_async_confirm_existing_connection", not_connected)
    monkeypatch.setattr(manager, "_async_get_paired_adapter_interfaces", interfaces)
    manager._variant_value = staticmethod(lambda value: value)
    return manager


async def test_missing_key_reports_a_stale_bond(monkeypatch) -> None:
    manager = make_manager(monkeypatch, "br-connection-key-missing")
    with pytest.raises(StaleBondError) as err:
        await manager.connect_by_mac(MAC, "1234")
    assert err.value.mac == MAC
    assert err.value.adapter_path == HCI0


async def test_other_connect_errors_are_not_a_stale_bond(monkeypatch) -> None:
    manager = make_manager(monkeypatch, "br-connection-page-timeout")
    with pytest.raises(RuntimeError) as err:
        await manager.connect_by_mac(MAC, "1234")
    assert not isinstance(err.value, StaleBondError)


class FakeAdapter:
    def __init__(self) -> None:
        self.removed: list[str] = []

    async def call_remove_device(self, path: str) -> None:
        self.removed.append(path)


async def test_remove_bond_removes_the_device_on_that_adapter() -> None:
    manager = BluetoothManager(allow_scanner=False)
    adapter = FakeAdapter()

    async def get_adapter(adapter_path: str | None = None):
        assert adapter_path == HCI0
        return adapter, None

    manager._async_get_adapter = get_adapter
    manager._remember_device_adapter(MAC, HCI0)
    manager._remember_device_adapter(MAC, "/org/bluez/hci1")
    await manager.remove_bond(MAC, HCI0)
    assert adapter.removed == [f"{HCI0}/dev_1E_59_33_E7_93_88"]
    assert manager._known_device_adapters(MAC) == ["/org/bluez/hci1"]


class FakeBtManager:
    def __init__(self, stale_times: int) -> None:
        self.stale_times = stale_times
        self.calls: list[tuple] = []

    async def connect_by_mac(self, mac, pin, *, preferred_adapter=None) -> bool:
        self.calls.append(("connect", mac))
        if self.stale_times:
            self.stale_times -= 1
            raise StaleBondError(mac, HCI0)
        return True

    async def remove_bond(self, mac, adapter_path) -> None:
        self.calls.append(("remove", mac, adapter_path))

    async def pair_and_trust_by_mac(self, mac, pin, *, adapter_path=None) -> bool:
        self.calls.append(("pair", mac, pin, adapter_path))
        return True

    def get_device_by_mac(self, mac):
        return None

    def get_device_adapter_path(self, mac):
        return HCI0


class FakeBleManager:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def connected_adapter(self, address):
        return None

    async def pause_scanning(self) -> None:
        self.calls.append("pause")

    async def resume_scanning(self) -> None:
        self.calls.append("resume")


class FakeAudioPlayer:
    async def stop_keepalive(self, mac) -> None:
        return None

    async def start_keepalive(self, mac, node) -> None:
        return None


class FakeRequest:
    async def json(self) -> dict:
        return {"mac": MAC, "pin": "1234"}


def make_server(bt: FakeBtManager) -> server_module.SkellyUltraServer:
    srv = object.__new__(server_module.SkellyUltraServer)
    srv.bt_manager = bt
    srv.ble_manager = FakeBleManager()
    srv.audio_player = FakeAudioPlayer()
    srv._live_addresses = {}
    srv._volume_tasks = set()
    srv.debug_json = False

    async def no_volume(mac) -> None:
        return None

    srv._set_sink_volume_when_ready = no_volume
    return srv


async def test_connect_pairs_again_after_a_stale_bond() -> None:
    bt = FakeBtManager(stale_times=1)
    srv = make_server(bt)
    response = await srv.handle_connect_by_mac(FakeRequest())
    assert response.status == 200
    assert bt.calls == [
        ("connect", MAC),
        ("remove", MAC, HCI0),
        ("pair", MAC, "1234", HCI0),
        ("connect", MAC),
    ]
    assert srv.ble_manager.calls == ["pause", "resume"]


async def test_connect_pairs_again_only_once() -> None:
    bt = FakeBtManager(stale_times=2)
    srv = make_server(bt)
    response = await srv.handle_connect_by_mac(FakeRequest())
    assert response.status == 400
    assert [call[0] for call in bt.calls] == ["connect", "remove", "pair", "connect"]
