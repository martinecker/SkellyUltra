"""Command line of the REST server: options, logging setup and main().

`python -m skelly_ultra_srv` (see __main__.py), run_server.py, Docker and
systemd all start the server through main().
"""

from __future__ import annotations

import argparse
import logging
import os
import sys

from aiohttp import web

from .colored_logging import setup_colored_logging
from .server import SkellyUltraServer

_LOGGER = logging.getLogger(__name__)

DEFAULT_HOST = "0.0.0.0"
DEFAULT_PORT = 8765
# Seconds a stop waits for requests still running (a /ble/notifications long
# poll, a pairing) before it cancels them, and again for them to end. Short,
# so the cleanup runs well before `docker stop` kills the process (10 s).
SHUTDOWN_TIMEOUT = 2.0
# Environment variables for the options, e.g. for Docker and systemd
ENV_HOST = "SKELLY_HOST"
ENV_PORT = "SKELLY_PORT"
ENV_KEEPALIVE = "SKELLY_KEEPALIVE"
ENV_VERBOSE = "SKELLY_VERBOSE"
ENV_DEBUG_JSON = "SKELLY_DEBUG_JSON"
ENV_LOG_FILTER = "SKELLY_LOG_FILTER"

_TRUE_WORDS = ("1", "true", "yes", "on")
_FALSE_WORDS = ("", "0", "false", "no", "off")


def parse_args(
    argv: list[str] | None = None, environ: dict[str, str] | None = None
) -> argparse.Namespace:
    """Parse the command line; options not on it come from the environment.

    Exits with a usage error (status 2) for a bad option or variable value.
    """
    env = os.environ if environ is None else environ
    parser = argparse.ArgumentParser(
        prog="python -m skelly_ultra_srv",
        description=(
            "Skelly Ultra REST server: Bluetooth Classic audio (live mode) "
            "and the BLE proxy for the Home Assistant integration"
        ),
        epilog=(
            f"Each option can also be set with an environment variable: "
            f"{ENV_HOST}, {ENV_PORT}, {ENV_LOG_FILTER} take a value; "
            f"{ENV_KEEPALIVE}, {ENV_VERBOSE}, {ENV_DEBUG_JSON} take 1/0 "
            f"(also true/false, yes/no, on/off). The command line wins."
        ),
    )

    def flag(name: str) -> bool:
        value = env.get(name, "").strip().lower()
        if value not in _TRUE_WORDS + _FALSE_WORDS:
            parser.error(f"{name} must be 1 or 0, not {env[name]!r}")
        return value in _TRUE_WORDS

    port_text = env.get(ENV_PORT, "").strip()
    try:
        port = int(port_text) if port_text else DEFAULT_PORT
    except ValueError:
        parser.error(f"{ENV_PORT} must be a port number, not {port_text!r}")

    parser.add_argument(
        "--host",
        default=env.get(ENV_HOST, "").strip() or DEFAULT_HOST,
        help=f"address to listen on (default: {DEFAULT_HOST})",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=port,
        help=f"port to listen on (default: {DEFAULT_PORT})",
    )
    parser.add_argument(
        "--keepalive",
        action="store_true",
        default=flag(ENV_KEEPALIVE),
        help=(
            "stream silence to live-mode devices to keep their sink awake "
            "(off by default: on some single-dongle setups it makes the "
            "controller drop its links)"
        ),
    )
    # Accepted for old command lines; the keep-alive is off by default now
    parser.add_argument("--no-keepalive", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        default=flag(ENV_VERBOSE),
        help="log at DEBUG level",
    )
    parser.add_argument(
        "--debug-json",
        action="store_true",
        default=flag(ENV_DEBUG_JSON),
        help="log the JSON of every request and response (shown with --verbose)",
    )
    parser.add_argument(
        "--log-filter",
        default=env.get(ENV_LOG_FILTER, "").strip(),
        metavar="PREFIX",
        help=(
            "only log loggers whose name starts with PREFIX (e.g. "
            "skelly_ultra_srv.ble_session_manager); others log warnings only"
        ),
    )
    args = parser.parse_args(argv)
    if not 0 < args.port < 65536:
        parser.error(f"the port must be from 1 to 65535, not {args.port}")
    if args.no_keepalive:
        args.keepalive = False
    return args


def _setup_logging(verbose: bool, log_filter: str) -> None:
    """Log to stderr, colored on a terminal, optionally only some loggers."""
    level = logging.DEBUG if verbose else logging.INFO
    setup_colored_logging(level=level, color=sys.stderr.isatty())
    if log_filter:
        logging.getLogger().setLevel(logging.WARNING)
        for name in list(logging.root.manager.loggerDict):
            if name.startswith(log_filter):
                logging.getLogger(name).setLevel(level)
        logging.getLogger(log_filter).setLevel(level)
        _LOGGER.warning(
            "Log filter: only '%s*' loggers log at %s",
            log_filter,
            logging.getLevelName(level),
        )


def main(argv: list[str] | None = None) -> None:
    """Run the server until SIGINT or SIGTERM, then clean up."""
    args = parse_args(argv)
    _setup_logging(args.verbose, args.log_filter)
    server = SkellyUltraServer(debug_json=args.debug_json, keepalive=args.keepalive)
    _LOGGER.info(
        "Starting Skelly Ultra REST server on http://%s:%d (keep-alive %s)",
        args.host,
        args.port,
        "on" if args.keepalive else "off",
    )
    # run_app handles SIGINT and SIGTERM and runs the app's cleanup (BLE
    # sessions, scanners, playback, uploads) before it returns
    web.run_app(
        server.app,
        host=args.host,
        port=args.port,
        shutdown_timeout=SHUTDOWN_TIMEOUT,
        print=None,
    )
