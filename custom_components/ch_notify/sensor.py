"""Status sensor: API accepted, not actual WeChat delivery confirmation."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([CHNotifyStatus(entry)])


class CHNotifyStatus(SensorEntity):
    _attr_has_entity_name = False
    _attr_should_poll = False
    _attr_icon = "mdi:information-outline"

    def __init__(self, entry: ConfigEntry) -> None:
        self._runtime = entry.runtime_data
        self.entity_id = "sensor.ch_notify_pushplus_fa_song_zhuang_tai"
        self._attr_unique_id = f"{DOMAIN}_{entry.entry_id}_status"
        self._attr_name = "CH Notify PushPlus 发送状态"

    @property
    def native_value(self) -> str:
        return self._runtime.status

    @property
    def extra_state_attributes(self) -> dict:
        runtime = self._runtime
        return {
            "来源": runtime.last_source,
            "上次请求时间": runtime.last_attempt.isoformat()
            if runtime.last_attempt
            else None,
            "上次接口接收时间": runtime.last_success.isoformat()
            if runtime.last_success
            else None,
            "说明": "接口已接收并不保证微信实际送达",
        }

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, self._runtime.signal, self.async_write_ha_state
            )
        )
