"""Pair and trust one Bluetooth device, as root.

The server runs as a normal user and starts this through `sudo -n` when a
device has to be paired (registering BlueZ's pairing agent needs root):

    python -m skelly_ultra_srv.pair_cli --mac AA:BB:CC:DD:EE:FF \
        --adapter /org/bluez/hci0 --timeout 30

The PIN is read from the first line of stdin, so it doesn't show up in the
process list. Every value is checked here again, since anyone who may run
this through sudo can pass anything.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import math
import os
import re
import sys

# Exit codes. 1 is left out: sudo -n exits with 1 when it needs a password,
# and so does Python on an uncaught exception.
EXIT_PAIRED = 0
EXIT_FAILED = 3
EXIT_BAD_ARGUMENTS = 4

MIN_TIMEOUT = 1.0
MAX_TIMEOUT = 300.0
# Time a pairing takes on top of its timeout for the device: Python start-up,
# preparing the adapter and discovery (up to 8 s) before pairing, trusting after
PAIRING_OVERHEAD = 30.0

_MAC_RE = re.compile(r"[0-9A-Fa-f]{2}(:[0-9A-Fa-f]{2}){5}")
_ADAPTER_RE = re.compile(r"/org/bluez/hci[0-9]+")
# BlueZ asks for a PIN of up to 16 characters (or a 6-digit passkey)
_PIN_RE = re.compile(r"[0-9A-Za-z]{1,16}")

_LOGGER = logging.getLogger(__name__)


def check_mac(mac: object) -> str:
    """Return mac in upper case, or raise ValueError if it isn't a MAC address."""
    if not isinstance(mac, str) or not _MAC_RE.fullmatch(mac):
        raise ValueError(f"Not a MAC address: {mac!r}")
    return mac.upper()


def check_adapter_path(adapter_path: object) -> str:
    """Return a BlueZ adapter path like /org/bluez/hci0, or raise ValueError."""
    if not isinstance(adapter_path, str) or not _ADAPTER_RE.fullmatch(adapter_path):
        raise ValueError(f"Not a Bluetooth adapter path: {adapter_path!r}")
    return adapter_path


def check_pin(pin: object) -> str:
    """Return the PIN as a string, or raise ValueError.

    1 to 16 letters or digits; a number is taken as its digits.
    """
    if isinstance(pin, int) and not isinstance(pin, bool) and pin >= 0:
        pin = str(pin)
    if not isinstance(pin, str) or not _PIN_RE.fullmatch(pin):
        raise ValueError("The PIN must be 1 to 16 letters or digits")
    return pin


def check_timeout(timeout: object) -> float:
    """Return a pairing timeout in seconds, or raise ValueError."""
    try:
        # A JSON true/false is not a number of seconds
        value = math.nan if isinstance(timeout, bool) else float(timeout)  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError):
        raise ValueError("The timeout must be a number of seconds") from None
    if not math.isfinite(value) or not MIN_TIMEOUT <= value <= MAX_TIMEOUT:
        raise ValueError(
            f"The timeout must be between {MIN_TIMEOUT:.0f} and "
            f"{MAX_TIMEOUT:.0f} seconds"
        )
    return value


def _parse_args(argv: list[str]) -> argparse.Namespace:
    """Parse the command line; exit with EXIT_BAD_ARGUMENTS on errors."""

    class Parser(argparse.ArgumentParser):
        def error(self, message: str):  # type: ignore[override]
            self.print_usage(sys.stderr)
            print(f"pair_cli: {message}", file=sys.stderr)
            sys.exit(EXIT_BAD_ARGUMENTS)

    parser = Parser(prog="python -m skelly_ultra_srv.pair_cli")
    parser.add_argument("--mac", required=True)
    parser.add_argument("--adapter", required=True)
    parser.add_argument("--timeout", required=True)
    return parser.parse_args(argv)


async def _pair(mac: str, pin: str, adapter_path: str, timeout: float) -> bool:
    """Pair and trust the device with a BluetoothManager of our own."""
    # Imported here: pairing (and so bluetooth_manager) imports this module
    from .bluetooth_manager import BluetoothManager

    manager = BluetoothManager(allow_scanner=False)
    return await manager.pair_and_trust_by_mac(
        mac, pin, timeout, adapter_path=adapter_path
    )


async def _pair_within(mac: str, pin: str, adapter_path: str, timeout: float) -> bool:
    """Pair, giving up after timeout + PAIRING_OVERHEAD."""
    limit = timeout + PAIRING_OVERHEAD
    try:
        async with asyncio.timeout(limit) as deadline:
            return await _pair(mac, pin, adapter_path, timeout)
    except TimeoutError:
        if not deadline.expired():
            raise  # A timeout inside the pairing, reported as it is
        raise RuntimeError(f"no result within {limit:.0f} s") from None


def main(argv: list[str] | None = None) -> int:
    """Run one pairing; return the exit code."""
    logging.basicConfig(
        level=logging.INFO,
        format="[skelly_ultra_srv.pair_cli] %(levelname)s - %(message)s",
        stream=sys.stderr,
    )
    args = _parse_args(sys.argv[1:] if argv is None else argv)
    try:
        mac = check_mac(args.mac)
        adapter_path = check_adapter_path(args.adapter)
        timeout = check_timeout(args.timeout)
        pin = check_pin(sys.stdin.readline().rstrip("\r\n"))
    except ValueError as exc:
        _LOGGER.error("%s", exc)
        return EXIT_BAD_ARGUMENTS
    if os.geteuid() != 0:
        # Not root, so pairing would start sudo again
        _LOGGER.error("Must run as root (through sudo)")
        return EXIT_BAD_ARGUMENTS

    _LOGGER.info("Pairing %s on %s", mac, adapter_path)
    try:
        paired = asyncio.run(_pair_within(mac, pin, adapter_path, timeout))
    except Exception as exc:  # noqa: BLE001 - reported through the exit code
        _LOGGER.error("Pairing failed: %s", exc)
        return EXIT_FAILED
    return EXIT_PAIRED if paired else EXIT_FAILED


if __name__ == "__main__":
    sys.exit(main())
