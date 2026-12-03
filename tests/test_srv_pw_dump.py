"""Finding a Skelly's PipeWire sink in pw-dump output that only parses partly.

When pw-dump's output doesn't parse as a whole, the bluez_output nodes are
scraped from the text. Those nodes had no id, so the sink was found but its
volume couldn't be set ("no PipeWire node named ...").
"""

import asyncio
import logging

import pytest

from custom_components.skelly_ultra.skelly_ultra_srv import pipewire_utils

MAC = "1E:59:33:E7:93:AA"
STRAY = "pw.conf: [W][00:12:01.234] mod.protocol-native: client 0x55 error"
NODE = "bluez_output.1E_59_33_E7_93_AA.1"

DEVICE = """  {
    "id": 80,
    "type": "PipeWire:Interface:Device",
    "version": 3,
    "info": {
      "props": {
        "device.name": "bluez_card.1E_59_33_E7_93_AA",
        "device.description": "Ultra Skelly v2",
        "object.id": 80
      }
    }
  }"""

PORT = """  {
    "id": 90,
    "type": "PipeWire:Interface:Port",
    "version": 3,
    "info": {
      "direction": "input",
      "props": {
        "object.path": "bluez_output.1E_59_33_E7_93_AA.1:playback_FL",
        "port.direction": "in",
        "port.name": "playback_FL",
        "node.id": 85,
        "object.id": 90
      }
    }
  }"""


def node(node_id: int, name: str = NODE, object_id: int | None = None) -> str:
    """A Node object whose params got cut off by a stray log line."""
    object_id = node_id if object_id is None else object_id
    return f"""  {{
    "id": {node_id},
    "type": "PipeWire:Interface:Node",
    "version": 3,
    "info": {{
      "max-input-ports": 64,
      "state": "suspended",
      "props": {{
        "object.path": "bluez_output.1E_59_33_E7_93_AA.1",
        "media.class": "Audio/Sink",
        "node.name": "{name}",
        "device.id": 80,
        "object.id": {object_id}
      }},
      "params": {{
        "PropInfo": [
          {{
            "id": "volume",
{STRAY}
            "type": "Float"
          }}
        ]
      }}
    }}
  }}"""


def dump(*objects: str) -> str:
    return "[\n" + ",\n".join(objects) + "\n]\n"


PARTIAL = dump(DEVICE, node(85), PORT)


@pytest.fixture
def pw(monkeypatch):
    """Serve payloads as pw-dump's output and record wpctl calls."""
    real_exec = asyncio.create_subprocess_exec
    state = {"payload": PARTIAL, "wpctl": []}

    async def fake_exec(program, *args, **kwargs):
        if program == "pw-dump":
            return await real_exec("printf", "%s", state["payload"], **kwargs)
        assert program == "wpctl"
        state["wpctl"].append(list(args))
        return await real_exec("true", **kwargs)

    monkeypatch.setattr(pipewire_utils.asyncio, "create_subprocess_exec", fake_exec)
    return state


async def test_partial_output_does_not_parse_as_a_whole(pw) -> None:
    dump_entries, _ = await pipewire_utils._run_pw_dump()

    # Only the stub carries the node's name, with the id of its object
    named = [
        entry
        for entry in dump_entries
        if (pipewire_utils._props(entry, "Node") or {}).get("node.name") == NODE
    ]
    assert named == [
        {
            "type": "PipeWire:Interface:Node",
            "info": {"props": {"node.name": NODE}},
            "id": 85,
        }
    ]


@pytest.mark.parametrize(
    "identifier", [MAC, MAC.lower(), MAC.replace(":", "_"), "1E5933E793AA", NODE]
)
async def test_resolve_finds_the_sink_by_mac(pw, identifier) -> None:
    assert await pipewire_utils.resolve_bluez_output_node(identifier) == NODE


async def test_resolve_ignores_another_skelly(pw) -> None:
    node_name = await pipewire_utils.resolve_bluez_output_node(
        "AA:BB:CC:DD:EE:FF", attempts=1
    )

    assert node_name is None


async def test_volume_is_set_on_the_scraped_node(pw) -> None:
    assert await pipewire_utils.set_node_volume(NODE, 1.0) is True

    assert pw["wpctl"] == [["set-volume", "85", "1.00"]]


async def test_node_without_an_id_says_so(pw, caplog) -> None:
    # The node's own header is lost, so the id before it isn't the node's
    pw["payload"] = dump(DEVICE, node(85).replace('"id": 85,\n', "", 1), PORT)

    assert await pipewire_utils.set_node_volume(NODE, 1.0) is False

    assert pw["wpctl"] == []
    assert f"{NODE} has no id in pw-dump output" in caplog.text


async def test_missing_node_says_so(pw, caplog) -> None:
    pw["payload"] = dump(DEVICE, PORT)

    assert await pipewire_utils.set_node_volume(NODE, 1.0) is False

    assert f"no PipeWire node named {NODE}" in caplog.text


async def test_whole_output_still_parses_normally(pw) -> None:
    clean = node(85).replace(STRAY + "\n", "")
    pw["payload"] = dump(DEVICE, clean, PORT)

    assert await pipewire_utils.set_node_volume(NODE, 0.5) is True
    assert pw["wpctl"] == [["set-volume", "85", "0.50"]]


def scrape(payload: str) -> list[dict[str, object]]:
    entries = pipewire_utils._extend_with_text_nodes([], payload)
    return [entry for entry in entries if entry["info"]["props"]["node.name"] == NODE]


def test_header_of_another_type_gives_no_id() -> None:
    payload = node(85).replace("PipeWire:Interface:Node", "PipeWire:Interface:Client")

    assert "id" not in scrape(payload)[0]


def test_disagreeing_object_id_gives_no_id() -> None:
    assert "id" not in scrape(node(85, object_id=86))[0]


def test_two_names_under_one_header_give_no_id() -> None:
    other = node(86, name="bluez_output.AA_BB_CC_DD_EE_FF.1")
    # The second object's header got lost, and it has no object.id
    rest = node(85).split('"version": 3,', 1)[1].replace('"object.id": 85', "")
    payload = other + rest

    assert "id" not in scrape(payload)[0]


def test_parsed_node_is_not_scraped_again() -> None:
    entries = [
        {
            "id": 85,
            "type": "PipeWire:Interface:Node",
            "info": {"props": {"node.name": NODE}},
        }
    ]

    assert pipewire_utils._extend_with_text_nodes(list(entries), PARTIAL) == entries


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (NODE, True),
        ("Skelly 1E:59:33:E7:93:AA", True),
        ("bluez_output.1e-59-33-e7-93-aa.1", True),
        ("bluez_output.1E_59_33_E7_93_AB.1", False),
    ],
)
def test_matches_ignores_case_and_separators(source, expected) -> None:
    assert pipewire_utils._matches(source, "1E5933E793AA") is expected


def test_empty_mac_matches_nothing() -> None:
    assert pipewire_utils._matches(NODE, "") is False


def test_mac_key_of_a_node_name() -> None:
    assert pipewire_utils._mac_key(NODE) == "1E5933E793AA"
    assert pipewire_utils._mac_key(MAC.lower()) == "1E5933E793AA"


@pytest.fixture(autouse=True)
def _log_warnings(caplog):
    caplog.set_level(logging.WARNING, logger=pipewire_utils.__name__)
