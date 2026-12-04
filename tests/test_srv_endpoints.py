"""The REST server's endpoints answer bad requests with JSON errors.

Every handler goes through one wrapper that reads the JSON body and maps
errors to status codes, and request fields are checked and normalized
(MACs upper-cased) before they reach a manager. These run the real aiohttp
app with fake managers.
"""

import json
import logging
from collections.abc import AsyncIterator

import pytest
from aiohttp import FormData, web
from aiohttp.test_utils import TestClient, TestServer

from custom_components.skelly_ultra.skelly_ultra_srv import server as server_module
from custom_components.skelly_ultra.skelly_ultra_srv.audio_player import PlayResponse
from custom_components.skelly_ultra.skelly_ultra_srv.bluetooth_manager import (
    DeviceInfo,
)

MAC = "1E:59:33:E7:93:88"
SKELLY = DeviceInfo(
    name="Skelly", mac=MAC, adapter_path="/org/bluez/hci0", pipewire_node=None
)

POST_JSON_ENDPOINTS = [
    "/classic/connect_by_name",
    "/classic/connect_by_mac",
    "/classic/pair_and_trust_by_name",
    "/classic/pair_and_trust_by_mac",
    "/classic/play_filename",
    "/classic/stop",
    "/classic/disconnect",
    "/ble/connect",
    "/ble/send_command",
    "/ble/disconnect",
]


class FakeBtManager:
    def __init__(self) -> None:
        self.disconnected: list[str | None] = []
        self.connected: list[tuple] = []
        self.paired: list[tuple] = []
        self.error: Exception | None = None

    async def connect_by_mac(self, mac, pin, *, preferred_adapter=None) -> bool:
        self.connected.append((mac, pin))
        return True

    async def pause_background_scanner(self) -> None:
        return None

    async def resume_background_scanner(self) -> None:
        return None

    def get_devices_by_name(self, name):
        if name == "Twin":
            return [SKELLY, SKELLY]
        return [SKELLY] if name == SKELLY.name else []

    def get_device_by_name(self, name):
        return SKELLY if name == SKELLY.name else None

    def get_device_by_mac(self, mac):
        return SKELLY if mac == MAC else None

    def get_connected_devices(self):
        return {MAC: SKELLY}

    async def disconnect(self, mac) -> bool:
        if self.error:
            raise self.error
        self.disconnected.append(mac)
        return True

    async def pair_and_trust_by_mac(self, mac, pin, timeout, **kwargs) -> bool:
        if self.error:
            raise self.error
        self.paired.append((mac, pin, timeout))
        return True

    def get_device_adapter_path(self, mac):
        return SKELLY.adapter_path


class FakeAudioPlayer:
    def __init__(self) -> None:
        self.stopped: list[str | None] = []
        self.played: list[list[str] | None] = []

    async def play(self, path, targets=None):
        self.played.append(targets)
        return PlayResponse(server_module.PlayResult.SUCCESS, [])

    async def start_keepalive(self, mac, node) -> None:
        return None

    async def stop(self, target=None):
        self.stopped.append(target)
        return server_module.PlayResult.SUCCESS

    async def stop_keepalive(self, mac=None) -> None:
        return None

    def is_playing(self) -> bool:
        return False

    def get_all_sessions(self) -> dict:
        return {}


class FakeBleManager:
    def connected_adapter(self, address):
        return None

    async def pause_scanning(self) -> None:
        return None

    async def resume_scanning(self) -> None:
        return None

    def __init__(self) -> None:
        self.sessions: list[dict] = []
        self.notifications_error: Exception | None = None
        self.calls: list[tuple] = []

    def adapter_rssi(self, address):
        return None

    async def scan_devices(self, name_filter=None, timeout=10.0) -> list:
        self.calls.append(("scan", name_filter, timeout))
        return []

    async def create_session(self, address, name_filter, timeout):
        self.calls.append(("connect", address, name_filter, timeout))
        return "s1", address, None

    def get_session_info(self, session_id):
        return {"adapter": "hci0"}

    async def send_command(self, session_id, data) -> None:
        self.calls.append(("send", session_id, data))

    def list_sessions(self) -> list[dict]:
        return self.sessions

    async def get_notifications(self, session_id, since, timeout) -> dict:
        if self.notifications_error:
            raise self.notifications_error
        return {"notifications": [], "next_sequence": since, "has_more": False}


