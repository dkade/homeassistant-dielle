"""Shared pytest fixtures: simulator factory and synthetic filemap."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # makes custom_components.dielle importable

# pytest_homeassistant_custom_component redirects the `custom_components`
# namespace to its own testing_config; re-add our integration directory.
try:
    import pytest_homeassistant_custom_component  # noqa: F401
    _HAS_HA_TEST_PLUGIN = True
except ImportError:  # CI / plain dev environments: HA tests are skipped
    _HAS_HA_TEST_PLUGIN = False
else:
    pytest_plugins = "pytest_homeassistant_custom_component"


@pytest.fixture(autouse=True)
def _allow_loopback_sockets(request):
    """The simulator and library tests need loopback sockets; the HA test
    plugin blocks them globally when it is installed."""
    try:
        request.getfixturevalue("socket_enabled")
    except Exception as err:  # noqa: BLE001 - pytest-socket not installed: nothing to unblock
        print(f"socket fixture unavailable ({err}); sockets stay as configured")


custom_components = __import__("custom_components")

if str(ROOT) not in custom_components.__path__:
    custom_components.__path__.append(str(ROOT) + "/custom_components")

from simulator import Simulator, SimulatorConfig


@pytest.fixture
def simulator_factory():
    started = []

    async def _make(config: SimulatorConfig | None = None) -> Simulator:
        sim = Simulator(config=config)
        await sim.start()
        started.append(sim)
        return sim

    yield _make
    # event loop tears down after; servers closed by loop shutdown

    for sim in started:
        if sim._server is not None:
            sim._server.close()


SYNTHETIC_FILEMAP = {
    "_provenance": "synthetic; structure per filemap-schema.md",
    "comunicazione": "2ways",
    "name": "Zefiro 70 (synthetic)",
    "codice_prod": "ZEF70",
    "versione_prod": "1.0",
    "versione_filemap": "42",
    "comandi_log": [
        {"comando": "I30001000000000000", "cod_comando": "80_Stato", "flag_server": True, "descrizione_en": "State"},
        {"comando": "I30002000000000000", "cod_comando": "79_Errore", "flag_server": True, "descrizione_en": "Error"},
        {"comando": "03100005", "cod_comando": "76_Temperatura fumi", "flag_server": True, "unita": "C", "descrizione_en": "Exhaust temperature", "min": 0, "max": 500},
        {"comando": "03100006", "cod_comando": "6_Temperatura ambiente", "flag_server": True, "unita": "C", "descrizione_en": "Room temperature"},
        {"comando": "03999999", "cod_comando": "999_Mistero", "flag_server": True, "descrizione_en": "Unknown thing"},
        {"comando": "04000001", "cod_comando": "123_Sblocco emergenza", "flag_server": True, "descrizione_en": "Emergency unblock"},
        {"comando": "04000002", "cod_comando": "124_Rotazione", "flag_server": False, "descrizione_en": "Not polled"},
    ],
    "comandi_on_off": {"accensione": "J30253000000000001", "spegnimento": "J30254000000000001", "sblocco": "J30255000000000001"},
    "comandi_term_princ": {"comando": "0e02a2", "lett_temperatura": "03100006", "lett_termostato": "12005a", "scritt_termostato": "12005a", "lett_val_min": "0", "lett_val_max": "0"},
    "gest_termostati": [{"cod": "t1", "lett_term": "12005a", "principale": True}],
    "gest_potenze": [{"cod": "p1", "lett_pot": "030e016c", "min": 1, "max": 7}],
    "avanzate": [],
    "comandi_menu": [],
    "lingue_stati": [{"val": 0, "descrizione_en": "OFF"}],
    "codici_errori": [{"cod": 0, "descrizione_en": "No"}],
}


@pytest.fixture
def synthetic_filemap() -> dict:
    return SYNTHETIC_FILEMAP


@pytest.fixture
def synthetic_filemap_json() -> str:
    import json

    return json.dumps(SYNTHETIC_FILEMAP)


@pytest.fixture
def entry_factory():
    """Minimal config-entry stand-in for entity construction tests."""

    class _Entry:
        entry_id = "test_entry"
        data = {"host": "127.0.0.1", "device_id": "testdev"}
        options = {}

    return lambda: _Entry()
