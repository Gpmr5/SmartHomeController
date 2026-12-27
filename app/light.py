"""MQTT protocol and approval flow for a selected test light."""

from collections import deque
from datetime import datetime, timedelta
import json
from time import monotonic
from uuid import UUID, uuid4

from app.mqtt_session import BrokerError, BrokerTimeout
from app.telemetry import sensor_id, utc_now


STATES = ("on", "off")


class LightTimeout(BrokerTimeout):
    """The matching device response did not arrive before the deadline."""


def topic(light, channel):
    return f"jarvis/lights/{sensor_id(light)}/{channel}"


def decode(message, light, channel):
    if message.retain or len(message.payload) > 4096:
        return None
    try:
        data = json.loads(message.payload.decode("utf-8"))
        if (data["device_id"] != light or type(data["schema"]) is not int or data["schema"] != 1
                or UUID(data["request_id"]).hex != data["request_id"]):
            return None
        if channel == "set" and (data["state"] not in STATES or data["expected_state"] not in STATES):
            return None
        if channel == "state" and (
            data["state"] not in STATES or data["status"] not in ("observed", "applied", "conflict")
            or datetime.fromisoformat(data["observed_at"]).utcoffset() != timedelta(0)
        ):
            return None
    except (AttributeError, KeyError, TypeError, ValueError, RecursionError):
        return None
    return data


def packet(light, request_id, **fields):
    return {"schema": 1, "device_id": light, "request_id": request_id, **fields}


def exchange(mqtt, light, channel, request_id, **fields):
    response = None
    allowed = ("observed",) if channel == "get" else ("applied", "conflict")
    response_topic = topic(light, "state")

    def receive(_client, _data, message):
        nonlocal response
        if message.topic == response_topic:
            value = decode(message, light, "state")
            if value and value["request_id"] == request_id and value["status"] in allowed and response is None:
                response = value

    mqtt.subscribe([response_topic], receive)
    mqtt.send(topic(light, channel), packet(light, request_id, **fields), retain=False)
    try:
        mqtt.wait(lambda: response is not None, monotonic() + mqtt.timeout,
                  "Төхөөрөмжөөс тохирох төлөвийн хариу ирэх хугацаа дууслаа.")
    except BrokerTimeout as error:
        raise LightTimeout(str(error)) from error
    return response


def light_status(args, connect):
    target = {"device_id": args.device, "device_name": args.name or args.device}
    try:
        with connect() as mqtt:
            current = exchange(mqtt, args.device, "get", uuid4().hex)
    except BrokerError as error:
        return {**target, "status": "state_timeout" if isinstance(error, LightTimeout) else "broker_error",
                "reason": str(error)}
    return {**target, "status": "observed", "current_state": current["state"],
            "observed_at": current["observed_at"]}


def control_light(args, connect, show, approve):
    current = light_status(args, connect)
    target = {"device_id": args.device, "device_name": current["device_name"], "desired_state": args.state}
    if current["status"] != "observed":
        show({**current, **target})
        return 1

    proposal = {
        **target, "proposal_id": uuid4().hex, "current_state": current["current_state"],
        "observed_at": current["observed_at"],
    }
    if current["current_state"] == args.state:
        show({**proposal, "status": "already_in_state"})
        return 0
    show({**proposal, "status": "proposed"})
    if not approve():
        show({**proposal, "status": "cancelled"})
        return 0

    try:
        with connect() as mqtt:
            try:
                result = exchange(mqtt, args.device, "set", proposal["proposal_id"],
                                  state=args.state, expected_state=current["current_state"])
            except BrokerError as error:
                status = "confirmation_timeout" if isinstance(error, LightTimeout) else "mqtt_error"
                show({**proposal, "status": status, "reason": str(error)})
                return 1
    except BrokerError as error:
        show({**proposal, "status": "broker_error", "reason": str(error)})
        return 1

    status = result["status"]
    if status == "applied" and result["state"] != args.state:
        status = "unexpected_state"
    show({**proposal, "status": status, "confirmed_state": result["state"],
          "confirmed_at": result["observed_at"]})
    return int(status != "applied")


def serve_light(mqtt, light, initial_state, show):
    """Run a simulated device implementing live reads and compare-and-set."""
    state = initial_state
    queue = deque()
    processed = {}
    channels = {topic(light, channel): channel for channel in ("get", "set")}

    def receive(_client, _data, message):
        channel = channels.get(message.topic)
        if channel is not None:
            request = decode(message, light, channel)
            if request is not None:
                queue.append((channel, request))

    mqtt.subscribe(channels, receive)
    show({"status": "ready", "device_id": light, "state": state, "simulated": True})
    while True:
        mqtt.pump(.25)
        while queue:
            channel, request = queue.popleft()
            request_id = request["request_id"]
            if channel == "get":
                response = packet(light, request_id, state=state, observed_at=utc_now(), status="observed")
            elif request_id in processed:
                response = processed[request_id]
            else:
                status = "conflict"
                if request["expected_state"] == state:
                    state = request["state"]
                    status = "applied"
                response = packet(light, request_id, state=state, observed_at=utc_now(), status=status)
                if len(processed) == 128:
                    del processed[next(iter(processed))]
                processed[request_id] = response
                show(response)
            mqtt.send(topic(light, "state"), response, retain=False)
