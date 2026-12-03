"""PipeWire helper utilities for bluez_output device nodes."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import tempfile
from bisect import bisect_right

_LOGGER = logging.getLogger(__name__)

# Longest a wpctl call may take before it is killed
WPCTL_TIMEOUT = 5.0


def _mac_key(identifier: str) -> str:
    """Return the identifier's MAC as upper-case hex digits without separators.

    Takes a MAC in any spelling or a bluez_output node name, whose MAC is the
    part after "bluez_output.".
    """

    remainder = identifier
    if identifier.lower().startswith("bluez_output."):
        remainder = identifier.split(".", 2)[1]
    return "".join(ch for ch in remainder if ch.isalnum()).upper()


def _node_candidates(identifier: str) -> tuple[str, ...]:
    """Return the set of node names that should be considered exact matches."""

    if not identifier:
        return ()
    trimmed = identifier.strip()
    if not trimmed:
        return ()
    if not trimmed.lower().startswith("bluez_output"):
        return ()
    # Preserve original casing plus normalized variants for robustness
    candidates = {trimmed, trimmed.lower(), trimmed.upper()}
    return tuple(candidates)


async def resolve_bluez_output_node(
    identifier: str,
    *,
    attempts: int = 5,
    delay: float = 1.0,
) -> str | None:
    """Return the PipeWire bluez_output node for a MAC/node identifier.

    Args:
        identifier: MAC address or PipeWire node hint supplied by the caller.
        attempts: Number of polls before giving up (PipeWire may publish late).
        delay: Delay between polls (seconds).

    Raises:
        RuntimeError: If pw-dump cannot be executed or its output parsed.

    Returns:
        The node.name string reported by PipeWire, or None if not found.
    """

    if not identifier:
        return None

    mac_key = _mac_key(identifier)
    node_candidates = _node_candidates(identifier)

    for attempt in range(1, attempts + 1):
        node = await _query_pipewire_for_node(node_candidates, mac_key, attempt)
        if node:
            return node
        if attempt < attempts:
            await asyncio.sleep(delay)
    return None


async def _query_pipewire_for_node(
    node_candidates: tuple[str, ...],
    mac_key: str,
    attempt: int,
) -> str | None:
    """Run pw-dump and search for a matching bluez_output node."""

    dump, payload = await _run_pw_dump()
    if not dump:
        return None

    for entry in dump:
        props = _props(entry, "Node")
        if props is None:
            continue
        node_name = props.get("node.name")
        if not isinstance(node_name, str):
            continue

        if node_candidates and node_name in node_candidates:
            if _has_playback_port(dump, node_name, payload) or _is_playback_sink(props):
                return node_name
            _LOGGER.debug(
                "pw resolve: candidate match %s has no playback ports (attempt %s)",
                node_name,
                attempt,
            )
            continue

        if not node_name.startswith("bluez_output"):
            continue

        if _matches(node_name, mac_key):
            if _has_playback_port(dump, node_name, payload) or _is_playback_sink(props):
                return node_name
            _LOGGER.debug(
                "pw resolve: matched MAC for %s but no playback ports (attempt %s)",
                node_name,
                attempt,
            )

        description = props.get("device.description")
        if isinstance(description, str) and _matches(description, mac_key):
            if _has_playback_port(dump, node_name, payload) or _is_playback_sink(props):
                return node_name
            _LOGGER.debug(
                "pw resolve: matched description for %s but no playback ports (attempt %s)",
                node_name,
                attempt,
            )

    return None


def _has_playback_port(
    entries: list[dict[str, object]], node_name: str, payload: str | None
) -> bool:
    """Return True if any port entry provides playback for the node."""

    seen_ports: list[str] = []

    for entry in entries:
        props = _props(entry, "Port")
        if props is None:
            continue
        port_node = props.get("node.name")
        object_path = props.get("object.path")
        direction = props.get("port.direction")
        port_name = props.get("port.name")

        if isinstance(port_node, str) and port_node != node_name:
            continue

        if isinstance(object_path, str) and object_path.startswith(node_name):
            # Keep a short record for debug if we miss playback below
            if isinstance(port_name, str) or isinstance(direction, str):
                seen_ports.append(
                    f"{object_path} direction={direction!s} name={port_name!s}"
                )

            if ":playback" in object_path:
                return True

    if seen_ports:
        _LOGGER.debug(
            "pw resolve: ports for %s but none playback: %s", node_name, seen_ports
        )
    else:
        _LOGGER.debug("pw resolve: no ports found for %s", node_name)

    if payload and _has_playback_port_from_payload(payload, node_name):
        return True
    return False


def _has_playback_port_from_payload(payload: str, node_name: str) -> bool:
    """Scan raw pw-dump payload for playback ports belonging to node."""

    matches: list[str] = []
    for match in re.finditer(r'"object\.path"\s*:\s*"([^"]+)"', payload):
        path = match.group(1)
        if not path.startswith(node_name):
            continue
        matches.append(path)
        if ":playback" in path:
            return True

    if matches:
        _LOGGER.debug(
            "pw resolve: raw payload paths for %s but none playback: %s",
            node_name,
            matches,
        )
    else:
        _LOGGER.debug("pw resolve: raw payload has no paths for %s", node_name)

    return False


def _is_playback_sink(props: dict[str, object]) -> bool:
    """Return True if the node props look like an A2DP sink."""

    media_class = props.get("media.class")
    if isinstance(media_class, str) and media_class.lower() == "audio/sink":
        return True

    profile = props.get("api.bluez5.profile")
    if isinstance(profile, str) and profile.lower() == "a2dp-sink":
        return True

    factory_name = props.get("factory.name")
    if isinstance(factory_name, str) and "a2dp" in factory_name.lower():
        return True

    return False


def _matches(source: str, mac_key: str) -> bool:
    """Return True if source contains the MAC, ignoring case and separators."""

    if not mac_key:
        return False
    compact = source.upper()
    for separator in (":", "_", "-", " "):
        compact = compact.replace(separator, "")
    return mac_key in compact


def _props(entry: dict[str, object], kind: str) -> dict[str, object] | None:
    """Return the props of a pw-dump entry whose type names kind, else None."""

    entry_type = entry.get("type")
    if not isinstance(entry_type, str) or kind not in entry_type:
        return None
    info = entry.get("info")
    if not isinstance(info, dict):
        return None
    props = info.get("props") or info.get("properties")
    return props if isinstance(props, dict) else None


async def _run_pw_dump() -> tuple[list[dict[str, object]], str]:
    """Execute pw-dump and return decoded JSON output with raw payload."""

    try:
        proc = await asyncio.create_subprocess_exec(
            "pw-dump",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except (FileNotFoundError, OSError) as exc:
        raise RuntimeError("pw-dump command is not available") from exc

    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=5.0)
    except TimeoutError as exc:
        proc.kill()
        await proc.wait()
        raise RuntimeError("Timed out while waiting for pw-dump") from exc

    if proc.returncode != 0:
        stderr_text = (stderr.decode(errors="ignore") if stderr else "").strip()
        raise RuntimeError(f"pw-dump exited with code {proc.returncode}: {stderr_text}")

    payload = stdout.decode(errors="replace").strip()
    if not payload:
        return [], payload

    # pw-dump's output isn't always one clean JSON document - depending on
    # pipewire version, timing, and what else is writing to stdout, it can
    # come back malformed in several different ways. Each fallback below
    # handles progressively messier input; only reached if the stricter
    # attempts before it fail.
    #
    # 1. The happy path: the whole payload is one valid JSON array/object.
    # Try it before stripping bracket-only lines, since pw-dump also puts
    # the closing "]" of nested arrays on their own lines and stripping
    # those breaks otherwise valid output (losing e.g. object ids).
    data = _try_parse(payload)
    if data is None:
        payload = _remove_lonely_bracket_lines(payload)
        data = _try_parse(payload)
    if data is None:
        # 2. Some versions/setups prepend log lines before the JSON blob;
        # retry starting from the first "[" or "{" found anywhere in the
        # payload, in case that's where the real document begins.
        start_index = -1
        for candidate in ("[", "{"):
            idx = payload.find(candidate)
            if idx != -1:
                if start_index == -1 or idx < start_index:
                    start_index = idx
        if start_index > 0:
            data = _try_parse(payload[start_index:])

    if data is None:
        # 3. The payload is several complete top-level JSON values
        # concatenated back to back (with or without separators/newlines
        # between them) rather than one array - e.g. multiple pw-dump
        # snapshots stitched together.
        data = _parse_streamed_json(payload)

    if data is None:
        # 4. Newline-delimited JSON: each non-empty line is its own
        # self-contained JSON value. Stricter than #3 (every line must
        # parse on its own), so it catches cases where raw_decode's more
        # permissive scanning still didn't line up correctly.
        data = _parse_ndjson(payload)

    if data is None:
        # 5. Last resort: track brace depth (respecting quoted strings) to
        # pull out individual {...} objects directly, ignoring anything
        # between/around them that isn't valid JSON at all.
        data = _parse_object_segments(payload)

    if data is None:
        _log_parse_failure(payload)

    assert data is not None
    return _extend_with_text_nodes(data, payload), payload


def _try_parse(content: str) -> list[dict[str, object]] | None:
    """Return parsed JSON content if it is a list or dict, else None."""

    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        return None
    if isinstance(data, list):
        return [entry for entry in data if isinstance(entry, dict)]
    if isinstance(data, dict):
        return [data]
    return None


def _remove_lonely_bracket_lines(payload: str) -> str:
    """Return payload without lines that only contain stray brackets.

    Some pw-dump output has been observed with array brackets on their own
    line, separate from the object entries (e.g. a lone "[" line, then each
    object, then a lone "]" line) - this strips those so the remaining text
    is more likely to parse as a single JSON document or object segments.
    """

    cleaned_lines: list[str] = []
    junk_lines = {"[", "]", "[]", "[ ]"}
    for line in payload.splitlines():
        stripped = line.strip()
        if stripped in junk_lines:
            continue
        cleaned_lines.append(line)
    return "\n".join(cleaned_lines)


# The start of a pw-dump object: its id, then its type
_OBJECT_HEADER = re.compile(r'"id"\s*:\s*(\d+)\s*,\s*"type"\s*:\s*"([^"]*)"')
_NODE_NAME = re.compile(r'"node\.name"\s*:\s*"([^"]+)"')
_OBJECT_ID = re.compile(r'"object\.id"\s*:\s*(\d+)')


def _extend_with_text_nodes(
    entries: list[dict[str, object]], payload: str
) -> list[dict[str, object]]:
    """Add the bluez_output nodes that parsing missed, scraped from the text.

    Each one gets the id of the object it's in, so its volume can be set.
    """

    existing_names: set[str] = set()
    for entry in entries:
        props = _props(entry, "Node")
        if props is not None and isinstance(props.get("node.name"), str):
            existing_names.add(props["node.name"])

    headers = list(_OBJECT_HEADER.finditer(payload))
    header_starts = [header.start() for header in headers]
    for match in _NODE_NAME.finditer(payload):
        node_name = match.group(1)
        if not node_name.startswith("bluez_output") or node_name in existing_names:
            continue
        stub_entry: dict[str, object] = {
            "type": "PipeWire:Interface:Node",
            "info": {"props": {"node.name": node_name}},
        }
        node_id = _scraped_node_id(payload, headers, header_starts, match)
        if node_id is not None:
            stub_entry["id"] = node_id
        entries.append(stub_entry)
        existing_names.add(node_name)

    return entries


def _scraped_node_id(
    payload: str,
    headers: list[re.Match[str]],
    header_starts: list[int],
    name_match: re.Match[str],
) -> int | None:
    """Return the id of the Node object that holds name_match, if it's clear.

    That's the object header just before the name. No id if that header is
    not a Node's, if another node.name comes between them (the name's own
    header is missing), or if the object's object.id says otherwise.
    """

    index = bisect_right(header_starts, name_match.start()) - 1
    if index < 0:
        return None
    header = headers[index]
    if "Node" not in header.group(2):
        return None
    node_id = int(header.group(1))
    end = header_starts[index + 1] if index + 1 < len(headers) else len(payload)
    names = _NODE_NAME.findall(payload, header.end(), end)
    if names != [name_match.group(1)]:
        return None
    object_ids = {
        int(found) for found in _OBJECT_ID.findall(payload, header.end(), end)
    }
    if object_ids - {node_id}:
        return None
    return node_id


def _parse_streamed_json(payload: str) -> list[dict[str, object]] | None:
    """Parse payload containing sequential JSON blobs."""

    decoder = json.JSONDecoder()
    idx = 0
    length = len(payload)
    results: list[dict[str, object]] = []
    while idx < length:
        while idx < length and payload[idx].isspace():
            idx += 1
        if idx >= length:
            break
        if payload[idx] in ",[]":
            idx += 1
            continue
        try:
            obj, offset = decoder.raw_decode(payload, idx)
        except json.JSONDecodeError:
            idx += 1
            continue
        results.extend(_ensure_dict_list(obj))
        idx = offset
    return results or None


def _parse_ndjson(payload: str) -> list[dict[str, object]] | None:
    """Parse newline-delimited JSON payloads."""

    results: list[dict[str, object]] = []
    for line in payload.splitlines():
        if not line.strip():
            continue
        obj = _try_parse(line)
        if obj is None:
            return None
        results.extend(entry for entry in obj if isinstance(entry, dict))
    return results or None


def _parse_object_segments(payload: str) -> list[dict[str, object]] | None:
    """Extract JSON objects by tracking brace depth as a last-resort parser."""

    results: list[dict[str, object]] = []
    depth = 0
    start = -1
    in_string = False
    escape = False
    for idx, char in enumerate(payload):
        if in_string:
            if escape:
                escape = False
                continue
            if char == "\\":
                escape = True
                continue
            if char == '"':
                in_string = False
            continue

        if char == '"':
            in_string = True
            continue

        if char == "{":
            if depth == 0:
                start = idx
            depth += 1
            continue

        if char == "}":
            if depth == 0:
                continue
            depth -= 1
            if depth == 0 and start != -1:
                segment = payload[start : idx + 1]
                segment = _remove_lonely_bracket_lines(segment)
                try:
                    parsed = json.loads(segment)
                except json.JSONDecodeError:
                    start = -1
                    continue
                if isinstance(parsed, dict):
                    results.append(parsed)
                start = -1
            continue

    return results or None


def _ensure_dict_list(obj: object) -> list[dict[str, object]]:
    """Return a list of dictionaries extracted from obj."""

    if isinstance(obj, dict):
        return [obj]
    if isinstance(obj, list):
        return [entry for entry in obj if isinstance(entry, dict)]
    return []


def _log_parse_failure(payload: str) -> None:
    """Persist payload to temporary file and raise RuntimeError."""

    snippet = payload[:500]
    try:
        with tempfile.NamedTemporaryFile(
            prefix="skelly_pw_dump_", suffix=".json", delete=False
        ) as tmp_file:
            tmp_file.write(payload.encode("utf-8", errors="replace"))
            tmp_path = tmp_file.name
    except OSError as exc:
        _LOGGER.error(
            "Failed to parse pw-dump output and could not save debug payload: %s",
            exc,
        )
        _LOGGER.error("pw-dump payload snippet: %s", snippet)
    else:
        _LOGGER.error("Failed to parse pw-dump output; payload saved to %s", tmp_path)

    raise RuntimeError("Failed to parse pw-dump output")


async def _find_node(node_name: str) -> dict[str, object] | None:
    """Return the pw-dump entry of the node named node_name.

    One with an id if there's such an entry, as only that can be used.
    """

    dump, _ = await _run_pw_dump()
    found = None
    for entry in dump:
        props = _props(entry, "Node")
        if props is None or props.get("node.name") != node_name:
            continue
        if isinstance(entry.get("id"), int):
            return entry
        found = found or entry
    return found


async def set_node_volume(node_name: str, volume: float = 1.0) -> bool:
    """Set a sink's volume with wpctl, by node name.

    WirePlumber gives a sink it hasn't seen before a default volume of 0.4
    and remembers per-device volumes, so a new Skelly would play quietly.
    wpctl only takes object ids, which change on every reconnect, so the id
    is looked up with pw-dump first. wpctl talks over the same pipewire-0
    socket as pw-play; pactl would also need the pipewire-pulse socket,
    which the container doesn't mount.

    Returns:
        True if wpctl accepted the change.
    """
    try:
        node = await _find_node(node_name)
    except RuntimeError as exc:
        _LOGGER.warning("Could not look up PipeWire id of %s: %s", node_name, exc)
        return False
    if node is None:
        _LOGGER.warning("Could not set volume: no PipeWire node named %s", node_name)
        return False
    node_id = node.get("id")
    if not isinstance(node_id, int):
        _LOGGER.warning(
            "Could not set volume: %s has no id in pw-dump output", node_name
        )
        return False

    level = f"{volume:.2f}"
    try:
        proc = await asyncio.create_subprocess_exec(
            "wpctl",
            "set-volume",
            str(node_id),
            level,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
    except (FileNotFoundError, OSError) as exc:
        _LOGGER.warning("wpctl set-volume failed for %s: %s", node_name, exc)
        return False
    try:
        _, stderr = await asyncio.wait_for(proc.communicate(), timeout=WPCTL_TIMEOUT)
    except TimeoutError:
        proc.kill()
        await proc.wait()
        _LOGGER.warning("wpctl set-volume timed out for %s", node_name)
        return False

    if proc.returncode != 0:
        _LOGGER.warning(
            "wpctl set-volume %s (%s) exited with code %s: %s",
            node_id,
            node_name,
            proc.returncode,
            (stderr or b"").decode(errors="replace").strip(),
        )
        return False

    _LOGGER.info("Set volume of %s (id %s) to %s", node_name, node_id, level)
    return True
