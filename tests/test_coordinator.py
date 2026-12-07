"""Tests for how the Bond Pro coordinators report a failed refresh."""

from __future__ import annotations

import logging
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from aiohttp import ClientConnectionError
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import (
    UpdateFailed,
    UpdateFailedUnreachable,
)

from .common import FAN_ID, make_client_response_error, patch_bond_api, setup_bond

BOND = "custom_components.bond_pro.bond_async_pro.Bond"
COORDINATOR_LOGGER = "custom_components.bond_pro.coordinator"


def _coordinator_records(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    """Return the coordinator records logged at info level or above."""
    return [
        record
        for record in caplog.records
        if record.name == COORDINATOR_LOGGER and record.levelno >= logging.INFO
    ]


def _mixed_failures(device_id: str) -> None:
    """Fail one device as unreachable and the others with an HTTP error."""
    if device_id == FAN_ID:
        raise ClientConnectionError
    raise make_client_response_error(500)


@pytest.mark.parametrize(
    "error",
    [
        pytest.param(ClientConnectionError(), id="connection"),
        pytest.param(TimeoutError(), id="timeout"),
        pytest.param(ConnectionResetError(), id="os"),
    ],
)
async def test_fallback_bridge_unreachable(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture, error: Exception
) -> None:
    """A sweep that reaches no device reports the bridge unreachable at info level."""
    entry = await setup_bond(hass)
    fallback = entry.runtime_data.fallback
    caplog.set_level(logging.INFO)
    caplog.clear()

    with patch(f"{BOND}.device_state", AsyncMock(side_effect=error)):
        await fallback.async_refresh()

    assert isinstance(fallback.last_exception, UpdateFailedUnreachable)
    [record] = _coordinator_records(caplog)
    assert record.levelno == logging.INFO
    assert "is unavailable: Unable to reach the Bond bridge" in record.getMessage()


@pytest.mark.parametrize(
    "side_effect",
    [
        pytest.param(make_client_response_error(500), id="server_error"),
        pytest.param(make_client_response_error(401), id="unauthorized"),
        pytest.param(_mixed_failures, id="mixed"),
    ],
)
async def test_fallback_bridge_answered_with_errors(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture, side_effect: Any
) -> None:
    """A sweep the bridge answered with errors stays UpdateFailed and logs an error."""
    entry = await setup_bond(hass)
    fallback = entry.runtime_data.fallback
    caplog.set_level(logging.INFO)
    caplog.clear()

    with patch(f"{BOND}.device_state", AsyncMock(side_effect=side_effect)):
        await fallback.async_refresh()

    assert isinstance(fallback.last_exception, UpdateFailed)
    assert not isinstance(fallback.last_exception, UpdateFailedUnreachable)
    [record] = _coordinator_records(caplog)
    assert record.levelno == logging.ERROR
    assert "Every device state request to the Bond bridge failed" in record.getMessage()


@pytest.mark.parametrize(
    ("error", "unreachable"),
    [
        pytest.param(TimeoutError(), True, id="timeout"),
        pytest.param(ClientConnectionError(), True, id="connection"),
        pytest.param(make_client_response_error(500), False, id="server_error"),
    ],
)
async def test_telemetry_failure(
    hass: HomeAssistant, error: Exception, unreachable: bool
) -> None:
    """Telemetry is unreachable only when the bridge did not answer."""
    entry = await setup_bond(hass)
    telemetry = entry.runtime_data.telemetry

    with patch_bond_api(overrides={"wifi_sta": AsyncMock(side_effect=error)}):
        await telemetry.async_refresh()

    assert isinstance(telemetry.last_exception, UpdateFailed)
    assert isinstance(telemetry.last_exception, UpdateFailedUnreachable) is unreachable
    assert telemetry.last_exception.__cause__ is error
