"""针对 fork 修复项的离线回归测试（不依赖完整 Home Assistant 运行时）。"""
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import asyncio
import json
import py_compile
import sys
import types
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "okii"


def _mod(name: str, **attrs) -> types.ModuleType:
    module = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(module, key, value)
    sys.modules[name] = module
    return module


def _install_stubs() -> None:
    """用最小 stub 隔离 HA / cryptography，便于在无 HA 环境运行核心逻辑测试。"""
    if "homeassistant.core" in sys.modules:
        return

    class _HomeAssistantError(Exception):
        pass

    class _ConfigEntryNotReady(_HomeAssistantError):
        pass

    class _DataUpdateCoordinator:
        def __init__(self, hass, logger, config_entry=None, name=None, update_interval=None):
            self.hass = hass
            self.data = None

    _mod("aiohttp", ClientSession=type("ClientSession", (), {}))
    for name in (
        "cryptography",
        "cryptography.hazmat",
        "cryptography.hazmat.primitives",
        "cryptography.hazmat.primitives.ciphers.algorithms",
        "cryptography.hazmat.primitives.ciphers.modes",
        "cryptography.hazmat.primitives.asymmetric",
    ):
        _mod(name)
    _mod(
        "cryptography.hazmat.primitives.ciphers",
        Cipher=object,
        algorithms=sys.modules["cryptography.hazmat.primitives.ciphers.algorithms"],
        modes=sys.modules["cryptography.hazmat.primitives.ciphers.modes"],
    )
    _mod("cryptography.hazmat.primitives.padding", PKCS7=lambda bits: None)
    _mod("cryptography.hazmat.primitives.asymmetric.padding", PKCS1v15=lambda: None)
    _mod("cryptography.hazmat.primitives.serialization", load_der_public_key=lambda data: None)

    _mod("homeassistant")
    _mod(
        "homeassistant.config_entries",
        ConfigEntry=type("ConfigEntry", (), {}),
        ConfigFlow=type("ConfigFlow", (), {}),
        OptionsFlowWithReload=type("OptionsFlowWithReload", (), {}),
    )
    _mod(
        "homeassistant.core",
        HomeAssistant=type("HomeAssistant", (), {}),
        ServiceCall=type("ServiceCall", (), {}),
        CALLBACK_TYPE=object,
        callback=lambda func: func,
    )
    _mod(
        "homeassistant.exceptions",
        ConfigEntryNotReady=_ConfigEntryNotReady,
        HomeAssistantError=_HomeAssistantError,
    )
    _mod("homeassistant.helpers")
    _mod("homeassistant.helpers.aiohttp_client", async_get_clientsession=lambda hass: None)
    _mod("homeassistant.helpers.device_registry", async_get=lambda hass: None)
    _mod("homeassistant.helpers.entity_registry", async_get=lambda hass: None)
    _mod(
        "homeassistant.helpers.event",
        async_track_time_interval=lambda *args, **kwargs: lambda: None,
    )
    _mod(
        "homeassistant.helpers.update_coordinator",
        DataUpdateCoordinator=_DataUpdateCoordinator,
        CoordinatorEntity=type("CoordinatorEntity", (), {}),
        UpdateFailed=type("UpdateFailed", (Exception,), {}),
    )
    _mod("homeassistant.util", slugify=lambda value: "".join(
        c if c.isalnum() else "_" for c in str(value).lower()
    ).strip("_"))
    _mod("voluptuous", Schema=lambda x: x, Required=lambda x, **k: x, Optional=lambda x, **k: x,
         Coerce=lambda x: x, Range=lambda **k: None, All=lambda *x: None)


_install_stubs()
sys.path.insert(0, str(ROOT))
from custom_components import okii  # noqa: E402


