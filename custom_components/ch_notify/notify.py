"""Native HA notification entity. Compatible with existing C&H Notify 1.0.0 IDs."""

from __future__ import annotations

from homeassistant.components.notify import NotifyEntity, NotifyEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([CHNotifyEntity(entry)])


class CHNotifyEntity(NotifyEntity):
    _attr_has_entity_name = False
    _attr_icon = "mdi:message-text"
    _attr_supported_features = NotifyEntityFeature.TITLE

    def __init__(self, entry: ConfigEntry) -> None:
        self._runtime = entry.runtime_data
        self.entity_id = "notify.ch_notify_pushplus"
        self._attr_name = "CH Notify PushPlus"
        self._attr_unique_id = f"{DOMAIN}_{entry.entry_id}"  # 1.0.0 preserved

    async def async_send_message(self, message: str, title: str | None = None) -> None:
        await self._runtime.async_send(
            message, title or "Home Assistant", "HA 通知动作"
        )