@pytest.fixture
async def srv(tmp_path) -> AsyncIterator[server_module.SkellyUltraServer]:
    server = object.__new__(server_module.SkellyUltraServer)
    server.bt_manager = FakeBtManager()
    server.audio_player = FakeAudioPlayer()
    server.ble_manager = FakeBleManager()
    server.debug_json = True
    server._live_addresses = {}
    server._volume_tasks = set()

    async def no_volume(mac) -> None:
        return None

    server._set_sink_volume_when_ready = no_volume
    server._pending_uploads = set()
    server._link_quality_denied_logged = False
    server._link_quality_last_error = None
    server.app = web.Application(middlewares=[server_module.cors_middleware])
    server.app["upload_dir"] = tmp_path
    server._setup_routes()
    yield server


@pytest.fixture
async def client(srv, socket_enabled) -> AsyncIterator[TestClient]:
    # A real server on 127.0.0.1 (socket_enabled lifts the test plugin's
    # socket block, which still only allows that host)
    async with TestClient(TestServer(srv.app)) as test_client:
        yield test_client


@pytest.mark.parametrize("path", POST_JSON_ENDPOINTS)
async def test_invalid_json_is_a_400(client, path) -> None:
    response = await client.post(path, data="{not json")
    assert response.status == 400
    assert await response.json() == {"success": False, "error": "Invalid JSON"}


@pytest.mark.parametrize("path", POST_JSON_ENDPOINTS)
async def test_a_json_body_that_is_not_an_object_is_a_400(client, path) -> None:
    response = await client.post(path, json=["not", "an", "object"])
    assert response.status == 400
    body = await response.json()
    assert body["success"] is False
    assert "object" in body["error"]


async def test_a_body_over_the_size_limit_is_a_413(client) -> None:
    payload = json.dumps({"mac": MAC, "padding": "x" * (1024 * 1024 + 1)})
    response = await client.post("/classic/stop", data=payload)
    assert response.status == 413
    assert (await response.json())["success"] is False


@pytest.mark.parametrize(
    "path", ["/classic/play_filename", "/classic/stop", "/classic/disconnect"]
)
async def test_an_unknown_device_name_is_a_404(client, srv, path) -> None:
    body = {"file_path": "/tmp/a.wav", "device_name": "Nobody"}
    response = await client.post(path, json=body)
    assert response.status == 404
    assert await response.json() == {
        "success": False,
        "error": "Device 'Nobody' not found",
    }
    assert srv.bt_manager.disconnected == []
    assert srv.audio_player.stopped == []


@pytest.mark.parametrize(
    "path", ["/classic/play_filename", "/classic/stop", "/classic/disconnect"]
)
async def test_a_name_several_devices_have_is_a_409(client, srv, path) -> None:
    body = {"file_path": "/tmp/a.wav", "device_name": "Twin"}
    response = await client.post(path, json=body)
    assert response.status == 409
    assert await response.json() == {
        "success": False,
        "error": "Several connected devices are named 'Twin', use the MAC",
    }
    assert srv.bt_manager.disconnected == []
    assert srv.audio_player.stopped == []


async def test_a_mac_lookup_by_a_name_several_devices_have_is_a_409(client) -> None:
    response = await client.get("/classic/mac?name=Twin")
    assert response.status == 409
    assert (await response.json())["error"] == (
        "Several connected devices are named 'Twin', use the MAC"
    )


async def test_an_unknown_device_name_in_an_upload_is_a_404(client) -> None:
    form = FormData()
    form.add_field("device_name", "Nobody")
    form.add_field("file", b"RIFF", filename="a.wav")
    response = await client.post("/classic/play", data=form)
    assert response.status == 404
    assert (await response.json())["error"] == "Device 'Nobody' not found"


