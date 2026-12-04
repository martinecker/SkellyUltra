"""The BlueZ D-Bus helpers the managers and the server share."""

import asyncio
from types import SimpleNamespace

import pytest
from dbus_fast import MessageType, Variant
from dbus_fast.errors import DBusError

from custom_components.skelly_ultra.skelly_ultra_srv import bluez

MAC = "1E:59:33:E7:93:AA"
HCI0 = "/org/bluez/hci0"
HCI1 = "/org/bluez/hci1"


def reply(*body):
    return SimpleNamespace(message_type=MessageType.METHOD_RETURN, body=list(body))


def error(name: str, text: str = "failed"):
    return SimpleNamespace(message_type=MessageType.ERROR, error_name=name, body=[text])


class FakeBus:
    """Answers calls in turn; the last answer repeats."""

    def __init__(self, *answers) -> None:
        self.answers = list(answers)
        self.calls: list = []
        self.disconnected = False

    async def call(self, message):
        self.calls.append(message)
        if len(self.answers) > 1:
            return self.answers.pop(0)
        return self.answers[0]

    def disconnect(self) -> None:
        self.disconnected = True


def device_object(adapter: str, mac: str = MAC, **props) -> dict:
    values = {"Address": Variant("s", mac), "Adapter": Variant("o", adapter)}
    values.update({key: Variant("b", value) for key, value in props.items()})
    return {"org.bluez.Device1": values}


OBJECTS = {
    "/org/bluez": {"org.bluez.AgentManager1": {}},
    HCI0: {"org.bluez.Adapter1": {"Powered": Variant("b", True)}},
    HCI1: {"org.bluez.Adapter1": {"Powered": Variant("b", False)}},
    "/org/bluez/hci2": {"org.bluez.Adapter1": {}},
    f"{HCI0}/dev_1E_59_33_E7_93_AA": device_object(HCI0, Paired=True),
    f"{HCI1}/dev_1E_59_33_E7_93_AA": device_object(HCI1, Connected=True),
    f"{HCI0}/dev_AA_BB_CC_DD_EE_FF": device_object(HCI0, "AA:BB:CC:DD:EE:FF"),
    f"{HCI0}/dev_1E_59_33_E7_93_AA/service000a": {"org.bluez.GattService1": {}},
}


def test_adapter_names_and_paths() -> None:
    assert bluez.adapter_name(HCI1) == "hci1"
    assert bluez.adapter_path("hci1") == HCI1
    assert bluez.adapter_of_path(f"{HCI1}/dev_1E_59_33_E7_93_AA") == "hci1"
    assert bluez.adapter_of_path(HCI0) == "hci0"
    assert bluez.adapter_of_path("/org/bluez") is None
    assert bluez.adapter_of_path("/some/other/path") is None


def test_device_path() -> None:
    assert bluez.device_path(HCI0, MAC.lower()) == f"{HCI0}/dev_1E_59_33_E7_93_AA"


def test_adapters_and_whether_they_are_powered() -> None:
    assert bluez.adapters(OBJECTS) == {
        HCI0: True,
        HCI1: False,
        "/org/bluez/hci2": False,
    }
    assert bluez.powered_adapter_names(OBJECTS) == ["hci0"]


def test_devices_of_one_mac() -> None:
    found = bluez.devices(OBJECTS, MAC.lower())

    assert [(d.path, d.adapter_path, d.paired, d.connected) for d in found] == [
        (f"{HCI0}/dev_1E_59_33_E7_93_AA", HCI0, True, False),
        (f"{HCI1}/dev_1E_59_33_E7_93_AA", HCI1, False, True),
    ]
    assert found[0].address == MAC
    assert found[0].props["Paired"] is True


def test_all_devices_and_their_names() -> None:
    objects = dict(OBJECTS)
    objects["/org/bluez/hci0/dev_11"] = {"org.bluez.Device1": {}}  # no Address
    named = device_object(HCI1, "aa:bb:cc:dd:ee:01")
    named["org.bluez.Device1"]["Name"] = Variant("s", "Animated Skelly")
    objects["/org/bluez/hci1/dev_AA_BB_CC_DD_EE_01"] = named

    found = {d.address: d.name for d in bluez.devices(objects)}

    assert found == {
        MAC: None,
        "AA:BB:CC:DD:EE:FF": None,
        "AA:BB:CC:DD:EE:01": "Animated Skelly",
    }


