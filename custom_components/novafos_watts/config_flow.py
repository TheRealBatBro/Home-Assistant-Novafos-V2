"""Sign in to Watts On using the mobile app redirect and PKCE."""
from __future__ import annotations

import base64
import hashlib
import secrets
from collections.abc import Mapping
from typing import Any
from urllib.parse import parse_qs, unquote, urlencode

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .api import WattsApi, WattsApiError, WattsAuthError
from .const import (
    AUTHORIZE_URL,
    CLIENT_ID,
    CONF_DEVICE_IDS,
    CONF_REFRESH_TOKEN,
    CONF_UNIT,
    CONF_USER_ID,
    DOMAIN,
    REDIRECT_URI,
    SCOPE,
    UNIT_LITER,
    UNIT_M3,
)

LOGIN_SCHEMA = vol.Schema(
    {
        vol.Required("redirect_url"): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        ),
    }
)
METER_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_DEVICE_IDS, default=""): str,
        vol.Required(CONF_UNIT, default=UNIT_M3): vol.In([UNIT_M3, UNIT_LITER]),
    }
)


class InvalidRedirect(ValueError):
    """The pasted address is not the callback for this sign-in attempt."""


class LoginRejected(InvalidRedirect):
    """Watts redirected back with an error instead of a code."""


def _unwrap(value: str, separator: str) -> str:
    """Decode up to two outer layers, leaving escapes inside parameters intact."""
    for _ in range(2):
        if separator in value or "%" not in value:
            break
        value = unquote(value)
    return value


def _redirect_code(redirect: str, state: str) -> str:
    """Accept only the Watts callback for this sign-in attempt."""
    target, _, query = _unwrap(redirect.strip(), "?").partition("?")
    if unquote(target) not in (REDIRECT_URI, unquote(REDIRECT_URI)):
        raise InvalidRedirect
    params = parse_qs(_unwrap(query, "=").partition("#")[0], keep_blank_values=True)
    codes = params.get("code", [])
    if params.get("state") == [state] and "error" in params:
        raise LoginRejected
    if (
        params.get("state") != [state]
        or "code_challenge" in params
        or len(codes) != 1
        or not codes[0]
    ):
        raise InvalidRedirect
    return codes[0]


class NovafosWattsConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    _login_state: str
    _verifier: str
    _api: WattsApi

    def _login_url(self) -> str:
        self._login_state = secrets.token_urlsafe(32)
        self._verifier = secrets.token_urlsafe(48)
        digest = hashlib.sha256(self._verifier.encode()).digest()
        query = urlencode(
            {
                "client_id": CLIENT_ID,
                "response_type": "code",
                "redirect_uri": REDIRECT_URI,
                "response_mode": "query",
                "scope": SCOPE,
                "state": self._login_state,
                "code_challenge": base64.urlsafe_b64encode(digest).rstrip(b"=").decode(),
                "code_challenge_method": "S256",
            }
        )
        return f"{AUTHORIZE_URL}?{query}"

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._async_login("user", user_input)

    async def async_step_meters(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            api = self._api
            try:
                manual = [d.strip() for d in user_input[CONF_DEVICE_IDS].split(",") if d.strip()]
                devices = manual or list(await api.async_water_devices())
            except WattsAuthError:
                return self.async_abort(reason="login_expired")
            except WattsApiError:
                errors["base"] = "cannot_connect"
            else:
                if not devices:
                    errors["base"] = "no_devices"
                else:
                    return self.async_create_entry(
                        title="Novafos water",
                        data={
                            # The token rotates on use, so keep the newest one.
                            CONF_REFRESH_TOKEN: api.refresh_token,
                            CONF_USER_ID: api.user_id,
                            CONF_DEVICE_IDS: devices,
                            CONF_UNIT: user_input[CONF_UNIT],
                        },
                    )
        return self.async_show_form(step_id="meters", data_schema=METER_SCHEMA, errors=errors)

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Started by Home Assistant when the saved login stops working."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._async_login("reauth_confirm", user_input)

    async def _async_login(
        self, step_id: str, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                code = _redirect_code(user_input["redirect_url"], self._login_state)
                api = await WattsApi.async_from_code(
                    async_get_clientsession(self.hass), code, self._verifier
                )
                user_id = await api.async_user_id()
            except LoginRejected:
                errors["base"] = "login_failed"
            except InvalidRedirect:
                errors["redirect_url"] = "invalid_redirect"
            except WattsAuthError:
                errors["base"] = "invalid_auth"
            except WattsApiError:
                errors["base"] = "cannot_connect"
            else:
                if step_id == "user":
                    await self.async_set_unique_id(user_id)
                    self._abort_if_unique_id_configured()
                    self._api = api
                    return await self.async_step_meters()
                entry = self._get_reauth_entry()
                if entry.unique_id and user_id != entry.unique_id:
                    errors["base"] = "wrong_account"
                else:
                    return self.async_update_reload_and_abort(
                        entry, data_updates={CONF_REFRESH_TOKEN: api.refresh_token}
                    )
        return self.async_show_form(
            step_id=step_id,
            data_schema=LOGIN_SCHEMA,
            description_placeholders={"login_url": self._login_url()},
            errors=errors,
        )
