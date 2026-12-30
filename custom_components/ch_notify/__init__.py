from homeassistant.const import Platform
from homeassistant.components import frontend
from homeassistant.helpers.storage import Store
from homeassistant.exceptions import ConfigEntryError
from .center import KEY, install, show_panel

PLATFORMS = [Platform.NOTIFY, Platform.SENSOR]


async def async_setup(hass, config):
    await install(hass)
    return True


async def async_setup_entry(hass, entry):
    if not entry.data.get("center"):
        raise ConfigEntryError("仅支持全新安装。请备份后删除旧条目再添加。")
    hub = hass.data[KEY]
    await hub.load()
    entry.runtime_data = hub
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    try:
        hub.running = True
        hub.subscribe()
        await show_panel(hass)
    except Exception:
        await hub.shutdown()
        await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
        raise
    return True


async def async_unload_entry(hass, entry):
    hub = entry.runtime_data
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    frontend.async_remove_panel(hass, "ch-notify")
    await hub.shutdown()
    return True


async def async_remove_entry(hass, entry):
    if entry.data.get("center"):
        hub = hass.data.get(KEY)
        if hub:
            await hub.store.async_remove()
            hub.data = {}
        else:
            await Store(hass, 1, KEY, private=True).async_remove()
