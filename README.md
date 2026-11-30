# KilnLink (unofficial) for Home Assistant

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/docs/faq/custom_repositories)
[![Validate](https://github.com/azbot1987/kilnlink-ha/actions/workflows/validate.yml/badge.svg)](https://github.com/azbot1987/kilnlink-ha/actions/workflows/validate.yml)

Unofficial, **read-only** Home Assistant integration for kilns connected to Skutt
KilnLink:

- `custom_components/kilnlink`: a Home Assistant integration, installable with HACS
- `homeassistant/`: an alerts blueprint, a dashboard and a status card for it
- `kilnlink.py`: a small command-line client used to explore the API

> **Not affiliated with Skutt.** This project is not made, endorsed or supported by
> Skutt Ceramic Products or Bartlett Instrument Co. "Skutt" and "KilnLink" are their
> trademarks, used here only to say what this works with. It uses an undocumented
> API that can change or stop working at any time. Using it may be against the
> KilnLink terms of service; that's your call, at your own risk. Never rely on it
> for kiln safety: always follow your kiln's own safety practices.

It talks to the same cloud servers as the official app (`api.kilnlink.com` for
sign-in, `kiln.bartinst.com` for kiln data). The kiln has no local interface. Skutt
doesn't document this API, so it can change without notice. It can't start,
stop or change a firing.

**Tested with:** a Skutt KM-822 with a KilnLink controller (firmware SDI-1.16,
free plan). Other KilnLink kilns should work the same way; please open an issue to
say whether yours does.

**Temperatures:** the controller always sends °F, even when its display is set to
°C. The integration converts to your Home Assistant unit system.

**Firing history:** KilnLink's own history endpoint returns nothing on the free
plan. Home Assistant's own history records every check instead. Firings from
before you installed it won't appear.

## Home Assistant

### Install with HACS (recommended)

1. In HACS, open the ⋮ menu › **Custom repositories**, add
   `https://github.com/azbot1987/kilnlink-ha` with type **Integration**.
2. Search HACS for **KilnLink (unofficial)**, download it, then restart Home Assistant.
3. Go to Settings › Devices & services › Add integration › **KilnLink (unofficial)**,
   then sign in with your KilnLink email and password.
4. Optional: set how often it checks (default 60 s, minimum 30 s) under the
   integration's **Configure**. Please don't go lower: every check hits Skutt's servers.

The integration shows its own flame icon on Home Assistant 2026.3 and newer
(older versions show a generic placeholder).

### Install by hand

Copy `custom_components/kilnlink` into your HA config folder as
`/config/custom_components/kilnlink` (Samba share, File editor or SSH add-on),
restart Home Assistant, then continue from step 3 above.

You get a device for each kiln (named as in KilnLink, e.g. "Serena") with:

| Entity | What it is |
|---|---|
| `sensor.serena_temperature` | Kiln temperature |
| `sensor.serena_set_point` | Current target temperature |
| `sensor.serena_mode`, `_step`, `_program` | Mode, step ("Ramp 1 of 6"), program; the program's attributes list every step |
| `sensor.serena_estimated_time_remaining`, `_firing_time`, `_hold_time`, `_delay_start` | Timing |
| `sensor.serena_max_temperature_this_firing`, `_firing_cost`, `_total_firings` | Per-firing and lifetime stats |
| `sensor.serena_last_firing_started` / `_ended` | Timestamps |
| `binary_sensor.serena_firing`, `_delay_start_active`, `_alarm`, `_error`, `_reporting_to_cloud` | On/off states for automations |

Events for automations: `kilnlink_mode_changed` (`from_mode`, `to_mode`) and
`kilnlink_firing_ended` (`program`, `max_temp_f`, `cost`).

**Alerts:** copy `homeassistant/blueprints/kilnlink_alerts.yaml` to
`/config/blueprints/automation/kilnlink/`, reload automations, then create an
automation from it. It notifies your phone (through the HA Companion app) when a
firing starts or finishes, on an alarm or error, if the kiln stops reporting during
a firing, and when the kiln has cooled enough to open.

**Dashboard:** `homeassistant/dashboard.yaml` is a ready-made view: live gauge,
24-hour chart, daily peak chart and a firing logbook. Paste it into a new
dashboard's raw configuration editor.

**Status card:** `homeassistant/kiln_card.yaml` is a single card for any
dashboard (Add card > Manual): current mode and program, alarm/error banners,
temperature gauge, firing numbers, the program's steps with the current one
highlighted, a 12-hour chart and lifetime stats. Built-in cards only. It only
shows while the kiln is firing or above 50° (cooling down); delete the
`visibility:` section at the end to always show it.

### Using the dashboard and card

Both files were written for a kiln named "Serena", so every entity ID in them
starts with `serena_` (for example `sensor.serena_temperature`). Before pasting:

1. Find your kiln's prefix. Go to Settings › Devices & services › Devices, open
   your kiln and click its **Temperature** sensor, then ⚙️. The entity ID is shown
   there, e.g. `sensor.my_kiln_temperature`, so the prefix is `my_kiln`.
2. Open the file in a text editor and replace every `serena_` with your prefix
   followed by `_` (e.g. `my_kiln_`). Use "replace all": the card uses it about
   30 times and the dashboard about 20.
3. If your Home Assistant uses °F, change the temperature gauge. Both files
   assume °C:

   | | °C (as shipped) | °F |
   |---|---|---|
   | Card gauge `max` | 1320 | 2400 |
   | Card gauge `segments` `from` | 0, 315, 650, 980 | 0, 600, 1200, 1800 |
   | Dashboard gauge `max` | 1320 | 2400 |
   | Dashboard gauge `severity` | yellow 540, red 1040 | yellow 1000, red 1900 |

4. Paste it in: the dashboard into a new dashboard's raw configuration editor, the
   card with Edit dashboard › Add card › Manual.

If you see "Entity not available" on the cards, a prefix was missed or mistyped.

Program step temperatures in the card are always °F, because that's what the
controller sends.

Run the tests with:

    pip install pytest-homeassistant-custom-component
    pytest -q

## Troubleshooting

### Everything shows "unavailable" (fixed in 0.1.0)

KilnLink sign-ins only last about 4 hours. An expired one comes back as
`HTTP 400 {"success": false, "message": "Invalid authentication"}`, not 401. The
integration used to sign in again only on 401/403, so they kept reusing the expired
sign-in and failed until restarted. Now it treats 400/401/403 from the kiln
servers as "sign in again and retry":

(`AUTH_FAILURE_CODES` in `custom_components/kilnlink/api.py`, covered by
`test_relogin_on_expired_token`).

If this happens again, check what KilnLink is sending back with the saved token:
`python3 kilnlink.py explore` (run `python3 kilnlink.py login` first if the token
is old). Sign-in problems show up as 400/401/403.

## How it signs in

It signs in with your own KilnLink email and password, as the official app does,
and only reads your kilns' status. Your password stays in Home Assistant and is
only ever sent to KilnLink. Each request also sends the public app identifier
that the KilnLink web app at www.kilnlink.com sends (`APP_INFO` in `custom_components/kilnlink/const.py`).

## License

MIT, see [LICENSE](LICENSE).
