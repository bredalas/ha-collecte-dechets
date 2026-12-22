"""Calendrier Home Assistant des collectes (événements sur la journée entière)."""
from __future__ import annotations

from datetime import datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import CollecteConfigEntry
from .api import Collection
from .coordinator import CollecteCoordinator, next_for
from .entity import CollecteEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: CollecteConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([CollecteCalendar(entry.runtime_data)])


def _event(c: Collection) -> CalendarEvent:
    return CalendarEvent(
        start=c.day,
        end=c.day + timedelta(days=1),
        summary=c.stream,
        description=c.kind,
        uid=f"{c.day.isoformat()}-{c.stream}",
    )


class CollecteCalendar(CollecteEntity, CalendarEntity):
    _attr_name = None  # nom de l'appareil : « Collecte des déchets »
    _attr_icon = "mdi:calendar-blank"

    def __init__(self, coordinator: CollecteCoordinator) -> None:
        super().__init__(coordinator, "calendrier")

    @property
    def event(self) -> CalendarEvent | None:
        upcoming = next_for(self.coordinator.data.collections, dt_util.now())
        return _event(upcoming[0]) if upcoming else None

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        start, end = dt_util.as_local(start_date).date(), dt_util.as_local(end_date).date()
        return [_event(c) for c in self.coordinator.data.collections if start <= c.day <= end]
