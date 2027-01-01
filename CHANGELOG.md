# Changelog

## 0.5.6
- Fix two Watts accounts overwriting each other's water history. The account added first keeps `novafos_watts:water_consumption`, which is written again once. Other accounts get an ID ending in their meter ID. If you have more than one account, select the new statistic in the Energy dashboard and your graphs.
- The consumption sensor no longer treats a lowered estimate from Watts as a meter reset.
- Wait as long as Watts asks when it reports too many requests.
- Extra meters on one account are now named "Novafos water 2", "Novafos water 3" and so on. Existing entity IDs do not change.
- Removing the integration now also deletes its stored hourly data. The statistics in Home Assistant stay.

## 0.5.5
- Stable release of 0.5.5b1–b3: sign in from the setup form, fixes for missing days (#2) and a "Rebuild history" button.
- Releases now include a zip file, so HACS can count downloads.

## 0.5.5b3 (beta)
- Once a day, fetch again from 1 January (at least 90 days back) to pick up very late data (#2).
- Add a "Rebuild history" button that fetches the stored history again and rewrites the statistics.

## 0.5.5b2 (beta)
- Fix missing days (#2): include estimated hours, refetch the last 30 days, and recalculate statistics when older hours arrive or change.
- The stored history is refetched once after upgrading, which fills existing gaps.

## 0.5.5b1 (beta)
- Show a separate message when Watts returns an error instead of a sign-in code.
- Fix a second water meter whose ID has capitals or hyphens breaking the statistics import.
- Fix "Last 7 days" on a fresh install in early January.
- Sign in and reauthenticate from the Home Assistant setup form. Paste the Watts On app redirect instead of running a Python script or handling a refresh token. Existing entries need no changes.
- Keep raw Watts error responses and request details out of integration error messages.

## 0.5.4
- First release after all HACS and hassfest checks pass (repository topics added), for the HACS default list / Home Assistant Marketplace submission. No code changes.

## 0.5.3
- `hacs.json` marks the integration as Denmark-only (`"country": ["DK"]`), as HACS and the Home Assistant Marketplace ask for integrations limited to certain countries. No code changes.

## 0.5.2
- Ready for the HACS default list: MIT license, HACS and hassfest validation on every push, README explains installing through HACS. No code changes.

## 0.5.1
- The one-time statistics repair from 0.5.0 now also works when the consumption sensor's unit was changed in its entity settings (for example to litres): it reads and writes the statistics in the unit they are stored in. In 0.5.0 that case wrote m³ values into a litre statistic.
- New repair issue (Settings > System > Repairs) when the Energy dashboard still uses `novafos_water:water_consumption`, which this integration stopped updating in 0.5.0. It is not raised if the older Novafos integration (domain `novafos_water`) is set up, since that id is then its own.

## 0.5.0
- Fix `sensor.novafos_water_consumption` statistics going negative. 0.3.0-0.4.1 imported the hourly history into the sensor's own statistics while the recorder compiled the same statistic from the sensor's state; the recorder started its own series at 0 underneath the imported sums. The integration no longer writes the sensor's statistics: the recorder owns them, and the hour-by-hour history lives only in the external statistic.
- One-time repair on the first start after upgrading: the sensor's statistics are rebased so every hour's sum equals the running total and the recorder continues from there. If the recorder never compiled the sensor, the imported rows are removed instead.
- **The external statistic is now `novafos_watts:water_consumption`** ("Novafos water consumption (Watts On)"). The old id `novafos_water:water_consumption` belongs to the separate, older Novafos integration (domain `novafos_water`), and both were writing to it. The full history is imported into the new id on the first start. Point Energy dashboard sources and statistics cards that should show this integration's data at the new id; this integration no longer writes the old one.
- Tests under `tests/` (pytest-homeassistant-custom-component), run by a GitHub workflow.

## 0.4.1
- Add a re-authentication screen: when the saved login stops working, Home Assistant now offers a form to paste a new refresh token (it checks it is the same Watts account) instead of leaving the integration broken.
- A 401 from the API now triggers one retry with a freshly refreshed access token; only a second 401 counts as a login failure.

## 0.4.0
- `sensor.novafos_water_consumption` now has `daily` (last 30 local days) and `hourly` (last 48 hours) attributes in m³, for templates and cards. They are excluded from the recorder database.

## 0.3.0
- Backfill the hourly history into the long-term statistics of `sensor.novafos_water_consumption` itself, not only the separate `novafos_water:water_consumption` statistic. Home Assistant cannot backfill past states, so the entity's state graph still starts at setup. (Withdrawn in 0.5.0: it made the sensor's statistics go negative.)

## 0.2.2
- Publish a GitHub Release for every version tag (workflow), so HACS shows real version numbers instead of commit hashes.

## 0.2.1
- Add a brand icon (`brand/icon.png`, generated by `tools/make_icon.py`) so Home Assistant and HACS stop showing a placeholder. Needs a Home Assistant version that loads local brand images from custom integrations.

## 0.2.0
- Use the real Watts API: `?startDate=` on consumptions, short field names (`sd`/`ed`/`vol`/`mq`), backend user id from `users/api/v3/User`.
- Volumes are cubic metres, whatever the device metadata says.
- Sensors: consumption, last full day, last 7 days, this month, this year, data until, token expires.
- Import hourly external statistic `novafos_water:water_consumption` for the Energy dashboard.
- `tools/login.py probe` reuses the saved token.

## 0.1.0
- First draft from static analysis of the Android app.
