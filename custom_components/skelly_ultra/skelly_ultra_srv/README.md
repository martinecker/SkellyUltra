# 🖥️ Skelly Ultra REST Server

A Python REST API server using aiohttp for managing Bluetooth Classic device connections and audio playback for the Home Depot Ultra Skelly and Lethal Lily Halloween animatronics. The server can also optionally act as BLE proxy.

## 📑 Table of Contents

- [📖 Overview](#-overview)
- [📋 Requirements](#-requirements)
- [⚙️ Installation](#️-installation)
- [🚀 Running the Server](#-running-the-server)
- [🔐 Important: Bluetooth Pairing](#-important-bluetooth-pairing)
- [🌐 API Endpoints](#-api-endpoints)
- [💡 Usage Examples](#-usage-examples)
- [🧪 Quick Testing](#-quick-testing)
- [🛠️ Troubleshooting](#️-troubleshooting)
- [⚙️ Default Configuration](#️-default-configuration)
- [🏗️ Architecture](#️-architecture)
- [📝 Notes](#-notes)

## 📖 Overview

This server is designed to work around limitations of managing Bluetooth Classic audio devices from within Home Assistant containers. It provides a REST API interface to:

- 📡 Pair and connect Bluetooth Classic devices (the speaker inside the animatronic)
- 🎵 Play audio files through connected devices
- 🔗 **Manage multiple device connections simultaneously** - connect to and control multiple devices at once

The server can also act as a BLE proxy to control the BLE device in one or more devices. It can:

- Forward raw BLE command bytes sent from clients to the device.
- Receive and buffer raw notification bytes from the device that can be polled by clients.

For details see the [🔷 BLE Proxy Endpoints](#-ble-proxy-endpoints)

**Note**: The server requires Linux with BlueZ, for both the BLE proxy and the Bluetooth Classic A2DP speaker endpoints. The BLE proxy talks to BlueZ directly over D-Bus (for example to recover a stuck scanner or drop a stale link), and the speaker endpoints use BlueZ over D-Bus and PipeWire, which are only available there. It does not run on Windows or macOS.

## 📋 Requirements

- 🐍 **Python 3.11+**
- 🌐 **aiohttp** (Python web framework)
- 📡 **BlueZ** (`bluetoothd`; the BLE library also calls `bluetoothctl --version`)
- 🔊 **pw-play**, **pw-cat** and **pw-dump** (part of PipeWire, `pipewire-bin` on Debian - audio playback, the optional keep-alive, and finding each Skelly's sink)
- 🎚️ **wpctl** (part of WirePlumber - sets each Skelly's speaker volume to 100% after it connects; without it a newly paired Skelly stays at WirePlumber's default of 40%)

**Important**: When using a Raspberry Pi to run the server it is *highly* recommended to use a dedicated Bluetooth USB dongle. The built-in Bluetooth controller usually has problems to stream audio to a classic Bluetooth speaker device like the Ultra Skelly, resulting in very choppy playback. I've successfully used the TP-Link UB500 Plus.

## ⚙️ Installation

### 1. Install System and Python Dependencies

```bash
# On Debian/Ubuntu
sudo apt-get update
sudo apt-get install bluez pipewire-bin wireplumber python3-venv

# On Fedora
sudo dnf install bluez pipewire-utils wireplumber python3-pip
```

Install the Python dependencies, which are specified in `pyproject.toml`, into a virtual environment (newer distributions, including Raspberry Pi OS, refuse a system-wide `pip install`):

```bash
python3 -m venv ~/skelly-venv
~/skelly-venv/bin/pip install /path/to/custom_components/skelly_ultra/skelly_ultra_srv
```

This only installs the dependencies; the server itself runs from its folder (see [Running the Server](#-running-the-server)). Run the commands there with the virtual environment's Python, or activate it first with `source ~/skelly-venv/bin/activate`.

If you'd rather use the system Python, install the dependencies from your distribution's packages instead. These usually have a `python3-` prefix, for example `sudo apt install python3-aiohttp python3-dbus-fast`. Check that the packaged versions are new enough (`pyproject.toml`); Debian bookworm's `python3-bleak`, for example, is too old, so a virtual environment is the safer choice.

### 🍓 Headless Raspberry Pi OS Lite

Without a desktop nobody is logged in at the Pi, so a few extra steps are needed:

- **WirePlumber**: By default WirePlumber 0.5 only enables Bluetooth audio for the user logged in at the machine's seat. On a headless Pi there is none, and connecting a Skelly's speaker fails with `br-connection-profile-unavailable`. Turn seat monitoring off for your user:

  ```bash
  mkdir -p ~/.config/wireplumber/wireplumber.conf.d
  nano ~/.config/wireplumber/wireplumber.conf.d/50-skelly-bluez.conf
  ```

  with this content:

  ```
  wireplumber.profiles = {
    main = {
      monitor.bluez.seat-monitoring = disabled
    }
  }
  ```

  Then restart WirePlumber: `systemctl --user restart wireplumber`

- **Start at boot**: Your user's services (PipeWire, WirePlumber and the server, see [Option 4](#-option-4-as-a-systemd-user-service-recommended-for-production)) only run while you're logged in, unless you enable lingering: `sudo loginctl enable-linger $USER`.
- **USB Bluetooth dongle**: See [Everything keeps reconnecting after the USB dongle reset](#-everything-keeps-reconnecting-after-the-usb-dongle-reset-no-hci0) in Troubleshooting.

### 2. Docker Installation (Alternative)

If you prefer containerized deployment, you can use Docker:

#### 🐳 Build the Docker Image

```bash
cd /path/to/custom_components/skelly_ultra/skelly_ultra_srv
docker build -t skelly-ultra-server .
```

After building the image, see [Option 5: Using Docker](#-option-5-using-docker-containerized-deployment) in the Running the Server section below.

## 🚀 Running the Server

### ▶️ Option 1: Using the provided run script (easiest)

```bash
cd /path/to/custom_components/skelly_ultra/skelly_ultra_srv
python3 run_server.py
```

For debug logging:

```bash
python3 run_server.py --verbose
```

To stream silence to each live-mode Skelly so its Bluetooth sink stays awake between clips (off by default; it didn't help in testing, and on some single-dongle setups the extra A2DP traffic may make the controller drop its BLE and A2DP links):

```bash
python3 run_server.py --keepalive
```

### 🔧 Option 2: Running the package

```bash
cd /path/to/custom_components/skelly_ultra
python3 -m skelly_ultra_srv
```

`run_server.py` is a shortcut for this, so both take the same options. The older `python3 -m skelly_ultra_srv.server` still works too. Each option can also be set with an environment variable, which is handy for Docker and systemd; an option on the command line wins:

| Option | Environment variable | Default |
| --- | --- | --- |
| `--host HOST` | `SKELLY_HOST` | `0.0.0.0` |
| `--port PORT` | `SKELLY_PORT` | `8765` |
| `--keepalive` | `SKELLY_KEEPALIVE=1` | off |
| `-v`, `--verbose` (DEBUG logging) | `SKELLY_VERBOSE=1` | off |
| `--debug-json` (log request/response JSON, with `--verbose`) | `SKELLY_DEBUG_JSON=1` | off |
| `--log-filter PREFIX` (only loggers starting with PREFIX) | `SKELLY_LOG_FILTER` | none |

The server stops cleanly on Ctrl+C or SIGTERM: it disconnects its BLE sessions, stops playback and deletes uploaded files.

### 💻 Option 3: Programmatically

```python
from skelly_ultra_srv.cli import main

main(["--port", "8765", "--keepalive"])
```

### 🔄 Option 4: As a systemd user service (recommended for production)

A systemd service file is provided: `skelly-ultra-server.service`. It runs as a *user* service, as your user, because audio playback needs your user's PipeWire session (a service running as root can't reach it). Pairing still works through `sudo`, see [Bluetooth Pairing](#-important-bluetooth-pairing).

1. Copy it to your user's systemd folder:

   ```bash
   mkdir -p ~/.config/systemd/user
   cp skelly-ultra-server.service ~/.config/systemd/user/
   ```

2. Edit `WorkingDirectory` (the folder that contains `skelly_ultra_srv`) and `ExecStart` (your virtual environment's Python) if they differ from the defaults. Server options go on `Environment=` lines (examples are in the file) or at the end of `ExecStart`:

   ```bash
   nano ~/.config/systemd/user/skelly-ultra-server.service
   ```

3. Enable and start it, and let it start at boot without a login:

   ```bash
   systemctl --user daemon-reload
   systemctl --user enable --now skelly-ultra-server
   sudo loginctl enable-linger $USER
   systemctl --user status skelly-ultra-server
   ```

4. View logs:

   ```bash
   journalctl --user -u skelly-ultra-server -f
   ```

### 🐳 Option 5: Using Docker (containerized deployment)

Run the server in a Docker container. First, [build the Docker image](#-build-the-docker-image) if you haven't already.

**Using docker run:**

```bash
# Replace 1000 with your user ID (run 'id -u' to find it)
docker run -d \
  --name skelly-ultra-server \
  --privileged \
  --network host \
  -v /var/run/dbus:/var/run/dbus \
  -v /run/dbus:/run/dbus \
  -v /run/user/1000/pipewire-0:/run/user/0/pipewire-0 \
  -e XDG_RUNTIME_DIR=/run/user/0 \
  --restart unless-stopped \
  skelly-ultra-server
```

**Using docker-compose (recommended):**

```bash
# Start the server
docker-compose up -d

# View logs
docker-compose logs -f

# Stop the server
docker-compose down
```

**Important Docker notes:**

- `--privileged` flag is **required** for Bluetooth hardware access
- `--network host` is **required** for Bluetooth device discovery
- D-Bus socket mounts (`/var/run/dbus`, `/run/dbus`) are **required** for automated pairing
- PipeWire socket mount is **required** for audio playback (see docker-compose.yml)
- The host system must have a working Bluetooth adapter and PipeWire running
- Automated pairing works because the container runs as root by default
- **Important**: Update the PipeWire volume mount in docker-compose.yml with your user ID (run `id -u`)
- Server options go in as environment variables, e.g. `-e SKELLY_KEEPALIVE=1` or the commented lines in docker-compose.yml (see the table in [Option 2](#-option-2-running-the-package))

**Monitor Docker container:**

```bash
# View logs
docker logs -f skelly-ultra-server

# Check status
docker ps | grep skelly-ultra-server

# Enter container for debugging
docker exec -it skelly-ultra-server /bin/bash

# Restart container
docker restart skelly-ultra-server
```

## 🔐 Important: Bluetooth Pairing

### Automated Pairing (Recommended)

The server supports **automated pairing using D-Bus** via the `/classic/pair_and_trust_by_name` and `/classic/pair_and_trust_by_mac` endpoints. The server automatically handles privilege elevation when needed for pairing operations.

**✨ Key Features:**

- ✅ Server runs as regular user (for PipeWire/audio access)
- ✅ Automatically uses `sudo` only when pairing/trusting devices
- ✅ Fully automated PIN entry via D-Bus
- ✅ No manual intervention needed

#### Setup: Configure Sudo for Pairing (One-time)

**Check if you need this step:**

First, test if you already have passwordless sudo:

```bash
sudo -l
```

If you see `(ALL) NOPASSWD: ALL` or similar, you can **skip this setup** - your system already allows passwordless sudo. This is common on:

- **Raspberry Pi OS** (default `pi` user configuration)
- Systems where you're in the `wheel` or `admin` group with NOPASSWD
- Development environments with relaxed sudo policies

**If sudo prompts for a password**, configure passwordless sudo for the Python executable:

1. **Find the Python the server runs with.** The server runs `sudo -n <its own Python>`, so the rule must name exactly that path. For a virtual environment:

   ```bash
   ~/skelly-venv/bin/python3 -c "import sys; print(sys.executable)"
   ```

   Use the same `python3` or `python` name as the command that starts the server (e.g. `ExecStart` in the service file).

2. **Add to sudoers**:

   ```bash
   sudo visudo -f /etc/sudoers.d/skelly-ultra-server
   ```

3. **Add this line** (replace `your_username` with your actual username and the path with the one from step 1):

   ```
   your_username ALL=(ALL) NOPASSWD: /home/your_username/skelly-venv/bin/python3
   ```

4. **Save and exit** (Ctrl+X, then Y, then Enter)

**Note:** Passwordless sudo for a Python interpreter lets that user run anything as root, so only add it for a user you'd trust with root anyway. If you already have broader sudo access (like on Raspberry Pi OS), this explicit rule is redundant but harmless.

#### Running the Server

Simply run as your regular user:

```bash
python3 -m skelly_ultra_srv
```

**How it works:**

1. Server runs as your user → ✅ PipeWire audio works perfectly
2. When pairing needed → Automatically uses `sudo` for that operation only
3. After pairing completes → Returns to user context
4. Audio playback continues → ✅ Uses your user's PipeWire session

#### Pairing Usage

**Pair by device name:**

```bash
curl -X POST http://localhost:8765/classic/pair_and_trust_by_name \
  -H "Content-Type: application/json" \
  -d '{"device_name": "Skelly Speaker", "pin": "1234"}'
```

**Pair by MAC address:**

```bash
curl -X POST http://localhost:8765/classic/pair_and_trust_by_mac \
  -H "Content-Type: application/json" \
  -d '{"mac": "AA:BB:CC:DD:EE:FF", "pin": "1234"}'
```

**After pairing once, the device can connect/disconnect automatically without sudo.**

#### Requirements

- Python package: `dbus-fast` (included in `pyproject.toml`)
- Sudo access for pairing (configured above)
- Device must be in pairing mode and within range. Pairing mode is automatically enabled by the HA integration if called from it. See the HA integration service `skelly_ultra.enable_classic_bt`.

### Manual Pairing (Fallback)

If you cannot configure sudo, you can pair manually:

#### Pairing with bluetoothctl

```bash
bluetoothctl
> power on
> agent on
> default-agent
> scan on
# Wait for your device to appear
> scan off
> pair <MAC_ADDRESS>
# Enter PIN when prompted
> trust <MAC_ADDRESS>
> exit
```

**After pairing once, the REST API can connect/disconnect automatically without root.**

## 🌐 API Endpoints

### 📑 Endpoint Table of Contents

- [GET /health](#-get-health) - Health check
- [GET /link_quality](#-get-link_quality) - RSSI of the LE/classic links to a device

#### Bluetooth Classic Audio Endpoints

- [POST /classic/pair_and_trust_by_name](#-post-classicpair_and_trust_by_name) - Automatically pair and trust device by name
- [POST /classic/pair_and_trust_by_mac](#-post-classicpair_and_trust_by_mac) - Automatically pair and trust device by MAC
- [POST /classic/connect_by_name](#-post-classicconnect_by_name) - Connect to device by name
- [POST /classic/connect_by_mac](#-post-classicconnect_by_mac) - Connect to device by MAC
- [GET /classic/name](#-get-classicname) - Get connected device names
- [GET /classic/mac](#-get-classicmac) - Get connected device MACs
- [POST /classic/play](#️-post-classicplay) - Upload and play audio file
- [POST /classic/play_filename](#-post-classicplay_filename) - Play audio from file path
- [POST /classic/stop](#️-post-classicstop) - Stop audio playback
- [POST /classic/disconnect](#-post-classicdisconnect) - Disconnect Bluetooth device
- [GET /classic/status](#-get-classicstatus) - Get comprehensive status

#### BLE Proxy Endpoints (Remote BLE Control)

- [GET /ble/scan_devices](#-get-blescan_devices) - Scan for nearby BLE devices
- [POST /ble/connect](#-post-bleconnect) - Connect to BLE device and create session
- [POST /ble/send_command](#-post-blesend_command) - Send raw command bytes to BLE device
- [GET /ble/notifications](#-get-blenotifications) - Long-poll for raw BLE notifications
- [POST /ble/disconnect](#-post-bledisconnect) - Disconnect BLE session
- [GET /ble/sessions](#-get-blesessions) - List active BLE sessions

---


### ✅ GET /health

Simple health check endpoint.

**Response:**

```json
{
    "status": "ok"
}
```

### 📶 GET /link_quality

**Read RSSI and TX power of the server's active Bluetooth links to a device.**

Covers BLE (proxy mode) and classic (live mode) links on any adapter. The values come from the kernel's Bluetooth management interface (like `btmgmt conn-info`), because BlueZ's D-Bus API only reports RSSI for discovery results and a connected Skelly stops advertising. Needs root or `CAP_NET_ADMIN` (the privileged Docker container has it); otherwise the endpoint returns 403.

**Query parameters:**
- `address` (required): MAC address of the device (the BLE address, or the live-mode classic address)

**Response:**

```json
{
    "address": "AA:BB:CC:DD:EE:FF",
    "connected": true,
    "links": [
        {
            "adapter": "hci0",
            "address": "AA:BB:CC:DD:EE:FF",
            "address_type": "le_public",
            "transport": "le",
            "rssi": -62,
            "tx_power": 4,
            "max_tx_power": 4
        }
    ]
}
```

`links` is empty if the server has no link to the address. `rssi`/`tx_power` are `null` when the controller can't report them. For LE links `rssi` is in dBm. For classic (`bredr`) links the controller reports RSSI in dB relative to its golden receive power range: 0 means the signal is inside the range, negative means it is too weak.

You can also run it from the command line: `sudo python3 -m skelly_ultra_srv.link_quality AA:BB:CC:DD:EE:FF`

### 🔐 POST /classic/pair_and_trust_by_name

**Automatically pair and trust a Bluetooth device by name using D-Bus agent.**

**✨ Auto-elevates with sudo when needed** - Server can run as regular user

This endpoint discovers the device by name, then uses a D-Bus agent to handle PIN code requests automatically, eliminating the need for manual pairing through `bluetoothctl`. If the server is not running as root and the device is not already paired, it will automatically use `sudo` to elevate privileges only for the pairing operation.

**Request Body:**

```json
{
    "device_name": "Skelly Speaker",
    "pin": "1234",
    "timeout": 30
}
```

**Parameters:**

- `device_name` (required): Name of the Bluetooth device to pair. Matched ignoring case; if no device has exactly this name, a name that contains it is used, but only if exactly one device's does
- `pin` (optional): PIN code for pairing, 1 to 16 letters or digits, default `1234`
- `timeout` (optional): Maximum time to wait for pairing, 1 to 300 seconds, default 30
- `adapter_path` (optional): Pair on this adapter, e.g. `/org/bluez/hci1`, instead of letting the server choose
- `ble_address` (optional): The Skelly's BLE address. If it has a BLE proxy session, the live link uses the same adapter (see [Adapter selection](#adapter-selection))

**Response (success):**

```json
{
    "success": true,
    "paired": true,
    "trusted": true,
    "device_name": "Skelly Speaker",
    "mac": "AA:BB:CC:DD:EE:FF",
    "adapter_path": "/org/bluez/hci0"
}
```

**Response (device not found):**

```json
{
    "success": false,
    "error": "Could not find device with name: Skelly Speaker"
}
```

**Status Codes:**

- `200`: Pairing successful
- `403`: Sudo needs a password (see [Configure Sudo for Pairing](#setup-configure-sudo-for-pairing-one-time))
- `404`: Device not found (not discovered, or no device with that name)
- `503`: Bluetooth isn't usable: BlueZ or D-Bus not available, sudo not installed, or no Bluetooth adapter
- `400`: Invalid request or pairing failed (refused, timed out, all adapters busy, several devices with that name)

**Note:** If not running as root, the server will automatically attempt to use `sudo` for pairing. Ensure your user has sudo privileges (preferably passwordless for automation).

**Example:**

```bash
# Pair device by name with PIN
curl -X POST http://localhost:8765/classic/pair_and_trust_by_name \
  -H "Content-Type: application/json" \
  -d '{"device_name": "Skelly Speaker", "pin": "1234"}'

# With custom timeout
curl -X POST http://localhost:8765/classic/pair_and_trust_by_name \
  -H "Content-Type: application/json" \
  -d '{"device_name": "Skelly Speaker", "pin": "1234", "timeout": 60}'
```

### 🔐 POST /classic/pair_and_trust_by_mac

**Automatically pair and trust a Bluetooth device by MAC address using D-Bus agent.**

**✨ Auto-elevates with sudo when needed** - Server can run as regular user

This endpoint uses a D-Bus agent to handle PIN code requests automatically, eliminating the need for manual pairing through `bluetoothctl`.

**Request Body:**

```json
{
    "mac": "AA:BB:CC:DD:EE:FF",
    "pin": "1234",
    "timeout": 30
}
```

**Parameters:**

- `mac` (required): MAC address of the device to pair
- `pin` (optional): PIN code for pairing, 1 to 16 letters or digits, default `1234`
- `timeout` (optional): Maximum time to wait for pairing, 1 to 300 seconds, default 30
- `adapter_path` (optional): Pair on this adapter, e.g. `/org/bluez/hci1`, instead of letting the server choose
- `ble_address` (optional): The Skelly's BLE address. If it has a BLE proxy session, the live link uses the same adapter (see [Adapter selection](#adapter-selection))

**Response (success, also if the device was already paired):**

```json
{
    "success": true,
    "paired": true,
    "trusted": true,
    "mac": "AA:BB:CC:DD:EE:FF",
    "adapter_path": "/org/bluez/hci0"
}
```

**Response (failure):**

```json
{
    "success": false,
    "error": "Pairing timed out after 30.0 seconds"
}
```

**Status Codes:**

- `200`: Pairing successful
- `403`: Sudo needs a password (see [Configure Sudo for Pairing](#setup-configure-sudo-for-pairing-one-time))
- `404`: Device not found (not discovered, or no device with that name)
- `503`: Bluetooth isn't usable: BlueZ or D-Bus not available, sudo not installed, or no Bluetooth adapter
- `400`: Invalid request or pairing failed (refused, timed out, all adapters busy, several devices with that name)

**Example:**

```bash
# Pair device with PIN
curl -X POST http://localhost:8765/classic/pair_and_trust_by_mac \
  -H "Content-Type: application/json" \
  -d '{"mac": "F5:A1:BC:80:63:EC", "pin": "1234"}'

# With custom timeout
curl -X POST http://localhost:8765/classic/pair_and_trust_by_mac \
  -H "Content-Type: application/json" \
  -d '{"mac": "F5:A1:BC:80:63:EC", "pin": "1234", "timeout": 60}'
```

**Notes:**

- Pairing needs root to register the D-Bus agent; when the server isn't root, it pairs through `sudo`
- Once paired, device can be connected without root using `/classic/connect_by_mac`
- Device will be automatically trusted after successful pairing
- If device is already paired on the adapter, trusts it and returns success (no root needed)

### 🔗 POST /classic/connect_by_name

Connect to a paired Bluetooth device by name. The name is matched like for [pair_and_trust_by_name](#-post-classicpair_and_trust_by_name). Connecting doesn't pair: pair the device first. `pin` is used to pair again if the device dropped its bond, and in the not-paired error (default `1234`).

**Request Body:**

```json
{
    "device_name": "Skelly Speaker",
    "pin": "1234",
    "ble_address": "AA:BB:CC:DD:EE:00"
}
```

`ble_address` (optional) is as for [connect_by_mac](#-post-classicconnect_by_mac).

**Response:**
```json
{
    "success": true,
    "device_name": "Skelly Speaker",
    "mac": "AA:BB:CC:DD:EE:FF",
    "adapter_path": "/org/bluez/hci0"
}
```

### 🔗 POST /classic/connect_by_mac

Connect to a paired Bluetooth device by MAC address. Connecting doesn't pair: pair the device first. `pin` is used to pair again if the device dropped its bond, and in the not-paired error (default `1234`).

**Request Body:**

```json
{
    "mac": "AA:BB:CC:DD:EE:FF",
    "pin": "1234",
    "ble_address": "AA:BB:CC:DD:EE:00"
}
```

`ble_address` (optional) is the Skelly's BLE address. If it has a BLE proxy session, the live link uses the same adapter (see [Adapter selection](#adapter-selection))

**Response:**

```json
{
    "success": true,
    "device_name": "Skelly Speaker",
    "mac": "AA:BB:CC:DD:EE:FF",
    "adapter_path": "/org/bluez/hci0"
}
```

### 📛 GET /classic/name

Get the names of all connected devices, or query for a specific device by MAC address.

**Query Parameters:**

- `mac` (optional): MAC address to query a specific device

**Response (all devices):**
```json
{
    "devices": [
        {
            "name": "Skelly Speaker 1",
            "mac": "AA:BB:CC:DD:EE:FF",
            "adapter_path": "/org/bluez/hci0",
            "pipewire_node": "bluez_output.AA_BB_CC_DD_EE_FF.1"
        },
        {
            "name": "Skelly Speaker 2",
            "mac": "AA:BB:CC:DD:EE:FE",
            "adapter_path": "/org/bluez/hci1",
            "pipewire_node": "bluez_output.AA_BB_CC_DD_EE_FE.1"
        }
    ],
    "count": 2
}
```

**Response (specific device by MAC):**

```json
{
    "device_name": "Skelly Speaker",
    "mac": "AA:BB:CC:DD:EE:FF",
    "connected": true,
    "adapter_path": "/org/bluez/hci0"
}
```

A MAC that isn't connected gives `"connected": false` and `null` for the name and adapter.

**Example:**

```bash
# Get all connected devices
curl http://localhost:8765/classic/name

# Get specific device by MAC
curl "http://localhost:8765/classic/name?mac=AA:BB:CC:DD:EE:FF"
```

### 🔍 GET /classic/mac

Get the MAC addresses of all connected devices, or search for a device by name.

**Query Parameters:**

- `name` (optional): Device name to search for among the connected devices, matched like for [pair_and_trust_by_name](#-post-classicpair_and_trust_by_name). Several connected devices with the name give a `409`

**Response (all devices):**
```json
{
    "devices": [
        {
            "name": "Skelly Speaker 1",
            "mac": "AA:BB:CC:DD:EE:FF",
            "adapter_path": "/org/bluez/hci0",
            "pipewire_node": "bluez_output.AA_BB_CC_DD_EE_FF.1"
        },
        {
            "name": "Skelly Speaker 2",
            "mac": "AA:BB:CC:DD:EE:FE",
            "adapter_path": "/org/bluez/hci1",
            "pipewire_node": "bluez_output.AA_BB_CC_DD_EE_FE.1"
        }
    ],
    "count": 2
}
```

**Response (specific device by name):**

```json
{
    "device_name": "Skelly Speaker",
    "mac": "AA:BB:CC:DD:EE:FF",
    "connected": true,
    "adapter_path": "/org/bluez/hci0"
}
```

**Example:**

```bash
# Get all connected devices
curl http://localhost:8765/classic/mac

# Search for device by name
curl "http://localhost:8765/classic/mac?name=Skelly%20Speaker"
```

### ▶️ POST /classic/play

Upload and play an audio file through the connected device(s).

**Request:** multipart/form-data with the following fields:

- `file`: The audio file (required)
- `mac`: Optional single target device MAC address
- `device_name`: Optional device name to look up
- `macs`: Optional JSON array of MAC addresses for multiple targets
- `all`: Optional "true" to play on all connected devices

**Example (single device by MAC):**

```bash
curl -X POST http://localhost:8765/classic/play \
  -F "file=@/path/to/audio.wav" \
  -F "mac=AA:BB:CC:DD:EE:FF"
```

**Example (by device name):**

```bash
curl -X POST http://localhost:8765/classic/play \
  -F "file=@/path/to/audio.wav" \
  -F "device_name=Skelly Speaker"
```

**Example (all devices):**

```bash
curl -X POST http://localhost:8765/classic/play \
  -F "file=@/path/to/audio.wav" \
  -F "all=true"
```

**Response:**
```json
{
    "success": true,
    "filename": "audio.wav",
    "is_playing": true,
    "sessions": {
        "AA:BB:CC:DD:EE:FF": ["/tmp/skelly_audio_k3j9x2/tmpa1b2c3d4.wav", true]
    }
}
```

`sessions` maps each target (its MAC, or `default` when no target was given) to `[file, still playing]`. The upload is saved under a temporary name and deleted after it has finished playing, by the next upload or at the latest when the server stops. Uploads can be up to 50 MB. If a target isn't connected, the response is a `400` with `"error": "The following devices are not connected: ..."`.

### 🎵 POST /classic/play_filename

Play an audio file from a file path (legacy endpoint for direct file access).

**Request Body:**

```json
{
    "file_path": "/path/to/audio.wav",
    "mac": "AA:BB:CC:DD:EE:FF",  // Optional: single target
    "device_name": "Skelly Speaker",  // Optional: find device by name
    "macs": ["mac1", "mac2"],  // Optional: multiple targets
    "all": true  // Optional: play on all devices
}
```

**Response:**

```json
{
    "success": true,
    "file_path": "/path/to/audio.wav",
    "is_playing": true,
    "sessions": {
        "AA:BB:CC:DD:EE:FF": ["/path/to/audio.wav", true]
    }
}
```

### ⏹️ POST /classic/stop

Stop currently playing audio.

**Request Body (optional):**

```json
{
    "mac": "AA:BB:CC:DD:EE:FF",  // Optional: stop specific device
    "device_name": "Skelly Speaker"  // Optional: find device by name
}
```

Without `mac` or `device_name`, playback stops on all devices. A `device_name` that isn't connected gives a `404`, and one that several connected devices have gives a `409`.

**Response:**

```json
{
    "success": true,
    "is_playing": false,
    "sessions": {}
}
```

### 🔌 POST /classic/disconnect

Disconnect Bluetooth device(s).

**Request Body (optional):**

```json
{
    "mac": "AA:BB:CC:DD:EE:FF",  // Optional: disconnect specific device
    "device_name": "Skelly Speaker"  // Optional: find device by name
}
```

Without `mac` or `device_name`, all devices are disconnected. A `device_name` that isn't connected gives a `404`, and one that several connected devices have gives a `409`.

**Response:**

```json
{
    "success": true,
    "connected": false
}
```

### 📊 GET /classic/status

Get comprehensive status information including all connected devices and their playback sessions.

**Response:**

```json
{
    "bluetooth": {
        "connected_count": 1,
        "devices": [
            {
                "name": "Skelly Speaker",
                "mac": "AA:BB:CC:DD:EE:FF",
                "adapter_path": "/org/bluez/hci0",
                "pipewire_node": "bluez_output.AA_BB_CC_DD_EE_FF.1"
            }
        ]
    },
    "audio": {
        "is_playing": true,
        "active_sessions": 1,
        "sessions": [
            {
                "target": "AA:BB:CC:DD:EE:FF",
                "file_path": "/tmp/skelly_audio_k3j9x2/tmpa1b2c3d4.wav",
                "is_playing": true
            }
        ]
    }
}
```

`active_sessions` counts the playback sessions the server still knows, including ones whose clip has ended (`"is_playing": false`).

---

## 🔷 BLE Proxy Endpoints

These endpoints enable remote BLE communication, allowing clients without BLE hardware to control the Halloween prop BLE devices through this server. The server acts as a BLE proxy, forwarding raw command bytes and buffering raw notification bytes.

**Use Case:** Run this server on a machine with BLE hardware (e.g., Raspberry Pi), and control devices from Home Assistant running in a container or on a different machine.

### 🔍 GET /ble/scan_devices

**Scan for nearby BLE devices.**

Discovers Bluetooth Low Energy devices within range. Useful for finding device MAC addresses or verifying devices are visible to the server.

**Query Parameters:**

- `name_filter` (optional): Filter devices by name (case-insensitive substring match)
- `timeout` (optional): Scan duration in seconds. Default: 10.0

**Response (success):**

```json
{
    "success": true,
    "devices": [
        {
            "name": "Animated Skelly",
            "address": "F5:A1:BC:26:B0:86",
            "rssi": -45
        },
        {
            "name": "Another BLE Device",
            "address": "AA:BB:CC:DD:EE:FF",
            "rssi": -67
        }
    ],
    "count": 2
}
```

**Response (failure):**
```json
{
    "success": false,
    "error": "Scan error message"
}
```

**Status Codes:**

- `200`: Scan successful
- `400`: Invalid parameters
- `500`: Internal server error

**Example:**

```bash
# Scan for all BLE devices (10 second scan)
curl "http://localhost:8765/ble/scan_devices"

# Scan for devices with "Skelly" in the name
curl "http://localhost:8765/ble/scan_devices?name_filter=Skelly"

# Quick 5-second scan
curl "http://localhost:8765/ble/scan_devices?timeout=5.0"

# Scan for devices matching "Animated" with custom timeout
curl "http://localhost:8765/ble/scan_devices?name_filter=Animated&timeout=15.0"

# Pretty print with jq
curl -s "http://localhost:8765/ble/scan_devices?name_filter=Skelly" | jq
```

**Notes:**

- Devices must be powered on and advertising to be discovered
- RSSI (signal strength) indicates proximity (-30 is very close, -90 is far)
- Longer timeouts may discover more devices but take more time
- Use `name_filter` to reduce results and speed up discovery
- Returns empty list if no devices match the filter

**Use Cases:**

- Find your Halloween prop's MAC address if unknown
- Verify the device is advertising and visible to the server
- Debug BLE connectivity issues
- Discover multiple devices in range
- Monitor BLE device availability

### 🔗 POST /ble/connect

**Connect to a BLE device and create a proxy session.**

This endpoint discovers and connects to a Halloween prop BLE device, then creates a session for sending commands and receiving notifications.

**Request Body:**

```json
{
    "address": "AA:BB:CC:DD:EE:FF",  // This or name_filter is required
    "name_filter": "Ultra Skelly",  // Device name substring, used without address
    "timeout": 10.0,  // Optional: discovery timeout in seconds (default: 10.0)
    "live_address": "AA:BB:CC:DD:EE:00"  // Optional: the Skelly's live mode (classic) MAC
}
```

**Parameters:**

- `address`: BLE device MAC address. If provided, connects directly to this address.
- `name_filter`: Device name substring (case-insensitive) for discovery, used when there's no `address`. One of the two is required.
- `timeout` (optional): Maximum time to wait for device discovery. Default is 10 seconds.
- `live_address` (optional): The Skelly's live mode MAC, so its BLE link can join its live link's adapter (see [Adapter selection](#adapter-selection)).

**Response (success):**

```json
{
    "success": true,
    "session_id": "sess-abc12345",
    "address": "AA:BB:CC:DD:EE:FF",
    "adapter": "hci1",
    "mtu": 517
}
```

#### Adapter selection

With more than one Bluetooth adapter, the server scans for BLE devices on all of them and keeps each adapter's average signal strength (RSSI) to each device. A connect by `address` then picks the adapter:

- A Skelly's BLE link and live mode (classic) link go through the same adapter, since they come from the same device. The HA integration tells the server which addresses belong together (`ble_address` and `live_address`).
- If the Skelly's live link is up, its BLE link uses that adapter.
- Skellys that use live mode each get an adapter of their own. Between them, the server picks the split that gives the weakest Skelly the best signal. Devices without live mode just use the adapter with the best signal.
- A Skelly only moves away from the adapter it used before if another one is at least 8 dB better, because moving the live link means pairing it again. Nothing moves while a link is connected.
- Adapters that aren't powered (for example a dongle whose firmware fails to load) are skipped for both BLE and live mode connects.

**Response (failure):**

```json
{
    "success": false,
    "error": "Device not found: Animated Skelly"
}
```

**Status Codes:**

- `200`: Connection successful
- `400`: Invalid request or device not found
- `500`: Internal server error

**Example:**

```bash
# Connect by name filter
curl -X POST http://localhost:8765/ble/connect \
  -H "Content-Type: application/json" \
  -d '{"name_filter": "Animated Skelly"}'

# Connect by specific address
curl -X POST http://localhost:8765/ble/connect \
  -H "Content-Type: application/json" \
  -d '{"address": "AA:BB:CC:DD:EE:FF"}'

# Connect with custom timeout
curl -X POST http://localhost:8765/ble/connect \
  -H "Content-Type: application/json" \
  -d '{"name_filter": "Animated Skelly", "timeout": 20.0}'
```

**Notes:**

- Save the returned `session_id` for subsequent requests
- Each session maintains its own notification buffer
- Sessions are closed after about 2 minutes without requests or polls

### 📤 POST /ble/send_command

**Send raw command bytes to the BLE device.**

Sends command bytes (as hex string) to the connected BLE device. The server forwards bytes directly without parsing.

**Request Body:**

```json
{
    "session_id": "sess-abc12345",  // Optional if only one session exists
    "command": "AA E0 00 00 E0"  // Required: hex string (spaces optional)
}
```

**Parameters:**

- `session_id` (optional): Session identifier. If omitted and only one session exists, that session is used automatically.
- `command` (required): Command bytes as hex string. Spaces are optional and will be removed.

**Response (success):**
```json
{
    "success": true
}
```

**Response (failure):**
```json
{
    "success": false,
    "error": "Invalid session_id: sess-xyz"
}
```

**Status Codes:**

- `200`: Command sent successfully
- `400`: Invalid request (bad hex string, missing session_id when multiple sessions, etc.)
- `500`: Internal server error

**Example:**

```bash
# Send command with session ID
curl -X POST http://localhost:8765/ble/send_command \
  -H "Content-Type: application/json" \
  -d '{"session_id": "sess-abc12345", "command": "AA E0 00 00 E0"}'

# Send command (auto-select if only one session)
curl -X POST http://localhost:8765/ble/send_command \
  -H "Content-Type: application/json" \
  -d '{"command": "AAE00000E0"}'

# Query device volume
curl -X POST http://localhost:8765/ble/send_command \
  -H "Content-Type: application/json" \
  -d '{"command": "AA E3 00 00 E3"}'
```

**Notes:**

- Hex string can have spaces or be continuous: `"AA E0"` and `"AAE0"` are equivalent
- Commands are forwarded as raw bytes - no validation or parsing
- Response notifications are buffered and retrieved via `/ble/notifications`

### 📥 GET /ble/notifications

**Long-poll for raw BLE notifications.**

Retrieves buffered BLE notifications as raw bytes (hex strings). This endpoint uses long-polling: if no notifications are available, the connection is held open until notifications arrive or the timeout expires.

**Query Parameters:**

- `session_id` (optional): Session identifier. If omitted and only one session exists, that session is used.
- `since` (optional): Last sequence number received. Only notifications with higher sequence numbers are returned. Default: 0.
- `timeout` (optional): Maximum time to wait for notifications in seconds. Default: 30.0.

**Response (with notifications):**

```json
{
    "notifications": [
        {
            "sequence": 1,
            "timestamp": "2025-11-14T10:30:00.123456+00:00",
            "sender": "0000ffe1-0000-1000-8000-00805f9b34fb",
            "data": "BB E0 32 00 01 00 00 00 00 00 00 00 00 00 00 00 00 00 FF"
        },
        {
            "sequence": 2,
            "timestamp": "2025-11-14T10:30:00.234567+00:00",
            "sender": "0000ffe1-0000-1000-8000-00805f9b34fb",
            "data": "BB D1 00 00 00 01 61 75 64 69 6F 31 2E 6D 70 33 00 FF"
        }
    ],
    "next_sequence": 3,
    "has_more": false
}
```

**Response (no notifications - timeout):**

```json
{
    "notifications": [],
    "next_sequence": 5,
    "has_more": false
}
```

**Response (error):**

```json
{
    "notifications": [],
    "next_sequence": 0,
    "has_more": false,
    "error": "Invalid session_id: sess-xyz"
}
```

**Status Codes:**

- `200`: Success (may have empty notifications list if timeout)
- `400`: Invalid request
- `500`: Internal server error

**Example:**

```bash
# Initial poll (get all notifications)
curl "http://localhost:8765/ble/notifications?session_id=sess-abc12345&since=0&timeout=30"

# Poll for new notifications after receiving up to sequence 5
curl "http://localhost:8765/ble/notifications?session_id=sess-abc12345&since=5&timeout=30"

# Quick poll with short timeout
curl "http://localhost:8765/ble/notifications?session_id=sess-abc12345&since=10&timeout=5"

# Auto-select session (if only one exists)
curl "http://localhost:8765/ble/notifications?since=0&timeout=30"
```

**Notes:**

- **Long-polling behavior**: Connection stays open until notifications arrive or timeout
- Always use `next_sequence` from the response for the next poll
- `has_more=true` indicates buffered notifications are available (poll again immediately)
- Notifications are raw bytes (hex strings) - client must parse them
- Buffer holds up to 200 notifications per session
- Continuous polling maintains near real-time notification delivery

**Typical polling pattern:**

```bash
# 1. Initial poll
RESPONSE=$(curl -s "http://localhost:8765/ble/notifications?since=0&timeout=30")
NEXT=$(echo $RESPONSE | jq -r '.next_sequence')

# 2. Continuous polling loop
while true; do
    RESPONSE=$(curl -s "http://localhost:8765/ble/notifications?since=$NEXT&timeout=30")
    NEXT=$(echo $RESPONSE | jq -r '.next_sequence')
    # Process notifications...
done
```

### 🔌 POST /ble/disconnect

**Disconnect BLE session and cleanup.**

Cleanly disconnects from the BLE device and removes the session.

**Request Body:**

```json
{
    "session_id": "sess-abc12345"  // Optional if only one session exists
}
```

**Parameters:**

- `session_id` (optional): Session identifier to disconnect. If omitted and only one session exists, that session is disconnected.

**Response (success):**
```json
{
    "success": true
}
```

**Response (failure):**
```json
{
    "success": false,
    "error": "Invalid session_id: sess-xyz"
}
```

**Status Codes:**

- `200`: Disconnection successful
- `400`: Invalid request
- `500`: Internal server error

**Example:**

```bash
# Disconnect specific session
curl -X POST http://localhost:8765/ble/disconnect \
  -H "Content-Type: application/json" \
  -d '{"session_id": "sess-abc12345"}'

# Disconnect (auto-select if only one session)
curl -X POST http://localhost:8765/ble/disconnect \
  -H "Content-Type: application/json" \
  -d '{}'
```

**Notes:**

- Session is completely removed and cannot be reused
- Buffered notifications are discarded
- Subsequent requests with that session_id will fail
- Sessions are also closed after about 2 minutes without requests or polls

### 📋 GET /ble/sessions

**List all active BLE sessions.**

Returns information about all currently active BLE proxy sessions.

**Response:**

```json
{
    "sessions": [
        {
            "session_id": "sess-abc12345",
            "address": "AA:BB:CC:DD:EE:FF",
            "created_at": "2025-11-14T10:00:00.000000+00:00",
            "last_activity": "2025-11-14T10:30:00.123456+00:00",
            "buffer_size": 5,
            "is_connected": true,
            "adapter": "hci0"
        },
        {
            "session_id": "sess-xyz67890",
            "address": "BB:CC:DD:EE:FF:00",
            "created_at": "2025-11-14T10:15:00.000000+00:00",
            "last_activity": "2025-11-14T10:31:00.456789+00:00",
            "buffer_size": 0,
            "is_connected": true,
            "adapter": "hci1"
        }
    ]
}
```

**Response fields:**

- `session_id`: Unique session identifier
- `address`: BLE device MAC address
- `created_at`: Session creation timestamp (ISO 8601)
- `last_activity`: Last activity timestamp (ISO 8601)
- `buffer_size`: Number of notifications currently buffered
- `is_connected`: Whether BLE device is still connected
- `adapter`: The Bluetooth adapter the link uses

**Status Codes:**
- `200`: Success
- `500`: Internal server error

**Example:**

```bash
# List all sessions
curl http://localhost:8765/ble/sessions

# Pretty print with jq
curl -s http://localhost:8765/ble/sessions | jq
```

**Notes:**

- Useful for monitoring and debugging
- Sessions with `last_activity` older than 2 minutes are closed (checked every minute)
- `buffer_size` indicates how many notifications are waiting to be retrieved

---

## 💡 Usage Examples

### � Pair and trust device (automated):

```bash
# Start server
python3 run_server.py

# Pair device with PIN
curl -X POST http://localhost:8765/classic/pair_and_trust_by_name \
  -H "Content-Type: application/json" \
  -d '{"device_name": "Skelly Speaker", "pin": "1234"}'

# After pairing, can connect without root
curl -X POST http://localhost:8765/classic/connect_by_mac \
  -H "Content-Type: application/json" \
  -d '{"mac": "F5:A1:BC:80:63:EC", "pin": "1234"}'
```

### 🔗 Connect to device by name:

```bash
curl -X POST http://localhost:8765/classic/connect_by_name \
  -H "Content-Type: application/json" \
  -d '{"device_name": "Skelly Speaker", "pin": "1234"}'
```

### 🔗 Connect to device by MAC:

```bash
curl -X POST http://localhost:8765/classic/connect_by_mac \
  -H "Content-Type: application/json" \
  -d '{"mac": "AA:BB:CC:DD:EE:FF", "pin": "1234"}'
```

### ▶️ Upload and play audio on specific device:

```bash
curl -X POST http://localhost:8765/classic/play \
  -F "file=@/path/to/spooky_sound.wav" \
  -F "mac=AA:BB:CC:DD:EE:FF"
```

### ▶️ Upload and play audio on all devices:

```bash
curl -X POST http://localhost:8765/classic/play \
  -F "file=@/path/to/spooky_sound.wav" \
  -F "all=true"
```

### 🎵 Play audio from file path (legacy):

```bash
curl -X POST http://localhost:8765/classic/play_filename \
  -H "Content-Type: application/json" \
  -d '{"file_path": "/path/to/spooky_sound.wav", "mac": "AA:BB:CC:DD:EE:FF"}'
```

### ⏹️ Stop playback on specific device:

```bash
curl -X POST http://localhost:8765/classic/stop \
  -H "Content-Type: application/json" \
  -d '{"mac": "AA:BB:CC:DD:EE:FF"}'
```

### ⏹️ Stop playback on all devices:

```bash
curl -X POST http://localhost:8765/classic/stop
```

### 📊 Get status:

```bash
curl http://localhost:8765/classic/status
```

### 🔌 Disconnect specific device:

```bash
curl -X POST http://localhost:8765/classic/disconnect \
  -H "Content-Type: application/json" \
  -d '{"mac": "AA:BB:CC:DD:EE:FF"}'
```

### 🔌 Disconnect all devices:

```bash
curl -X POST http://localhost:8765/classic/disconnect
```

### 🔷 Complete BLE proxy workflow:

```bash
# 1. Connect to BLE device
RESPONSE=$(curl -s -X POST http://localhost:8765/ble/connect \
  -H "Content-Type: application/json" \
  -d '{"name_filter": "Animated Skelly"}')
SESSION_ID=$(echo $RESPONSE | jq -r '.session_id')
echo "Connected with session: $SESSION_ID"

# 2. Start notification polling in background
(while true; do
  curl -s "http://localhost:8765/ble/notifications?session_id=$SESSION_ID&since=0&timeout=30" | \
    jq -r '.notifications[] | "[\(.sequence)] \(.data)"'
done) &
POLL_PID=$!

# 3. Send query commands
curl -X POST http://localhost:8765/ble/send_command \
  -H "Content-Type: application/json" \
  -d "{\"session_id\": \"$SESSION_ID\", \"command\": \"AA E0 00 00 E0\"}"
sleep 1

curl -X POST http://localhost:8765/ble/send_command \
  -H "Content-Type: application/json" \
  -d "{\"session_id\": \"$SESSION_ID\", \"command\": \"AA E3 00 00 E3\"}"
sleep 2

# 4. Check active sessions
curl -s http://localhost:8765/ble/sessions | jq

# 5. Cleanup
kill $POLL_PID
curl -X POST http://localhost:8765/ble/disconnect \
  -H "Content-Type: application/json" \
  -d "{\"session_id\": \"$SESSION_ID\"}"
```

### 🔷 Monitor BLE notifications in real-time:

```bash
# Start monitoring (run in separate terminal)
SESSION_ID="sess-abc12345"
SEQUENCE=0
while true; do
  RESPONSE=$(curl -s "http://localhost:8765/ble/notifications?session_id=$SESSION_ID&since=$SEQUENCE&timeout=30")
  echo "$RESPONSE" | jq -r '.notifications[] | "[\(.timestamp)] [\(.sequence)] \(.data)"'
  SEQUENCE=$(echo "$RESPONSE" | jq -r '.next_sequence')
done
```

## 🧪 Quick Testing

### ✅ Basic connectivity test:

```bash
curl http://localhost:8765/health
# Expected: {"status": "ok"}
```

### 📊 Check status:

```bash
curl http://localhost:8765/classic/status
```

## 🛠️ Troubleshooting

### ❌ Server won't start

- Check if port 8765 is already in use: `sudo netstat -tulpn | grep 8765`
- Check that the tools are available: `which bluetoothctl pw-play pw-cat pw-dump wpctl`

### 📡 Can't connect to Bluetooth device

- Make sure Bluetooth is powered on: `bluetoothctl power on`
- Try scanning manually first: `bluetoothctl scan on`
- Check if device is already paired: `bluetoothctl devices`
- If device is already paired, try removing it first: `bluetoothctl remove AA:BB:CC:DD:EE:FF`

### 🔇 Audio playback not working

- Check PipeWire is running: `systemctl --user status pipewire`
- List available audio devices: `pw-cli list-objects | grep node.name`. You should see a device called `bluez_output.AA_BB_CC_DD_EE_FF.1` or similar with the MAC address of the Skelly live speaker.
- Test pw-play directly: `pw-play --target bluez_output.AA_BB_CC_DD_EE_FF.1 /path/to/test.wav`, using the node name from the step above (or `pipewire_node` in `/classic/status`).
- Check that certain packages that often conflict with pipewire's ability to use Bluetooth speakers. Remove them via `sudo apt purge`. In particular:
  - bluez-alsa-utils
  - libasound2-plugin-bluez
  - pulseaudio
  - pulseaudio-utils

### 🔁 Everything keeps reconnecting after the USB dongle reset (no `hci0`)

If a USB Bluetooth dongle hangs (for example `command 0x2005 tx timeout` in `dmesg`), the kernel resets it and it can come back as `hci1`. When there is then no `hci0` at all (e.g. the dongle is the only adapter because the built-in one is disabled), BlueZ 5.82's `bluetoothd` exits every time an A2DP stream starts, logging `avdtp_set_priority() Can't open device hci0: No such device`. systemd restarts it, all BLE and live-mode links drop and reconnect, and the cycle repeats.

- Check the adapter names: `hciconfig` or `bluetoothctl list`, and look for the error with `journalctl -u bluetooth`.
- Reboot (or unplug and replug the dongle) to get it back as `hci0`.
- To keep the dongle from hanging and resetting, turn off USB autosuspend for Bluetooth: `echo "options btusb enable_autosuspend=0" | sudo tee /etc/modprobe.d/btusb.conf`, then reboot.

### 🔐 Permission issues

- Make sure your user is in the `bluetooth` group: `sudo usermod -aG bluetooth $USER`
- Log out and back in for group changes to take effect

## ⚙️ Default Configuration

- **Host**: `0.0.0.0` (all interfaces)
- **Port**: `8765`
- **Default PIN**: `1234` (if not specified)
- **Pairing timeout**: 30 seconds (1 to 300)
- **Classic connect timeout**: 30 seconds
- **Background classic discovery**: 15 seconds every 20 seconds, on all adapters; device names stay cached for 5 minutes. A by-name request that misses the cache discovers for 5 seconds
- **BLE scan and connect discovery timeout**: 10 seconds (scan up to 60, connect up to 120)
- **BLE session idle timeout**: about 2 minutes
- **Notification long-poll timeout**: 30 seconds (up to 60), 200 notifications buffered per session
- **Upload size limit**: 50 MB

## 🏗️ Architecture

The server consists of these main components:

1. **server.py**: Main REST API server using aiohttp
   - **cli.py**: Command line options, logging setup and `main()`, which `python -m skelly_ultra_srv` and `run_server.py` call
2. **bluetooth_manager.py**: Connects and disconnects Bluetooth classic (audio) links using D-Bus, and notices dropped ones
   - **pairing.py**: Pairing (the BlueZ agent, and `pair_cli.py` through sudo when not root) and choosing the adapter
   - **adapter_slots.py**: Which device is connected on each adapter and where each device is paired
   - **bluez_client.py**: Adapters, device objects and discovery over D-Bus; **bluez.py** has the shared BlueZ helpers
   - **classic_scanner.py**: Background discovery that caches device names for the by-name endpoints
   - **name_match.py**: The rule for finding devices by name
3. **audio_player.py**: Manages audio playback using pw-play (PipeWire), and the optional silence keep-alive (pw-cat)
   - **pipewire_utils.py**: Finds a Skelly's PipeWire sink (pw-dump) and sets its volume (wpctl)
4. **ble_session_manager.py**: Manages sessions for BLE proxy connections
   - **adapter_selection.py**: Chooses the adapter for each Skelly by signal strength
   - **mtu.py**: Reads the negotiated MTU from BlueZ
5. **bluez_discovery.py**: Serializes BlueZ discovery calls, which BlueZ can't take from two clients at once
6. **link_quality.py**: RSSI of the server's links, for `/link_quality`
7. **colored_logging.py**: Colored log output

## 📝 Notes

- Pairing uses a D-Bus agent, through sudo when the server isn't root (sudo not required after pairing)
- Audio playback uses PipeWire's pw-play command for streaming
- The server is designed to run outside of the Home Assistant container to have direct access to the host's Bluetooth stack
- Multiple devices can be connected and controlled simultaneously
