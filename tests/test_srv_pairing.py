"""The REST server pairs through sudo without running request text as code.

Pairing as a normal user runs `sudo -n <python> -m skelly_ultra_srv.pair_cli`
with the values as separate arguments and the PIN on stdin. The request's
values are checked before anything runs as root.
"""

import asyncio
import io
import subprocess
import sys
from pathlib import Path

import pytest

from custom_components.skelly_ultra.skelly_ultra_srv import (
    pair_cli,
    pairing,
)
from custom_components.skelly_ultra.skelly_ultra_srv import (
    server as server_module,
)
from custom_components.skelly_ultra.skelly_ultra_srv.bluetooth_manager import (
    BluetoothManager,
)

MAC = "1E:59:33:E7:93:88"
HCI0 = "/org/bluez/hci0"
SRV_PARENT = Path(server_module.__file__).resolve().parent.parent


class FakeBtManager:
    def __init__(self) -> None:
        self.calls: list[tuple] = []

    async def pair_and_trust_by_mac(self, mac, pin, timeout, **kwargs) -> bool:
        self.calls.append((mac, pin, timeout, kwargs.get("adapter_path")))
        return True

    def get_device_adapter_path(self, mac):
        return HCI0


class FakeBleManager:
    def connected_adapter(self, address):
        return None

    async def pause_scanning(self) -> None:
        return None

    async def resume_scanning(self) -> None:
        return None


class FakeRequest:
    def __init__(self, data: dict) -> None:
        self.data = data

    async def json(self) -> dict:
        return self.data


def make_server() -> server_module.SkellyUltraServer:
    srv = object.__new__(server_module.SkellyUltraServer)
    srv.bt_manager = FakeBtManager()
    srv.ble_manager = FakeBleManager()
    srv._live_addresses = {}
    srv.debug_json = False
    return srv


@pytest.mark.parametrize(
    "fields",
    [
        {"timeout": "__import__('os').system('id') or 30"},
        {"timeout": True},
        {"timeout": 0},
        {"timeout": 1e9},
        {"timeout": "nan"},
        {"timeout": 10**400},
        {"pin": "1234\nimport os"},
        {"pin": ""},
        {"pin": ["1234"]},
        {"adapter_path": "/org/bluez/hci0'); import os; ('"},
        {"mac": "AA:BB:CC:DD:EE:FF'); import os; ('"},
    ],
)
async def test_bad_pairing_values_are_rejected(fields) -> None:
    srv = make_server()
    data = {"mac": MAC, "pin": "1234", **fields}
    response = await srv.handle_pair_and_trust_by_mac(FakeRequest(data))
    assert response.status == 400
    assert srv.bt_manager.calls == []


async def test_good_pairing_values_are_passed_on() -> None:
    srv = make_server()
    data = {"mac": MAC.lower(), "pin": 1234, "timeout": "45", "adapter_path": HCI0}
    response = await srv.handle_pair_and_trust_by_mac(FakeRequest(data))
    assert response.status == 200
    assert srv.bt_manager.calls == [(MAC, "1234", 45.0, HCI0)]


class FakeProcess:
    def __init__(self, returncode: int, stderr: bytes = b"") -> None:
        self.returncode = returncode
        self.stderr = stderr
        self.stdin_data: bytes | None = None
        self.pid = 4242

    async def communicate(self, data: bytes | None = None):
        self.stdin_data = data
        return None, self.stderr


def fake_exec(monkeypatch, process: FakeProcess) -> list[dict]:
    started: list[dict] = []

    async def create_subprocess_exec(*args, **kwargs):
        started.append({"args": list(args), **kwargs})
        return process

    monkeypatch.setattr(asyncio, "create_subprocess_exec", create_subprocess_exec)
    return started


def manager_without_scanner() -> BluetoothManager:
    return BluetoothManager(allow_scanner=False)


