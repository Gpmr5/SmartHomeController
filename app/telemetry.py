"""A versioned MQTT payload for a simulated temperature and humidity sensor."""

from datetime import datetime, timedelta, timezone
import json
from math import isfinite
import re


PREFIX = "jarvis/sensors"
SENSOR = re.compile(r"[a-z0-9][a-z0-9_-]{0,31}")
FIELDS = {"schema", "sensor_id", "observed_at", "temperature_c", "humidity_percent", "simulated"}


class TelemetryError(ValueError):
    pass


def sensor_id(value):
    if not isinstance(value, str) or not SENSOR.fullmatch(value):
        raise TelemetryError("Мэдрэгчийн ID нь 1–32 жижиг латин үсэг, тоо, зураас эсвэл доогуур зураастай байна.")
    return value


def topic_for(value):
    return f"{PREFIX}/{sensor_id(value)}/state"


def validate(payload, topic):
    if not isinstance(payload, dict) or payload.keys() != FIELDS:
        raise TelemetryError("Мэдрэгчийн JSON бүтэц буруу байна.")
    if type(payload["schema"]) is not int or payload["schema"] != 1:
        raise TelemetryError("Мэдрэгчийн өгөгдлийн хувилбар танигдсангүй.")
    if topic_for(payload["sensor_id"]) != topic:
        raise TelemetryError("Мэдрэгчийн ID MQTT topic-той таарсангүй.")
    if type(payload["simulated"]) is not bool:
        raise TelemetryError("simulated талбар boolean байна.")
    for field, low, high in (("temperature_c", -50, 125), ("humidity_percent", 0, 100)):
        value = payload[field]
        if type(value) not in {int, float} or not low <= value <= high or not isfinite(value):
            raise TelemetryError(f"{field} утга {low}–{high} байна.")
    try:
        observed = datetime.fromisoformat(payload["observed_at"])
        if observed.utcoffset() != timedelta(0):
            raise ValueError
    except (TypeError, ValueError) as error:
        raise TelemetryError("Мэдрэгчийн хугацааг ISO 8601 UTC хэлбэрээр өгнө үү.") from error
    return payload


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def sample(sensor, temperature, humidity, *, simulated=True):
    payload = {
        "schema": 1, "sensor_id": sensor,
        "observed_at": utc_now(), "temperature_c": temperature,
        "humidity_percent": humidity, "simulated": simulated,
    }
    return validate(payload, topic_for(sensor))


def decode(raw, topic):
    if len(raw) > 4096:
        raise TelemetryError("Мэдрэгчийн өгөгдөл 4096 байтаас их байна.")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeError, ValueError, RecursionError) as error:
        raise TelemetryError("Мэдрэгчийн өгөгдөл UTF-8 JSON байна.") from error
    return validate(payload, topic)


AVAILABILITY = {"online", "sensor_unavailable", "publisher_offline"}


def availability_topic(sensor):
    return f"{PREFIX}/{sensor_id(sensor)}/availability"


def availability(sensor, status, reason=None, *, will=False):
    if status not in AVAILABILITY:
        raise TelemetryError("Мэдрэгчийн төлөв буруу байна.")
    return {
        "schema": 1, "sensor_id": sensor_id(sensor), "status": status,
        "reason": reason, "reported_at": None if will else utc_now(),
    }


def decode_availability(raw, topic):
    try:
        if len(raw) > 4096:
            raise ValueError
        payload = json.loads(raw.decode("utf-8"))
        if (not isinstance(payload, dict)
                or payload.keys() != {"schema", "sensor_id", "status", "reason", "reported_at"}
                or type(payload["schema"]) is not int or payload["schema"] != 1
                or availability_topic(payload["sensor_id"]) != topic
                or payload["status"] not in AVAILABILITY
                or (payload["reason"] is not None and not isinstance(payload["reason"], str))):
            raise ValueError
        reported = payload["reported_at"]
        if reported is None:
            if payload["status"] != "publisher_offline":
                raise ValueError
        elif datetime.fromisoformat(reported).utcoffset() != timedelta(0):
            raise ValueError
    except (ValueError, TypeError, RecursionError) as error:
        raise TelemetryError("Мэдрэгчийн холболтын төлөв танигдсангүй.") from error
    return payload


def freshness(payload, stale_after, *, now=None):
    current = now if now is not None else datetime.now(timezone.utc)
    elapsed = (current - datetime.fromisoformat(payload["observed_at"])).total_seconds()
    if elapsed < -5:
        state = "clock_skew"
    elif elapsed >= stale_after:
        state = "stale"
    else:
        state = "fresh"
    return {"age_seconds": round(max(0, elapsed), 3), "freshness": state}
