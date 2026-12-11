"""Tests for JSON decoding of data received from the Bond bridge."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.bond_pro.bond_async_pro import bond as bond_module, bpup as bpup_module
from custom_components.bond_pro.bond_async_pro.bond import Bond
from custom_components.bond_pro.bond_async_pro.bpup import (
    BPUProtocol,
    BPUPSubscriptions,
)

HOST = "192.0.2.10"
ADDR = (HOST, 30007)
TOPIC = "devices/abc/state"

INVALID_DOCUMENTS = [
    b'{"t":"devices/abc/state","b":{"speed":NaN}}\n',
    b'{"t":"devices/abc/state","b":{"speed":Infinity}}\n',
    b'{"t":"devices/abc/state","b":{"speed":1e400}}\n',
    b'{"t":"devices/abc/state","b":{"name":"\\ud800"}}\n',
    b'\xef\xbb\xbf{"t":"devices/abc/state","b":{}}\n',
    b'{"t":"devices/abc/state","b":{"name":"\xff"}}\n',
    b'{"t":"devices/abc/state",}\n',
]


def test_vendored_library_does_not_import_orjson() -> None:
    """The vendored library parses bridge data without orjson."""
    assert not hasattr(bpup_module, "orjson")
    assert not hasattr(bond_module, "orjson")


async def test_bpup_datagram_with_trailing_newline() -> None:
    """A BPUP datagram ends in a newline and still reaches subscribers."""
    subscriptions = BPUPSubscriptions()
    callback = MagicMock()
    subscriptions.subscribe(TOPIC, callback)

    BPUProtocol(subscriptions).datagram_received(
        b'{"t":"devices/abc/state","s":200,"b":{"power":1,"name":"K\xc3\xbcche"}}\n',
        ADDR,
    )

    callback.assert_called_once_with(
        {"t": TOPIC, "s": 200, "b": {"power": 1, "name": "K\u00fcche"}}
    )


@pytest.mark.parametrize("datagram", INVALID_DOCUMENTS)
async def test_bpup_rejects_invalid_datagram(
    datagram: bytes, caplog: pytest.LogCaptureFixture
) -> None:
    """A datagram that is not strict JSON is logged and dropped."""
    subscriptions = BPUPSubscriptions()
    callback = MagicMock()
    subscriptions.subscribe(TOPIC, callback)

    BPUProtocol(subscriptions).datagram_received(datagram, ADDR)

    callback.assert_not_called()
    assert "Failed to process BPUP message" in caplog.text


async def test_http_response_decodes(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A normal HTTP response body decodes to a dict."""
    aioclient_mock.get(f"http://{HOST}/v2/sys/version", text='{"fw_ver": "v4.32.7"}')
    bond = Bond(HOST, "token", session=async_get_clientsession(hass))

    assert await bond.version() == {"fw_ver": "v4.32.7"}


@pytest.mark.parametrize("body", INVALID_DOCUMENTS)
async def test_http_response_rejects_invalid_body(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, body: bytes
) -> None:
    """An HTTP response body that is not strict JSON raises ValueError."""
    aioclient_mock.get(f"http://{HOST}/v2/sys/version", content=body)
    bond = Bond(HOST, "token", session=async_get_clientsession(hass))

    with pytest.raises(ValueError):
        await bond.version()
