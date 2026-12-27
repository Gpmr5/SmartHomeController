"""A loopback broker for development and sensor simulation."""

import asyncio
from contextlib import suppress

from app.mqtt_session import BrokerError, HOST


async def serve(port):
    try:
        from amqtt.broker import Broker, BrokerError as StartupError
    except ImportError as error:
        raise BrokerError("aMQTT суулгаагүй байна. requirements.txt-ийг суулгана уу.") from error
    broker = Broker({
        "listeners": {"default": {"type": "tcp", "bind": f"{HOST}:{port}"}},
        "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True}},
    })
    try:
        await broker.start()
    except (OSError, StartupError) as error:
        raise BrokerError(f"Локал MQTT broker ассангүй ({HOST}:{port}).") from error
    # CLI readiness line is written only after the socket is listening.
    print(f"MQTT broker ажиллаж байна · {HOST}:{port}", flush=True)
    try:
        await asyncio.Event().wait()
    finally:
        with suppress(StartupError):
            await broker.shutdown()