async def test_sudo_pairing_passes_values_as_arguments(monkeypatch) -> None:
    process = FakeProcess(pair_cli.EXIT_PAIRED)
    started = fake_exec(monkeypatch, process)
    manager = manager_without_scanner()

    assert await manager._pairing._pair_with_sudo(MAC.lower(), "1234", HCI0, 30)

    assert len(started) == 1
    assert started[0]["args"] == [
        "sudo",
        "-n",
        sys.executable,
        "-m",
        "skelly_ultra_srv.pair_cli",
        "--mac",
        MAC,
        "--adapter",
        HCI0,
        "--timeout",
        "30.0",
    ]
    assert started[0]["cwd"] == SRV_PARENT
    # So that sudo passes our SIGTERM on to pair_cli
    assert started[0]["start_new_session"] is True
    # The PIN only goes through stdin
    assert process.stdin_data == b"1234\n"
    assert "1234" not in " ".join(started[0]["args"])


@pytest.mark.parametrize(
    ("mac", "pin", "adapter", "timeout"),
    [
        ("not a mac", "1234", HCI0, 30),
        (MAC, "12 34", HCI0, 30),
        (MAC, "1234", "/org/bluez/hci0/../x", 30),
        (MAC, "1234", HCI0, "30); import os; (30"),
    ],
)
async def test_sudo_pairing_refuses_bad_values(
    monkeypatch, mac, pin, adapter, timeout
) -> None:
    started = fake_exec(monkeypatch, FakeProcess(pair_cli.EXIT_PAIRED))
    with pytest.raises(RuntimeError, match="Cannot pair"):
        await manager_without_scanner()._pairing._pair_with_sudo(
            mac, pin, adapter, timeout
        )
    assert started == []


async def test_sudo_password_needed_is_explained(monkeypatch) -> None:
    fake_exec(monkeypatch, FakeProcess(1, b"sudo: a password is required\n"))
    with pytest.raises(RuntimeError, match="passwordless sudo"):
        await manager_without_scanner()._pairing._pair_with_sudo(MAC, "1234", HCI0, 30)


async def test_failed_pairing_reports_its_last_line(monkeypatch) -> None:
    stderr = b"[pair_cli] INFO - Pairing\n[pair_cli] ERROR - Pairing failed: boom\n"
    fake_exec(monkeypatch, FakeProcess(pair_cli.EXIT_FAILED, stderr))
    with pytest.raises(RuntimeError, match=r"exit code 3\): .*Pairing failed: boom"):
        await manager_without_scanner()._pairing._pair_with_sudo(MAC, "1234", HCI0, 30)


class HangingProcess(FakeProcess):
    """A sudo pairing that never finishes; sudo passes SIGTERM on."""

    def __init__(self) -> None:
        super().__init__(None)
        self.signals: list[str] = []
        self.exited = asyncio.Event()

    async def communicate(self, data: bytes | None = None):
        await self.exited.wait()
        return None, b""

    def terminate(self) -> None:
        self.signals.append("TERM")
        self.returncode = -15
        self.exited.set()

    def kill(self) -> None:
        self.signals.append("KILL")
        self.returncode = -9
        self.exited.set()

    async def wait(self) -> int:
        await self.exited.wait()
        return self.returncode


async def test_a_hanging_sudo_pairing_is_terminated(monkeypatch) -> None:
    process = HangingProcess()
    fake_exec(monkeypatch, process)
    monkeypatch.setattr(pair_cli, "PAIRING_OVERHEAD", 0.0)
    monkeypatch.setattr(pairing, "SUDO_PAIRING_MARGIN", 0.0)
    with pytest.raises(RuntimeError, match="timed out after 1s"):
        await manager_without_scanner()._pairing._pair_with_sudo(MAC, "1234", HCI0, 1)
    # Terminated, not killed: sudo can't pass SIGKILL on to pair_cli
    assert process.signals == ["TERM"]


async def test_a_cancelled_sudo_pairing_is_terminated(monkeypatch) -> None:
    process = HangingProcess()
    started = fake_exec(monkeypatch, process)
    task = asyncio.create_task(
        manager_without_scanner()._pairing._pair_with_sudo(MAC, "1234", HCI0, 30)
    )
    while not started:
        await asyncio.sleep(0)
    await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert process.signals == ["TERM"]


def test_cli_gives_up_after_its_own_limit(monkeypatch, caplog) -> None:
    async def pair(*args):
        await asyncio.sleep(60)

    monkeypatch.setattr(pair_cli, "_pair", pair)
    monkeypatch.setattr(pair_cli, "PAIRING_OVERHEAD", 0.0)
    monkeypatch.setattr(pair_cli.os, "geteuid", lambda: 0)
    argv = ["--mac", MAC, "--adapter", HCI0, "--timeout", "1"]
    assert run_cli(monkeypatch, argv) == pair_cli.EXIT_FAILED
    assert "no result within 1 s" in caplog.text


