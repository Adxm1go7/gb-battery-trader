"""The battery's rules, and the profit from following a schedule."""

import math
from dataclasses import dataclass

CHARGE, IDLE, DISCHARGE = 1, 0, -1


@dataclass(frozen=True)
class Battery:
    capacity_mwh: float = 100
    power_mw: float = 50
    efficiency: float = 0.85

    @property
    def bought_per_slot(self):
        """MWh bought in one half-hour of charging."""
        return self.power_mw * 0.5

    @property
    def sold_per_slot(self):
        """MWh sold in one half-hour of discharging, after losses."""
        return self.bought_per_slot * self.efficiency

    @property
    def slots_to_fill(self):
        """Half-hours needed to go from empty to full."""
        return int(self.capacity_mwh / self.bought_per_slot)


def simulate(prices, schedule, battery):
    """Return one day's profit in £. Raise ValueError if the schedule is illegal.

    prices and schedule each have one value per half-hour.
    """
    if len(prices) != len(schedule):
        raise ValueError("The schedule needs one action for every half-hour")

    profit = 0
    filled = 0  # how many half-hours of charge the battery is holding
    has_discharged = False

    for price, action in zip(prices, schedule):
        if math.isnan(price):
            raise ValueError("A price is missing")

        if action == CHARGE:
            if has_discharged:
                raise ValueError("Cannot charge after discharging")
            if filled == battery.slots_to_fill:
                raise ValueError("Cannot charge: the battery is full")
            filled += 1
            profit -= price * battery.bought_per_slot
        elif action == DISCHARGE:
            if filled == 0:
                raise ValueError("Cannot discharge: the battery is empty")
            has_discharged = True
            filled -= 1
            profit += price * battery.sold_per_slot
        elif action != IDLE:
            raise ValueError("Each action must be 1, 0 or -1")

    if filled != 0:
        raise ValueError("The battery must end the day empty")
    return profit
