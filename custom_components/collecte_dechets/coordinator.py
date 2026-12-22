"""Coordinateur : récupère une année de collectes et calcule l'état du jour."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import CollectivClient, CollectivError, Collection, Stream, group_streams
from .const import (
    CONF_ADDRESS_ID,
    CONF_EVENING_HOUR,
    CONF_HOST,
    DAYS_AFTER,
    DAYS_BEFORE,
    DEFAULT_EVENING_HOUR,
    DOMAIN,
    UPDATE_HOURS,
)

_LOGGER = logging.getLogger(__name__)

# Le bac reste « à sortir » jusqu'à cette heure le jour de la collecte
MORNING_END_HOUR = 10

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]


def day_text(day: date, today: date) -> str:
    delta = (day - today).days
    if delta == 0:
        return "aujourd'hui"
    if delta == 1:
        return "demain"
    if delta == 2:
        return "après-demain"
    if 0 < delta < 7:
        return f"{JOURS[day.weekday()]} (dans {delta} jours)"
    return f"{JOURS[day.weekday()]} {day.day} {MOIS[day.month - 1]}"


@dataclass
class CollecteData:
    collections: list[Collection]
    streams: dict[str, Stream]


def next_for(collections: list[Collection], now: datetime) -> list[Collection]:
    """Collectes à venir. Celle du jour compte jusqu'à 10 h, ensuite elle est passée."""
    today = now.date()
    if now.hour >= MORNING_END_HOUR:
        return [c for c in collections if c.day > today]
    return [c for c in collections if c.day >= today]


def to_put_out(collections: list[Collection], now: datetime, evening_hour: int) -> tuple[date | None, list[Collection]]:
    """Bacs à sortir : la veille à partir de evening_hour, et le matin même jusqu'à 10 h."""
    today = now.date()
    if now.hour < MORNING_END_HOUR:
        todays = [c for c in collections if c.day == today]
        if todays:
            return today, todays
    if now.hour >= evening_hour:
        tomorrow = today + timedelta(days=1)
        tomorrows = [c for c in collections if c.day == tomorrow]
        if tomorrows:
            return tomorrow, tomorrows
    return None, []


class CollecteCoordinator(DataUpdateCoordinator[CollecteData]):
    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=timedelta(hours=UPDATE_HOURS),
        )
        self.entry = entry
        self.client = CollectivClient(async_get_clientsession(hass), entry.data[CONF_HOST])
        self.address_id: str = entry.data[CONF_ADDRESS_ID]
        self.evening_hour = int(entry.options.get(CONF_EVENING_HOUR, DEFAULT_EVENING_HOUR))
        self.known_streams: set[str] | None = None

    async def _async_update_data(self) -> CollecteData:
        today = dt_util.now().date()
        try:
            collections = await self.client.calendar(
                self.address_id, today - timedelta(days=DAYS_BEFORE), today + timedelta(days=DAYS_AFTER)
            )
        except CollectivError as err:
            if self.data:  # on garde le calendrier connu (il couvre un an)
                _LOGGER.warning("Calendrier non mis à jour, anciennes données conservées : %s", err)
                return self.data
            raise UpdateFailed(str(err)) from err
        streams = group_streams(collections)
        if self.known_streams is not None and set(streams) - self.known_streams:
            _LOGGER.info("Nouveau type de collecte : rechargement pour créer ses capteurs")
            self.hass.config_entries.async_schedule_reload(self.entry.entry_id)
        return CollecteData(collections=collections, streams=streams)

    @callback
    def async_start_clock(self) -> None:
        """Rafraîchit les états (« demain », « à sortir ») à chaque heure pile."""

        @callback
        def _tick(_now: datetime) -> None:
            self.async_update_listeners()

        self.entry.async_on_unload(async_track_time_change(self.hass, _tick, minute=0, second=5))