async def test_play_refuses_a_body_that_is_not_multipart(client) -> None:
    response = await client.post("/classic/play", json={"mac": MAC})
    assert response.status == 400
    assert (await response.json())["success"] is False


async def test_play_without_file_data_is_a_400(client) -> None:
    form = FormData()
    form.add_field("mac", MAC)
    # An empty file part keeps the body multipart
    form.add_field("file", b"", filename="a.wav")
    response = await client.post("/classic/play", data=form)
    assert response.status == 400
    assert await response.json() == {"success": False, "error": "No file uploaded"}


@pytest.mark.parametrize(
    ("error", "status"),
    [
        ("Sudo requires a password but cannot prompt for one. ...", 403),
        (f"Device {MAC} was not discovered on hci0 (/org/bluez/hci0). ...", 404),
        (f"Device {MAC} not found at path /org/bluez/hci0/dev_X. ...", 404),
        ("Could not find device with name: Skelly", 404),
        ("BlueZ service not available on D-Bus. ...", 503),
        ("Failed to connect to D-Bus system bus", 503),
        ("sudo command not found. Please install sudo ...", 503),
        ("No powered Bluetooth adapters found", 503),
        ("No Bluetooth adapters found", 503),
        (
            "Bluetooth adapter hci0 is not available. Ensure Bluetooth hardware is available and enabled.",
            503,
        ),
        ("Pairing failed: org.bluez.Error.AuthenticationFailed", 400),
        ("Pairing timed out after 30.0 seconds", 400),
        ("Several devices are named Skelly: A, B; use the MAC", 400),
        ("All Bluetooth adapters are currently connected to other devices. ...", 400),
        ("Sudo pairing failed (exit code 1): Pairing refused", 400),
    ],
)
async def test_pairing_errors_keep_their_own_status(client, srv, error, status) -> None:
    srv.bt_manager.error = RuntimeError(error)
    response = await client.post(
        "/classic/pair_and_trust_by_mac", json={"mac": MAC, "pin": "1234"}
    )
    assert response.status == status
    assert await response.json() == {"success": False, "error": error}


async def test_a_runtime_error_elsewhere_is_a_400(client, srv) -> None:
    srv.bt_manager.error = RuntimeError("D-Bus call failed")
    response = await client.post("/classic/disconnect", json={"mac": MAC})
    assert response.status == 400
    assert await response.json() == {"success": False, "error": "D-Bus call failed"}


async def test_a_known_device_name_is_resolved_to_its_mac(client, srv) -> None:
    response = await client.post("/classic/disconnect", json={"device_name": "Skelly"})
    assert response.status == 200
    assert await response.json() == {"success": True, "connected": True}
    assert srv.bt_manager.disconnected == [MAC]


async def test_stop_and_disconnect_take_an_empty_body(client, srv) -> None:
    assert (await client.post("/classic/stop")).status == 200
    assert (await client.post("/classic/disconnect")).status == 200
    assert srv.audio_player.stopped == [None]
    assert srv.bt_manager.disconnected == [None]


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        (
            "/classic/name?mac=" + MAC,
            {
                "device_name": "Skelly",
                "mac": MAC,
                "connected": True,
                "adapter_path": "/org/bluez/hci0",
            },
        ),
        (
            "/classic/mac?name=Skelly",
            {
                "device_name": "Skelly",
                "mac": MAC,
                "connected": True,
                "adapter_path": "/org/bluez/hci0",
            },
        ),
        (
            "/classic/mac?name=Nobody",
            {
                "device_name": "Nobody",
                "mac": None,
                "connected": False,
                "adapter_path": None,
            },
        ),
    ],
)
async def test_name_and_mac_lookups(client, query, expected) -> None:
    response = await client.get(query)
    assert response.status == 200
    assert await response.json() == expected


