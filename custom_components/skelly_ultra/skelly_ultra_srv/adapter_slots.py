"""Bookkeeping of the Bluetooth adapters for classic (audio) links.

Each adapter carries at most one Skelly's audio link. A Skelly stays paired
on the adapters it paired on, which are reserved for it, so other Skellys
pair elsewhere while there is another adapter.
"""

from __future__ import annotations

import asyncio


class AdapterSlots:
    """The adapters in use, the device each one carries and where devices are paired.

    Pairing, connecting and disconnecting read and update this across
    awaits. Locks, always taken in this order:
    - per device (MAC): one pair/connect/disconnect per device
    - pairing: one pairing at a time, as they share one agent path and may
      take another device's adapter reservation
    - per adapter: one pairing or connect per adapter, so connects to
      devices on different adapters run side by side

    MACs are upper case.
    """

    def __init__(self) -> None:
        """Start with no adapters."""
        # Powered adapters, sorted
        self.paths: list[str] = []
        # Adapters left out because they aren't powered
        self.unpowered: set[str] = set()
        # Adapter -> MAC of the device connected on it
        self._occupants: dict[str, str | None] = {}
        # MAC -> adapters the device is paired on
        self._paired_on: dict[str, list[str]] = {}
        self._next_index = 0
        self._device_locks: dict[str, asyncio.Lock] = {}
        self.pairing_lock = asyncio.Lock()
        self._adapter_locks: dict[str, asyncio.Lock] = {}

    def update(self, paths: list[str], unpowered: set[str]) -> set[str]:
        """Use these adapters from now on; return the ones that went away."""
        removed = set(self._occupants) - set(paths)
        for path in removed:
            del self._occupants[path]
        for path in paths:
            self._occupants.setdefault(path, None)
        self.paths = paths
        self.unpowered = unpowered
        return removed

    def device_lock(self, mac: str) -> asyncio.Lock:
        """Return the lock for pairing/connecting/disconnecting one device."""
        return self._device_locks.setdefault(mac, asyncio.Lock())

    def adapter_lock(self, adapter_path: str) -> asyncio.Lock:
        """Return the lock for pairing/connecting a device on one adapter."""
        return self._adapter_locks.setdefault(adapter_path, asyncio.Lock())

    def occupant(self, adapter_path: str) -> str | None:
        """Return the MAC of the device connected on the adapter."""
        return self._occupants.get(adapter_path)

    def connected_adapter(self, mac: str) -> str | None:
        """Return the adapter the device is connected on."""
        return next(
            (path for path, occupant in self._occupants.items() if occupant == mac),
            None,
        )

    def occupy(self, adapter_path: str, mac: str) -> None:
        """Record the device connected on the adapter (and on no other)."""
        self.free(mac)
        self._occupants[adapter_path] = mac
        self.remember(mac, adapter_path)

    def free(self, mac: str, adapter_path: str | None = None) -> None:
        """Record the device as connected nowhere, or not on adapter_path."""
        for path, occupant in self._occupants.items():
            if occupant == mac and adapter_path in (None, path):
                self._occupants[path] = None

    def available(self, adapter_path: str, mac: str | None = None) -> bool:
        """Return whether nothing (or only mac) is connected on the adapter."""
        return self.occupant(adapter_path) in (None, mac)

    def remember(self, mac: str, adapter_path: str | None) -> None:
        """Record that the device is paired on the adapter."""
        if not adapter_path:
            return
        adapters = self._paired_on.setdefault(mac, [])
        if adapter_path not in adapters:
            adapters.append(adapter_path)

    def forget(self, mac: str, adapter_path: str | None = None) -> None:
        """Forget that the device is paired on the adapter, or anywhere."""
        if adapter_path is None:
            self._paired_on.pop(mac, None)
            return
        adapters = self._paired_on.get(mac)
        if not adapters:
            return
        if adapter_path in adapters:
            adapters.remove(adapter_path)
        if not adapters:
            del self._paired_on[mac]

    def known(self, mac: str) -> list[str]:
        """Return the adapters the device is known to be paired on."""
        return list(self._paired_on.get(mac, []))

    def idle_known(self, mac: str) -> list[str]:
        """Return the device's adapters that are in use and carry no link.

        Forgets adapters that went away, unless they are only unpowered.
        """
        idle: list[str] = []
        for path in self.known(mac):
            if path not in self.paths:
                if path not in self.unpowered:
                    self.forget(mac, path)
                continue
            if self.occupant(path) is None:
                idle.append(path)
        return idle

    def reserved_for_others(self, mac: str | None = None) -> set[str]:
        """Return the adapters devices other than mac are paired on."""
        return {
            path
            for other, adapters in self._paired_on.items()
            if other != mac
            for path in adapters
        }

    def reserving(self, adapter_path: str, mac: str) -> list[str]:
        """Return the devices other than mac that are paired on the adapter."""
        return [
            other
            for other, adapters in self._paired_on.items()
            if other != mac and adapter_path in adapters
        ]

    def find_available(self, mac: str | None = None) -> str | None:
        """Return the next free adapter no other device is paired on, in turn."""
        if not self.paths:
            return None
        reserved = self.reserved_for_others(mac)
        for offset in range(len(self.paths)):
            index = (self._next_index + offset) % len(self.paths)
            path = self.paths[index]
            if path not in reserved and self.available(path, mac):
                self._next_index = (index + 1) % len(self.paths)
                return path
        return None
