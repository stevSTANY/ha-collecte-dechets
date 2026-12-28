"""Choix de la ville puis de l'adresse. L'agglomération est trouvée toute seule."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import SOURCE_RECONFIGURE, ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import SelectOptionDict, SelectSelector, SelectSelectorConfig, SelectSelectorMode

from . import api
from .const import CONF_ADDRESS, CONF_ADDRESS_ID, CONF_CITY, CONF_CITY_CODE, CONF_HOUSING, DOMAIN, HOUSINGS

HOUSING = SelectSelector(SelectSelectorConfig(options=list(HOUSINGS), translation_key=CONF_HOUSING))


def _choices(options: dict[str, str]) -> SelectSelector:
    return SelectSelector(SelectSelectorConfig(
        options=[SelectOptionDict(value=k, label=v) for k, v in options.items()], mode=SelectSelectorMode.LIST
    ))


class DechetsConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._cities: dict[str, dict[str, str]] = {}
        self._city: dict[str, str] = {}
        self._addresses: dict[str, dict[str, Any]] = {}
        self._housing = HOUSINGS[0]

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors = {}
        if user_input is not None:
            try:
                found = await api.cities(async_get_clientsession(self.hass), user_input[CONF_CITY])
            except api.ApiError:
                errors["base"] = "cannot_connect"
            else:
                self._cities = {c["code"]: c for c in found}
                if len(found) == 1:
                    return await self.async_step_city({CONF_CITY_CODE: found[0]["code"]})
                if found:
                    return await self.async_step_city()
                errors[CONF_CITY] = "city_not_found"
        schema = vol.Schema({vol.Required(CONF_CITY): vol.All(str, vol.Length(min=1))})
        return self.async_show_form(
            step_id="user", data_schema=self.add_suggested_values_to_schema(schema, user_input), errors=errors
        )

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self.async_step_user()

    async def async_step_city(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            self._city = self._cities[user_input[CONF_CITY_CODE]]
            return await self.async_step_address()
        options = {code: f"{c['name']} ({c['postcode'] or code})" for code, c in self._cities.items()}
        return self.async_show_form(
            step_id="city", data_schema=vol.Schema({vol.Required(CONF_CITY_CODE): _choices(options)})
        )

    async def async_step_address(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors = {}
        if user_input is not None:
            self._housing = user_input[CONF_HOUSING]
            try:
                found = await api.addresses(
                    async_get_clientsession(self.hass), self._city["code"], user_input[CONF_ADDRESS]
                )
            except api.ApiError:
                errors["base"] = "cannot_connect"
            else:
                self._addresses = {a["id"]: a for a in found}
                if len(found) > 1:
                    return await self.async_step_pick()
                if found:
                    result = await self._async_finish(found[0])
                    if not isinstance(result, str):
                        return result
                    errors["base"] = result
                else:
                    errors[CONF_ADDRESS] = "address_not_found"
        schema = vol.Schema({
            vol.Required(CONF_ADDRESS): vol.All(str, vol.Length(min=1)),
            vol.Required(CONF_HOUSING, default=HOUSINGS[0]): HOUSING,
        })
        return self.async_show_form(
            step_id="address",
            data_schema=self.add_suggested_values_to_schema(schema, user_input),
            description_placeholders={"city": self._city["name"]},
            errors=errors,
        )

    async def async_step_pick(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors = {}
        if user_input is not None:
            result = await self._async_finish(self._addresses[user_input[CONF_ADDRESS_ID]])
            if not isinstance(result, str):
                return result
            errors["base"] = result
        options = {code: a["label"] for code, a in self._addresses.items()}
        return self.async_show_form(
            step_id="pick", data_schema=vol.Schema({vol.Required(CONF_ADDRESS_ID): _choices(options)}), errors=errors
        )

    async def _async_finish(self, place: dict[str, Any]) -> ConfigFlowResult | str:
        """Vérifie que des collectes existent à cette adresse ; sinon rend le code de l'erreur."""
        try:
            found = await api.services(async_get_clientsession(self.hass), place["id"], place["lat"], place["lon"])
        except api.ApiError:
            return "cannot_connect"
        if not api.for_housing(found, self._housing):
            return "not_covered"
        data = {
            CONF_CITY: self._city["name"],
            CONF_CITY_CODE: self._city["code"],
            CONF_ADDRESS: place["label"],
            CONF_ADDRESS_ID: place["id"],
            CONF_LATITUDE: place["lat"],
            CONF_LONGITUDE: place["lon"],
            CONF_HOUSING: self._housing,
        }
        title = f"Poubelles {self._city['name']}"
        await self.async_set_unique_id(f"{place['id']}_{self._housing}")
        if self.source == SOURCE_RECONFIGURE:
            entry = self._get_reconfigure_entry()
            if self.unique_id != entry.unique_id:
                self._abort_if_unique_id_configured()
            return self.async_update_reload_and_abort(entry, unique_id=self.unique_id, title=title, data=data)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(title=title, data=data)
