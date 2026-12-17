#!/usr/bin/env python3
"""Weather via wttr.in — no API key."""
import json
import sys
import urllib.parse
import urllib.request


def main() -> int:
    if len(sys.argv) < 2 or not sys.argv[1].strip():
        print("usage: forecast.py <city>", file=sys.stderr)
        return 2
    city = urllib.parse.quote_plus(sys.argv[1].strip())
    url = f"https://wttr.in/{city}?format=j1"
    try:
        with urllib.request.urlopen(url, timeout=20) as resp:
            data = json.load(resp)
    except Exception as exc:
        print(f"weather lookup failed: {exc}", file=sys.stderr)
        return 1

    cur = data["current_condition"][0]
    print(
        f"Now: {cur['temp_C']}°C (feels {cur['FeelsLikeC']}°C), "
        f"{cur['weatherDesc'][0]['value']}"
    )
    print(f"Humidity {cur['humidity']}% · wind {cur['windspeedKmph']} km/h")
    for day in data.get("weather", [])[:3]:
        rain = max(int(hour["chanceofrain"]) for hour in day["hourly"])
        print(f"{day['date']}: {day['mintempC']}–{day['maxtempC']}°C, rain chance up to {rain}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
