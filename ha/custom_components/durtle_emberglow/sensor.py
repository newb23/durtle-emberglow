"""Sensors for Durtle Emberglow."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import EmberglowCoordinator

type Entry = Any  # ConfigEntry[EmberglowCoordinator]


def _parse_ts(value: Any) -> datetime | None:
    """WaniKani timestamps are ISO 8601 strings; HA wants a datetime."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


@dataclass(frozen=True, kw_only=True)
class EmberglowSensorDescription(SensorEntityDescription):
    value_fn: Callable[[dict[str, Any]], Any]


SENSORS: tuple[EmberglowSensorDescription, ...] = (
    EmberglowSensorDescription(
        key="reviews_available",
        name="Durtle Emberglow Reviews available",
        icon="mdi:cards-outline",
        state_class="measurement",
        value_fn=lambda data: data["summary"].get("reviews_available", 0),
    ),
    EmberglowSensorDescription(
        key="lessons_available",
        name="Durtle Emberglow Lessons available",
        icon="mdi:book-open-variant",
        state_class="measurement",
        value_fn=lambda data: data["summary"].get("lessons_available", 0),
    ),
    EmberglowSensorDescription(
        key="next_reviews_at",
        name="Durtle Emberglow Next reviews at",
        icon="mdi:clock-outline",
        device_class="timestamp",
        value_fn=lambda data: _parse_ts(data["summary"].get("next_reviews_at")),
    ),
    EmberglowSensorDescription(
        key="level",
        name="Durtle Emberglow Level",
        icon="mdi:stairs-up",
        state_class="measurement",
        value_fn=lambda data: data["user"].get("level"),
    ),
    EmberglowSensorDescription(
        key="username",
        name="Durtle Emberglow Username",
        icon="mdi:account",
        value_fn=lambda data: data["user"].get("username"),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: Entry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: EmberglowCoordinator = entry.runtime_data
    async_add_entities(EmberglowSensor(coordinator, desc) for desc in SENSORS)


class EmberglowSensor(CoordinatorEntity[EmberglowCoordinator], SensorEntity):
    """A sensor backed by the Emberglow coordinator."""

    entity_description: EmberglowSensorDescription
    _attr_has_entity_name = True

    def __init__(
        self, coordinator: EmberglowCoordinator, description: EmberglowSensorDescription
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{DOMAIN}_{description.key}"

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self.coordinator.data or {})
