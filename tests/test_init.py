"""Tests for Bond Pro setup and unload."""

from __future__ import annotations

import pytest
from aiohttp import ClientConnectionError
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar, device_registry as dr

from custom_components.bond_pro.const import DOMAIN

from .common import (
    BOND_ID,
    DEVICES,
    FAN_ID,
    FAN_LIGHT_ID,
    VERSION,
    make_client_response_error,
    make_entry,
    patch_bond_api,
    patch_start_bpup,
    setup_bond,
)

# Logged by core 2026.12 for any dict-style use of a DeviceInfo.
DEVICE_INFO_MAPPING_DEPRECATION = "which is deprecated as device infos are dataclasses"


async def test_setup_and_unload(hass: HomeAssistant) -> None:
    """Successful setup registers the hub device and unload cleans up."""
    entry = await setup_bond(hass)
    assert entry.state is ConfigEntryState.LOADED

    registry = dr.async_get(hass)
    hub_device = registry.async_get_device_by_identifier(
        (DOMAIN, BOND_ID), entry.entry_id
    )
    assert hub_device is not None
    assert hub_device.manufacturer == "Olibra"
    assert hub_device.sw_version == "v4.32.7"

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_setup_invalid_token_starts_reauth(hass: HomeAssistant) -> None:
    """A 401 during setup puts the entry in SETUP_ERROR and starts reauth."""
    entry = make_entry()
    entry.add_to_hass(hass)
    with (
        patch_bond_api(version_side_effect=make_client_response_error(401)),
        patch_start_bpup(),
    ):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert any(flow["context"]["source"] == "reauth" for flow in flows)


async def test_setup_offline_retries(hass: HomeAssistant) -> None:
    """A connection error during setup leads to SETUP_RETRY."""
    entry = make_entry()
    entry.add_to_hass(hass)
    with (
        patch_bond_api(version_side_effect=ClientConnectionError()),
        patch_start_bpup(),
    ):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_bridge_device_info_set_as_attributes(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    """Bridge devices register their area and model without dict-style DeviceInfo use."""
    entry = await setup_bond(hass)

    assert DEVICE_INFO_MAPPING_DEPRECATION not in caplog.text
    registry = dr.async_get(hass)
    hub_device = registry.async_get_device_by_identifier(
        (DOMAIN, BOND_ID), entry.entry_id
    )
    assert hub_device is not None
    assert hub_device.model == VERSION["target"]
    device = registry.async_get_device_by_identifier(
        (DOMAIN, f"{BOND_ID}_{FAN_LIGHT_ID}"), entry.entry_id
    )
    assert device is not None
    assert device.via_device_id == hub_device.id
    # The template is the model on a bridge; the location becomes the area.
    assert device.model == "L2"
    assert device.area_id is not None
    area = ar.async_get(hass).async_get_area(device.area_id)
    assert area is not None
    assert area.name == "Front Bedroom"


async def test_smart_by_bond_device_info_set_as_attributes(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    """A Smart by Bond device carries the hub's model and versions as attributes."""
    # A K serial is a Smart by Bond ceiling fan, so is_bridge is False.
    version = {**VERSION, "bondid": "KTEST0001", "model": "SBB-TEST", "mcu_ver": "v0.0.1"}
    entry = await setup_bond(hass, devices={FAN_ID: DEVICES[FAN_ID]}, version=version)

    assert DEVICE_INFO_MAPPING_DEPRECATION not in caplog.text
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, f"KTEST0001_{FAN_ID}"), entry.entry_id
    )
    assert device is not None
    assert device.model == "SBB-TEST"
    assert device.sw_version == VERSION["fw_ver"]
    assert device.hw_version == "v0.0.1"
