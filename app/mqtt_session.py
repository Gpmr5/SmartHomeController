"""Publish and receive sensor state through a local MQTT broker."""

from collections import deque
from contextlib import contextmanager
import json
import os
from time import monotonic

from app.telemetry import (
    PREFIX, TelemetryError, availability_topic, decode, decode_availability, freshness, topic_for, utc_now,
)


HOST = "127.0.0.1"
QOS = 1


class BrokerError(RuntimeError):
    pass


class BrokerTimeout(BrokerError):
    pass


class Session:
    def __init__(self, mqtt, port, timeout, will=None, *, host=HOST, ca_file=None):
        self.mqtt = mqtt
        self.host = host
        self.port = port
        self.timeout = timeout
        self.accepted = None
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, protocol=mqtt.MQTTv311,
                                  reconnect_on_failure=False)
        self.client.connect_timeout = timeout
        self.client.on_connect = self.on_connect
        username = os.environ.get("JARVIS_MQTT_USERNAME")
        password = os.environ.get("JARVIS_MQTT_PASSWORD")
        if (username is None) != (password is None) or username == "" or password == "":
            raise BrokerError("JARVIS_MQTT_USERNAME, JARVIS_MQTT_PASSWORD-ийг хамтад нь тохируулна уу.")
        if username is not None:
            self.client.username_pw_set(username, password)
        if ca_file is not None:
            try:
                self.client.tls_set(ca_certs=ca_file)
            except (OSError, ValueError) as error:
                raise BrokerError("MQTT TLS-ийн CA файлыг уншиж чадсангүй.") from error
        if will is not None:
            self.client.will_set(availability_topic(will["sensor_id"]), json.dumps(will), qos=QOS, retain=True)

    def on_connect(self, _client, _data, _flags, reason_code, _properties):
        self.accepted = not reason_code.is_failure

    def wait(self, condition, deadline, failure):
        while not condition():
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise BrokerTimeout(failure)
            result = self.client.loop(timeout=min(.25, remaining))
            if result != self.mqtt.MQTT_ERR_SUCCESS and not condition():
                raise BrokerError("MQTT холболт тасарлаа.")

    def connect(self):
        deadline = monotonic() + self.timeout
        try:
            status = self.client.connect(self.host, self.port, keepalive=15)
        except OSError as error:
            raise BrokerError(f"MQTT broker-т холбогдож чадсангүй ({self.host}:{self.port}).") from error
        if status != self.mqtt.MQTT_ERR_SUCCESS:
            raise BrokerError("MQTT холболт үүссэнгүй.")
        self.wait(lambda: self.accepted is not None, deadline, "MQTT broker холболтыг хугацаандаа баталсангүй.")
        if not self.accepted:
            raise BrokerError("MQTT broker холболтын хүсэлтийг буцаалаа.")

    def publish(self, payload):
        return self.send(topic_for(payload["sensor_id"]), payload)

    def publish_availability(self, payload):
        return self.send(availability_topic(payload["sensor_id"]), payload)

    def send(self, topic, payload, *, retain=True):
        message = self.client.publish(topic, json.dumps(payload, separators=(",", ":"), allow_nan=False),
                                      qos=QOS, retain=retain)
        if message.rc != self.mqtt.MQTT_ERR_SUCCESS:
            raise BrokerError("MQTT мессеж илгээж чадсангүй.")
        self.wait(message.is_published, monotonic() + self.timeout, "MQTT broker мессежийг хугацаандаа баталсангүй.")
        return topic

    def pump(self, timeout):
        if self.client.loop(timeout=timeout) != self.mqtt.MQTT_ERR_SUCCESS:
            raise BrokerError("MQTT холболт тасарлаа.")

    def keep_alive(self, deadline):
        while (remaining := deadline - monotonic()) > 0:
            self.pump(min(.25, remaining))

    def subscribe(self, topics, on_message):
        subscribed = None

        def on_subscribe(_client, _data, _mid, reason_codes, _properties):
            nonlocal subscribed
            subscribed = bool(reason_codes) and not any(code.is_failure for code in reason_codes)

        self.client.on_subscribe = on_subscribe
        self.client.on_message = on_message
        code, _ = self.client.subscribe([(topic, QOS) for topic in topics])
        if code != self.mqtt.MQTT_ERR_SUCCESS:
            raise BrokerError("MQTT topic захиалж чадсангүй.")
        self.wait(lambda: subscribed is not None, monotonic() + self.timeout, "MQTT захиалгын хугацаа дууслаа.")
        if not subscribed:
            raise BrokerError("MQTT broker захиалгыг буцаалаа.")

    def incoming(self, sensor, warn, *, with_availability=False):
        topic = topic_for(sensor) if sensor is not None else f"{PREFIX}/+/state"
        queue = deque()
        topics = [topic]
        if with_availability:
            topics.append(availability_topic(sensor))

        def on_message(_client, _data, message):
            envelope = {"topic": message.topic, "qos": message.qos, "retained": bool(message.retain)}
            try:
                if message.topic.endswith("/availability"):
                    payload = decode_availability(message.payload, message.topic)
                    queue.append({**envelope, "availability": payload, "received_at": utc_now()})
                else:
                    queue.append({**envelope, "sample": decode(message.payload, message.topic)})
            except TelemetryError as error:
                warn(str(error))

        self.subscribe(topics, on_message)
        return queue

    def observe(self, sensor, count, warn, stale_after=15):
        queue = self.incoming(sensor, warn)
        deadline = monotonic() + self.timeout
        for _ in range(count):
            self.wait(lambda: bool(queue), deadline, "Мэдрэгчийн өгөгдөл хүлээх хугацаа дууслаа.")
            record = queue.popleft()
            yield {**record, **freshness(record["sample"], stale_after)}


@contextmanager
def session(port, timeout, *, will=None, host=HOST, ca_file=None):
    try:
        from paho.mqtt import client as mqtt
    except ImportError as error:
        raise BrokerError("Paho MQTT суулгаагүй байна. requirements.txt-ийг суулгана уу.") from error

    connected = Session(mqtt, port, timeout, will, host=host, ca_file=ca_file)
    try:
        connected.connect()
        yield connected
    finally:
        connected.client.disconnect()
