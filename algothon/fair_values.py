"""
fair_values.py — Compute fair value estimates for all 8 markets.
Run standalone: python fair_values.py
"""

from datetime import datetime

from data_feeds import get_tidal_readings, get_weather_hourly, get_weather_15min


class FairValueEngine:
    """Computes and caches fair values for all markets."""

    def __init__(self):
        self.values = {}
        self.confidence = {}
        self.last_update = None

    def update_all(self):
        """Fetch fresh data and recompute all fair values."""
        tidal = get_tidal_readings(limit=200)
        weather_h = get_weather_hourly()
        weather_15 = get_weather_15min()

        self.values["TIDE_SPOT"] = self._tide_spot(tidal)
        self.values["TIDE_SWING"] = self._tide_swing(tidal)
        self.values["WX_SPOT"] = self._wx_spot(weather_h)
        self.values["WX_SUM"] = self._wx_sum(weather_15)
        self.values["LHR_COUNT"] = self._lhr_count_estimate()
        self.values["LHR_INDEX"] = self._lhr_index_estimate()

        tide_spot = self.values.get("TIDE_SPOT")
        wx_spot = self.values.get("WX_SPOT")
        lhr_count = self.values.get("LHR_COUNT")
        if all(value is not None for value in [tide_spot, wx_spot, lhr_count]):
            self.values["LON_ETF"] = tide_spot + wx_spot + lhr_count
        self.values["LON_FLY"] = self._lon_fly(self.values.get("LON_ETF"))

        self.last_update = datetime.now()
        return self.values

    def _tide_spot(self, readings):
        """ABS(water_level_MAOD) * 1000 at settlement."""
        if not readings:
            return None
        return abs(readings[0]["value"]) * 1000

    def _tide_swing(self, readings):
        """Sum of strangle(0.2/0.25) on 15-min diffs * 100."""
        if len(readings) < 2:
            return None
        chronological = list(reversed(readings))
        total = 0.0
        for i in range(1, len(chronological)):
            diff = abs(chronological[i]["value"] - chronological[i - 1]["value"])
            if diff < 0.2:
                total += 0.2 - diff
            elif diff > 0.25:
                total += diff - 0.25
        return total * 100

    def _wx_spot(self, weather_h):
        """round(Temp_F) * Humidity at settlement."""
        if not weather_h:
            return None
        for row in weather_h:
            if "03-01" in row["time"] and "12:00" in row["time"]:
                return round(row["temp_f"]) * row["humidity"]
        for row in weather_h:
            if "12:00" in row["time"]:
                return round(row["temp_f"]) * row["humidity"]
        return None

    def _wx_sum(self, weather_15):
        """SUM(Temp_F * Humidity / 100) over all 15-min intervals."""
        if not weather_15:
            return None
        total = 0.0
        count = 0
        for row in weather_15:
            if row["time"] < "2026-02-28T12:00" or row["time"] > "2026-03-01T12:00":
                continue
            total += (row["temp_f"] * row["humidity"]) / 100
            count += 1
        return total if count > 0 else None

    def _lhr_count_estimate(self):
        """Total arrivals + departures over 24h. Historical estimate."""
        return 1300

    def _lhr_index_estimate(self):
        """ABS(SUM(100*(arr-dep)/max(arr+dep,1))) per 30-min."""
        return 50

    def _lon_fly(self, etf_value):
        """Options structure: +2P6200 +1C6200 -2C6600 +3C7000."""
        if etf_value is None:
            return None
        settle = etf_value
        return (
            2 * max(0, 6200 - settle)
            + max(0, settle - 6200)
            - 2 * max(0, settle - 6600)
            + 3 * max(0, settle - 7000)
        )

    def get_spread(self, product):
        """Suggested spread (half-width) for market making."""
        spreads = {
            "TIDE_SPOT": 150,
            "TIDE_SWING": 50,
            "WX_SPOT": 200,
            "WX_SUM": 100,
            "LHR_COUNT": 100,
            "LHR_INDEX": 30,
            "LON_ETF": 300,
            "LON_FLY": 100,
        }
        return spreads.get(product, 100)


def lon_fly_payoff_table():
    """Print LON_FLY payoffs at various ETF levels."""
    print("\nLON_FLY Payoff Table:")
    print(f"  {'ETF':>7} | {'Payoff':>7}")
    print(f"  {'-' * 7}-+-{'-' * 7}")
    for settle in range(4000, 9001, 200):
        payoff = (
            2 * max(0, 6200 - settle)
            + max(0, settle - 6200)
            - 2 * max(0, settle - 6600)
            + 3 * max(0, settle - 7000)
        )
        marker = " <- min" if payoff == 0 else ""
        print(f"  {settle:>7} | {payoff:>7}{marker}")


if __name__ == "__main__":
    print("=" * 60)
    print("FAIR VALUE ESTIMATES")
    print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    engine = FairValueEngine()
    vals = engine.update_all()

    for product in [
        "TIDE_SPOT",
        "TIDE_SWING",
        "WX_SPOT",
        "WX_SUM",
        "LHR_COUNT",
        "LHR_INDEX",
        "LON_ETF",
        "LON_FLY",
    ]:
        value = vals.get(product)
        spread = engine.get_spread(product)
        if value is not None:
            print(
                f"  [{product:>12}]  fair={value:>8.0f}   "
                f"bid={value - spread:.0f}  ask={value + spread:.0f}"
            )
        else:
            print(f"  [{product:>12}]  NO DATA")

    lon_fly_payoff_table()

    print("\n" + "=" * 60)
    print("COMPARE WITH EXCHANGE PRICES — TRADE THE DIFFERENCES")
    print("=" * 60)
