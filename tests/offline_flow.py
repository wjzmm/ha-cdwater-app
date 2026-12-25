"""Run inside a disposable Home Assistant Core container with --network none."""
import asyncio
import logging
from pathlib import Path
import shutil
import sys
import tempfile
from datetime import timedelta
from unittest.mock import patch

from homeassistant import bootstrap, core, loader
from homeassistant.helpers import entity_registry as registry


async def test_flow(path):
    sys.path.insert(0, str(path))
    hass = core.HomeAssistant(str(path))
    loader.async_setup(hass)
    hass.config.skip_pip = True
    config = {
        "homeassistant": {"time_zone": "Asia/Shanghai", "country": "CN"},
        "http": {"server_host": ["127.0.0.1"], "server_port": 18123},
    }
    # No multicast interface exists in the offline Docker network. These two
    # onboarding services would try to start Zeroconf on a nonexistent NIC.
    defaults = bootstrap.DEFAULT_INTEGRATIONS - {"analytics", "marketplace"}
    with patch.object(bootstrap, "DEFAULT_INTEGRATIONS", defaults):
        assert await bootstrap.async_from_config_dict(config, hass) is hass
    await hass.async_start()
    try:
        flow = hass.config_entries.flow

        async def start():
            return await flow.async_init("cdwater", context={"source": "user"})

        form = await start()
        assert form["type"] == "form" and form["step_id"] == "user", form["type"]
        invalid = await flow.async_configure(form["flow_id"], {"kh": "abc"})
        assert invalid["errors"].get("kh") == "invalid_kh"
        print("PASS form, invalid input")

        from custom_components.cdwater.api import Bill, CdWaterClient, Snapshot
        from custom_components.cdwater.sensor import SENSORS

        bills = [
            Bill("2025-02", "20250215", 10, 15, 5, 2, 10, 10, 0, 0, 0, "", "paid"),
            Bill("2025-01", "20250115", 9, 10, 1, 2, 2, 2, 0, 0, 0, "", "paid"),
        ]
        data = {"kh": "000000000", "name": "Fixture"}
        fixture = Snapshot(data["kh"], 0, 0, 0, 0, 0, 32, bills)
        with patch.object(CdWaterClient, "async_query", return_value=fixture) as query:
            result = await flow.async_configure(form["flow_id"], data)
            assert result["type"] == "create_entry", result["type"]
            entry = result["result"]
            await hass.async_block_till_done()
            assert entry.state.value == "loaded", entry.state
            assert entry.runtime_data.update_interval == timedelta(hours=24)
            print("PASS configured entry with daily polling")
            entities = registry.async_get(hass)

            def check_sensors():
                states = []
                for sensor in SENSORS:
                    entity_id = entities.async_get_entity_id(
                        "sensor", "cdwater", f"{data['kh']}_{sensor.key}"
                    )
                    state = hass.states.get(entity_id)
                    assert state and state.state == str(sensor.value(fixture)), sensor.key
                    states.append(state)
                assert len(states) == 7
                assert len(states[-1].attributes["bills"]) == 2

            check_sensors()
            print("PASS seven sensor values and two-month history")
            duplicate = await flow.async_configure((await start())["flow_id"], data)
            assert duplicate["type"] == "abort" and duplicate["reason"] == "already_configured"
            options = hass.config_entries.options
            form = await options.async_init(entry.entry_id)
            assert form["type"] == "form"
            saved = await options.async_configure(form["flow_id"], {"scan_interval": 12})
            assert saved["type"] == "create_entry"
            await hass.async_block_till_done()
            assert entry.runtime_data.update_interval == timedelta(hours=12)
            print("PASS interval change")
            assert await hass.config_entries.async_reload(entry.entry_id)
            await hass.async_block_till_done()
            check_sensors()
            assert query.await_count >= 2
            await hass.config_entries.async_remove(entry.entry_id)
            print("PASS duplicate rejection, reload, removal")
    finally:
        await hass.async_stop(force=True)


if __name__ == "__main__":
    logging.basicConfig(level=logging.ERROR)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        target = root / "custom_components" / "cdwater"
        shutil.copytree("/bundle", target)
        # Never use a real internal address or credentials in the offline test.
        (target / "_cdwater_link.py").write_text('HOST = "offline.invalid"\nKEY = "offline"\n')
        asyncio.run(test_flow(root))