@pytest.mark.parametrize("path", ["/classic/name", "/classic/mac"])
async def test_name_and_mac_list_connected_devices(client, path) -> None:
    response = await client.get(path)
    assert await response.json() == {
        "devices": [
            {
                "name": "Skelly",
                "mac": MAC,
                "adapter_path": "/org/bluez/hci0",
                "pipewire_node": None,
            }
        ],
        "count": 1,
    }


async def test_notification_errors_keep_their_fields(client, srv, caplog) -> None:
    srv.ble_manager.sessions = [{"session_id": "s1"}]
    srv.ble_manager.notifications_error = RuntimeError("BLE device disconnected")
    with caplog.at_level(logging.INFO):
        response = await client.get("/ble/notifications?since=7")
    assert response.status == 400
    assert await response.json() == {
        "success": False,
        "error": "BLE device disconnected",
        "notifications": [],
        "next_sequence": 7,
        "has_more": False,
    }
    # Polled, so a dropped link isn't logged on every poll
    assert "BLE device disconnected" not in caplog.text


async def test_a_bad_notifications_value_is_a_400(client) -> None:
    response = await client.get("/ble/notifications?since=x")
    assert response.status == 400
    body = await response.json()
    assert body["next_sequence"] == 0
    assert body["notifications"] == []


async def test_an_unexpected_error_is_a_500(client, srv) -> None:
    srv.ble_manager.sessions = [{"session_id": "s1"}]
    srv.ble_manager.notifications_error = KeyError("boom")
    response = await client.get("/ble/notifications")
    assert response.status == 500
    assert (await response.json())["notifications"] == []


async def test_a_bad_link_quality_address_is_a_400(client) -> None:
    response = await client.get("/link_quality?address=nope")
    assert response.status == 400
    assert (await response.json())["success"] is False


async def test_health_and_status(client) -> None:
    assert await (await client.get("/health")).json() == {"status": "ok"}
    status = await (await client.get("/classic/status")).json()
    assert status["bluetooth"]["connected_count"] == 1
    assert status["audio"]["sessions"] == []


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("post", "/classic/connect_by_mac", {"mac": "not a mac"}),
        ("post", "/classic/connect_by_mac", {"mac": 42}),
        ("post", "/classic/connect_by_name", {"device_name": ["Skelly"]}),
        ("post", "/classic/connect_by_mac", {"mac": MAC, "pin": {"x": 1}}),
        ("post", "/classic/play_filename", {"file_path": 7}),
        ("post", "/classic/play_filename", {"file_path": "/a.wav", "all": "yes"}),
        ("post", "/classic/play_filename", {"file_path": "/a.wav", "all": 1}),
        ("post", "/classic/play_filename", {"file_path": "/a.wav", "macs": MAC}),
        ("post", "/classic/play_filename", {"file_path": "/a.wav", "macs": [1]}),
        ("post", "/classic/play_filename", {"file_path": "/a.wav", "macs": [""]}),
        ("post", "/classic/play_filename", {"file_path": "/a.wav", "mac": "x"}),
        ("post", "/classic/stop", {"mac": "x"}),
        ("post", "/classic/disconnect", {"mac": ["x"]}),
        ("post", "/ble/connect", {"address": MAC, "timeout": "soon"}),
        ("post", "/ble/connect", {"address": MAC, "timeout": -1}),
        ("post", "/ble/connect", {"address": MAC, "timeout": 1e9}),
        ("post", "/ble/connect", {"address": MAC, "timeout": True}),
        ("post", "/ble/connect", {"address": "x"}),
        ("post", "/ble/connect", {"name_filter": 3}),
        # Neither an address nor a name to look for
        ("post", "/ble/connect", {}),
        ("post", "/ble/connect", {"name_filter": ""}),
        ("post", "/ble/send_command", {"command": 170}),
        ("post", "/ble/send_command", {"command": "AA", "session_id": 1}),
        ("post", "/ble/disconnect", {"session_id": ["s1"]}),
        ("get", "/classic/name?mac=x", None),
        ("get", "/link_quality?address=AA:BB", None),
        ("get", "/link_quality", None),
        ("get", "/ble/scan_devices?timeout=nan", None),
        ("get", "/ble/scan_devices?timeout=600", None),
        ("get", "/ble/notifications?since=-1", None),
        ("get", "/ble/notifications?since=1.5", None),
        ("get", "/ble/notifications?timeout=inf", None),
    ],
)
async def test_bad_request_fields_are_a_400(client, srv, method, path, body) -> None:
    srv.ble_manager.sessions = [{"session_id": "s1"}]
    response = await getattr(client, method)(path, json=body)
    assert response.status == 400, await response.text()
    assert (await response.json())["success"] is False
    assert srv.bt_manager.connected == []
    assert srv.bt_manager.paired == []
    assert srv.bt_manager.disconnected == []
    assert srv.audio_player.stopped == []
    assert srv.audio_player.played == []
    assert srv.ble_manager.calls == []


