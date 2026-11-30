"""
settings.py - Configuración del gateway leída de variables de entorno / archivo .env
Copia `.env.example` a `.env` en la raíz del proyecto y completa tus claves.
"""
import os
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:          # python-dotenv es opcional
    load_dotenv = None

ROOT = Path(__file__).resolve().parent.parent
if load_dotenv:
    load_dotenv(ROOT / ".env")


def _get(name, default=None, cast=str):
    val = os.getenv(name)
    if val is None or val == "":
        return default
    return cast(val)


# --- Broker MQTT (el mismo que usa el Pico W) ---
MQTT_BROKER = _get("MQTT_BROKER", "broker.hivemq.com")
MQTT_PORT = _get("MQTT_PORT", 1883, int)
MQTT_USER = _get("MQTT_USER")
MQTT_PASSWORD = _get("MQTT_PASSWORD")
MQTT_PREFIX = _get("MQTT_PREFIX", "utp/ds8/g4/reefer")       # sin el device_id
DEFAULT_DEVICE_ID = _get("DEVICE_ID", "REEFER-PA-001")

# --- Base de datos ---
DB_PATH = Path(_get("DB_PATH", str(ROOT / "data" / "reefer.db")))
SQL_DIR = ROOT / "sql"

# --- Nube: adafruit | thingspeak | none ---
CLOUD_PROVIDER = _get("CLOUD_PROVIDER", "adafruit").lower()
CLOUD_INTERVAL_S = _get("CLOUD_INTERVAL_S", 20, int)          # throttling hacia la nube

AIO_USERNAME = _get("AIO_USERNAME")
AIO_KEY = _get("AIO_KEY")
AIO_FEED_PREFIX = _get("AIO_FEED_PREFIX", "reefer")

TS_WRITE_KEY = _get("TS_WRITE_KEY")
TS_TALKBACK_ID = _get("TS_TALKBACK_ID")
TS_TALKBACK_KEY = _get("TS_TALKBACK_KEY")
TS_TALKBACK_POLL_S = _get("TS_TALKBACK_POLL_S", 10, int)

# --- Comandos ---
CMD_TIMEOUT_S = _get("CMD_TIMEOUT_S", 30, int)
LOG_LEVEL = _get("LOG_LEVEL", "INFO")