def test_cli_reports_a_timeout_inside_the_pairing(monkeypatch, caplog) -> None:
    async def pair(*args):
        raise TimeoutError("D-Bus call timed out")

    monkeypatch.setattr(pair_cli, "_pair", pair)
    monkeypatch.setattr(pair_cli.os, "geteuid", lambda: 0)
    argv = ["--mac", MAC, "--adapter", HCI0, "--timeout", "30"]
    assert run_cli(monkeypatch, argv) == pair_cli.EXIT_FAILED
    assert "D-Bus call timed out" in caplog.text
    assert "no result within" not in caplog.text


def run_cli(monkeypatch, argv: list[str], stdin: str = "1234\n") -> int:
    monkeypatch.setattr(sys, "stdin", io.StringIO(stdin))
    return pair_cli.main(argv)


def test_cli_pairs_with_the_pin_from_stdin(monkeypatch) -> None:
    calls = []

    async def pair(mac, pin, adapter_path, timeout):
        calls.append((mac, pin, adapter_path, timeout))
        return True

    monkeypatch.setattr(pair_cli, "_pair", pair)
    monkeypatch.setattr(pair_cli.os, "geteuid", lambda: 0)
    argv = ["--mac", MAC.lower(), "--adapter", HCI0, "--timeout", "30"]
    assert run_cli(monkeypatch, argv) == pair_cli.EXIT_PAIRED
    assert calls == [(MAC, "1234", HCI0, 30.0)]


@pytest.mark.parametrize(
    ("argv", "stdin"),
    [
        (["--mac", "x", "--adapter", HCI0, "--timeout", "30"], "1234\n"),
        (["--mac", MAC, "--adapter", "hci0", "--timeout", "30"], "1234\n"),
        (["--mac", MAC, "--adapter", HCI0, "--timeout", "-1"], "1234\n"),
        (["--mac", MAC, "--adapter", HCI0, "--timeout", "30"], "\n"),
    ],
)
def test_cli_rejects_bad_values(monkeypatch, argv, stdin) -> None:
    async def pair(*args):
        raise AssertionError("must not pair")

    monkeypatch.setattr(pair_cli, "_pair", pair)
    monkeypatch.setattr(pair_cli.os, "geteuid", lambda: 0)
    assert run_cli(monkeypatch, argv, stdin) == pair_cli.EXIT_BAD_ARGUMENTS


def test_cli_rejects_missing_arguments(monkeypatch) -> None:
    with pytest.raises(SystemExit) as exit_info:
        run_cli(monkeypatch, ["--mac", MAC, "--adapter", HCI0])
    assert exit_info.value.code == pair_cli.EXIT_BAD_ARGUMENTS


def test_cli_refuses_to_run_without_root(monkeypatch) -> None:
    monkeypatch.setattr(pair_cli.os, "geteuid", lambda: 1000)
    argv = ["--mac", MAC, "--adapter", HCI0, "--timeout", "30"]
    assert run_cli(monkeypatch, argv) == pair_cli.EXIT_BAD_ARGUMENTS


def test_cli_reports_a_failed_pairing(monkeypatch) -> None:
    async def pair(*args):
        raise RuntimeError("Pairing failed: boom")

    monkeypatch.setattr(pair_cli, "_pair", pair)
    monkeypatch.setattr(pair_cli.os, "geteuid", lambda: 0)
    argv = ["--mac", MAC, "--adapter", HCI0, "--timeout", "30"]
    assert run_cli(monkeypatch, argv) == pair_cli.EXIT_FAILED


def test_cli_runs_as_a_module_from_the_package_parent() -> None:
    # What _pair_with_sudo starts (minus sudo), with a value it must refuse
    result = subprocess.run(
        [sys.executable, "-m", "skelly_ultra_srv.pair_cli", "--mac", "bad"]
        + ["--adapter", HCI0, "--timeout", "30"],
        cwd=SRV_PARENT,
        input="1234\n",
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == pair_cli.EXIT_BAD_ARGUMENTS, result.stderr
    assert "Not a MAC address" in result.stderr
