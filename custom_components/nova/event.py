"""Nova's camera events: one event entity for each place a camera watches.

A place gets its entity the first time a camera there sees something, and
keeps it from then on. camera_semantic decides what counts as an event.
"""
from __future__ import annotations

from homeassistant.components.event import EventEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .camera_semantic import EVENT_TYPES, SIGNAL_CAMERA_EVENT, event_entities
from .const import DOMAIN


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry,
                            async_add_entities: AddEntitiesCallback) -> None:
    made: dict[str, NovaCameraEvent] = {}

    @callback
    def entity_for(place: str) -> NovaCameraEvent:
        if place not in made:
            made[place] = NovaCameraEvent(entry, place, made)
            async_add_entities([made[place]])
        return made[place]

    @callback
    def seen(place: str, event_type: str, source: str) -> None:
        entity_for(place).seen(event_type, source)

    prefix = _unique_id(entry, "")
    for known in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id):
        if known.unique_id.startswith(prefix):
            entity_for(known.unique_id.removeprefix(prefix))
    entry.async_on_unload(async_dispatcher_connect(hass, SIGNAL_CAMERA_EVENT, seen))


def _unique_id(entry: ConfigEntry, place: str) -> str:
    return f"{entry.entry_id}-camera_event-{place}"


class NovaCameraEvent(EventEntity):
    """What a camera last saw at one place. No resident or confidence: any
    signed-in user can read an entity."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "camera_event"
    _attr_event_types = EVENT_TYPES

    def __init__(self, entry: ConfigEntry, place: str, made: dict) -> None:
        self._place = place
        self._made = made
        self._attr_unique_id = _unique_id(entry, place)
        self._attr_translation_placeholders = {"place": place.replace("_", " ").capitalize()}
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)})
        self._waiting: tuple[str, str] | None = None

    @callback
    def seen(self, event_type: str, source: str) -> None:
        if event_entities.get(self._place) is not self:
            self._waiting = (event_type, source)   # still being added
            return
        self._trigger_event(event_type, {"source": source, "area": self._place})
        self.async_write_ha_state()

    async def async_added_to_hass(self) -> None:
        event_entities[self._place] = self
        if self._waiting:
            waited, self._waiting = self._waiting, None
            self.seen(*waited)

    async def async_removed_from_registry(self) -> None:
        self._made.pop(self._place, None)   # deleted: the next event makes a new one

    async def async_will_remove_from_hass(self) -> None:
        event_entities.pop(self._place, None)
