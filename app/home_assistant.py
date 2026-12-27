"""Generate Home Assistant MQTT discovery and a dashboard for a selected sensor."""

import json

from app.telemetry import availability_topic, topic_for


METRICS = (
    ("temperature", "Температур", "temperature_c", "°C"),
    ("humidity", "Чийгшил", "humidity_percent", "%"),
)


def entity_id(sensor, metric):
    return "sensor.jarvis_" + sensor.replace("-", "_") + "_" + metric


def value_template(field, expire_after):
    return (
        "{% set observed = as_timestamp(value_json.observed_at | default(none), none) %}"
        "{% set age = as_timestamp(now()) - observed if observed is not none else none %}"
        "{{ value_json." + field + " if age is not none and -5 <= age < " + str(expire_after) + " else none }}"
    )


def discovery(sensor, name, expire_after):
    state = topic_for(sensor)
    device = {"identifiers": [f"jarvis_sensor_{sensor}"], "name": name, "manufacturer": "JARVIS"}
    for metric, label, field, unit in METRICS:
        yield {
            "topic": f"homeassistant/sensor/jarvis_{sensor}/{metric}/config",
            "config": {
                "name": label,
                "device": device,
                "unique_id": f"jarvis_{sensor}_{metric}",
                "default_entity_id": entity_id(sensor, metric),
                "device_class": metric,
                "state_class": "measurement",
                "unit_of_measurement": unit,
                "state_topic": state,
                "value_template": value_template(field, expire_after),
                "availability_topic": availability_topic(sensor),
                "availability_template": "{{ 'online' if value_json is mapping and value_json.get('status') == 'online' else 'offline' }}",
                "payload_available": "online",
                "payload_not_available": "offline",
                "expire_after": expire_after,
                "qos": 1,
            },
        }


def dashboard(sensor, name):
    heading = json.dumps(name, ensure_ascii=False)
    lines = [
        "title: JARVIS",
        "views:",
        f"  - title: {heading}",
        "    path: jarvis-sensor",
        "    cards:",
        "      - type: entities",
        f"        title: {heading}",
        "        entities:",
    ]
    for metric, label, _, _ in METRICS:
        lines.append(f"          - entity: {entity_id(sensor, metric)}")
        lines.append(f"            name: {label}")
    return "\n".join(lines)
