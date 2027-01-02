# Dolphin for Home Assistant

[![Marketplace](https://img.shields.io/badge/Home%20Assistant-Marketplace-41BDF5.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=0xAlon&repository=dolphin&category=integration)
[![Latest release](https://img.shields.io/github/v/release/0xAlon/dolphin)](https://github.com/0xAlon/dolphin/releases/latest)
[![Tests](https://github.com/0xAlon/dolphin/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/0xAlon/dolphin/actions/workflows/tests.yml)

<p align="center"><img src="https://raw.githubusercontent.com/0xAlon/dolphin/main/custom_components/dolphin/brand/logo.png" width="647" alt="Dolphin"/></p>

Control your [Dolphin](https://www.dolphinboiler.com) smart water heater from [Home Assistant](https://www.home-assistant.io/): heat the water, choose a number of showers, use Sabbath mode, and automate all of it.

This is a community project and is not affiliated with Dolphin. It is developed by [Alon Teplitsky](https://www.linkedin.com/in/alon-teplitsky/).

> [!IMPORTANT]
> Updating from an older version? Read the [changelog](CHANGELOG.md) first. Some automations may need a change.

## What you get

Every boiler on your Dolphin account becomes a device with these entities:

| Entity | What it does |
|---|---|
| **Water heater** | Shows the water temperature, and turns heating on or off with a target from 30 to 71 °C |
| **Climate** (deprecated) | The old entity for the same boiler. It will be removed in 3.0.0. |
| **1 Shower** to **6 Showers** | Heats the water for that number of showers. During heating, it changes the target. |
| **Fixed temperature** | Keeps the water at the last target temperature |
| **Sabbath mode** | Turns on Sabbath mode, and blocks the other controls until you turn it off |
| **Estimated target time** | When the water will reach the target |
| **Electric current** | Only for boilers that measure it |

A shower switch is unavailable if Dolphin sends no temperature for that number of showers.

## How it looks

### Water heater

Use **Mode** to turn the heating on (**Electric**) or **Off**. While it is on, choose the target temperature on the dial.

| On | Off |
|:---:|:---:|
| <img src="https://raw.githubusercontent.com/0xAlon/dolphin/main/images/water-heater-on.png" width="330" alt="Water heater on, heating from 18 to 71 °C, with mode Electric"> | <img src="https://raw.githubusercontent.com/0xAlon/dolphin/main/images/water-heater-off.png" width="330" alt="Water heater off, with the water at 19 °C"> |

### All controls

The shower switch that matches the target temperature is on too.

| On | Off |
|:---:|:---:|
| <img src="https://raw.githubusercontent.com/0xAlon/dolphin/main/images/controls-on.png" width="300" alt="Boiler controls while heating to 71 °C, with 4 Showers on"> | <img src="https://raw.githubusercontent.com/0xAlon/dolphin/main/images/controls-off.png" width="300" alt="Boiler controls with everything off"> |

## Requirements

- A Dolphin account with at least one boiler
- Home Assistant 2025.3 or newer

## Installation

### Marketplace

The Marketplace is part of Home Assistant 2026.11 and newer.

1. Open Dolphin in the Marketplace:

   [![Open in the Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=0xAlon&repository=dolphin&category=integration)

   Or go to **Settings > Marketplace** and search for "Dolphin Boiler".

2. Select **Install**, check the version, and select **Install** again.
3. If Home Assistant asks you to restart, do so.

**Home Assistant 2026.10 or older:** install [HACS](https://hacs.xyz/), search for "dolphin", select **Download**, and restart Home Assistant.

### Manual

1. Download the [latest release](https://github.com/0xAlon/dolphin/releases/latest).
2. Copy its `custom_components/dolphin` folder to the `custom_components` folder next to your `configuration.yaml`. Create that folder if it doesn't exist.
3. Restart Home Assistant.

## Setup

[![Add the integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=dolphin)

Or go to **Settings > Devices & services > Add integration** and search for "Dolphin".

| Field | Description |
|---|---|
| User name | The user name of your Dolphin account |
| Password | The password you use in the Dolphin app |

To change the password later, open the integration's menu and select **Reconfigure**.

## Moving from climate to water heater

The climate entity is deprecated since 2.0.0. It keeps working in all 2.x versions and will be removed in 3.0.0. On new installations it is disabled.

1. Replace the climate entity in your dashboards, automations and voice assistants:

   | Climate | Water heater |
   |---|---|
   | `climate.my_boiler` | `water_heater.my_boiler` |
   | State `heat` | State `electric` |
   | State `off` | State `off` |
   | `climate.turn_on`, `climate.turn_off` | `water_heater.turn_on`, `water_heater.turn_off` |
   | `climate.set_hvac_mode` | `water_heater.turn_on` or `water_heater.turn_off` |
   | `climate.set_temperature` | `water_heater.set_temperature` |
   | Attribute `current_temperature` | Attribute `current_temperature` |
   | Attribute `estimated_target_time` | The **Estimated target time** sensor |

2. Disable the climate entity in its settings.
3. Reload the Dolphin integration. The notice in **Settings > Repairs** then disappears.

The history of the climate entity isn't moved to the water heater.

## Good to know

- **Updates:** Home Assistant asks Dolphin for the status every 30 seconds, and right after every command. Changes in the Dolphin app can take up to 30 seconds to appear.
- **Internet:** the integration uses Dolphin's cloud service, so it doesn't work without an internet connection.
- **Sabbath mode:** turning it on stops the heating. Heat the water first, and wait until it is done.
- **Target temperature:** it can't be lower than the current water temperature.
- **Voice assistants:** expose the water heater, and not the deprecated climate entity as well. They control the same boiler.

## Troubleshooting

| Problem | What to do |
|---|---|
| Everything is unavailable | Check that the Dolphin app works. The entities come back by themselves. |
| Only one boiler is unavailable | Check its Wi-Fi connection in the Dolphin app. |
| Home Assistant asks you to log in again | Enter your current Dolphin password. |
| "The command to Dolphin failed" | Check the state of the boiler, then try again. The command may still have worked. |
| "The boiler is in Sabbath mode" | Turn off Sabbath mode to control the boiler. |
| A new boiler doesn't appear | Reload the integration. |

Still a problem? Open an [issue](https://github.com/0xAlon/dolphin/issues) with your Home Assistant version, the Dolphin version and the log lines about `dolphin`. Remove your user name and device name first.

## Removal

1. Go to **Settings > Devices & services > Dolphin**.
2. Open the menu and select **Delete**.
3. Uninstall Dolphin in the Marketplace (or HACS), or delete the `custom_components/dolphin` folder.
4. Restart Home Assistant.
