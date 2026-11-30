"""Fábrica de adaptadores de nube según CLOUD_PROVIDER."""
from .base import CloudAdapter, NullCloud


def create_cloud(settings):
    provider = settings.CLOUD_PROVIDER
    if provider == "adafruit":
        from .adafruit_io import AdafruitIOCloud
        return AdafruitIOCloud(settings.AIO_USERNAME, settings.AIO_KEY,
                               settings.AIO_FEED_PREFIX, settings.CLOUD_INTERVAL_S)
    if provider == "thingspeak":
        from .thingspeak import ThingSpeakCloud
        return ThingSpeakCloud(settings.TS_WRITE_KEY, settings.TS_TALKBACK_ID,
                               settings.TS_TALKBACK_KEY, settings.CLOUD_INTERVAL_S,
                               settings.TS_TALKBACK_POLL_S)
    if provider in ("none", "", "local"):
        return NullCloud(settings.CLOUD_INTERVAL_S)
    raise ValueError(f"CLOUD_PROVIDER desconocido: {provider} (usa adafruit | thingspeak | none)")


__all__ = ["create_cloud", "CloudAdapter", "NullCloud"]