class TestPackaging(unittest.TestCase):
    def test_all_python_files_compile_and_have_spdx(self):
        files = sorted(COMPONENT.rglob("*.py")) + sorted((ROOT / "tests").glob("*.py"))
        self.assertGreaterEqual(len(files), 8)
        for path in files:
            py_compile.compile(str(path), doraise=True)
            self.assertIn(
                "# SPDX-License-Identifier: AGPL-3.0-only",
                path.read_text(encoding="utf-8"),
                path.name,
            )

    def test_hacs_and_translations(self):
        manifest = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))
        hacs = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))
        strings = json.loads((COMPONENT / "strings.json").read_text(encoding="utf-8"))
        en = json.loads((COMPONENT / "translations" / "en.json").read_text(encoding="utf-8"))
        zh = json.loads((COMPONENT / "translations" / "zh.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["version"], "0.1.4")
        self.assertEqual(manifest["codeowners"], ["@MF-142"])
        self.assertIn("MF-142/ha-okii", manifest["documentation"])
        self.assertEqual(hacs["name"], manifest["name"])
        self.assertEqual(strings, en)
        self.assertEqual(set(zh["config"]["step"]), set(en["config"]["step"]))
        self.assertIn("refresh", zh["services"])

    def test_platforms_use_serial_unique_id(self):
        platforms = ("device_tracker.py", "sensor.py", "binary_sensor.py", "button.py", "number.py")
        for name in platforms:
            path = COMPONENT / name
            source = path.read_text(encoding="utf-8")
            self.assertNotIn("CONF_WATCH_ID", source, path.name)
            if "unique_id" in source:
                self.assertIn("coordinator.serial", source, path.name)


class TestFixes(unittest.TestCase):
    def test_clamp_location_refresh_interval(self):
        self.assertEqual(okii.clamp_location_refresh_interval(1), 60)
        self.assertEqual(okii.clamp_location_refresh_interval(1200), 1200)
        self.assertEqual(okii.clamp_location_refresh_interval(999999), 86400)
        self.assertEqual(okii.clamp_location_refresh_interval("bad"), 1200)

    def test_merge_location_keeps_newer_cache_when_missing_or_older(self):
        now = datetime(2026, 12, 26, 10, 0, tzinfo=timezone.utc)
        cached = {
            "latitude": 30.5, "longitude": 114.3, "gps_accuracy": 20,
            "position_time": now, "wifi_aps": [], "wifi_ap_count": 0,
        }
        missing = {"latitude": None, "longitude": None, "gps_accuracy": None,
                   "position_time": None, "wifi_aps": [], "wifi_ap_count": 0}
        merged = okii.merge_location_data(cached, missing)
        self.assertEqual(merged["latitude"], 30.5)
        self.assertEqual(merged["position_time"], now)

        older = {**missing, "latitude": 1.0, "longitude": 2.0,
                 "position_time": now - timedelta(minutes=5)}
        merged = okii.merge_location_data(cached, older)
        self.assertEqual(merged["latitude"], 30.5)

        newer = {**missing, "latitude": 31.0, "longitude": 115.0,
                 "position_time": now + timedelta(minutes=1)}
        merged = okii.merge_location_data(cached, newer)
        self.assertEqual(merged["latitude"], 31.0)

    def test_unique_id_migration(self):
        entry_id = "01ABC"
        watch_id = "W123456789"
        serial = "ABC12DEF3GH"
        old_ids = {
            f"okii_{watch_id}",
            f"okii_{watch_id}_battery",
            f"okii_{watch_id}_motion",
            f"okii_{entry_id}_location_refresh_interval",
            "okii_custom_user_entity",
        }
        migrations = okii.build_unique_id_migrations(entry_id, watch_id, serial, old_ids)
        self.assertEqual(migrations[f"okii_{watch_id}_battery"], f"okii_{serial}_battery")
        self.assertEqual(migrations[f"okii_{watch_id}"], f"okii_{serial}")
        self.assertEqual(
            migrations[f"okii_{entry_id}_location_refresh_interval"],
            f"okii_{serial}_location_refresh_interval",
        )
        self.assertNotIn("okii_custom_user_entity", migrations)

    def test_shared_session_reused(self):
        shared = object()
        api = okii.OkiiApi({}, session=shared)
        seen = []

        async def run():
            async with api._session() as session:
                seen.append(session)

        asyncio.run(run())
        self.assertEqual(seen, [shared])

    def test_watch_info_requires_serial(self):
        class _FailingApi:
            async def async_get_watch_info(self):
                return {"code": "000001", "data": {"serial": "", "name": "测试"}}

        class _Entry:
            entry_id = "01ABC"
            data = {okii.CONF_WATCH_ID: "W1"}
            options = {}

        coordinator = okii.OkiiCoordinator.__new__(okii.OkiiCoordinator)
        coordinator.entry = _Entry()
        coordinator.api = _FailingApi()
        coordinator.watch_info = {}
        coordinator.serial = None
        coordinator.device_info = {}
        with self.assertRaises(okii.ConfigEntryNotReady):
            asyncio.run(coordinator.async_load_device_info())
        self.assertIsNone(coordinator.serial)

    def test_refresh_service_targets_all_and_single(self):
        class _Coord:
            def __init__(self, entry_id, serial):
                self.entry = types.SimpleNamespace(entry_id=entry_id)
                self.serial = serial
                self.refreshed = 0

            async def async_request_refresh(self):
                self.refreshed += 1

        a = _Coord("e1", "SER1")
        b = _Coord("e2", "SER2")
        hass = types.SimpleNamespace(
            data={okii.DOMAIN: {"e1": a, "e2": b}},
            services=types.SimpleNamespace(),
        )
        asyncio.run(okii._async_handle_refresh(hass, types.SimpleNamespace(data={})))
        self.assertEqual((a.refreshed, b.refreshed), (1, 1))
        asyncio.run(okii._async_handle_refresh(hass, types.SimpleNamespace(data={"entry_id": "e1"})))
        self.assertEqual((a.refreshed, b.refreshed), (2, 1))


if __name__ == "__main__":
    unittest.main()
