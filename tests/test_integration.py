"""End-to-end tests: real captured kiln data -> HA entities and events."""
from datetime import timedelta

from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_system import US_CUSTOMARY_SYSTEM
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry, async_capture_events, async_fire_time_changed,
)

from custom_components.kilnlink.const import CLAIM_API, DEFAULT_SCAN_INTERVAL, DOMAIN, KILN_API

ENTRY = {CONF_EMAIL: "kiln@example.com", CONF_PASSWORD: "pw"}


async def _setup(hass, aioclient_mock, login_response, kilns_view):
    aioclient_mock.post(CLAIM_API + "/users/login", json=login_response)
    aioclient_mock.post(KILN_API + "/kilns/view", json=kilns_view)
    entry = MockConfigEntry(domain=DOMAIN, data=ENTRY, unique_id="kiln@example.com")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_entities_from_real_data(hass: HomeAssistant, aioclient_mock, login_response, kilns_view):
    hass.config.units = US_CUSTOMARY_SYSTEM
    await _setup(hass, aioclient_mock, login_response, kilns_view)

    assert float(hass.states.get("sensor.serena_temperature").state) == 71
    assert hass.states.get("sensor.serena_mode").state == "Delay Start"
    assert hass.states.get("sensor.serena_step").state == "Ramp 1 of 6"
    assert hass.states.get("sensor.serena_program").state == "Cone 03 Medium"
    prog = hass.states.get("sensor.serena_program").attributes
    assert prog["cone"] == "Cone 03"
    assert prog["steps_f"][-1]["target_f"] == 1987
    assert hass.states.get("sensor.serena_delay_start").state == "11:31"
    assert hass.states.get("sensor.serena_total_firings").state == "42"
    assert hass.states.get("binary_sensor.serena_firing").state == "off"
    assert hass.states.get("binary_sensor.serena_delay_start_active").state == "on"
    assert hass.states.get("binary_sensor.serena_alarm").state == "off"
    assert hass.states.get("binary_sensor.serena_error").state == "off"
    # Single-zone kiln: no zone 2/3 sensors.
    assert hass.states.get("sensor.serena_temperature_zone_2") is None
    # Login headers: the kiln API call carried the token.
    view_calls = [c for c in aioclient_mock.mock_calls if str(c[1]).endswith("/kilns/view")]
    assert view_calls and view_calls[0][3]["x-access-token"] == "test-token"


async def test_metric_conversion(hass: HomeAssistant, aioclient_mock, login_response, kilns_view):
    # Default test config is metric: 71°F should show as ~22°C.
    await _setup(hass, aioclient_mock, login_response, kilns_view)
    state = hass.states.get("sensor.serena_temperature")
    assert state.attributes["unit_of_measurement"] == "°C"
    assert round(float(state.state)) == 22


async def test_power_up_zero_reading_is_unknown(hass: HomeAssistant, aioclient_mock, login_response, kilns_view):
    # The kiln reports t1 = 0°F for one update while it powers up; that isn't a real temperature.
    kiln = kilns_view["kilns"][0]
    kiln["status"]["t1"] = 0
    await _setup(hass, aioclient_mock, login_response, kilns_view)
    assert hass.states.get("sensor.serena_temperature").state == "unknown"
    # Not firing: the kiln sends set_pt = 0, meaning no target yet.
    assert hass.states.get("sensor.serena_set_point").state == "unknown"


async def test_firing_lifecycle_events(hass: HomeAssistant, aioclient_mock, login_response, kilns_view):
    kiln = kilns_view["kilns"][0]
    kiln["status"]["mode"] = "Firing"
    kiln["latest_firing"]["ended"] = False
    kiln["status"]["t1"] = 1500
    await _setup(hass, aioclient_mock, login_response, kilns_view)
    assert hass.states.get("binary_sensor.serena_firing").state == "on"

    mode_events = async_capture_events(hass, "kilnlink_mode_changed")
    end_events = async_capture_events(hass, "kilnlink_firing_ended")

    kiln["status"]["mode"] = "Complete"
    kiln["latest_firing"]["ended"] = True
    kiln["status"]["firing"]["max_temp"] = 1990
    aioclient_mock.clear_requests()
    aioclient_mock.post(KILN_API + "/kilns/view", json=kilns_view)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=DEFAULT_SCAN_INTERVAL + 1))
    await hass.async_block_till_done()

    assert hass.states.get("binary_sensor.serena_firing").state == "off"
    assert [e.data["to_mode"] for e in mode_events] == ["Complete"]
    assert len(end_events) == 1
    assert end_events[0].data["name"] == "Serena"
    assert end_events[0].data["max_temp_f"] == 1990


async def test_relogin_on_expired_token(hass: HomeAssistant, aioclient_mock, login_response, kilns_view):
    await _setup(hass, aioclient_mock, login_response, kilns_view)
    aioclient_mock.clear_requests()
    calls = {"n": 0}

    async def view(method, url, data):
        from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMockResponse
        calls["n"] += 1
        if calls["n"] == 1:
            return AiohttpClientMockResponse(method, url, status=400, json={"success": False, "message": "Invalid authentication"})
        return AiohttpClientMockResponse(method, url, json=kilns_view)

    aioclient_mock.post(CLAIM_API + "/users/login", json=login_response)
    aioclient_mock.post(KILN_API + "/kilns/view", side_effect=view)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=DEFAULT_SCAN_INTERVAL + 1))
    await hass.async_block_till_done()
    assert calls["n"] == 2
    assert any(str(c[1]).endswith("/users/login") for c in aioclient_mock.mock_calls)
    assert hass.states.get("sensor.serena_temperature").state != "unavailable"


async def test_config_flow_bad_password(hass: HomeAssistant, aioclient_mock):
    aioclient_mock.post(CLAIM_API + "/users/login", status=401, json={"message": "bad"})
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], ENTRY)
    assert result["errors"] == {"base": "invalid_auth"}


async def test_config_flow_success(hass: HomeAssistant, aioclient_mock, login_response, kilns_view):
    aioclient_mock.post(CLAIM_API + "/users/login", json=login_response)
    aioclient_mock.post(KILN_API + "/kilns/view", json=kilns_view)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], ENTRY)
    assert result["type"] == "create_entry"
    assert result["data"][CONF_EMAIL] == "kiln@example.com"
