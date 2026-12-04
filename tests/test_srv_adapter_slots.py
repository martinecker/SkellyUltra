"""The adapter bookkeeping of classic links: who is connected and paired where."""

from custom_components.skelly_ultra.skelly_ultra_srv.adapter_slots import AdapterSlots

MAC_A = "1E:59:33:E7:93:AA"
MAC_B = "1E:59:33:E7:93:BB"
HCI0 = "/org/bluez/hci0"
HCI1 = "/org/bluez/hci1"
HCI2 = "/org/bluez/hci2"


def slots_with(*paths: str) -> AdapterSlots:
    slots = AdapterSlots()
    slots.update(list(paths), set())
    return slots


def test_a_device_is_connected_on_one_adapter_at_a_time() -> None:
    slots = slots_with(HCI0, HCI1)

    slots.occupy(HCI0, MAC_A)
    slots.occupy(HCI1, MAC_A)

    assert slots.occupant(HCI0) is None
    assert slots.connected_adapter(MAC_A) == HCI1
    assert slots.known(MAC_A) == [HCI0, HCI1]


def test_free_only_on_the_given_adapter() -> None:
    slots = slots_with(HCI0, HCI1)
    slots.occupy(HCI1, MAC_A)

    slots.free(MAC_A, HCI0)
    assert slots.occupant(HCI1) == MAC_A

    slots.free(MAC_A)
    assert slots.connected_adapter(MAC_A) is None


def test_update_drops_adapters_that_went_away() -> None:
    slots = slots_with(HCI0, HCI1)
    slots.occupy(HCI1, MAC_A)

    assert slots.update([HCI0], {HCI1}) == {HCI1}
    assert slots.connected_adapter(MAC_A) is None
    assert slots.unpowered == {HCI1}


def test_idle_known_skips_busy_and_forgets_removed_adapters() -> None:
    slots = slots_with(HCI0, HCI1)
    for adapter in (HCI0, HCI1, HCI2):
        slots.remember(MAC_A, adapter)
    slots.occupy(HCI0, MAC_B)

    assert slots.idle_known(MAC_A) == [HCI1]
    # hci2 is gone, not just unpowered: forgotten
    assert slots.known(MAC_A) == [HCI0, HCI1]

    slots.update([HCI0], {HCI1})
    assert slots.idle_known(MAC_A) == []
    # Only unpowered: still remembered
    assert slots.known(MAC_A) == [HCI0, HCI1]


def test_reservations_of_other_devices() -> None:
    slots = slots_with(HCI0, HCI1)
    slots.remember(MAC_A, HCI0)
    slots.remember(MAC_B, HCI0)
    slots.remember(MAC_B, HCI1)

    assert slots.reserved_for_others(MAC_A) == {HCI0, HCI1}
    assert slots.reserved_for_others(MAC_B) == {HCI0}
    assert slots.reserving(HCI0, MAC_A) == [MAC_B]


def test_find_available_takes_free_unreserved_adapters_in_turn() -> None:
    slots = slots_with(HCI0, HCI1, HCI2)
    slots.remember(MAC_B, HCI1)

    assert slots.find_available(MAC_A) == HCI0
    assert slots.find_available(MAC_A) == HCI2
    slots.occupy(HCI0, MAC_B)
    assert slots.find_available(MAC_A) == HCI2
    assert slots.find_available(MAC_B) == HCI0  # its own
