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
   and select **Novafos water (Watts On)**.
2. Open **Sign in with Watts On** in a new tab and sign in on the Watts page.
   Home Assistant never needs your Watts password.
3. Watts redirects to its mobile app. It's normal for the browser to be unable
   to open it. Copy the **entire** `msauth://` address from the address bar
   (or the Network tab in browser developer tools) and paste it into the
   Home Assistant setup form. Look for `code=` and `state=` in the final
   redirect. An address with `code_challenge` is the initial sign-in request,
   not the result. Encoded redirects (`msauth%3A%2F%2F...`) are accepted.
   Keep the address private: it contains a one-time code. If you need to
   retry, use the new sign-in link in the form.
4. Leave device IDs empty for automatic detection, or enter comma-separated
   meter IDs. Keep the unit on m³ unless your numbers say otherwise. Watts
   typically returns m³ even when the meter metadata says "liter".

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
year and imports it as statistics. After that it refetches the last two days on
each poll, so late corrections are picked up. Only intervals marked `measured`
are used. If the log warns that history is truncated, the API returned less
than a year; month/year totals then cover only what it returned.

## Session lifetime

Azure AD B2C rotates the refresh token on every refresh, and the integration
saves the new one each time. It polls every 30 minutes, which keeps the sliding
window open. Watts controls the maximum lifetime. If the token is rejected,
follow Home Assistant's reauthentication prompt and sign in with the same
Watts account. Existing meter settings and statistics are preserved.

The refresh token is stored in the Home Assistant configuration entry, not in
a separate file. The optional developer tool `tools/login.py` is not used by
the integration. Unlike the setup form, it writes `probe_refresh_token.txt`
and its `probe` command prints private account and consumption data.
