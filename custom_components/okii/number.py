"""Number 实体，配置每只手表的主动定位间隔。"""
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import (
    MAX_LOCATION_REFRESH_INTERVAL,
    MIN_LOCATION_REFRESH_INTERVAL,
    OkiiCoordinator,
)
from .const import CONF_LOCATION_REFRESH_INTERVAL, DOMAIN


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: OkiiCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([OkiiLocationRefreshInterval(coordinator)])


class OkiiLocationRefreshInterval(NumberEntity):
    """设备的主动定位间隔。"""

    _attr_has_entity_name = True
    _attr_name = "主动定位间隔"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_device_class = NumberDeviceClass.DURATION
    _attr_mode = NumberMode.BOX
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS
    _attr_native_min_value = MIN_LOCATION_REFRESH_INTERVAL
    _attr_native_max_value = MAX_LOCATION_REFRESH_INTERVAL
    _attr_native_step = 1

    def __init__(self, coordinator: OkiiCoordinator) -> None:
        self.coordinator = coordinator
        self._attr_unique_id = f"{DOMAIN}_{coordinator.serial}_location_refresh_interval"

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(**self.coordinator.device_info)

    @property
    def native_value(self) -> int:
        return self.coordinator.location_refresh_interval

    async def async_set_native_value(self, value: float) -> None:
        if not self.native_min_value <= value <= self.native_max_value or value % 1:
            raise HomeAssistantError(
                f"主动定位间隔必须为 {self.native_min_value} 到 {self.native_max_value} 之间的整数秒"
            )
        entry = self.coordinator.entry
        options = {**entry.options, CONF_LOCATION_REFRESH_INTERVAL: int(value)}
        if self.hass.config_entries.async_update_entry(entry, options=options):
            self.coordinator.async_schedule_location_refresh()
            self.async_write_ha_state()
