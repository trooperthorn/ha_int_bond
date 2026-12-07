"""Tests for request limiting, action errors, and redundant-write avoidance."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.components.light import DOMAIN as LIGHT_DOMAIN
from homeassistant.components.switch import DOMAIN as SWITCH_DOMAIN
from homeassistant.const import (
    ATTR_ENTITY_ID,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    STATE_OFF,
    STATE_ON,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.setup import async_setup_component

from custom_components.bond_pro.bond_async_pro import Bond
from custom_components.bond_pro.const import DOMAIN
from custom_components.bond_pro.services import SERVICE_RF_SCAN

from .common import SWITCH_ID, setup_bond

SWITCH_ENTITY = "switch.dining_room_christmas_tree"
BLUE_LIGHT_ENTITY = "light.lab_master_bridge_blue_light"


async def test_bond_limits_concurrent_requests() -> None:
    """No more than max_concurrent requests are in flight at once."""
    bond = Bond("host", "token", session=MagicMock(), max_concurrent=2)
    in_flight = 0
    peak = 0

    async def handler(session: object) -> None:
        nonlocal in_flight, peak
        in_flight += 1
        peak = max(peak, in_flight)
        await asyncio.sleep(0.01)
        in_flight -= 1

    await asyncio.gather(*(bond._Bond__call(handler) for _ in range(8)))
    assert peak == 2


async def test_action_transport_error_raises_ha_error(hass: HomeAssistant) -> None:
    """A timeout on an entity action surfaces as HomeAssistantError."""
    await setup_bond(hass)

    with (
        patch(
            "custom_components.bond_pro.bond_async_pro.Bond.action",
            AsyncMock(side_effect=TimeoutError),
        ),
        pytest.raises(HomeAssistantError, match="TurnOn"),
    ):
        await hass.services.async_call(
            SWITCH_DOMAIN,
            SERVICE_TURN_ON,
            {ATTR_ENTITY_ID: SWITCH_ENTITY},
            blocking=True,
        )


async def test_drift_sweep_skips_unchanged_state(hass: HomeAssistant) -> None:
    """A fallback sweep that finds no change does not rewrite entity state."""
    entry = await setup_bond(hass)
    fallback = entry.runtime_data.fallback
    before = hass.states.get(SWITCH_ENTITY)

    fallback.async_set_updated_data(
        {device_id: dict(state) for device_id, state in fallback.data.items()}
    )
    await hass.async_block_till_done()
    assert hass.states.get(SWITCH_ENTITY).last_reported == before.last_reported

    changed = {device_id: dict(state) for device_id, state in fallback.data.items()}
    changed[SWITCH_ID] = {"power": 1}
    fallback.async_set_updated_data(changed)
    await hass.async_block_till_done()
    assert hass.states.get(SWITCH_ENTITY).state == STATE_ON


async def test_blue_light_write_does_not_refetch(hass: HomeAssistant) -> None:
    """Changing the ring light patches telemetry instead of refetching it."""
    await setup_bond(hass)
    assert hass.states.get(BLUE_LIGHT_ENTITY).state == STATE_ON

    with (
        patch(
            "custom_components.bond_pro.bond_async_pro.Bond.set_bluelight_brightness",
            AsyncMock(),
        ) as set_bluelight,
        patch(
            "custom_components.bond_pro.bond_async_pro.Bond.bridge", AsyncMock()
        ) as bridge,
    ):
        await hass.services.async_call(
            LIGHT_DOMAIN,
            SERVICE_TURN_OFF,
            {ATTR_ENTITY_ID: BLUE_LIGHT_ENTITY},
            blocking=True,
        )
        await hass.async_block_till_done()

    set_bluelight.assert_awaited_once_with(0)
    bridge.assert_not_called()
    assert hass.states.get(BLUE_LIGHT_ENTITY).state == STATE_OFF


async def test_services_registered_without_entry(hass: HomeAssistant) -> None:
    """Services exist from async_setup and fail clearly with no hub loaded."""
    assert await async_setup_component(hass, DOMAIN, {})
    assert hass.services.has_service(DOMAIN, SERVICE_RF_SCAN)

    with pytest.raises(ServiceValidationError, match="No Bond hub"):
        await hass.services.async_call(
            DOMAIN, SERVICE_RF_SCAN, {}, blocking=True, return_response=True
        )
