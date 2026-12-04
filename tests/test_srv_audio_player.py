"""AudioPlayer starts and stops playback in request order.

Plays and stops can overlap (a play waits for a speaker's PipeWire node, a
multi-target play goes through its targets one by one). Each request gets a
number, and an older request never stops or replaces a newer one's
playback. These run the real AudioPlayer with fake pw-play processes.
"""

import asyncio
import signal
from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from custom_components.skelly_ultra.skelly_ultra_srv import audio_player
from custom_components.skelly_ultra.skelly_ultra_srv.audio_player import (
    AudioPlayer,
    PlayResult,
)

A = "1E:59:33:E7:93:AA"
B = "1E:59:33:E7:93:BB"


class FakeProcess:
    """A pw-play that runs until terminated or finish() is called."""

    def __init__(self, file: str, target: str | None) -> None:
        self.file = file
        self.target = target
        self.returncode: int | None = None
        self.stderr = asyncio.StreamReader()
        self._done = asyncio.Event()

    def finish(self, returncode: int = 0) -> None:
        if self.returncode is None:
            self.returncode = returncode
            self.stderr.feed_eof()
            self._done.set()

    def terminate(self) -> None:
        self.finish(-signal.SIGTERM)

    def kill(self) -> None:
        self.finish(-signal.SIGKILL)

    async def wait(self) -> int:
        await self._done.wait()
        assert self.returncode is not None
        return self.returncode


class Harness:
    """Fake pw-play and node lookup, recording what happens in order."""

    def __init__(self, monkeypatch, tmp_path: Path) -> None:
        self.tmp_path = tmp_path
        self.events: list[str] = []
        self.processes: list[FakeProcess] = []
        # Target -> event a node lookup for it waits for (set = no wait)
        self.node_ready: dict[str, asyncio.Event] = {}
        self.active: list[bool] = []

        async def resolve(target: str) -> str:
            self.events.append(f"resolve {target}")
            ready = self.node_ready.get(target)
            if ready is not None:
                await ready.wait()
            return f"bluez_output.{target.replace(':', '_')}.1"

        async def set_volume(node: str, volume: float) -> bool:
            return True

        async def spawn(*cmd, **kwargs) -> FakeProcess:
            target = cmd[cmd.index("--target") + 1] if "--target" in cmd else None
            process = FakeProcess(Path(cmd[-1]).name, target)
            self.processes.append(process)
            self.events.append(f"spawn {process.file}")
            original = process.terminate

            def terminate() -> None:
                self.events.append(f"terminate {process.file}")
                original()

            process.terminate = terminate  # type: ignore[method-assign]
            return process

        async def on_active_change(active: bool) -> None:
            self.active.append(active)

        monkeypatch.setattr(audio_player, "resolve_bluez_output_node", resolve)
        monkeypatch.setattr(audio_player, "set_node_volume", set_volume)
        monkeypatch.setattr(audio_player.asyncio, "create_subprocess_exec", spawn)
        self.player = AudioPlayer(on_active_change=on_active_change)

    def clip(self, name: str) -> str:
        path = self.tmp_path / name
        path.write_bytes(b"RIFF")
        return str(path)

    def block(self, target: str) -> asyncio.Event:
        """Make node lookups for target wait until the event is set."""
        event = self.node_ready[target] = asyncio.Event()
        return event

    def playing(self) -> dict[str, str]:
        """Session key -> file name of what is playing now."""
        return {
            key: Path(file).name
            for key, (file, running) in self.player.get_all_sessions().items()
            if running
        }


async def settle() -> None:
    for _ in range(20):
        await asyncio.sleep(0)


@pytest.fixture
async def harness(monkeypatch, tmp_path) -> AsyncIterator[Harness]:
    harness = Harness(monkeypatch, tmp_path)
    yield harness
    # Stop what still plays and end its monitor tasks
    await harness.player.close()


async def test_a_new_play_stops_the_old_one_before_starting(harness) -> None:
    player = harness.player
    assert (await player.play(harness.clip("one.wav"), [A])).result is (
        PlayResult.SUCCESS
    )
    assert (await player.play(harness.clip("two.wav"), [A])).result is (
        PlayResult.SUCCESS
    )
    assert [e for e in harness.events if not e.startswith("resolve")] == [
        "spawn one.wav",
        "terminate one.wav",
        "spawn two.wav",
    ]
    assert harness.playing() == {A: "two.wav"}


