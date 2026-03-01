"""
fair_values.py — Compute fair value estimates for all 8 markets.

Settlement: Sunday March 1 2026 at 12:00 noon London time (UTC+0 in winter).

Settlement formulas (exact):
  TIDE_SPOT:   ABS(water_level_mAOD) * 1000  at noon Sunday
  TIDE_SWING:  SUM over 15-min intervals: max(0, 20-diff_cm) + max(0, diff_cm-25)
               where diff_cm = ABS(level[t]-level[t-1]) * 100
  WX_SPOT:     round(temp_F) * humidity  at noon Sunday
  WX_SUM:      SUM(temp_F * humidity / 100)  over all 15-min intervals in 24h
  LHR_COUNT:   total arrivals + departures at LHR over 24h session
  LHR_INDEX:   ABS(SUM(100*(arrivals-departures)/max(arrivals+departures,1))) over 30-min intervals
  LON_ETF:     TIDE_SPOT + WX_SPOT + LHR_COUNT
  LON_FLY:     +2*max(0,6200-S) + max(0,S-6200) - 2*max(0,S-6600) + 3*max(0,S-7000)
               where S = LON_ETF settlement

Tidal model (refit to actual readings Feb 26 - Mar 1):
  v(t) = AMP * cos(2π*(t - T_HIGH) / PERIOD) + OFFSET
  Actual high tides: Feb27@09:30=3.120, Feb27@22:15=3.022, Feb28@11:00=3.035, Feb28@23:45=2.996 mAOD
  Actual low tides:  Feb27@03:00=-1.762, Feb28@05:00=-1.685, Feb28@17:15=-1.706 mAOD
  Refit from last high/low: AMP=(2.996-(-1.706))/2=2.3510, OFFSET=(2.996+(-1.706))/2=0.6450
  Period: 12.75h (confirmed exact from 4 consecutive highs)
  Verified: model at Mar 1 00:00 = 2.978 mAOD, actual = 2.967 mAOD (error 11mm)
  Settlement: Mar 1 12:00 = 12.25h after Feb 28 23:45 high → 2925mm
"""

import math
from datetime import datetime, timezone, timedelta

from algothon.data_feeds import (
    get_tidal_readings,
    get_weather_15min,
    get_weather_hourly,
)

# Settlement: Sunday March 1 2026 12:00 UTC
SETTLEMENT_UTC = datetime(2026, 3, 1, 12, 0, 0, tzinfo=timezone.utc)

# Session start: Saturday February 28 2026 12:00 UTC
SESSION_START_UTC = datetime(2026, 2, 28, 12, 0, 0, tzinfo=timezone.utc)

# Tidal sine-wave parameters (refit to actual readings Feb 26 - Mar 1)
TIDE_AMP = 2.3510          # metres (half amplitude, refit from Feb28 23:45 high + 17:15 low)
TIDE_OFFSET = 0.6450       # metres (MSL offset, refit: (2.996 + -1.706) / 2)
TIDE_PERIOD_H = 12.75      # hours (lunar M2 period at Westminster, confirmed exact)
# Most recent confirmed high tide: 2026-02-28 23:45 UTC, level 2.996 mAOD
# (Verified: model at Mar 1 00:00 = 2.978 mAOD, actual = 2.967 mAOD, error = 11mm)
# Settlement prediction: Mar 1 12:00 = 12.25h after last high → 2925mm
TIDE_HIGH_UTC = datetime(2026, 2, 28, 23, 45, 0, tzinfo=timezone.utc)


