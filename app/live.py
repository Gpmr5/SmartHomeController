"""Read SHT31 data, report availability, and track the age of MQTT readings."""

from time import monotonic, sleep

from app.mqtt_session import BrokerError, session
from app.sht31 import SensorError, read_sht31
from app.telemetry import TelemetryError, availability, freshness, sample, utc_now


def broker_event(status, error=None):
    event = {"event": "broker", "status": status, "reported_at": utc_now()}
    if error is not None:
        event["error"] = str(error)
    return event


def publish_sensor(mqtt, args, show, *, read=read_sht31):
    try:
        temperature, humidity = read(args.bus, args.address)
        reading = sample(args.sensor, temperature, humidity, simulated=False)
    except (SensorError, TelemetryError) as error:
        reason = error.code if isinstance(error, SensorError) else "invalid_reading"
        state = availability(args.sensor, "sensor_unavailable", reason)
        show({"event": "availability", **state, "error": str(error)})
        mqtt.publish_availability(state)
        return False
    topic = mqtt.publish(reading)
    mqtt.publish_availability(availability(args.sensor, "online"))
    show({"event": "measurement", "status": "published", "topic": topic, "sample": reading})
    return True


def run_sensor(args, show):
    remaining = args.count
    failed = False
    will = availability(args.sensor, "publisher_offline", "connection_lost", will=True)

    while remaining is None or remaining > 0:
        connected = False
        last_online = False
        try:
            with session(args.port, args.timeout, will=will, host=args.host, ca_file=args.ca_file) as mqtt:
                connected = True
                show(broker_event("connected"))
                try:
                    while remaining is None or remaining > 0:
                        started = monotonic()
                        if remaining is not None:
                            remaining -= 1
                        last_online = publish_sensor(mqtt, args, show)
                        failed |= not last_online
                        if remaining is None or remaining > 0:
                            mqtt.keep_alive(started + args.interval)
                except KeyboardInterrupt:
                    if last_online:
                        try:
                            mqtt.publish_availability(availability(args.sensor, "publisher_offline", "publisher_stopped"))
                        except BrokerError:
                            pass
                    raise
                if last_online:
                    mqtt.publish_availability(availability(args.sensor, "publisher_offline", "publisher_stopped"))
        except BrokerError as error:
            failed = True
            show(broker_event("broker_disconnected" if connected else "broker_unavailable", error))
            if remaining is not None and not connected:
                remaining -= 1
            if remaining is None or remaining > 0:
                sleep(args.interval)
    return int(failed)


def watch(args, show, warn):
    connected = False
    try:
        with session(args.port, args.timeout, host=args.host, ca_file=args.ca_file) as mqtt:
            connected = True
            show(broker_event("connected"))
            queue = mqtt.incoming(args.sensor, warn, with_availability=True)
            started = monotonic()
            deadline = started + args.duration if args.duration is not None else float("inf")
            latest = None
            previous = None
            while monotonic() < deadline:
                while queue:
                    record = queue.popleft()
                    if "availability" in record:
                        show({"event": "availability", **record})
                    else:
                        latest = record["sample"]
                        health = freshness(latest, args.stale_after)
                        previous = health["freshness"]
                        show({"event": "measurement", **record, **health})
                if latest:
                    health = freshness(latest, args.stale_after)
                    if health["freshness"] != previous:
                        previous = health["freshness"]
                        show({"event": "freshness", "sensor_id": args.sensor, "observed_at": latest["observed_at"],
                              "reported_at": utc_now(), **health})
                elif previous is None and monotonic() - started >= args.stale_after:
                    previous = "measurement_missing"
                    show({"event": "freshness", "sensor_id": args.sensor, "freshness": previous,
                          "reported_at": utc_now()})
                remaining = deadline - monotonic()
                if remaining > 0:
                    mqtt.pump(min(.25, remaining))
    except BrokerError as error:
        show(broker_event("broker_disconnected" if connected else "broker_unavailable", error))
        return 1
    return 0
