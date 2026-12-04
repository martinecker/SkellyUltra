"""BlueZ D-Bus helpers shared by the BLE and classic managers and the server.

BlueZ's objects come from one GetManagedObjects call, as
path -> interface -> property -> Variant. Adapters live at /org/bluez/hci0,
and a device at /org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF for every adapter
that has seen it.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, cast

from dbus_fast import BusType, Message, MessageType, Variant
from dbus_fast.aio import MessageBus
from dbus_fast.errors import DBusError, InterfaceNotFoundError

SERVICE = "org.bluez"
ADAPTER_INTERFACE = "org.bluez.Adapter1"
DEVICE_INTERFACE = "org.bluez.Device1"
PROPERTIES_INTERFACE = "org.freedesktop.DBus.Properties"
ROOT = "/org/bluez"

BluezObjects = dict[str, dict[str, dict[str, Any]]]


def variant_value(value: Any) -> Any:
    """Return a Variant's value; anything else as it is."""
    return value.value if hasattr(value, "value") else value


def adapter_name(adapter_path: str) -> str:
    """Return "hci0" for "/org/bluez/hci0"."""
    return adapter_path.rsplit("/", 1)[-1]


def describe_adapter(adapter_path: str | None) -> str:
    """Return "hci0 (/org/bluez/hci0)" for logs and errors."""
    if not adapter_path:
        return "unknown adapter"
    return f"{adapter_name(adapter_path)} ({adapter_path})"


def adapter_path(name: str) -> str:
    """Return "/org/bluez/hci0" for "hci0"."""
    return f"{ROOT}/{name}"


def adapter_of_path(path: str) -> str | None:
    """Return the adapter name of an adapter's or device's path, e.g. "hci0"."""
    if not path.startswith(f"{ROOT}/hci"):
        return None
    return path.split("/")[3]


def device_path(adapter: str, mac: str) -> str:
    """Return the object path of mac on an adapter (given as its path)."""
    return f"{adapter}/dev_{mac.upper().replace(':', '_')}"


def raise_for_error(reply: Message) -> Message:
    """Return reply, or raise its D-Bus error."""
    if reply.message_type == MessageType.ERROR:
        text = reply.body[0] if reply.body and isinstance(reply.body[0], str) else ""
        raise DBusError(reply.error_name, text)
    return reply


async def managed_objects(bus: MessageBus | None = None) -> BluezObjects:
    """Return BlueZ's objects, asked over bus or a connection of its own.

    Raises DBusError if BlueZ answers with an error.
    """
    own_bus = bus is None
    if bus is None:
        bus = await MessageBus(bus_type=BusType.SYSTEM).connect()
    try:
        reply = await bus.call(
            Message(
                destination=SERVICE,
                path="/",
                interface="org.freedesktop.DBus.ObjectManager",
                member="GetManagedObjects",
            )
        )
    finally:
        if own_bus:
            bus.disconnect()
    return raise_for_error(reply).body[0]


def adapters(objects: BluezObjects) -> dict[str, bool]:
    """Return each adapter's path and whether it is powered."""
    return {
        path: bool(variant_value(props.get("Powered")))
        for path, interfaces in objects.items()
        if (props := interfaces.get(ADAPTER_INTERFACE)) is not None
    }


def powered_adapter_names(objects: BluezObjects) -> list[str]:
    """Return the names of the powered adapters, e.g. ["hci0", "hci1"]."""
    return sorted(
        adapter_name(path) for path, powered in adapters(objects).items() if powered
    )


@dataclass(frozen=True)
class DeviceObject:
    """One of BlueZ's Device1 objects, with its properties unwrapped."""

    path: str
    address: str  # upper case
    adapter_path: str | None
    props: dict[str, Any]

    @property
    def name(self) -> str | None:
        """Return the device's name as BlueZ reports it."""
        return self.props.get("Name")

    @property
    def paired(self) -> bool:
        """Return whether the device is paired on this adapter."""
        return bool(self.props.get("Paired"))

    @property
    def connected(self) -> bool:
        """Return whether the device is connected on this adapter."""
        return bool(self.props.get("Connected"))


def devices(objects: BluezObjects, mac: str | None = None) -> list[DeviceObject]:
    """Return the Device1 objects, of one MAC if given, in BlueZ's order."""
    wanted = mac.upper() if mac else None
    found: list[DeviceObject] = []
    for path, interfaces in objects.items():
        props = interfaces.get(DEVICE_INTERFACE)
        if not props:
            continue
        address = variant_value(props.get("Address"))
        if not isinstance(address, str) or not address:
            continue
        address = address.upper()
        if wanted is not None and address != wanted:
            continue
        values = {key: variant_value(value) for key, value in props.items()}
        found.append(DeviceObject(path, address, values.get("Adapter") or None, values))
    return found


def proxy_interface(proxy_obj: Any, interface: str) -> Any:
    """Return one interface of a proxy object, loosely typed.

    Raises RuntimeError if the object doesn't have the interface (any
    more), e.g. an adapter that was unplugged.
    """
    try:
        return cast(Any, proxy_obj.get_interface(interface))
    except InterfaceNotFoundError as exc:
        raise RuntimeError(f"{interface} is not available on {proxy_obj.path}") from exc


async def device_property(device_props: Any, name: str) -> Any:
    """Read a Device1 property through its Properties interface."""
    return variant_value(await device_props.call_get(DEVICE_INTERFACE, name))


async def ensure_trusted(device_props: Any) -> bool:
    """Set a device Trusted unless it is; return whether it had to be set.

    A Trusted state that can't be read counts as not trusted. Raises
    DBusError if setting it fails.
    """
    try:
        if await device_property(device_props, "Trusted"):
            return False
    except DBusError:
        pass
    await device_props.call_set(DEVICE_INTERFACE, "Trusted", Variant("b", True))
    return True


async def _call(bus: MessageBus, path: str, member: str, signature: str, body: list):
    """Call a Properties method on path; return the reply or raise its error."""
    reply = await bus.call(
        Message(
            destination=SERVICE,
            path=path,
            interface=PROPERTIES_INTERFACE,
            member=member,
            signature=signature,
            body=body,
        )
    )
    return raise_for_error(reply)


async def power_on(bus: MessageBus, adapter: str, timeout: float = 3.0) -> None:
    """Power on an adapter (given as its path) and wait until it is on.

    BlueZ answers once the adapter is on or failed to turn on. If someone
    else (e.g. bluetoothd at startup) is powering it on already, waits for
    that, again for up to timeout. Raises DBusError or TimeoutError if it
    doesn't come on.
    """
    try:
        async with asyncio.timeout(timeout):
            await _call(
                bus,
                adapter,
                "Set",
                "ssv",
                [ADAPTER_INTERFACE, "Powered", Variant("b", True)],
            )
    except DBusError as exc:
        if exc.type != "org.bluez.Error.Busy":
            raise
    else:
        return
    async with asyncio.timeout(timeout):
        while True:
            reply = await _call(
                bus, adapter, "Get", "ss", [ADAPTER_INTERFACE, "Powered"]
            )
            if variant_value(reply.body[0]):
                return
            await asyncio.sleep(0.25)
