"""The pairing agent BlueZ calls (org.bluez.Agent1), as exported by dbus_fast.

dbus_fast reads the D-Bus signatures from the methods' annotations, so
these must match what BlueZ sends and expects back.
"""

from dbus_fast.service import ServiceInterface

from custom_components.skelly_ultra.skelly_ultra_srv.bluetooth_manager import (
    PairingAgent,
)

AGENT1 = {
    "AuthorizeService": ("os", ""),
    "Cancel": ("", ""),
    "DisplayPasskey": ("ouq", ""),
    "DisplayPinCode": ("os", ""),
    "Release": ("", ""),
    "RequestAuthorization": ("o", ""),
    "RequestConfirmation": ("ou", ""),
    "RequestPasskey": ("o", "u"),
    "RequestPinCode": ("o", "s"),
}


def test_agent_exports_the_agent1_methods() -> None:
    agent = PairingAgent("1234")

    methods = {
        m.name: (m.in_signature, m.out_signature)
        for m in ServiceInterface._get_methods(agent)
    }

    assert agent.name == "org.bluez.Agent1"
    assert methods == AGENT1


def test_agent_answers_with_the_pin() -> None:
    agent = PairingAgent("1234")
    device = "/org/bluez/hci0/dev_1E_59_33_E7_93_AA"

    assert agent.RequestPinCode.__wrapped__(agent, device) == "1234"
    assert agent.RequestPasskey.__wrapped__(agent, device) == 1234
