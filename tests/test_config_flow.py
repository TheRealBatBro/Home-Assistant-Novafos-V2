"""Exercise Watts sign-in with simulated token and meter responses."""
import base64
import hashlib
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
import logging
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import parse_qs, quote, urlencode, urlsplit

import aiohttp
from homeassistant.config_entries import SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.novafos_watts.api import WattsApi, WattsApiError, WattsAuthError
from custom_components.novafos_watts.const import DOMAIN, REDIRECT_URI, TOKEN_URL


def _response(body, status=200):
    request = MagicMock()
    response = request.__aenter__.return_value
    response.status = status
    response.json = AsyncMock(return_value=body)
    return request


@pytest.fixture
def session():
    with (
        patch("custom_components.novafos_watts.config_flow.async_get_clientsession") as client,
        patch("custom_components.novafos_watts.async_setup_entry", return_value=True),
    ):
        session = client.return_value
        session.post.return_value = _response(
            {"access_token": "test-access", "refresh_token": "test-refresh"}
        )
        session.get.return_value = _response({"id": "user-1"})
        yield session


def _query(form):
    return parse_qs(urlsplit(form["description_placeholders"]["login_url"]).query)


async def _sign_in(hass, form):
    state = _query(form)["state"][0]
    return await hass.config_entries.flow.async_configure(
        form["flow_id"],
        {"redirect_url": f"{REDIRECT_URI}?code=test-code&state={state}"},
    )


async def test_sign_in_and_discover(hass, session, caplog):
    caplog.set_level(logging.DEBUG, logger="custom_components.novafos_watts")
    session.get.side_effect = [
        _response({"id": "user-1"}),
        _response([{"locationId": "loc-1"}]),
        _response({"devices": [{"deviceId": "dev-1", "utilityType": "Water"}]}),
    ]
    form = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    query = _query(form)
    assert query["redirect_uri"] == [REDIRECT_URI]
    assert query["code_challenge_method"] == ["S256"]
    meters = await _sign_in(hass, form)
    assert meters["step_id"] == "meters"
    assert session.post.call_args.args == (TOKEN_URL,)
    grant = session.post.call_args.kwargs["data"]
    assert grant["grant_type"] == "authorization_code"
    assert grant["code"] == "test-code"
    digest = hashlib.sha256(grant["code_verifier"].encode()).digest()
    assert query["code_challenge"] == [base64.urlsafe_b64encode(digest).rstrip(b"=").decode()]
    assert session.get.call_args.kwargs["headers"]["Authorization"] == "Bearer test-access"

    result = await hass.config_entries.flow.async_configure(meters["flow_id"], {})
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == "user-1"
    assert result["data"] == {
        "refresh_token": "test-refresh",
        "user_id": "user-1",
        "device_ids": ["dev-1"],
        "unit": "m3",
    }
    session.post.assert_called_once()
    for value in ("test-code", "test-access", "test-refresh", grant["code_verifier"]):
        assert value not in caplog.text


@pytest.mark.parametrize("encoding", ["plain", "full", "double", "target", "query"])
async def test_pasted_redirect_preserves_code(hass, session, encoding):
    form = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    code = "test+code/=%2F&part"
    query = urlencode({"code": code, "state": _query(form)["state"][0]})
    redirect = f"{REDIRECT_URI}?{query}"
    if encoding == "full":
        redirect = quote(redirect, safe="")
    elif encoding == "double":
        redirect = quote(quote(redirect, safe=""), safe="")
    elif encoding == "target":
        redirect = f"{quote(REDIRECT_URI, safe='')}?{query}"
    elif encoding == "query":
        redirect = f"{REDIRECT_URI}?{quote(query, safe='')}"

    result = await hass.config_entries.flow.async_configure(
        form["flow_id"], {"redirect_url": f"  {redirect}  "}
    )
    assert result["step_id"] == "meters"
    assert session.post.call_args.kwargs["data"]["code"] == code


@pytest.mark.parametrize("redirect", [
    "not a redirect",
    quote(REDIRECT_URI, safe="") + "&response_mode=query&state={state}&code_challenge=test",
    f"{REDIRECT_URI}?code=test-code&state=wrong",
    "https://example.org/?code=test-code&state={state}",
    quote(f"{REDIRECT_URI}?code=test-code&state=wrong", safe=""),
    quote(f"{REDIRECT_URI}?code=test-code", safe=""),
    quote(f"{REDIRECT_URI}?code=one&code=two&state={{state}}", safe="{}"),
    quote("https://example.org/?code=test-code&state={state}", safe="{}"),
])
async def test_invalid_redirect_restarts_sign_in(hass, session, redirect):
    form = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    state = _query(form)["state"][0]
    retry = await hass.config_entries.flow.async_configure(
        form["flow_id"], {"redirect_url": redirect.format(state=state)}
    )
    assert retry["errors"] == {"redirect_url": "invalid_redirect"}
    assert _query(retry)["state"] != [state]
    assert _query(retry)["code_challenge"] != _query(form)["code_challenge"]
    session.post.assert_not_called()


