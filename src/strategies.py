"""Ways of choosing a day's schedule."""

from src.battery import CHARGE, DISCHARGE, IDLE


def rule_schedule(times):
    """Charge 02:00-04:00 and discharge 17:00-19:00 UK time, whatever the price."""
    hours = times.dt.tz_convert("Europe/London").dt.hour
    actions = {2: CHARGE, 3: CHARGE, 17: DISCHARGE, 18: DISCHARGE}
    return [actions.get(hour, IDLE) for hour in hours]


def best_schedule(prices, battery):
    """Return the most profitable legal schedule for these prices.

    Actual prices give the perfect-foresight ceiling. Forecast prices give the optimiser.
    """
    prices = list(prices)
    slots = range(len(prices))
    best_profit, best_trades = 0, []

    for split in slots:  # charge before the split, discharge from it onwards
        cheapest = sorted(slots[:split], key=lambda i: prices[i])
        priciest = sorted(slots[split:], key=lambda i: prices[i], reverse=True)

        profit, trades = 0, []
        for buy, sell in list(zip(cheapest, priciest))[: battery.slots_to_fill]:
            gain = prices[sell] * battery.sold_per_slot - prices[buy] * battery.bought_per_slot
            if gain <= 0:
                break
            profit += gain
            trades.append((buy, sell))

        if profit > best_profit:
            best_profit, best_trades = profit, trades

    schedule = [IDLE] * len(prices)
    for buy, sell in best_trades:
        schedule[buy] = CHARGE
        schedule[sell] = DISCHARGE
    return schedule
