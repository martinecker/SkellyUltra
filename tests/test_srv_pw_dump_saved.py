"""pw-dump parsing still finds a Skelly's sink in a real dump.

fixtures/pw_dump_pi.json is pw-dump output from the Raspberry Pi with two
Skellys in live mode: their bluez_output sinks (nodes 80 and 86) with their
cards and ports, and the Pi's built-in audio sink. Host and user details are
removed, and the cards' params are left out.

pw-dump's output doesn't always parse as one JSON document, so _run_pw_dump
tries several fallbacks and then scrapes bluez_output node names (with
their object ids) from the text. These pin which of those finds the sinks
for each kind of damage, as a safety net for changing the parsing later:

- A whole dump, and one object per line, parse fully.
- A log line before a dump on one line parses from the first bracket (the
  streamed parse after that fallback would parse it whole too).
- For a damaged indented dump (log lines before it, two dumps, junk or a
  stray line between or inside objects, cut off), only the scraping finds
  the sinks: removing the lines that hold only a bracket breaks the
  indented dump's nested arrays before the later fallbacks see it, so they
  only pick up fragments.
- The ndjson and object-segment fallbacks are never reached here: the
  streamed parse before them returns something whenever any {...} in the
  payload is valid JSON.
"""

import asyncio
import json
from pathlib import Path

import pytest

from custom_components.skelly_ultra.skelly_ultra_srv import pipewire_utils

SANTA = "1E:59:33:E7:93:88"
SANTA_NODE = "bluez_output.1E_59_33_E7_93_88.1"
ULTRA = "F5:A1:BC:80:63:EC"
ULTRA_NODE = "bluez_output.F5_A1_BC_80_63_EC.1"
BUILT_IN = "alsa_output.platform-fe00b840.mailbox.stereo-fallback"

DUMP = (Path(__file__).parent / "fixtures" / "pw_dump_pi.json").read_text()
OBJECTS = json.loads(DUMP)
# PipeWire's own log lines start with a bracket
LOG = "[W][00:12:01.234] mod.protocol-native: client 0x55 error\n"


def cut_before(object_id: int) -> str:
    """The dump cut off just before the object with this id starts."""
    header = DUMP.index(f'"id": {object_id},')
    return DUMP[: DUMP.rindex("{", 0, header)]


# Payload, and whether the sinks come from parsing or only from scraping
PAYLOADS = {
    "whole": (DUMP, "parsed"),
    "one object per line": (
        "\n".join(json.dumps(o) for o in OBJECTS) + "\n",
        "parsed",
    ),
    "a log line before a dump on one line": (
        "pw-dump: some warning\n" + json.dumps(OBJECTS),
        "parsed",
    ),
    "log lines before it": (LOG + LOG + DUMP, "scraped"),
    "two dumps back to back": (DUMP + DUMP, "scraped"),
    "junk between objects": (
        "\n".join(json.dumps(o, indent=2) + "\n" + LOG for o in OBJECTS),
        "scraped",
    ),
    "a stray line inside an object": (
        DUMP.replace(
            '"media.class": "Audio/Sink",', '"media.class": "Audio/Sink",\n' + LOG, 1
        ),
        "scraped",
    ),
}
CASES = [
    pytest.param(payload, found_by, id=name)
    for name, (payload, found_by) in PAYLOADS.items()
]


@pytest.fixture
def pw(monkeypatch, tmp_path):
    """Serve a payload as pw-dump's output and record wpctl calls."""
    real_exec = asyncio.create_subprocess_exec
    output = tmp_path / "pw-dump.out"
    state = {"wpctl": []}

    def serve(payload: str) -> None:
        output.write_text(payload)

    async def fake_exec(program, *args, **kwargs):
        if program == "pw-dump":
            return await real_exec("cat", str(output), **kwargs)
        assert program == "wpctl"
        state["wpctl"].append(list(args))
        return await real_exec("true", **kwargs)

    monkeypatch.setattr(pipewire_utils.asyncio, "create_subprocess_exec", fake_exec)
    state["serve"] = serve
    return state


async def found_by(node_id: int) -> str | None:
    """How _run_pw_dump found the node with this id, if it did."""
    dump, _ = await pipewire_utils._run_pw_dump()
    for entry in dump:
        if entry.get("id") == node_id and entry.get("type", "").endswith("Node"):
            # Scraped nodes only have a name; parsed ones are whole
            return "parsed" if "permissions" in entry else "scraped"
    return None


def test_the_fixture_has_both_skellys_and_the_built_in_sink() -> None:
    names = {
        o["id"]: o["info"]["props"].get("node.name")
        for o in OBJECTS
        if o["type"] == "PipeWire:Interface:Node"
    }
    assert names == {57: BUILT_IN, 80: SANTA_NODE, 86: ULTRA_NODE}


@pytest.mark.parametrize(("payload", "how"), CASES)
async def test_each_skellys_sink_is_found(pw, payload, how) -> None:
    pw["serve"](payload)
    assert await found_by(80) == how
    assert await found_by(86) == how
    assert await pipewire_utils.resolve_bluez_output_node(SANTA, attempts=1) == (
        SANTA_NODE
    )
    assert await pipewire_utils.resolve_bluez_output_node(ULTRA, attempts=1) == (
        ULTRA_NODE
    )
    assert (
        await pipewire_utils.resolve_bluez_output_node("AA:BB:CC:DD:EE:FF", attempts=1)
        is None
    )


@pytest.mark.parametrize(("payload", "how"), CASES)
async def test_the_volume_goes_to_the_sinks_id(pw, payload, how) -> None:
    pw["serve"](payload)
    assert await pipewire_utils.set_node_volume(SANTA_NODE, 1.0) is True
    assert await pipewire_utils.set_node_volume(ULTRA_NODE, 0.5) is True
    assert pw["wpctl"] == [["set-volume", "80", "1.00"], ["set-volume", "86", "0.50"]]


async def test_a_dump_cut_off_still_gives_the_sinks_before_the_cut(pw) -> None:
    # Ends with node 80's ports; Ultra's card (85) and sink (86) are cut off
    pw["serve"](cut_before(85))
    assert await found_by(80) == "scraped"
    assert await pipewire_utils.resolve_bluez_output_node(SANTA, attempts=1) == (
        SANTA_NODE
    )
    assert await pipewire_utils.set_node_volume(SANTA_NODE, 1.0) is True
    assert pw["wpctl"] == [["set-volume", "80", "1.00"]]
    assert await pipewire_utils.resolve_bluez_output_node(ULTRA, attempts=1) is None


async def test_output_that_is_no_json_at_all_is_an_error(pw) -> None:
    pw["serve"](LOG * 3)
    with pytest.raises(RuntimeError, match="Failed to parse pw-dump output"):
        await pipewire_utils.resolve_bluez_output_node(SANTA, attempts=1)
