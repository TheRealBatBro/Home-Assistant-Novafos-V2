# Novafos water for Home Assistant (via Watts On)

Reads Novafos water consumption through the Watts On backend. Watts holds the
Novafos link (customer number + meter number) server-side, so Home Assistant
only needs a Watts login. No MitID is needed after the first login.

This is an unofficial integration, not made or supported by Novafos or Watts.
It uses the same API as the Watts On app, so it can break if Watts changes it.

## Install

With [HACS](https://hacs.xyz): search for "Novafos water (Watts On)", download
it and restart Home Assistant. (If it isn't listed yet: HACS > ⋮ > Custom
repositories, add `https://github.com/TheRealBatBro/Home-Assistant-Novafos-V2`
as an Integration.)

Manually: copy `custom_components/novafos_watts` into your Home Assistant
`config/custom_components/` and restart Home Assistant.

## Add the integration

Add your Novafos meter in the Watts On app first. No Python script or public
Home Assistant URL is needed.

1. In a desktop browser, go to **Settings > Devices & services > Add integration**
   and select **Novafos water (Watts On)**. Keep the setup form open.
2. Right-click **Sign in with Watts On** and choose **Open link in Incognito
   window** in Chrome, or copy the link into a private window. This can help
   if a regular window shows **400 Bad Request** before sign-in.
3. **Before signing in**, open Developer Tools in that window (`Cmd+Option+I`
   on Mac or `Ctrl+Shift+I` on Windows/Linux). Select **Network** and enable
   **Preserve log** so the requests stay visible while the page redirects.
4. Sign in on the Watts page. Watts tries to open its mobile app, so the
   browser may show an error or leave the sign-in URL in the address bar.
   In **Network**, look for the final `msauth://` request and copy its full
   **Request URL**. If it isn't listed, select the last redirect response
   and copy the `msauth://` value under **Headers > Response Headers > Location**.
5. Paste the full address into the original Home Assistant form. It should
   contain `code=` and `state=`. Encoded addresses (`msauth%3A%2F%2F...`)
   are accepted. A URL with `code_challenge` is the initial request, not
   the result. Keep the redirect and network log private.
6. Leave device IDs empty for automatic detection, or enter comma-separated
   meter IDs. Keep the unit on m³ unless your numbers say otherwise. Watts
   typically returns m³ even when the meter metadata says "liter".

If no meter is found automatically, you can look up the ID with the developer
tool: run `python tools/login.py login` and then `python tools/login.py probe`.
It prints your water devices. Delete `probe_refresh_token.txt` afterwards.

To report a day with missing data, run `python tools/login.py dump 2026-12-04`
(with your date) after `login`. It prints only that day's water records, with
identifying fields removed. Look through the output before you share it.

## Sensors

The device is called "Novafos water", so the entity ids come out as
`sensor.novafos_water_<name>`.

| Entity | Meaning |
|---|---|
| `sensor.novafos_water_consumption` | Cumulative total through the last imported hour (`total_increasing`). The hourly history behind it is the statistic `novafos_watts:water_consumption` ("Novafos water consumption (Watts On)"), ready for the Energy dashboard. |
| `sensor.novafos_water_last_full_day` | Consumption on the latest complete day (attribute `date`). |
| `sensor.novafos_water_last_7_days` | The last 7 complete days. |
| `sensor.novafos_water_this_month` / `sensor.novafos_water_this_year` | Month-to-date and year-to-date. |
| `sensor.novafos_water_data_until` | How far the meter data reaches (Novafos is typically about a day behind). |
| `sensor.novafos_water_token_expires` | When the current access token stops working (diagnostic). |

The consumption sensor also carries two attributes for templates and cards (for example ApexCharts): `daily` (the last 30 local days, keyed by date) and `hourly` (the last 48 hours, keyed by local start time), both in m³. They are kept out of the recorder database, so they only ever show the current values.

The hour-by-hour history is imported only into that external statistic. Use it for the Energy dashboard and statistics graph cards. The sensor's own long-term statistics are compiled by the recorder from its state, so they start when the sensor was created and follow the data as it arrives (about a day late), not the hour it was used. Home Assistant has no way to backfill past *states* either.

Versions before 0.5.0 wrote the external statistic as `novafos_water:water_consumption`, the id the older, separate Novafos integration (domain `novafos_water`) also uses. If a dashboard should show this integration's data, switch it to `novafos_watts:water_consumption`. When the Energy dashboard still uses the old id and the older integration isn't set up, Home Assistant shows a repair issue saying so.

On the first run the integration fetches hourly data from 1 January of this
year (at least 90 days back) and imports it as statistics. Once a day it fetches
that period again, for data that arrives very late, and each poll refetches the
last 30 days, so data that Watts delivers or corrects late is picked up and the
statistics are recalculated from that hour. Estimated values are included, like
in the Watts On app. The device's **Rebuild history** button fetches all stored
history again and rewrites the statistics. If the log warns that history is truncated, the API returned less
than a year; month/year totals then cover only what it returned.

## Session lifetime

Azure AD B2C rotates the refresh token on every refresh, and the integration
saves the new one each time. It polls every 30 minutes, which keeps the sliding
window open. Watts controls the maximum lifetime. If the token is rejected,
follow Home Assistant's reauthentication prompt and repeat
[steps 2–5](#add-the-integration) with the same Watts account. Use the new
link in the form for each retry; a redirect from a previous attempt won't
work. Existing meter settings and statistics are preserved.

The refresh token is stored in the Home Assistant configuration entry, not in
a separate file. The optional developer tool `tools/login.py` is not used by
the integration. Unlike the setup form, it writes `probe_refresh_token.txt`
and its `probe` command prints private account and consumption data.
