# Dolphin for Home Assistant

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://github.com/hacs/integration)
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
| **Water heater** (2.0.0 and newer) | Shows the water temperature, and turns heating on or off with a target from 20 to 71 °C |
| **Climate** (deprecated) | The old entity for the same boiler. It will be removed in 3.0.0. |
| **1 Shower** to **6 Showers** | Heats the water for that number of showers. During heating, it changes the target. |
| **Fixed temperature** | Keeps the water at the last target temperature |
| **Sabbath mode** | Enable the Sabbath mode, and blocks the other controls until you turn it off |
| **Estimated target time** | When the water will reach the target |
| **Electric current** | *Only for boilers that measure it |

A shower switch is unavailable if Dolphin sends no temperature for that number of showers.

## Requirements

- A Dolphin account with at least one boiler
- Home Assistant 2025.3 or newer (2024.11 for version 1.0.3)

## Installation

### HACS

1. Install [HACS](https://hacs.xyz/), if you don't have it yet.
2. Open the repository in HACS and select **Download**:

   [![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=0xAlon&repository=dolphin&category=integration)

3. Restart Home Assistant.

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

To change the password later, open the integration's menu and select **Reconfigure** (2.0.0 and newer).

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
3. Remove Dolphin in HACS, or delete the `custom_components/dolphin` folder.
4. Restart Home Assistant.
