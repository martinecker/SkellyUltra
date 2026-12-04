"""One entry point runs the REST server, with options from argv or env vars.

`python -m skelly_ultra_srv`, run_server.py, Docker and systemd all go
through cli.main(), which uses web.run_app so SIGINT/SIGTERM run the app's
cleanup. The older `python -m skelly_ultra_srv.server` still works.
"""

import os
import queue
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from custom_components.skelly_ultra.skelly_ultra_srv import cli

SRV_PARENT = Path(cli.__file__).resolve().parent.parent


def test_defaults() -> None:
    args = cli.parse_args([], {})
    assert (args.host, args.port) == ("0.0.0.0", 8765)
    assert not (args.keepalive or args.verbose or args.debug_json)
    assert args.log_filter == ""


def test_environment_sets_options() -> None:
    args = cli.parse_args(
        [],
        {
            "SKELLY_HOST": "127.0.0.1",
            "SKELLY_PORT": "9000",
            "SKELLY_KEEPALIVE": "1",
            "SKELLY_VERBOSE": "true",
            "SKELLY_DEBUG_JSON": "Yes",
            "SKELLY_LOG_FILTER": "skelly_ultra_srv.audio_player",
        },
    )
    assert (args.host, args.port) == ("127.0.0.1", 9000)
    assert args.keepalive and args.verbose and args.debug_json
    assert args.log_filter == "skelly_ultra_srv.audio_player"


def test_command_line_wins() -> None:
    env = {"SKELLY_PORT": "9000", "SKELLY_KEEPALIVE": "1"}
    args = cli.parse_args(["--port", "9100", "--no-keepalive"], env)
    assert args.port == 9100
    assert not args.keepalive


def test_off_values_and_command_line_flags() -> None:
    args = cli.parse_args(
        ["--keepalive", "-v"], {"SKELLY_KEEPALIVE": "0", "SKELLY_VERBOSE": "off"}
    )
    assert args.keepalive and args.verbose


@pytest.mark.parametrize(
    ("argv", "env"),
    [
        ([], {"SKELLY_KEEPALIVE": "maybe"}),
        ([], {"SKELLY_PORT": "http"}),
        ([], {"SKELLY_PORT": "70000"}),
        (["--port", "0"], {}),
        (["--unknown"], {}),
    ],
)
def test_bad_values_are_usage_errors(argv, env) -> None:
    with pytest.raises(SystemExit) as exit_info:
        cli.parse_args(argv, env)
    assert exit_info.value.code == 2


def test_main_runs_the_app(monkeypatch) -> None:
    created: list[dict] = []
    ran: list[tuple] = []

    class FakeServer:
        def __init__(self, **kwargs) -> None:
            created.append(kwargs)
            self.app = object()

    def run_app(app, **kwargs) -> None:
        ran.append((app, kwargs))

    monkeypatch.setattr(cli, "SkellyUltraServer", FakeServer)
    monkeypatch.setattr(cli.web, "run_app", run_app)
    monkeypatch.setattr(cli, "_setup_logging", lambda *args: None)
    monkeypatch.setenv("SKELLY_KEEPALIVE", "1")

    cli.main(["--port", "9001", "--debug-json"])

    assert created == [{"debug_json": True, "keepalive": True}]
    assert ran[0][1] == {
        "host": "0.0.0.0",
        "port": 9001,
        "shutdown_timeout": cli.SHUTDOWN_TIMEOUT,
        "print": None,
    }


