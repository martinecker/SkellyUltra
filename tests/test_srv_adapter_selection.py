"""choose_adapter picks the adapter for a Skelly's BLE link.

The live link (classic) follows it, so a Skelly that uses live mode needs an
adapter of its own, and one only moves away from the adapter it used before
for a clear gain (RSSI_MARGIN_DB), as moving means pairing again.
"""

import pytest

from custom_components.skelly_ultra.skelly_ultra_srv.adapter_selection import (
    RSSI_MARGIN_DB,
    AdapterChoice,
    LiveConstraints,
    choose_adapter,
)


def live(**kwargs) -> LiveConstraints:
    return LiveConstraints(needs_slot=True, **kwargs)


def test_the_live_links_adapter_wins() -> None:
    # Even when another one is much better, or nothing has seen it
    for rssi in ({"hci0": -40, "hci1": -80}, {}):
        assert choose_adapter(
            rssi, previous="hci0", constraints=LiveConstraints(pinned="hci1")
        ) == AdapterChoice("hci1", "its live link is on it")


def test_nothing_chosen_when_no_adapter_has_seen_it() -> None:
    assert choose_adapter({}, previous="hci0") == AdapterChoice(
        None, "no adapter has seen it"
    )


@pytest.mark.parametrize(
    ("rssi", "previous", "expected"),
    [
        # Best signal
        ({"hci0": -70, "hci1": -50}, None, AdapterChoice("hci1", "best signal")),
        # The one used before, unless another is RSSI_MARGIN_DB better
        (
            {"hci0": -55, "hci1": -50},
            "hci0",
            AdapterChoice("hci0", "used before, not enough gain"),
        ),
        (
            {"hci0": -50 - RSSI_MARGIN_DB, "hci1": -50},
            "hci0",
            AdapterChoice("hci1", "best signal"),
        ),
        # One used before that can't reach it now doesn't count
        ({"hci1": -80}, "hci0", AdapterChoice("hci1", "best signal")),
    ],
)
def test_without_live_mode(rssi, previous, expected) -> None:
    assert choose_adapter(rssi, previous=previous) == expected


def test_the_live_pairings_adapter_counts_as_used_before() -> None:
    rssi = {"hci0": -55, "hci1": -50}
    assert choose_adapter(
        rssi, previous="hci1", constraints=LiveConstraints(previous="hci0")
    ) == AdapterChoice("hci0", "used before, not enough gain")


def test_live_mode_skips_adapters_another_skelly_is_live_on() -> None:
    rssi = {"hci0": -40, "hci1": -60}
    assert choose_adapter(
        rssi, previous=None, constraints=live(blocked={"hci0"})
    ) == AdapterChoice("hci1", "best signal with its own adapter")


def test_with_every_live_slot_taken_ble_shares_the_best_one() -> None:
    rssi = {"hci0": -40, "hci1": -60}
    assert choose_adapter(
        rssi, previous=None, constraints=live(blocked={"hci0", "hci1"})
    ) == AdapterChoice("hci0", "best signal")


def test_live_mode_leaves_a_rival_its_good_adapter() -> None:
    rssi = {"hci0": -50, "hci1": -55}
    rival = {"hci0": -60, "hci1": -90}
    # Alone it takes hci0
    assert choose_adapter(rssi, previous=None, constraints=live()).adapter == "hci0"
    # hci0 for the rival keeps the weakest signal at -60 instead of -90
    assert choose_adapter(
        rssi, previous=None, constraints=live(rivals=[rival])
    ) == AdapterChoice("hci1", "best signal with its own adapter")
    # Without live mode, rivals don't matter
    assert choose_adapter(
        rssi, previous=None, constraints=LiveConstraints(rivals=[rival])
    ) == AdapterChoice("hci0", "best signal")


def test_an_adapter_a_rival_hasnt_seen_counts_as_very_weak() -> None:
    rssi = {"hci0": -50, "hci1": -55}
    assert (
        choose_adapter(
            rssi, previous=None, constraints=live(rivals=[{"hci0": -60}])
        ).adapter
        == "hci1"
    )


def test_more_skellys_than_adapters_still_chooses() -> None:
    rssi = {"hci0": -50, "hci1": -55}
    rivals = [{"hci0": -60, "hci1": -90}, {"hci0": -61, "hci1": -95}]
    # Only one rival can get the other adapter; the best one for that wins
    assert (
        choose_adapter(rssi, previous=None, constraints=live(rivals=rivals)).adapter
        == "hci1"
    )


@pytest.mark.parametrize(
    ("rssi", "rivals", "expected"),
    [
        # Not enough gain: stays
        (
            {"hci0": -55, "hci1": -50},
            [],
            AdapterChoice("hci0", "used before, not enough gain"),
        ),
        # Enough gain for itself
        (
            {"hci0": -60, "hci1": -50},
            [],
            AdapterChoice("hci1", "best signal with its own adapter"),
        ),
        # A worse signal for itself, but a much better weakest signal
        (
            {"hci0": -50, "hci1": -52},
            [{"hci0": -60, "hci1": -95}],
            AdapterChoice("hci1", "best signal with its own adapter"),
        ),
        # The weakest signal gains a little, and its own a lot
        (
            {"hci0": -70, "hci1": -60},
            [{"hci0": -65, "hci1": -65}],
            AdapterChoice("hci1", "best signal with its own adapter"),
        ),
        # Its own signal would gain a lot, but the rival would lose more
        (
            {"hci0": -70, "hci1": -60},
            [{"hci0": -75, "hci1": -50}],
            AdapterChoice("hci0", "best signal with its own adapter"),
        ),
    ],
)
def test_live_mode_moves_only_for_a_clear_gain(rssi, rivals, expected) -> None:
    assert (
        choose_adapter(rssi, previous="hci0", constraints=live(rivals=rivals))
        == expected
    )


def test_live_mode_moves_off_a_blocked_adapter_it_used_before() -> None:
    rssi = {"hci0": -40, "hci1": -60}
    assert choose_adapter(
        rssi, previous="hci0", constraints=live(blocked={"hci0"})
    ) == AdapterChoice("hci1", "best signal with its own adapter")