async def test_managed_objects_over_a_given_bus() -> None:
    bus = FakeBus(reply(OBJECTS))

    assert await bluez.managed_objects(bus) is OBJECTS
    assert bus.calls[0].member == "GetManagedObjects"
    assert not bus.disconnected


async def test_managed_objects_on_its_own_bus(monkeypatch) -> None:
    bus = FakeBus(error("org.freedesktop.DBus.Error.ServiceUnknown", "no BlueZ"))

    class FakeMessageBus:
        def __init__(self, bus_type) -> None:
            pass

        async def connect(self):
            return bus

    monkeypatch.setattr(bluez, "MessageBus", FakeMessageBus)

    with pytest.raises(DBusError, match="no BlueZ"):
        await bluez.managed_objects()
    assert bus.disconnected


async def test_power_on() -> None:
    bus = FakeBus(reply())

    await bluez.power_on(bus, HCI1)

    assert bus.calls[0].path == HCI1
    assert bus.calls[0].member == "Set"
    assert bus.calls[0].body[:2] == ["org.bluez.Adapter1", "Powered"]
    assert bus.calls[0].body[2].value is True


async def test_power_on_waits_while_someone_else_powers_it() -> None:
    bus = FakeBus(
        error("org.bluez.Error.Busy"),
        reply(Variant("b", False)),
        reply(Variant("b", True)),
    )

    await bluez.power_on(bus, HCI1)

    assert [call.member for call in bus.calls] == ["Set", "Get", "Get"]


async def test_power_on_failure_is_raised() -> None:
    # Only Busy means wait: anything else fails at once
    bus = FakeBus(error("org.bluez.Error.Failed", "rfkill"), reply(Variant("b", True)))

    with pytest.raises(DBusError, match="rfkill"):
        await bluez.power_on(bus, HCI1)


async def test_set_that_gets_no_answer_times_out() -> None:
    class SilentBus(FakeBus):
        async def call(self, message):
            await asyncio.sleep(10)

    async with asyncio.timeout(2):
        with pytest.raises(TimeoutError):
            await bluez.power_on(SilentBus(), HCI1, timeout=0.1)


async def test_busy_wait_gets_its_own_timeout() -> None:
    class SlowBusyBus(FakeBus):
        async def call(self, message):
            self.calls.append(message)
            if message.member == "Set":
                await asyncio.sleep(0.2)
                return error("org.bluez.Error.Busy")
            # On after 0.2 s more
            return reply(Variant("b", len(self.calls) > 2))

    bus = SlowBusyBus()
    await bluez.power_on(bus, HCI1, timeout=0.3)

    assert bus.calls[-1].member == "Get"


async def test_power_on_gives_up_after_the_timeout() -> None:
    bus = FakeBus(error("org.bluez.Error.Busy"), reply(Variant("b", False)))

    async with asyncio.timeout(2):
        with pytest.raises(TimeoutError):
            await bluez.power_on(bus, HCI1, timeout=0.3)


class FakeProps:
    """A device's Properties interface."""

    def __init__(self, trusted, set_error: str = "") -> None:
        self.trusted = trusted
        self.set_error = set_error
        self.sets: list = []

    async def call_get(self, interface: str, name: str):
        assert (interface, name) == ("org.bluez.Device1", "Trusted")
        if isinstance(self.trusted, Exception):
            raise self.trusted
        return Variant("b", self.trusted)

    async def call_set(self, interface: str, name: str, value) -> None:
        if self.set_error:
            raise DBusError(self.set_error, "refused")
        self.sets.append((interface, name, value.value))


async def test_ensure_trusted_sets_it_once() -> None:
    props = FakeProps(trusted=False)

    assert await bluez.ensure_trusted(props) is True
    assert props.sets == [("org.bluez.Device1", "Trusted", True)]

    props.trusted = True
    assert await bluez.ensure_trusted(props) is False
    assert len(props.sets) == 1


async def test_ensure_trusted_sets_it_when_it_cant_be_read() -> None:
    props = FakeProps(trusted=DBusError("org.bluez.Error.Failed", "no"))

    assert await bluez.ensure_trusted(props) is True
    assert props.sets == [("org.bluez.Device1", "Trusted", True)]


async def test_ensure_trusted_raises_when_setting_fails() -> None:
    props = FakeProps(trusted=False, set_error="org.bluez.Error.Failed")

    with pytest.raises(DBusError, match="refused"):
        await bluez.ensure_trusted(props)


def test_describe_adapter() -> None:
    assert bluez.describe_adapter(HCI1) == f"hci1 ({HCI1})"
    assert bluez.describe_adapter(None) == "unknown adapter"
