"""
data_feeds.py — Fetch live data from Thames, Weather, and Airport APIs.
Run standalone: python data_feeds.py
"""

import time
import json
from datetime import datetime, timedelta
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

try:
    import requests
except ImportError:
    class _CompatResponse:
        def __init__(self, payload, status_code):
            self._payload = payload
            self.status_code = status_code

        def raise_for_status(self):
            if self.status_code >= 400:
                raise HTTPError(None, self.status_code, "HTTP error", None, None)

        def json(self):
            return json.loads(self._payload.decode("utf-8"))

    class _RequestsCompat:
        @staticmethod
        def get(url, headers=None, timeout=10):
            request = Request(url, headers=headers or {})
            try:
                with urlopen(request, timeout=timeout) as response:
                    return _CompatResponse(response.read(), response.status)
            except HTTPError as exc:
                payload = exc.read() if exc.fp else b"{}"
                return _CompatResponse(payload, exc.code)
            except URLError:
                raise

    requests = _RequestsCompat()

THAMES_URL = (
    "https://environment.data.gov.uk/flood-monitoring/id/measures/"
    "0006-level-tidal_level-i-15_min-mAOD/readings"
)


def get_tidal_readings(limit=200):
    """Fetch recent tidal readings. Returns newest-first reading dicts."""
    try:
        resp = requests.get(f"{THAMES_URL}?_sorted&_limit={limit}", timeout=10)
        resp.raise_for_status()
        items = resp.json().get("items", [])
        return [{"datetime": r["dateTime"], "value": float(r["value"])} for r in items]
    except Exception as exc:
        print(f"[ERROR] Thames API: {exc}")
        return []


def get_tidal_readings_since(since_iso):
    """Fetch tidal readings since a given ISO timestamp."""
    try:
        resp = requests.get(
            f"{THAMES_URL}?since={since_iso}&_sorted&_limit=500",
            timeout=10,
        )
        resp.raise_for_status()
        items = resp.json().get("items", [])
        return [{"datetime": r["dateTime"], "value": float(r["value"])} for r in items]
    except Exception as exc:
        print(f"[ERROR] Thames API: {exc}")
        return []


def get_weather_hourly():
    """Fetch hourly forecast for London."""
    url = (
        "https://api.open-meteo.com/v1/forecast"
        "?latitude=51.5074&longitude=-0.1278"
        "&hourly=temperature_2m,relative_humidity_2m"
        "&temperature_unit=fahrenheit"
        "&timezone=Europe/London"
        "&forecast_days=3"
    )
    try:
        resp = requests.get(url, timeout=10)
        resp.raise_for_status()
        hourly = resp.json()["hourly"]
        return [
            {
                "time": hourly["time"][i],
                "temp_f": hourly["temperature_2m"][i],
                "humidity": hourly["relative_humidity_2m"][i],
            }
            for i in range(len(hourly["time"]))
        ]
    except Exception as exc:
        print(f"[ERROR] Weather hourly API: {exc}")
        return []


def get_weather_15min():
    """Fetch 15-minute forecast for London."""
    url = (
        "https://api.open-meteo.com/v1/forecast"
        "?latitude=51.5074&longitude=-0.1278"
        "&minutely_15=temperature_2m,relative_humidity_2m"
        "&temperature_unit=fahrenheit"
        "&timezone=Europe/London"
        "&forecast_days=3"
    )
    try:
        resp = requests.get(url, timeout=10)
        resp.raise_for_status()
        data = resp.json()["minutely_15"]
        return [
            {
                "time": data["time"][i],
                "temp_f": data["temperature_2m"][i],
                "humidity": data["relative_humidity_2m"][i],
            }
            for i in range(len(data["time"]))
        ]
    except Exception as exc:
        print(f"[ERROR] Weather 15min API: {exc}")
        return []


def get_lhr_flights(api_key, from_dt, to_dt):
    """
    Fetch Heathrow flights for a time window.
    Returns (num_arrivals, num_departures) or (None, None) on error.
    """
    if not api_key:
        return None, None

    if isinstance(from_dt, datetime):
        from_dt = from_dt.strftime("%Y-%m-%dT%H:%M")
    if isinstance(to_dt, datetime):
        to_dt = to_dt.strftime("%Y-%m-%dT%H:%M")

    url = f"https://aerodatabox.p.rapidapi.com/flights/airports/iata/LHR/{from_dt}/{to_dt}"
    headers = {
        "X-RapidAPI-Key": api_key,
        "X-RapidAPI-Host": "aerodatabox.p.rapidapi.com",
    }
    try:
        resp = requests.get(url, headers=headers, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        return len(data.get("arrivals", [])), len(data.get("departures", []))
    except Exception as exc:
        print(f"[ERROR] Airport API: {exc}")
        return None, None


def get_lhr_24h(api_key):
    """Fetch 24h of Heathrow data in 6-hour chunks."""
    if not api_key:
        return None

    start = datetime(2026, 2, 28, 12, 0)
    results = []

    for i in range(4):
        chunk_start = start + timedelta(hours=i * 6)
        chunk_end = chunk_start + timedelta(hours=6)

        if chunk_start > datetime.utcnow():
            break

        arrivals, departures = get_lhr_flights(api_key, chunk_start, chunk_end)
        if arrivals is not None:
            results.append(
                {
                    "start": chunk_start.isoformat(),
                    "end": chunk_end.isoformat(),
                    "arrivals": arrivals,
                    "departures": departures,
                }
            )
        time.sleep(1)

    return results


if __name__ == "__main__":
    print("=" * 60)
    print("TESTING DATA FEEDS")
    print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    print("\n--- Thames Tidal Data ---")
    readings = get_tidal_readings(limit=10)
    if readings:
        for reading in readings[:5]:
            print(f"  {reading['datetime']}: {reading['value']:.3f} MAOD")
        latest = readings[0]
        print(f"  >> Latest TIDE_SPOT proxy: {abs(latest['value']) * 1000:.0f}")
    else:
        print("  No data!")

    print("\n--- Weather Hourly ---")
    weather = get_weather_hourly()
    if weather:
        for row in weather:
            if "12:00" in row["time"]:
                spot = round(row["temp_f"]) * row["humidity"]
                print(f"  {row['time']}: {row['temp_f']}°F x {row['humidity']}% = WX_SPOT {spot}")
    else:
        print("  No data!")

    print("\n--- Weather 15-min ---")
    weather_15 = get_weather_15min()
    if weather_15:
        print(
            f"  Got {len(weather_15)} data points "
            f"({weather_15[0]['time']} to {weather_15[-1]['time']})"
        )
    else:
        print("  No data!")

    print("\n--- Airport ---")
    print("  Skipping (set RAPIDAPI_KEY in config.py)")
    print("\nDone.")