async def test_a_stop_right_after_a_play_stops_it(harness) -> None:
    player = harness.player
    ready = harness.block(A)
    play = asyncio.create_task(player.play(harness.clip("one.wav"), [A]))
    await settle()
    # The play is still looking up the node; the stop waits for it
    stop = asyncio.create_task(player.stop(A))
    await settle()
    assert not stop.done()
    ready.set()
    await play
    assert await stop is PlayResult.SUCCESS
    assert harness.events[-2:] == ["spawn one.wav", "terminate one.wav"]
    assert harness.playing() == {}


async def test_an_older_play_does_not_replace_a_newer_one(harness) -> None:
    player = harness.player
    ready = harness.block(A)
    # Plays on A, then B; waits on A meanwhile
    older = asyncio.create_task(player.play(harness.clip("older.wav"), [A, B]))
    await settle()
    newer = await player.play(harness.clip("newer.wav"), [B])
    assert newer.result is PlayResult.SUCCESS
    ready.set()
    assert (await older).result is PlayResult.SUCCESS
    # The older play started on A but left B to the newer one
    assert harness.playing() == {A: "older.wav", B: "newer.wav"}
    assert "terminate newer.wav" not in harness.events


async def test_a_stop_of_all_ends_an_older_play_still_going_through_targets(
    harness,
) -> None:
    player = harness.player
    ready = harness.block(A)
    older = asyncio.create_task(player.play(harness.clip("older.wav"), [A, B]))
    await settle()
    stop = asyncio.create_task(player.stop())
    await settle()
    ready.set()
    await older
    assert await stop is PlayResult.SUCCESS
    # Stopped on A once it started there, and never started on B
    assert harness.events.count("spawn older.wav") == 1
    assert "terminate older.wav" in harness.events
    assert f"resolve {B}" not in harness.events
    assert harness.playing() == {}


async def test_a_play_after_a_stop_of_all_keeps_playing(harness) -> None:
    player = harness.player
    # B played before, so the stop of all goes through it too
    await player.play(harness.clip("earlier.wav"), [B])
    harness.processes[0].finish()
    await settle()
    ready = harness.block(A)
    older = asyncio.create_task(player.play(harness.clip("older.wav"), [A]))
    await settle()
    # The stop of all waits for A's lock while the older play looks up A's
    # node, and a newer play starts on B meanwhile
    stop = asyncio.create_task(player.stop())
    await settle()
    newer = await player.play(harness.clip("newer.wav"), [B])
    assert newer.result is PlayResult.SUCCESS
    ready.set()
    await older
    assert await stop is PlayResult.SUCCESS
    # The stop ended older.wav, but not newer.wav, which came after it
    assert "terminate older.wav" in harness.events
    assert harness.playing() == {B: "newer.wav"}


async def test_an_untargeted_play_stops_every_speaker(harness) -> None:
    player = harness.player
    await player.play(harness.clip("one.wav"), [A])
    await player.play(harness.clip("two.wav"), [B])
    await player.play(harness.clip("all.wav"))
    assert harness.playing() == {"default": "all.wav"}
    assert {"terminate one.wav", "terminate two.wav"} <= set(harness.events)


async def test_a_targeted_play_does_not_stop_other_speakers(harness) -> None:
    player = harness.player
    await player.play(harness.clip("one.wav"), [A])
    await player.play(harness.clip("two.wav"), [B])
    assert harness.playing() == {A: "one.wav", B: "two.wav"}


async def test_active_is_reported_once_per_stretch_of_playback(harness) -> None:
    player = harness.player
    await player.play(harness.clip("one.wav"), [A])
    await player.play(harness.clip("two.wav"), [B])
    assert harness.active == [True]
    harness.processes[0].finish()
    await settle()
    assert harness.active == [True]
    harness.processes[1].finish()
    await settle()
    assert harness.active == [True, False]
    assert harness.playing() == {}


async def test_an_unreachable_target_is_reported(harness, monkeypatch) -> None:
    async def no_node(target: str) -> None:
        return None

    monkeypatch.setattr(audio_player, "resolve_bluez_output_node", no_node)
    response = await harness.player.play(harness.clip("one.wav"), [A])
    assert response.result is PlayResult.TARGET_UNREACHABLE
    assert response.unreachable_targets == [A]
    assert harness.processes == []
    assert harness.active == []