async def test_rejected_code_is_not_logged_and_can_be_retried(hass, session, caplog):
    caplog.set_level(logging.DEBUG, logger="custom_components.novafos_watts")
    session.post.side_effect = [
        _response({"error_description": "private details: test-code"}, 400),
        _response({"access_token": "test-access", "refresh_token": "test-refresh"}),
    ]
    form = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    retry = await _sign_in(hass, form)
    assert retry["errors"] == {"base": "invalid_auth"}
    assert _query(retry)["state"] != _query(form)["state"]
    assert "test-code" not in caplog.text
    assert "private details" not in caplog.text
    assert (await _sign_in(hass, retry))["step_id"] == "meters"


async def test_duplicate_account(hass, session):
    entry = MockConfigEntry(domain=DOMAIN, unique_id="user-1", data={"refresh_token": "old"})
    entry.add_to_hass(hass)
    form = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await _sign_in(hass, form)
    assert result["reason"] == "already_configured"
    assert entry.data["refresh_token"] == "old"


async def test_retry_manual_meter_without_new_login(hass, session):
    session.get.side_effect = [_response({"id": "user-1"}), _response([])]
    flow = hass.config_entries.flow
    form = await flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    meters = await _sign_in(hass, form)
    retry = await flow.async_configure(meters["flow_id"], {})
    assert retry["errors"] == {"base": "no_devices"}
    result = await flow.async_configure(
        retry["flow_id"], {"device_ids": "one, two", "unit": "l"}
    )
    await hass.async_block_till_done()
    assert result["data"]["device_ids"] == ["one", "two"]
    assert result["data"]["unit"] == "l"
    session.post.assert_called_once()


async def test_reauth_only_updates_same_account(hass, session):
    data = {"refresh_token": "old", "user_id": "user-1", "device_ids": ["one"], "unit": "l"}
    entry = MockConfigEntry(domain=DOMAIN, unique_id="user-1", data=data)
    entry.add_to_hass(hass)
    session.get.side_effect = [_response({"id": "other"}), _response({"id": "user-1"})]
    form = await entry.start_reauth_flow(hass)
    assert form["step_id"] == "reauth_confirm"
    retry = await _sign_in(hass, form)
    assert retry["errors"] == {"base": "wrong_account"}
    assert entry.data == data
    result = await _sign_in(hass, retry)
    await hass.async_block_till_done()
    assert result["reason"] == "reauth_successful"
    assert entry.data == {**data, "refresh_token": "test-refresh"}


@pytest.mark.parametrize(("status", "error"), [(400, WattsAuthError), (503, WattsApiError)])
async def test_token_errors_do_not_echo_response(session, status, error):
    response = _response({"error_description": "private response"}, status)
    session.post.return_value = response
    with pytest.raises(error, match=f"HTTP {status}") as exc:
        await WattsApi(session, "test-refresh").async_user_id()
    assert "private response" not in str(exc.value)
    response.__aenter__.return_value.json.assert_not_awaited()


async def test_refresh_rotation_and_transport_errors(session):
    save = AsyncMock()
    api = WattsApi(session, "old", save)
    session.get.side_effect = aiohttp.ClientError("private request details")
    with pytest.raises(WattsApiError) as exc:
        await api.async_user_id()
    save.assert_awaited_once_with("test-refresh")
    assert "private request details" not in str(exc.value)
    assert exc.value.__suppress_context__


async def test_error_redirect_is_reported(hass, session):
    form = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    state = _query(form)["state"][0]
    retry = await hass.config_entries.flow.async_configure(
        form["flow_id"], {"redirect_url": f"{REDIRECT_URI}?error=access_denied&state={state}"}
    )
    assert retry["errors"] == {"base": "login_failed"}
    session.post.assert_not_called()


@pytest.mark.parametrize("status", [401, 503])
async def test_meter_step_errors(hass, session, status):
    session.get.side_effect = [_response({"id": "user-1"})] + [_response({}, status)] * 2
    flow = hass.config_entries.flow
    form = await flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    meters = await _sign_in(hass, form)
    result = await flow.async_configure(meters["flow_id"], {})
    if status == 401:
        assert result["reason"] == "login_expired"
    else:
        assert result["errors"] == {"base": "cannot_connect"}


@pytest.mark.parametrize(("status", "header", "low", "high"), [
    (429, "7200", 7200, 7200),
    (429, "1", 60, 60),
    (429, "9999999", 86400, 86400),
    (429, format_datetime(datetime.now(timezone.utc) + timedelta(hours=2), usegmt=True), 6000, 7200),
    (429, "soon", None, None),
    (429, None, None, None),
    (503, "7200", None, None),
])
async def test_retry_after(session, status, header, low, high):
    response = _response({}, status)
    response.__aenter__.return_value.headers = {"Retry-After": header} if header else {}
    session.get.return_value = response
    with pytest.raises(WattsApiError) as exc:
        await WattsApi(session, "test-refresh").async_user_id()
    wait = exc.value.retry_after
    assert wait is None if low is None else low <= wait <= high
