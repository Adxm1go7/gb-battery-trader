import pytest

from src.battery import Battery, simulate

BATTERY = Battery()


def test_full_cycle_from_50_to_100_pounds_makes_3500():
    prices = [50] * 4 + [100] * 4
    schedule = [1] * 4 + [-1] * 4
    assert simulate(prices, schedule, BATTERY) == pytest.approx(3500)


def test_doing_nothing_makes_nothing():
    assert simulate([50, 100], [0, 0], BATTERY) == 0


def test_negative_price_pays_us_to_charge():
    # Paid £10 x 25 MWh to charge, then sell 21.25 MWh at £20
    assert simulate([-10, 20], [1, -1], BATTERY) == pytest.approx(250 + 425)


@pytest.mark.parametrize(
    "schedule, reason",
    [
        ([-1, 1, 0, 0, 0, 0], "empty"),
        ([1, 1, 1, 1, 1, -1], "full"),
        ([1, 0, 0, 0, 0, 0], "end the day empty"),
        ([1, -1, 1, -1, 0, 0], "after discharging"),
        ([2, -1, 0, 0, 0, 0], "1, 0 or -1"),
        ([1, -1], "every half-hour"),
    ],
)
def test_rejects_illegal_schedules(schedule, reason):
    with pytest.raises(ValueError, match=reason):
        simulate([50] * 6, schedule, BATTERY)


def test_rejects_missing_prices():
    with pytest.raises(ValueError, match="missing"):
        simulate([50, float("nan")], [1, -1], BATTERY)
