# Bond Pro for Home Assistant

A modernized rework of the Home Assistant [Bond](https://www.home-assistant.io/integrations/bond) integration, built and verified against a live Bond Bridge BD-1000 (fw v4.32.7). It targets, and in several areas exceeds, the requirements of the Home Assistant quality scale's Platinum tier (the core integration is unrated/grandfathered).

Runs alongside or instead of the core `bond` integration under its own domain, `bond_pro`.

## What it adds over the core integration

### Reliability
- **Reauth flow**: an invalidated token triggers Home Assistant's reauth UI instead of silently killing the entry (core returns `False` on a 401).
- **Reconfigure flow**: change host/token without deleting the entry.
- **Self-healing BPUP push**: the forked [`bond-async`](https://github.com/trooperthorn/bond-async) reconnects the UDP push channel with jittered backoff and sends keep-alives every 30 s (core's client never reconnects and keeps alive at exactly the bridge's 60 s session timeout).
- **One fallback poller per hub**: a single `DataUpdateCoordinator` sweeps device state (30 s while push is down, 5 min as a drift check) instead of one timer per entity (~20 timers on an 8-device bridge).
- **Per-request HTTP headers**: fixes a shared-mutable-header race in upstream `bond-async` that could mis-tag `BOND-UUID` message IDs across concurrent requests.

### New entities
| Entity | Source | Notes |
| --- | --- | --- |
| Wi-Fi signal (dBm) | `/v2/sys/wifi/sta` | Diagnostic sensor on the bridge device |
| Last restart | `uptime_s` | Timestamp sensor, detects bridge reboots |
| RF frequency per device | device properties | Diagnostic, disabled by default; carries `bps`, `zero_gap` attributes |
| Blue light | `/v2/bridge` `bluelight` | The bridge's ring light as a dimmable light (config category) |
| Flame | `SetFlame` | Number entity (0-100 %) for fireplaces |
| Faults | `/v2/sys/faults` | Problem binary sensor (`faults`, `raise_count` attributes); only created when the bridge supports fault reporting |
| Clear faults | `PATCH /v2/sys/faults` | Config button on the bridge; clears faults that need a manual clear |
| Pair / Unpair / Unpair from all appliances | `Pair`, `Unpair`, `UnpairSelf` | Config buttons, disabled by default, on devices that expose those actions. Without `Unpair`, `Pair` toggles |
| Groups | `/v2/groups` | Each group with a single member type becomes an entity of that type (cover, fan, light, fireplace, switch) on its own device; actions go out as one group request |
| Scenes | `/v2/scenes` | One scene entity per bridge scene (`PUT /v2/scenes/{id}/run`) |
| Restart | `PUT /v2/sys/reboot` | Restart button on the bridge |
| Identify | `/v2/sys/indicate` | Identify button (10 s animation); Mate Pro only, created when supported |
| Power | `/v2/sys/power` | DC voltage/current/power and board/CPU temperature sensors, only for readings the unit reports (v4.37.12+) |
| Broadcast state updates | `/v2/api/bpup` | Config switch, disabled by default |
| Shade tilt | `SetTiltPosition`, `ToggleTilt` | Tilt position on the cover (scaled over `min_tilt`..`max_tilt`) and a toggle button |
| Upper / Lower rail | top-down/bottom-up rail actions | Extra cover entities per rail |
| Sheer / Blackout | `SetSheerPosition`, `SetBlackoutPosition` | Extra cover entities per layer |
| Raise/Lower-only shades | `Raise`/`Lower`, `Retract`/`Extend` | Used for open/close when the shade has no `Open`/`Close` |
| Heat | `SetHeat`, `IncreaseHeat`, `DecreaseHeat`, `HeatPresetNext`/`Prev` | Heat number (0 turns off) and step/preset buttons |

### New actions (services)
- `bond_pro.rf_scan`: returns the bridge's RF noise scan (`freq_khz`/`rssi` pairs across all supported bands) as response data. Useful for diagnosing flaky RF devices.
- `bond_pro.transmit_command`: transmits a stored command's raw RF signal directly.
- `bond_pro.list_skeds`, `create_sked`, `update_sked`, `delete_sked`: manage the bridge's own schedules for a device, group, scene or channel (`mark` + `seconds` offset + `days_of_week`). `list_skeds` and `create_sked` return response data.
- `bond_pro.reload_device`: rebuilds a templated device's default command table (overwrites command customisations).
- `bond_pro.channel_action`: runs an action on a Mate Pro / Sidekick Blue channel.
- The core tracked-state services (`set_fan_speed_tracked_state`, `set_switch_power_tracked_state`, `set_light_power_tracked_state`, `set_light_brightness_tracked_state`) are kept as-is. The deprecated light services (`start_increasing_brightness`, `start_decreasing_brightness`, `stop`) are dropped; the equivalent buttons remain.

### Modernization
- `has_entity_name` naming, entity translations, icon translations.
- `ConfigEntryAuthFailed` / `ConfigEntryNotReady` semantics, `PARALLEL_UPDATES`, typed `runtime_data`.
- Diagnostics with token/network/RF-address redaction plus a live Wi-Fi + RF-scan snapshot.
- `quality_scale.yaml` tracking every rule.

## Installation

Requires Home Assistant 2026.12.0 or later.

<!-- ha-marketplace:exclude-start -->
### Marketplace
[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=trooperthorn&repository=ha_int_bond&category=integration)

1. Open the link above. The Marketplace (Settings → Marketplace) offers to add this repository as a custom repository, which needs a GitHub connection.
2. Install **Bond Pro**. A first install loads without a restart; an update asks for one.

### Manual
Copy `custom_components/bond_pro` into your `config/custom_components/`, then restart Home Assistant. No pip requirements: the forked `bond-async` library is vendored inside the component as `bond_async_pro` (the Home Assistant container ships upstream `bond-async==0.2.1` for the core integration, which would otherwise shadow the fork and break setup with `'Bond' object has no attribute 'wifi_sta'`). The fork's source of truth is [trooperthorn/bond-async@pro](https://github.com/trooperthorn/bond-async/tree/pro); re-vendor by copying its `bond_async/` package over `custom_components/bond_pro/bond_async_pro/`.
<!-- ha-marketplace:exclude-end -->

### Setup
Settings → Devices & Services → Add integration → **Bond Pro**. Bridges on the LAN are also discovered automatically (DHCP/zeroconf).

### Token
The local token is in the Bond app under your bridge → Settings → *Local API*, or is fetched automatically if the bridge was power-cycled in the last 10 minutes (the config flow tries this first).

## Blueprints

Import from `blueprints/automation/bond_pro/`:

- **Storm guard**: weather turns stormy → fans off, covers closed, phone notified to shut windows.
- **Solar-aware comfort**: boost ceiling fans while solar production exceeds a threshold; settle back on deficit.
- **Seasonal fan direction**: forward in summer, reverse in winter (needs the Season integration).
- **Evening switch schedule**: sunset-to-time schedule for an RF outlet (e.g. holiday lights), date-window gated.

## Development

```bash
pip install -r requirements_test.txt
pip install -r requirements_core.txt
pytest
```

The test suite (58 tests) runs on Linux; on Windows run it under WSL, because Home Assistant imports `fcntl`. The harness is `pytest-homeassistant`, pinned to the same version as `homeassistant`; see [docs/operations.md](docs/operations.md).

See [docs/README.md](docs/README.md) for protocol- and wire-level facts behind the code.

## Known limitations

- Groups spanning several Bond bridges (sharded groups) are shown per bridge; the shards are not merged.
- Whether a subscribed BPUP client receives group and `sys/*` pushes is undocumented; group state and bridge telemetry fall back to polling.
- Mixed-type groups get no entity. Group state cannot take tracked-state (belief) updates.
- Vitals, Ethernet and channel listings are in diagnostics only.
- Devices added to the bridge after setup appear after a reload of the config entry.
- The firmware **update entity** is not implemented yet: `/v2/sys/upgrade` reports upgrade *status* but the availability check goes through Bond's cloud; needs further protocol work.
- Sidekick remote **event entities** are planned; the library fork already exposes `/v2/sidekicks`.
- `strict-typing` (Platinum) is pending typed models in the library fork.

## Credits

Based on the Home Assistant core `bond` integration (Apache-2.0) by @bdraco, @prystupa, @joshs85, @marciogranzotto, and on Olibra's `bond-async` (MIT). See NOTICE.md.
