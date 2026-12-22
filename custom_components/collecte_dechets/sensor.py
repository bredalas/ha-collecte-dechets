"""Capteurs : prochaine collecte par bac, et prochaine collecte tous bacs confondus."""
from __future__ import annotations

from datetime import date
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import CollecteConfigEntry
from .api import Collection
from .coordinator import CollecteCoordinator, day_text, next_for
from .entity import CollecteEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: CollecteConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    c = entry.runtime_data
    entities: list[SensorEntity] = [StreamSensor(c, key) for key in c.data.streams]
    entities.append(NextCollectionSensor(c))
    async_add_entities(entities)


def _icon(name: str) -> str:
    n = name.lower()
    if "verre" in n:
        return "mdi:bottle-wine"
    if "bio" in n or "vert" in n:
        return "mdi:leaf"
    if "jaune" in n or "tri" in n or "recycl" in n:
        return "mdi:recycle"
    if "papier" in n or "carton" in n:
        return "mdi:package-variant"
    return "mdi:trash-can"


class StreamSensor(CollecteEntity, SensorEntity):
    """Date de la prochaine collecte d'un bac."""

    _attr_device_class = SensorDeviceClass.DATE

    def __init__(self, coordinator: CollecteCoordinator, key: str) -> None:
        super().__init__(coordinator, key)
        self._key = key
        stream = coordinator.data.streams[key]
        self._attr_name = stream.name
        self._attr_icon = _icon(stream.name)

    def _upcoming(self) -> list[Collection]:
        stream = self.coordinator.data.streams.get(self._key)
        if stream is None:
            return []
        return next_for(stream.dates, dt_util.now())

    @property
    def native_value(self) -> date | None:
        upcoming = self._upcoming()
        return upcoming[0].day if upcoming else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        today = dt_util.now().date()
        upcoming = self._upcoming()
        stream = self.coordinator.data.streams.get(self._key)
        first = upcoming[0] if upcoming else None
        return {
            "jours_restants": (first.day - today).days if first else None,
            "quand": day_text(first.day, today) if first else None,
            "remarque": first.kind if first else None,
            "couleur": stream.color if stream else None,
            "prochaines_dates": [c.day.isoformat() for c in upcoming[:6]],
        }


class NextCollectionSensor(CollecteEntity, SensorEntity):
    """Prochaine collecte, tous bacs confondus (« Bac Gris (OMR) », ou plusieurs)."""

    _attr_icon = "mdi:delete-clock"
    _attr_name = "Prochaine collecte"

    def __init__(self, coordinator: CollecteCoordinator) -> None:
        super().__init__(coordinator, "prochaine_collecte")

    def _next_day(self) -> list[Collection]:
        upcoming = next_for(self.coordinator.data.collections, dt_util.now())
        if not upcoming:
            return []
        return [c for c in upcoming if c.day == upcoming[0].day]

    @property
    def native_value(self) -> str | None:
        same_day = self._next_day()
        return " + ".join(c.stream for c in same_day) if same_day else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        same_day = self._next_day()
        today = dt_util.now().date()
        if not same_day:
            return {}
        day = same_day[0].day
        return {
            "date": day.isoformat(),
            "jours_restants": (day - today).days,
            "quand": day_text(day, today),
            "bacs": [c.stream for c in same_day],
        }
