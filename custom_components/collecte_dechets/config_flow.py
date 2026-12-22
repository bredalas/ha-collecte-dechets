"""Assistant : commune, puis adresse."""
from __future__ import annotations

from datetime import timedelta
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
from homeassistant.util import dt as dt_util

from .api import DEFAULT_HOST, Address, CollectivClient, CollectivError, Commune
from .const import (
    CONF_ADDRESS_ID,
    CONF_ADDRESS_LABEL,
    CONF_ADDRESS_SEARCH,
    CONF_COMMUNE,
    CONF_COMMUNE_NAME,
    CONF_COMMUNE_SEARCH,
    CONF_EVENING_HOUR,
    CONF_HOST,
    DEFAULT_EVENING_HOUR,
    DOMAIN,
)


class CollecteConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._host = DEFAULT_HOST
        self._communes: list[Commune] = []
        self._commune: Commune | None = None
        self._addresses: list[Address] = []

    def _client(self) -> CollectivClient:
        return CollectivClient(async_get_clientsession(self.hass), self._host)

    # 1. Commune --------------------------------------------------------------
    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            self._host = user_input[CONF_HOST]
            try:
                self._communes = await self._client().communes(user_input[CONF_COMMUNE_SEARCH])
            except CollectivError:
                errors["base"] = "cannot_connect"
            else:
                if not self._communes:
                    errors[CONF_COMMUNE_SEARCH] = "no_commune"
                elif len(self._communes) == 1:
                    self._commune = self._communes[0]
                    return await self.async_step_adresse()
                else:
                    return await self.async_step_choix_commune()

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_HOST, default=(user_input or {}).get(CONF_HOST, DEFAULT_HOST)): str,
                    vol.Required(CONF_COMMUNE_SEARCH, default=(user_input or {}).get(CONF_COMMUNE_SEARCH, "")): str,
                }
            ),
            errors=errors,
        )

    async def async_step_choix_commune(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            self._commune = next(c for c in self._communes if c.code_insee == user_input[CONF_COMMUNE])
            return await self.async_step_adresse()
        options = [SelectOptionDict(value=c.code_insee, label=c.label) for c in self._communes]
        return self.async_show_form(
            step_id="choix_commune",
            data_schema=vol.Schema(
                {vol.Required(CONF_COMMUNE): SelectSelector(SelectSelectorConfig(options=options, mode=SelectSelectorMode.LIST))}
            ),
        )

    # 2. Adresse --------------------------------------------------------------
    async def async_step_adresse(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        assert self._commune
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                self._addresses = await self._client().addresses(
                    self._commune.code_insee, user_input[CONF_ADDRESS_SEARCH]
                )
            except CollectivError:
                errors["base"] = "cannot_connect"
            else:
                if not self._addresses:
                    errors[CONF_ADDRESS_SEARCH] = "no_address"
                elif len(self._addresses) == 1:
                    return await self._create(self._addresses[0])
                else:
                    return await self.async_step_choix_adresse()
        return self.async_show_form(
            step_id="adresse",
            data_schema=vol.Schema({vol.Required(CONF_ADDRESS_SEARCH): str}),
            description_placeholders={"commune": self._commune.label},
            errors=errors,
        )

    async def async_step_choix_adresse(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return await self._create(next(a for a in self._addresses if a.id == user_input[CONF_ADDRESS_ID]))
        options = [SelectOptionDict(value=a.id, label=a.label) for a in self._addresses[:50]]
        return self.async_show_form(
            step_id="choix_adresse",
            data_schema=vol.Schema(
                {vol.Required(CONF_ADDRESS_ID): SelectSelector(SelectSelectorConfig(options=options, mode=SelectSelectorMode.DROPDOWN))}
            ),
        )

    async def _create(self, address: Address) -> ConfigFlowResult:
        assert self._commune
        await self.async_set_unique_id(address.id)
        self._abort_if_unique_id_configured()
        today = dt_util.now().date()
        try:
            collections = await self._client().calendar(address.id, today, today + timedelta(days=60))
        except CollectivError:
            return self.async_abort(reason="cannot_connect")
        if not collections:
            return self.async_abort(reason="no_collection")
        return self.async_create_entry(
            title=address.label.title(),
            data={
                CONF_HOST: self._client().host,
                CONF_COMMUNE: self._commune.code_insee,
                CONF_COMMUNE_NAME: self._commune.name,
                CONF_ADDRESS_ID: address.id,
                CONF_ADDRESS_LABEL: address.label,
            },
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return CollecteOptionsFlow()


class CollecteOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data={CONF_EVENING_HOUR: int(user_input[CONF_EVENING_HOUR])})
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_EVENING_HOUR,
                        default=self.config_entry.options.get(CONF_EVENING_HOUR, DEFAULT_EVENING_HOUR),
                    ): NumberSelector(NumberSelectorConfig(min=0, max=23, step=1, mode=NumberSelectorMode.BOX, unit_of_measurement="h"))
                }
            ),
        )
