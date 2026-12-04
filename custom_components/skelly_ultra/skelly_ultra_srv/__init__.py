"""Skelly Ultra REST server.

Plays audio on Skellys over Bluetooth Classic (live mode) and proxies their
BLE connections for Home Assistant hosts without a nearby adapter.
"""

from __future__ import annotations

import sys
from pathlib import Path

__version__ = "1.0.0"


def _put_integration_folder_last() -> None:
    """Move the folder holding this package behind the standard library.

    `python -m skelly_ultra_srv` (and run_server.py, and the sudo pairing)
    run from custom_components/skelly_ultra, which puts that folder first
    on sys.path. The HA integration there has a select.py, which then
    shadows the standard library's select module, so asyncio fails to
    import. Pythons that build select in (like many distributions') don't
    show it; GitHub's and the official Docker images' do.
    """
    folder = Path(__file__).resolve().parent.parent

    def is_folder(entry: object) -> bool:
        if not isinstance(entry, str):
            return False
        try:
            return Path(entry or ".").resolve() == folder
        except (OSError, RuntimeError):
            return False

    entries = [p for p in sys.path if is_folder(p)]
    if entries:
        sys.path[:] = [p for p in sys.path if p not in entries]
        sys.path.append(str(folder))


_put_integration_folder_last()
