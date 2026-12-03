"""pw-play, the keep-alive pw-cat and wpctl can't hang the server.

Their stderr used to be read only after they exited, so one that wrote more
than a pipe holds (64 KB) blocked forever, and a wpctl that timed out was
left running.
"""

import asyncio
import logging

from custom_components.skelly_ultra.skelly_ultra_srv import (
    audio_player,
    pipewire_utils,
)
from custom_components.skelly_ultra.skelly_ultra_srv.audio_player import (
    AudioPlayer,
    PlaybackSession,
)

MAC = "1E:59:33:E7:93:AA"
NODE = "bluez_output.1E_59_33_E7_93_AA.1"
# 200 KB of numbered lines on stderr, then exit 3
NOISY = "seq 1 30000 | sed 's/^/pipewire complains: /' >&2; exit 3"


async def test_playback_writing_lots_to_stderr_does_not_block(caplog) -> None:
    caplog.set_level(logging.DEBUG, logger=audio_player.__name__)
    player = AudioPlayer()
    process = await asyncio.create_subprocess_exec(
        "sh",
        "-c",
        NOISY,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    session = PlaybackSession(process, "clip.wav", MAC, 1)
    player._playback_sessions[MAC] = session

    async with asyncio.timeout(10):
        await player._monitor_playback(MAC, session)

    assert process.returncode == 3
    assert MAC not in player._playback_sessions
    debug = [r for r in caplog.records if r.levelno == logging.DEBUG]
    # Logged up to the cap, then one note
    assert len([r for r in debug if "pipewire complains" in r.getMessage()]) == (
        audio_player._STDERR_LOG_LINES
    )
    assert any("further output not logged" in r.getMessage() for r in debug)
    # The exit warning carries the last lines
    warning = next(r for r in caplog.records if r.levelno == logging.WARNING)
    assert "pipewire complains: 30000" in warning.getMessage()
    assert "pipewire complains: 29995" not in warning.getMessage()


async def test_keepalive_writing_lots_to_stderr_does_not_block(
    monkeypatch, caplog
) -> None:
    caplog.set_level(logging.INFO, logger=audio_player.__name__)
    # pw-cat's options follow and become the shell's $0, $1, ...
    monkeypatch.setattr(audio_player, "_KEEPALIVE_ARGS", ["sh", "-c", NOISY])
    player = AudioPlayer(keepalive=True)
    await player.start_keepalive(MAC, NODE)

    try:
        async with asyncio.timeout(10):
            while MAC in player._keepalives:
                await asyncio.sleep(0.05)
    finally:
        await player.close()

    exited = [
        r.getMessage() for r in caplog.records if "exited with code 3" in r.getMessage()
    ]
    assert exited
    assert exited[0].endswith("pipewire complains: 30000")


async def test_a_very_long_stderr_line_is_skipped() -> None:
    reader = asyncio.StreamReader(limit=16)
    reader.feed_data(b"x" * 100 + b"\nlast\n")
    reader.feed_eof()

    assert await audio_player._read_stderr(reader, "test") == "(line too long)\nlast"


async def test_wpctl_timeout_kills_it(monkeypatch) -> None:
    started: list[asyncio.subprocess.Process] = []
    real_exec = asyncio.create_subprocess_exec

    async def find_node(node_name: str) -> dict[str, object]:
        return {"id": 42}

    async def hanging_wpctl(*args, **kwargs):
        process = await real_exec("sleep", "60", **kwargs)
        started.append(process)
        return process

    monkeypatch.setattr(pipewire_utils, "_find_node", find_node)
    monkeypatch.setattr(pipewire_utils, "WPCTL_TIMEOUT", 0.1)
    monkeypatch.setattr(pipewire_utils.asyncio, "create_subprocess_exec", hanging_wpctl)

    assert await pipewire_utils.set_node_volume(NODE, 1.0) is False

    assert started[0].returncode is not None


async def test_stopping_playback_ends_its_monitor_quietly(caplog) -> None:
    caplog.set_level(logging.INFO, logger=audio_player.__name__)
    player = AudioPlayer()
    process = await asyncio.create_subprocess_exec(
        "sh",
        "-c",
        "echo starting >&2; exec sleep 60",
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    # As if played by request 1, so a later stop() replaces it
    player._request_seq = 1
    session = PlaybackSession(process, "clip.wav", MAC, 1)
    player._playback_sessions[MAC] = session
    monitor = asyncio.create_task(player._monitor_playback(MAC, session))
    await asyncio.sleep(0.1)

    async with asyncio.timeout(10):
        await player.stop(MAC)
        await monitor

    assert not player.is_playing(MAC)
    assert "Playback ended: clip.wav" in caplog.text
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]


async def test_a_failing_stderr_read_still_waits_for_the_process() -> None:
    class BrokenReader:
        async def readline(self) -> bytes:
            raise OSError("broken pipe")

    assert await audio_player._read_stderr(BrokenReader(), "test") == ""


async def test_missing_wpctl_is_reported(monkeypatch) -> None:
    async def find_node(node_name: str) -> dict[str, object]:
        return {"id": 42}

    async def no_wpctl(*args, **kwargs):
        raise FileNotFoundError("wpctl")

    monkeypatch.setattr(pipewire_utils, "_find_node", find_node)
    monkeypatch.setattr(pipewire_utils.asyncio, "create_subprocess_exec", no_wpctl)

    assert await pipewire_utils.set_node_volume(NODE, 1.0) is False
