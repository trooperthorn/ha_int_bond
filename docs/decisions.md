# Decisions

Dated decisions with the alternative rejected and why.

## 2026-09-04, the flame number reports `UnitOfRatio.PERCENTAGE`

`PERCENTAGE` as a unit of measurement is deprecated since core 2026.7 (developer blog
2026-06-30). Rejected: keeping the bare constant until removal.

## 2026-09-04, `aiohttp.ClientResponseError` catches stay

The scanner flags every `ClientResponseError` catch because the OAuth2 helper now raises
its own subclasses (developer blog 2026-02-19). This integration talks to the Bond Local
API with a static token and never uses the OAuth2 helper, so those subclasses can never
appear; the catches handle real HTTP errors from the bridge. Rejected: catching
`OAuth2TokenRequestReauthError`, which would be dead code.

## 2026-09-04, the config flow keeps `async_update_reload_and_abort`

The scanner flags the three reload sites because combining them with a config entry
update listener becomes an error in core 2026.12 (developer blog 2026-05-07). This
integration registers no update listener, so the flow's reloads are the only reload path
and the rule does not apply. Rejected: switching to `async_update_and_abort`, which would
leave a host or token change unapplied until a manual reload.

## 2026-09-04, ruff joins the gate; mypy waits

Ruff with the house rule set (E, W, F, I, UP, B, SIM, C4, RUF; E501 and RUF012 ignored,
the latter because Home Assistant entity classes set `_attr_supported_color_modes` as a
class-level set by design) runs in CI. Rejected for now: mypy, which reports 29 errors in
five files that need individual review; see `backlog.md`.

## 2026-09-04, `Prepare release` compares versions without the tag prefix

The decision step compared the bare manifest version with the tagged name, so every run
concluded the version was already ahead and never opened a bump PR. The tag prefix is
stripped before the comparison. Rejected: dropping the `v` prefix from tags, which the
existing releases already carry.

## 2026-11-23, the test harness is `pytest-homeassistant`

`pytest-homeassistant-custom-component` stopped at 0.13.375, which pins core 2026.10.4, and
its README points to `pytest-homeassistant`, published from `home-assistant/core`. Core
2026.11 aliases httpx at import, which the old plugin cannot load under. The suite now
installs `pytest-homeassistant==2026.11.1`, imports `pytest_homeassistant`, and takes the
pytest settings from that package's README (`asyncio_default_fixture_loop_scope`,
`-p no:respx`, `pythonpath`). The wrapper fixture that requested
`enable_custom_integrations` is gone because `hass` enables custom integrations by default.
The harness pin, the core pin and the CI version literal name one version and move
together. Rejected: staying on core 2026.10 until the old harness caught up, which it will
not.

## 2026-12-06, optional `DeviceInfo` fields are set as attributes after construction

Core 2026.12 deprecates dict-style use of a `DeviceInfo`, which stops working in 2027.12
(developer blog 2026-11-19). `bond_device_info` builds the `DeviceInfo` with the fields
every device has, then sets `suggested_area`, `model`, `sw_version` and `hw_version` as
attributes only when the hub reports a value for them. A `None` passed to the constructor
is a value, and the registry writes it over a stored model or version. A field left unset
stays `Undefined`, the default that `async_update_device` treats as no change (core
`homeassistant/helpers/device_registry.py`). Setting `suggested_area` on a `DeviceInfo` is
still supported; only `DeviceEntry.suggested_area` was removed, in 2026.9 (developer blog
2025-08-01). The scanner's `device-suggested-area` rule was narrowed on 2026-12-06 and no
longer reports this line.

Rejected: passing every value to the constructor, with `None` where the hub reports
nothing, because that would clear a model or version an existing device already has.

## 2026-12-06, the HACS action still ignores `brands`

The Marketplace catalog wants the HACS action to pass with no `ignore` (contributors docs,
`marketplace/guides/catalog.md`). Its `brands` check passes when the integration ships
`custom_components/bond_pro/brand/icon.png`, which Home Assistant reads since 2026.3, or
when the domain is listed in `home-assistant/brands`. Neither is true, and the icon is
artwork for the owner to supply: the docs forbid Home Assistant branded images, and nothing
in this repository can stand in for one. The ignore stays until a 256 by 256 pixel
`brand/icon.png` lands, with an optional 512 by 512 `icon@2x.png`.

The `license` ignore on branches other than `main` is gone. That check reads the
repository's license from the GitHub API, which reports Apache-2.0 whichever branch runs
it, and the `main` runs already pass it.

Rejected: drawing a placeholder icon, which the Marketplace would show as the face of the
integration.
