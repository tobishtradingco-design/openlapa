---
name: weather
description: Current weather and a short forecast for a city. Use when asked «what's it like outside», «will it rain today», «погода в …».
---

# Weather

One call, one short answer.

1. Run the script with the city name from this skill's own directory
   (the directory is given at the top of this file):

   ```bash
   python3 scripts/forecast.py "Moscow"
   ```

   In the `shell` tool, pass this skill's directory as `cwd`:

   It prints current conditions plus three days.

2. Answer in one or two lines: temperature, what it feels like, whether to take
   an umbrella. Skip the wind speed unless it matters.

3. The user asked in their language — answer in it. City names the script does not
   recognise: try the English name, then tell the user plainly.

If the script fails, say so in one line; do not invent a forecast.