@pytest.mark.parametrize(
    ("field", "value"),
    [("all", "maybe"), ("macs", "not json"), ("macs", '["x"]'), ("mac", "x")],
)
async def test_bad_upload_fields_are_a_400(client, srv, field, value) -> None:
    form = FormData()
    form.add_field(field, value)
    form.add_field("file", b"RIFF", filename="a.wav")
    response = await client.post("/classic/play", data=form)
    assert response.status == 400
    assert srv.audio_player.played == []


async def test_upload_fields_are_parsed(client, srv) -> None:
    form = FormData()
    form.add_field("macs", json.dumps([MAC.lower()]))
    form.add_field("all", "FALSE")
    form.add_field("file", b"RIFF", filename="a.wav")
    response = await client.post("/classic/play", data=form)
    assert response.status == 200, await response.text()
    assert srv.audio_player.played == [[MAC]]


async def test_macs_reach_the_managers_in_upper_case(client, srv) -> None:
    lower = MAC.lower()
    ble = "aa:bb:cc:dd:ee:ff"

    response = await client.post(
        "/classic/connect_by_mac", json={"mac": lower, "ble_address": ble}
    )
    assert response.status == 200
    assert srv.bt_manager.connected == [(MAC, "1234")]
    assert srv._live_addresses == {ble.upper(): MAC}

    response = await client.post(
        "/classic/play_filename", json={"file_path": "/a.wav", "macs": [lower]}
    )
    assert response.status == 200
    assert srv.audio_player.played == [[MAC]]

    await client.post("/classic/stop", json={"mac": lower})
    await client.post("/classic/disconnect", json={"mac": lower})
    assert srv.audio_player.stopped == [MAC]
    assert srv.bt_manager.disconnected == [MAC]

    response = await client.post("/ble/connect", json={"address": ble, "timeout": "5"})
    assert response.status == 200
    assert srv.ble_manager.calls == [("connect", ble.upper(), None, 5.0)]

    response = await client.get("/classic/name?mac=" + lower)
    assert (await response.json())["connected"] is True


async def test_number_fields_take_strings_and_defaults(client, srv) -> None:
    await client.get("/ble/scan_devices?timeout=2.5&name_filter=Skelly")
    await client.get("/ble/scan_devices")
    assert srv.ble_manager.calls == [
        ("scan", "Skelly", 2.5),
        ("scan", None, 10.0),
    ]


async def test_bad_adapter_hints_are_ignored(client, srv) -> None:
    # ble_address and live_address only help choose an adapter
    response = await client.post(
        "/classic/connect_by_mac",
        json={"mac": MAC, "pin": "1 2\x00", "ble_address": "None"},
    )
    assert response.status == 200
    assert srv.bt_manager.connected == [(MAC, "1 2\x00")]

    response = await client.post(
        "/classic/pair_and_trust_by_mac", json={"mac": MAC, "ble_address": 1}
    )
    assert response.status == 200

    response = await client.post(
        "/ble/connect", json={"address": MAC, "live_address": "x"}
    )
    assert response.status == 200
    assert srv._live_addresses == {}