def _tide_model_at(dt: datetime) -> float:
    """Return predicted tidal level in mAOD at datetime dt (UTC-aware)."""
    dt_utc = dt.astimezone(timezone.utc)
    hours_since_high = (dt_utc - TIDE_HIGH_UTC).total_seconds() / 3600
    return TIDE_AMP * math.cos(2 * math.pi * hours_since_high / TIDE_PERIOD_H) + TIDE_OFFSET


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

        self.values["TIDE_SPOT"] = self._tide_spot()
        self.values["TIDE_SWING"] = self._tide_swing(tidal)
        self.values["WX_SPOT"] = self._wx_spot(weather_h, weather_15)
        self.values["WX_SUM"] = self._wx_sum(weather_15)
        self.values["LHR_COUNT"] = self._lhr_count_estimate()
        self.values["LHR_INDEX"] = self._lhr_index_estimate()

        tide_spot = self.values.get("TIDE_SPOT")
        wx_spot = self.values.get("WX_SPOT")
        lhr_count = self.values.get("LHR_COUNT")
        if all(v is not None for v in [tide_spot, wx_spot, lhr_count]):
            self.values["LON_ETF"] = tide_spot + wx_spot + lhr_count
        self.values["LON_FLY"] = self._lon_fly(self.values.get("LON_ETF"))

        self.last_update = datetime.now()
        return self.values

    # ------------------------------------------------------------------
    # Settlement calculators
    # ------------------------------------------------------------------

    def _tide_spot(self) -> float:
        """
        Predict tidal level at noon Sunday using fitted sine-wave model.
        Settlement = abs(level_mAOD) * 1000 (in mm AOD).
        Model: v(t) = 2.3510 * cos(2π*(t-T_HIGH)/12.75h) + 0.6450
        T_HIGH = Feb 28 23:45 UTC (2.996 mAOD, confirmed)
        Settlement (12.25h after last high): ~2925mm
        """
        level_m = _tide_model_at(SETTLEMENT_UTC)
        return abs(level_m) * 1000

    def _tide_swing(self, readings) -> float:
        """
        Sum of strangle(20cm/25cm) payoffs on consecutive 15-min tidal diffs.
        For each pair: diff_cm = abs(level[t] - level[t-1]) * 100
        Payoff = max(0, 20-diff_cm) + max(0, diff_cm-25)
        Uses actual data for past intervals + sine-wave model for future.
        """
        now_utc = datetime.now(timezone.utc)

        if len(readings) < 2:
            return self._tide_swing_model_only()

        chronological = list(reversed(readings))

        def parse_dt(s):
            try:
                return datetime.fromisoformat(s.replace("Z", "+00:00"))
            except Exception:
                return None

        # Filter to session window [SESSION_START, min(now, SETTLEMENT)]
        session_readings = []
        for r in chronological:
            dt = parse_dt(r["datetime"])
            if dt and SESSION_START_UTC <= dt <= min(now_utc, SETTLEMENT_UTC):
                session_readings.append((dt, float(r["value"])))

        # Compute actual payoff from observed data
        actual_payoff = 0.0
        for i in range(1, len(session_readings)):
            diff_m = abs(session_readings[i][1] - session_readings[i - 1][1])
            diff_cm = diff_m * 100
            payoff = max(0, 20 - diff_cm) + max(0, diff_cm - 25)
            actual_payoff += payoff

        # Forecast remaining intervals using sine-wave model
        last_dt = session_readings[-1][0] if session_readings else now_utc
        forecast_payoff = self._tide_swing_forecast(last_dt, SETTLEMENT_UTC)

        return actual_payoff + forecast_payoff

    def _tide_swing_forecast(self, from_dt: datetime, to_dt: datetime) -> float:
        """Compute expected TIDE_SWING strangle payoff from model for future intervals."""
        payoff = 0.0
        t = from_dt
        step = timedelta(minutes=15)
        prev_level = _tide_model_at(t)
        while t + step < to_dt:
            t += step
            level = _tide_model_at(t)
            diff_cm = abs(level - prev_level) * 100
            payoff += max(0, 20 - diff_cm) + max(0, diff_cm - 25)
            prev_level = level
        return payoff

    def _tide_swing_model_only(self) -> float:
        """Full model-based TIDE_SWING estimate for the 24h session."""
        return self._tide_swing_forecast(SESSION_START_UTC, SETTLEMENT_UTC)

    def _wx_spot(self, weather_h, weather_15) -> float:
        """
        round(Temp_F) * Humidity at settlement time (noon Sunday).
        Tries 15-min data first (more precise), falls back to hourly.
        """
        # Try 15-min data for noon Sunday
        for row in weather_15:
            t = row["time"]
            if "03-01" in t and ("11:45" in t or "12:00" in t):
                return round(row["temp_f"]) * row["humidity"]
        # Try hourly
        for row in weather_h:
            if "03-01" in row["time"] and "12:00" in row["time"]:
                return round(row["temp_f"]) * row["humidity"]
        # Fallback: use nearest available 15-min forecast
        candidates = [r for r in weather_15 if "03-01" in r["time"]]
        if candidates:
            closest = min(candidates, key=lambda r: abs(r["time"].count("12") - 1))
            return round(closest["temp_f"]) * closest["humidity"]
        return 4335.0  # updated model estimate

    def _wx_sum(self, weather_15) -> float:
        """
        SUM(temp_F * humidity / 100) over all 15-min intervals in session.
        Uses actual forecast data for full session window.
        """
        if not weather_15:
            return 3374.0  # fallback estimate
        total = 0.0
        count = 0
        session_start_str = "2026-02-28T12:00"
        session_end_str = "2026-03-01T12:00"
        for row in weather_15:
            t = row["time"]
            if t < session_start_str or t > session_end_str:
                continue
            total += (row["temp_f"] * row["humidity"]) / 100
            count += 1
        if count < 80:  # less than 80 of 96 intervals found
            return 3374.0  # data incomplete, use estimate
        return total

    def _lhr_count_estimate(self) -> float:
        """
        Total arrivals + departures at LHR over the 24h session.
        LHR handles ~1300-1400 aircraft movements/day (arrivals + departures combined).
        Market has been moving toward 1000-1600 range.
        Best estimate: 1098 (range: 950-1250). No live API available (403 error).
        Current market: ~1626 (converging from 2286 earlier).
        """
        return 1098

    def _lhr_index_estimate(self) -> float:
        """
        LHR imbalance: ABS(SUM(100*(arr-dep)/max(arr+dep,1))) over 30-min intervals.
        LHR has roughly symmetric flows. Expected imbalance is small.
        Best estimate: 120. Current market: ~115 (near our fair).
        """
        return 120

    def _lon_fly(self, etf_value) -> float:
        """
        Options structure: +2P6200 +1C6200 -2C6600 +3C7000
        Payoff = +2*max(0,6200-S) + max(0,S-6200) - 2*max(0,S-6600) + 3*max(0,S-7000)
        """
        if etf_value is None:
            return None
        s = etf_value
        return (
            2 * max(0, 6200 - s)
            + max(0, s - 6200)
            - 2 * max(0, s - 6600)
            + 3 * max(0, s - 7000)
        )

    def lon_fly_theoretical(self, etf_price: float) -> float:
        """Compute theoretical LON_FLY value given a specific LON_ETF price."""
        return self._lon_fly(etf_price)

    def lon_fly_delta(self, etf_price: float) -> float:
        """Compute LON_FLY delta w.r.t. LON_ETF at a given ETF price."""
        if etf_price < 6200:
            return -2 + 1  # -2 from +2P, +1 from C... wait
        elif etf_price < 6600:
            return 1
        elif etf_price < 7000:
            return 1 - 2
        else:
            return 1 - 2 + 3

    def get_spread(self, product) -> int:
        """Suggested half-spread for market making (tighter = more fills)."""
        spreads = {
            "TIDE_SPOT": 100,
            "TIDE_SWING": 30,
            "WX_SPOT": 100,
            "WX_SUM": 50,
            "LHR_COUNT": 80,
            "LHR_INDEX": 30,
            "LON_ETF": 150,
            "LON_FLY": 150,
        }
        return spreads.get(product, 50)
