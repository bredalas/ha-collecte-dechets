"""« Poubelles à sortir » : allumé la veille (dès l'heure choisie) et le matin même."""
from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import CollecteConfigEntry
from .coordinator import CollecteCoordinator, day_text, to_put_out
from .entity import CollecteEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: CollecteConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([PutOutSensor(entry.runtime_data)])


class PutOutSensor(CollecteEntity, BinarySensorEntity):
    _attr_name = "Poubelles à sortir"

    def __init__(self, coordinator: CollecteCoordinator) -> None:
        super().__init__(coordinator, "a_sortir")

    def _state(self):
        return to_put_out(self.coordinator.data.collections, dt_util.now(), self.coordinator.evening_hour)

    @property
    def is_on(self) -> bool:
        return bool(self._state()[1])

    @property
    def icon(self) -> str:
        return "mdi:delete-alert" if self.is_on else "mdi:delete-outline"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        day, items = self._state()
        if not items:
            return {"bacs": [], "message": None}
        names = [c.stream for c in items]
        when = day_text(day, dt_util.now().date())
        message = f"{' et '.join(names)} : collecte {when}"
        remarks = [c.kind for c in items if c.kind]
        if remarks:
            message += f" ({', '.join(remarks)})"
        return {"bacs": names, "date": day.isoformat(), "message": message}
