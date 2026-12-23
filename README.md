# 💧 Novafos water for Home Assistant (via Watts On)

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=TheRealBatBro&repository=Home-Assistant-Novafos-V2&category=integration)
[![Add integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=novafos_watts)

Your **Novafos water consumption** in Home Assistant, hour by hour in **m³** and
ready for the Energy dashboard. The data comes from the Watts On backend: Watts
holds the Novafos link (customer number + meter number) server-side, so Home
Assistant only needs a Watts login. No MitID is needed after the first login.

> [!WARNING]
> **Unofficial integration**, not made or supported by Novafos or Watts. It uses
> the same API as the Watts On app, so it can break if Watts changes it.

> [!NOTE]
> This page describes the beta **0.5.5b3**. Signing in from the setup form, the
> **Rebuild history** button, the fixes for missing days and the `dump` command
> are not in the stable 0.5.4. To try the beta, open the integration in HACS,
> choose **⋮ > Redownload** and pick `v0.5.5b3`. See [CHANGELOG.md](CHANGELOG.md).

---

## ✨ What you get

- **📊 Hourly history** imported as the statistic `novafos_watts:water_consumption`, for the Energy dashboard and statistics graph cards.
- **📅 Ready-made sensors** for the last full day, the last 7 days, this month and this year.
- **🔁 Late data is picked up:** the last 30 days are fetched again on every poll, and the whole period once a day.
- **🔐 Login in Home Assistant:** no Python script and no public Home Assistant URL.
- **🚰 More than one meter:** meters are detected automatically.

---

## 🚀 Get started (3 steps)

Add your Novafos meter in the **Watts On** app first.

1. **Install with [HACS](https://hacs.xyz):** click **Open in HACS** above (or search for "Novafos water (Watts On)"), download it and **restart Home Assistant**.
2. **Add the integration:** click **Add integration** above and [sign in with Watts On](#-set-up-the-integration).
3. **Add it to the Energy dashboard:** go to **Settings > Dashboards > Energy**, add a water source and pick **Novafos water consumption (Watts On)**.

<details>
<summary>Install without the button, or manually</summary>

If it isn't listed in HACS yet: HACS > ⋮ > Custom repositories, add
`https://github.com/TheRealBatBro/Home-Assistant-Novafos-V2` as an Integration.

Manually: copy `custom_components/novafos_watts` into your Home Assistant
`config/custom_components/` and restart Home Assistant.

</details>

---

## 🔑 Set up the integration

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

<details>
<summary>No meter found automatically?</summary>

You can look up the ID with the developer tool: run `python tools/login.py login`
and then `python tools/login.py probe`. It prints your water devices and other
private account data. Delete `probe_refresh_token.txt` afterwards.

</details>

---

## 🧩 Entities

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

There is also a **Rebuild history** button on the device.

<details>
<summary>Attributes, statistics and upgrading from before 0.5.0</summary>

The consumption sensor also carries two attributes for templates and cards (for example ApexCharts): `daily` (the last 30 local days, keyed by date) and `hourly` (the last 48 hours, keyed by local start time), both in m³. They are kept out of the recorder database, so they only ever show the current values.

The hour-by-hour history is imported only into that external statistic. Use it for the Energy dashboard and statistics graph cards. The sensor's own long-term statistics are compiled by the recorder from its state, so they start when the sensor was created and follow the data as it arrives (about a day late), not the hour it was used. Home Assistant has no way to backfill past *states* either.

Versions before 0.5.0 wrote the external statistic as `novafos_water:water_consumption`, the id the older, separate Novafos integration (domain `novafos_water`) also uses. If a dashboard should show this integration's data, switch it to `novafos_watts:water_consumption`. When the Energy dashboard still uses the old id and the older integration isn't set up, Home Assistant shows a repair issue saying so.

</details>

---

## 🔄 How data is updated

On the first run the integration fetches hourly data from 1 January of this
year (at least 90 days back) and imports it as statistics. Once a day it fetches
that period again, for data that arrives very late, and each poll refetches the
last 30 days, so data that Watts delivers or corrects late is picked up and the
statistics are recalculated from that hour. Estimated values are included, like
in the Watts On app. The device's **Rebuild history** button fetches all stored
history again and rewrites the statistics. If the log warns that history is truncated, the API returned less
than a year; month/year totals then cover only what it returned.

<details>
<summary>Session lifetime and logging in again</summary>

Azure AD B2C rotates the refresh token on every refresh, and the integration
saves the new one each time. It polls every 30 minutes, which keeps the sliding
window open. Watts controls the maximum lifetime. If the token is rejected,
follow Home Assistant's reauthentication prompt and repeat
[steps 2–5](#-set-up-the-integration) with the same Watts account. Use the new
link in the form for each retry; a redirect from a previous attempt won't
work. Existing meter settings and statistics are preserved.

</details>

---

## 🔒 Privacy

- Home Assistant talks directly to Watts (sign-in and data). There is no other server in between.
- The refresh token is stored in the Home Assistant configuration entry, not in a separate file.
- The optional developer tool `tools/login.py` is not used by the integration. Unlike the setup form, it writes `probe_refresh_token.txt`, and its `probe` command prints private account and consumption data.

---

## 🛠️ Missing data?

Press **Rebuild history** first. If a day is still missing, open an
[issue](https://github.com/TheRealBatBro/Home-Assistant-Novafos-V2/issues).
You can attach Watts' records for that day: run `python tools/login.py login`
and then `python tools/login.py dump 2026-12-04` (with your date). Post only the
output from `dump`. It prints that day's water records with identifying fields
removed, but look through it before you share it.

---

## 🗓️ Version history

| Version | What changed |
|---|---|
| **0.5.5** (beta) | Sign in from the setup form, fixes for missing days, **Rebuild history** button |
| **0.5.2 – 0.5.4** | Added to HACS; no code changes |
| **0.5.0 – 0.5.1** | Fixed negative statistics; history moved to `novafos_watts:water_consumption` |
| **0.4** | `daily` and `hourly` attributes, log in again from Home Assistant |
| **0.2 – 0.3** | Sensors, hourly history for the Energy dashboard, icon |
| **0.1** | First draft |

Full details are in the [changelog](CHANGELOG.md).

---

## 🙏 Thanks

The new versions are better thanks to these users:

- **[@vasililiev](https://github.com/vasililiev)** moved sign-in into the Home Assistant setup form, so no script or refresh token is needed ([#3](https://github.com/TheRealBatBro/Home-Assistant-Novafos-V2/pull/3)).
- **[@elprebse](https://github.com/elprebse)** reported the missing days, with a thorough analysis of the cause, which led to the fixes in 0.5.5 ([#2](https://github.com/TheRealBatBro/Home-Assistant-Novafos-V2/issues/2)).

---

## 🇩🇰 Kort på dansk

Uofficiel integration, der viser dit **Novafos-vandforbrug** i Home Assistant via
Watts On, time for time i m³ og klar til Energi-dashboardet. Tilføj først din
måler i Watts On-appen, installér via HACS, genstart Home Assistant, og tilføj
integrationen **Novafos water (Watts On)**. Brugerfladen er på engelsk.

---

## 📄 License

[MIT](LICENSE)