def test_run_server_script_takes_the_same_options() -> None:
    result = subprocess.run(
        [sys.executable, str(SRV_PARENT / "skelly_ultra_srv" / "run_server.py")]
        + ["--help"],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "--keepalive" in result.stdout
    assert "SKELLY_KEEPALIVE" in result.stdout


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


# Starts the server as Docker and systemd do
START = ["-m", "skelly_ultra_srv"]
# As older Docker and systemd setups do
START_OLD = ["-m", "skelly_ultra_srv.server"]
# Makes /health take a minute, like a long poll or a pairing
# skelly_ultra_srv first: run from the integration's folder, its import
# keeps the integration's select.py from shadowing the one asyncio needs
START_SLOW_CODE = """
from skelly_ultra_srv import cli, server
import asyncio

async def slow(self, request, data):
    await asyncio.sleep(60)
    return {}

server.SkellyUltraServer.handle_health = server.json_endpoint(
    "health", body="none"
)(slow)
cli.main()
"""


class ServerProcess:
    """The server in a subprocess, its stderr read by a thread."""

    def __init__(self, args: list[str], **env_vars: str) -> None:
        self.port = free_port()
        env = {
            **os.environ,
            "SKELLY_HOST": "127.0.0.1",
            "SKELLY_PORT": str(self.port),
            **env_vars,
        }
        self.process = subprocess.Popen(
            [sys.executable, *args],
            cwd=SRV_PARENT,
            env=env,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.lines: queue.Queue[str] = queue.Queue()
        self.seen: list[str] = []
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        assert self.process.stderr is not None
        for line in self.process.stderr:
            self.lines.put(line)

    def wait_for(self, text: str, timeout: float) -> None:
        deadline = time.monotonic() + timeout
        while not any(text in line for line in self.seen):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                pytest.fail(f"no {text!r} within {timeout} s:\n{''.join(self.seen)}")
            try:
                self.seen.append(self.lines.get(timeout=remaining))
            except queue.Empty:
                continue

    def stop(self) -> None:
        if self.process.poll() is None:
            self.process.kill()
        self.process.wait(timeout=10)


def connect(port: int) -> socket.socket:
    """Connect once the server listens (it does after its startup hooks)."""
    deadline = time.monotonic() + 10
    while True:
        try:
            return socket.create_connection(("127.0.0.1", port), timeout=5)
        except ConnectionRefusedError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.1)


@pytest.mark.parametrize(
    ("start", "sig"),
    [(START, signal.SIGTERM), (START, signal.SIGINT), (START_OLD, signal.SIGTERM)],
    ids=["package-SIGTERM", "package-SIGINT", "old-module-SIGTERM"],
)
def test_a_signal_runs_the_cleanup(socket_enabled, start, sig) -> None:
    # Without BlueZ the scanners log errors, but the app starts and stops.
    # The lines it waits for come from server.py's logger, so they also
    # show that it is named skelly_ultra_srv.server for --log-filter.
    server = ServerProcess(start, SKELLY_LOG_FILTER="skelly_ultra_srv.server")
    try:
        server.wait_for("background scanner started", timeout=30)
        # A signal during startup ends the server without its cleanup
        connect(server.port).close()
        server.process.send_signal(sig)
        server.wait_for("BLE session manager stopped", timeout=15)
        assert server.process.wait(timeout=15) == 0
    finally:
        server.stop()


def test_a_running_request_does_not_hold_up_the_cleanup(socket_enabled) -> None:
    server = ServerProcess(["-c", START_SLOW_CODE])
    try:
        server.wait_for("background scanner started", timeout=30)
        with connect(server.port) as conn:
            conn.sendall(b"GET /health HTTP/1.1\r\nHost: test\r\n\r\n")
            time.sleep(0.5)
            stopped_at = time.monotonic()
            server.process.send_signal(signal.SIGTERM)
            # Well before `docker stop` kills the server after 10 s
            server.wait_for("BLE session manager stopped", timeout=8)
        assert time.monotonic() - stopped_at < 8
        assert server.process.wait(timeout=15) == 0
    finally:
        server.stop()


@pytest.mark.parametrize(
    "code", ["pass", f"import sys; sys.path.insert(0, {str(SRV_PARENT)!r})"]
)
def test_the_integration_folder_does_not_shadow_the_standard_library(code) -> None:
    # Run from custom_components/skelly_ultra (like -m and run_server.py),
    # whose select.py would shadow the standard library's select
    check = (
        f"{code}; import skelly_ultra_srv, asyncio, os, select, sys; "
        "from pathlib import Path; "
        "here = Path.cwd().resolve(); "
        "first = [Path(p or '.').resolve() for p in sys.path].index(here); "
        "stdlib = [Path(p or '.').resolve() for p in sys.path].index("
        "Path(os.__file__).resolve().parent); "
        "assert first > stdlib, sys.path; "
        "assert getattr(select, '__file__', '').find(str(here)) < 0, select"
    )
    result = subprocess.run(
        [sys.executable, "-c", check],
        cwd=SRV_PARENT,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr
