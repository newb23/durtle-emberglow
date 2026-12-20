"""Binary sensors for Durtle Emberglow."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import EmberglowCoordinator

type Entry = Any


@dataclass(frozen=True, kw_only=True)
class EmberglowBinarySensorDescription(BinarySensorEntityDescription):
    is_on_fn: Callable[[dict[str, Any]], bool]


BINARY_SENSORS: tuple[EmberglowBinarySensorDescription, ...] = (
    EmberglowBinarySensorDescription(
        key="reviews_due",
        name="Durtle Emberglow Reviews due",
        icon="mdi:bell-ring-outline",
        is_on_fn=lambda data: data["summary"].get("reviews_available", 0) > 0,
    ),
    EmberglowBinarySensorDescription(
        key="lessons_available",
        name="Durtle Emberglow Lessons available",
        icon="mdi:school-outline",
        is_on_fn=lambda data: data["summary"].get("lessons_available", 0) > 0,
    ),
    EmberglowBinarySensorDescription(
        key="on_vacation",
        name="Durtle Emberglow On vacation",
        icon="mdi:beach",
        is_on_fn=lambda data: data["user"].get("vacation_started_at") is not None,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: Entry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: EmberglowCoordinator = entry.runtime_data
    async_add_entities(EmberglowBinarySensor(coordinator, desc) for desc in BINARY_SENSORS)


class EmberglowBinarySensor(CoordinatorEntity[EmberglowCoordinator], BinarySensorEntity):
    entity_description: EmberglowBinarySensorDescription
    _attr_has_entity_name = True

    def __init__(
        self, coordinator: EmberglowCoordinator, description: EmberglowBinarySensorDescription
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{DOMAIN}_{description.key}"

    @property
    def is_on(self) -> bool:
        return self.entity_description.is_on_fn(self.coordinator.data or {})
