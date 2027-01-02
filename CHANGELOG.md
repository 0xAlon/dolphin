# Changelog

## 2.0.0 (2027-01-02)

Existing entities keep their IDs, history and settings. Going back to 1.0.3 is possible.

Requires Home Assistant 2025.3 or newer.

### New

- **Water heater** entity, which is the right type for a boiler. It replaces the climate
  entity. Turn it on and off with the modes **Electric** and **Off**.
- When Dolphin rejects the password, Home Assistant asks for the new one. You can also
  change it yourself with **Reconfigure**.
- The same account can't be added twice.

### Deprecated

- The **climate** entity. It keeps working in all 2.x versions and will be removed in
  3.0.0. If you use it, a notice in **Settings > Repairs** explains what to do. On new
  installations it is disabled. See
  [Moving from climate to water heater](README.md#moving-from-climate-to-water-heater).

### Changed

- The connection to Dolphin is now a separate library,
  [dolphin-boiler-api](https://pypi.org/project/dolphin-boiler-api/).
- **Shower switches** no longer have the temperature in their name. "2 Showers - 50°C"
  is now "2 Showers", and the temperature is in the `shower_temperature` attribute.
- The lowest target is now 30 °C instead of 20 °C. Dolphin heated to 71 °C when the target
  was too low.
- The climate entity has no target temperature while the boiler is off. Before, it was 0.
- Property names that stop working in Home Assistant 2027.11 were replaced.
- A target below the water temperature, and turning on fixed temperature without a known
  target, now show an error. Before, this was only in the log.

### Effect on automations

| Situation | Before | Now | What to do |
|---|---|---|---|
| Target of the climate entity while off | `0` | Empty (`None`) | Use the `float(0)` filter in templates |
| Target below the water temperature | Ignored, with a warning in the log | An error stops the automation at that step | Compare with `current_temperature` first, or use `continue_on_error: true` |
| Target below 30 °C | Could heat to 71 °C | An error stops the automation at that step | Use 30 °C or higher |
| Using the name of a shower switch | Had the temperature in it | Does not change | Use the `shower_temperature` attribute |
| Voice assistants | One device for the boiler | The climate and the water heater | Expose only one of them |

## 1.0.3 (2026-12-19)

Changes since 1.0.2. Existing entities keep their IDs, history and settings.

**Read [Effect on automations](#effect-on-automations) before you update.**

Requires Home Assistant 2024.11 or newer.

### New

- **Estimated target time** sensor: when the water will reach the target temperature.
  It is unknown while the boiler is not heating. The climate entity has the same time
  in its `estimated_target_time` attribute, as text such as `04:39`.
- The climate entity supports the `turn_on`, `turn_off` and `toggle` actions.
- The electric current sensor can be used in long-term statistics.

### Changed

- **Sabbath mode:** the climate entity and shower switches stay visible and show their
  real state, instead of becoming unavailable. Commands are blocked, with a message that
  explains why. This now includes the fixed temperature switch.
- **Turning on Sabbath mode** first stops the heating and turns off the shower switches
  and fixed temperature. They stay off when Sabbath mode ends.
- **Shower switches:** they also stay visible while the boiler is heating or fixed
  temperature is on. Turning one on during heating changes the target temperature, and
  the switch that was on before turns off. With fixed temperature on, a message explains
  why it can't be used. Turning off a switch that is already off does not stop the
  heating.
  The switch that matches the boiler's target is on, also when the target was set in the
  climate entity or the Dolphin app.
- **Failed commands:** a message is shown when Dolphin rejects a command or doesn't
  answer. Before, this was only in the log.
- **Outages:** entities become unavailable when Dolphin can't be reached, and recover by
  themselves. Before, they kept showing old values.
- **Offline boiler:** if an account has more than one boiler, only the offline one
  becomes unavailable.
- **Names:** every entity uses the name of the boiler. Before, the whole boiler could be
  shown as "Electric current" or "Fixed temperature" after a restart.
- **Login form:** the password is hidden, the fields start empty, and a connection
  problem has its own message.

### Fixed

- Turning the climate entity off while the boiler was off started heating to 71 °C.
- Turning the climate entity off did not turn off fixed temperature when the boiler was
  not heating at that moment.
- Sabbath mode stayed on in Home Assistant after it was turned off in the Dolphin app.
- Setup did not try again when Dolphin was unavailable while Home Assistant started.
- A rejected API key left old values in place until a restart. The integration now logs
  in again.
- A connection problem during setup was accepted as a valid login.
- With two accounts, one could use the user name of the other.
- A missing water temperature caused errors.
- Turning on fixed temperature without a known target temperature sent an invalid value.
  Nothing is sent now, and a warning is logged.
- After a command, other entities could take 10 seconds or more to show the new state.
- The active shower switch was lost when Home Assistant restarted during heating.
- Requests to Dolphin stop after 10 seconds instead of 5 minutes.
- Entity IDs and constants that stop working in Home Assistant 2027.5 were replaced.

### Effect on automations

| Situation | Before | Now | What to do |
|---|---|---|---|
| Checking for Sabbath mode | The climate entity and shower switches were `unavailable` | They show their real state | Check the **Sabbath mode** switch |
| Sending a command in Sabbath mode | Skipped for unavailable entities, and the automation went on | An error stops the automation at that step | Add a condition, or `continue_on_error: true` |
| Checking whether the boiler is heating | Shower switches were `unavailable` | They are `off`, except the one that is in use | Check the climate entity |
| Turning on a shower switch while the boiler is heating | Skipped | Changes the target temperature | Add a condition if you don't want this |
| Turning on a shower switch while fixed temperature is on | Skipped, and the automation went on | An error stops the automation at that step | Add a condition, or `continue_on_error: true` |
| Turning on Sabbath mode while the boiler is heating | The heating was not stopped by Home Assistant | The heating stops first | Heat the water before you turn on Sabbath mode, and wait until it is done |
| A command to Dolphin fails | Only logged, and the automation went on | An error stops the automation at that step | Add `continue_on_error: true` if later steps must still run |
| Dolphin can't be reached | Entities kept their old values | Entities are `unavailable` | Ignore `unavailable` in triggers where needed |
| Turning the climate entity off when it is already off | Started heating | Does nothing | Nothing, unless you relied on it |
| Target below the water temperature | Ignored | Still ignored, with a warning in the log | Nothing |
| Estimated target time sensor, only in 1.0.3-rc1 | Text, and `unavailable` when not heating | A timestamp, and `unknown` when not heating | Update templates that use it |

Only run an automation when Sabbath mode is off:

```yaml
conditions:
  - condition: state
    entity_id: switch.my_boiler_sabbath_mode
    state: "off"
```

Or let the automation go on when a command is blocked:

```yaml
actions:
  - action: climate.turn_on
    target:
      entity_id: climate.my_boiler
    continue_on_error: true
```

Ignore short outages in a trigger:

```yaml
triggers:
  - trigger: state
    entity_id: climate.my_boiler
    to: "off"
    not_from:
      - unavailable
      - unknown
```

Replace the entity IDs in these examples with your own.
