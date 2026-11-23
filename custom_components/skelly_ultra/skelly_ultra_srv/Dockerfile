# Skelly Ultra REST Server Docker Image
# Provides Bluetooth Classic audio playback and the BLE proxy for the Home
# Assistant integration

# Trixie for PipeWire 1.4: bookworm's pw-cat 0.3.65 has no --raw, which the
# silence keep-alive needs
FROM python:3.13-slim-trixie

# Only client tools: Bluetooth and PipeWire themselves run on the host, the
# container talks to them through the mounted D-Bus and PipeWire sockets.
# - bluez: bluetoothctl (bleak checks the BlueZ version with it)
# - pipewire-bin: pw-play, pw-cat (keep-alive) and pw-dump (finding a
#   Skelly's sink)
# - wireplumber: wpctl (setting a Skelly's sink volume)
RUN apt-get update && apt-get install -y --no-install-recommends \
    bluez \
    pipewire-bin \
    wireplumber \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Dependencies first, so a code change doesn't reinstall them. pyproject.toml
# installs no code of its own (the package is run from /app, see CMD).
COPY pyproject.toml .
RUN pip install --no-cache-dir .

COPY . ./skelly_ultra_srv

EXPOSE 8765

# D-Bus system bus of the host (mounted), for BlueZ
ENV DBUS_SYSTEM_BUS_ADDRESS=unix:path=/var/run/dbus/system_bus_socket
# Log lines show up in `docker logs` right away
ENV PYTHONUNBUFFERED=1

# Note: This container must be run with --privileged and host network to
# reach the Bluetooth hardware, plus the host's D-Bus and PipeWire sockets
# (see docker-compose.yml)
#
# Example run command (replace 1000 with your user id, `id -u`):
# docker run -d \
#   --name skelly-ultra-server \
#   --privileged \
#   --network host \
#   -v /var/run/dbus:/var/run/dbus \
#   -v /run/dbus:/run/dbus \
#   -v /run/user/1000/pipewire-0:/run/user/0/pipewire-0 \
#   -e XDG_RUNTIME_DIR=/run/user/0 \
#   skelly-ultra-server
#
# Server options go in as environment variables, e.g. -e SKELLY_KEEPALIVE=1
# or -e SKELLY_VERBOSE=1 (see `python -m skelly_ultra_srv --help`)

CMD ["python3", "-m", "skelly_ultra_srv"]
