from homeassistant.helpers import device_registry as dr, entity_registry as er

from tests.test_integration import _setup


async def test_device_created(hass, aioclient_mock, login_response, kilns_view):
    entry = await _setup(hass, aioclient_mock, login_response, kilns_view)
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    ents = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    print("DEVICES", [(d.name, d.identifiers) for d in devices])
    print("ENTITY DEVICE IDS", {e.device_id for e in ents})
    assert len(devices) == 1
    assert devices[0].name == "Serena"
    assert all(e.device_id == devices[0].id for e in ents)
