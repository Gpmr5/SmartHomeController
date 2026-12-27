"""Run the local broker, simulate a sensor, or observe MQTT sensor state."""

import argparse
import asyncio
from functools import partial
import json
from math import isfinite
import sys
from time import monotonic

from app.broker import serve
from app.home_assistant import dashboard, discovery
from app.light import STATES, control_light, light_status, serve_light
from app.live import run_sensor, watch
from app.mqtt_session import BrokerError, HOST, session
from app.telemetry import TelemetryError, availability, sample, sensor_id


def integer(value, low, high):
    try:
        parsed = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("Бүхэл тоо оруулна уу.") from error
    if not low <= parsed <= high:
        raise argparse.ArgumentTypeError(f"Утга {low}–{high} байна.")
    return parsed


def number(value, low, high):
    try:
        parsed = float(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("Тоо оруулна уу.") from error
    if not isfinite(parsed) or not low <= parsed <= high:
        raise argparse.ArgumentTypeError(f"Утга {low}–{high} байна.")
    return parsed


def sensor(value):
    try:
        return sensor_id(value)
    except TelemetryError as error:
        raise argparse.ArgumentTypeError(str(error)) from error


def address(value):
    if value not in {"0x44", "0x45"}:
        raise argparse.ArgumentTypeError("SHT31-ийн хаяг 0x44 эсвэл 0x45 байна.")
    return int(value, 16)


def device_name(value):
    value = value.strip()
    if not 1 <= len(value) <= 80 or not value.isprintable():
        raise argparse.ArgumentTypeError("Төхөөрөмжийн нэр 1–80 харагдах тэмдэгттэй байна.")
    return value


def show(value):
    print(json.dumps(value, ensure_ascii=False), flush=True)


def warn(message):
    print(f"MQTT өгөгдлийг алгаслаа. {message}", file=sys.stderr, flush=True)


def approve_light():
    print("Команд илгээхийг батлах бол yes гэж бичнэ үү.", file=sys.stderr, flush=True)
    try:
        return input().strip() == "yes"
    except EOFError:
        return False


def main(argv=None):
    parser = argparse.ArgumentParser(description="JARVIS Smart Home Controller")
    commands = parser.add_subparsers(dest="command", required=True)
    broker = commands.add_parser("broker", help="Локал MQTT broker асаах")
    simulator = commands.add_parser("simulate", help="Туршилтын мэдрэгчийн төлөв илгээх")
    monitor = commands.add_parser("monitor", help="Мэдрэгчийн төлөв хүлээж авах")
    device = commands.add_parser("sht31", help="Raspberry Pi I²C-ээс SHT31 мэдрэгч унших")
    watcher = commands.add_parser("watch", help="Нэг мэдрэгчийн өгөгдлийн нас, холболтын төлөвийг ажиглах")
    discover = commands.add_parser("ha-discover", help="Home Assistant-д сонгосон мэдрэгчээ бүртгэх")
    card = commands.add_parser("ha-dashboard", help="Home Assistant dashboard-ийн YAML гаргах")
    light_control = commands.add_parser("light-control", help="Туршилтын гэрлийн өөрчлөлт санал болгож батлуулах")
    light_device = commands.add_parser("light-device", help="MQTT туршилтын гэрэл ажиллуулах")
    light_read = commands.add_parser("light-status", help="Туршилтын гэрлийн төлөв унших")
    for command in (light_control, light_device, light_read):
        command.add_argument("--device", required=True, type=sensor)
    light_control.add_argument("--name", type=device_name)
    light_read.add_argument("--name", type=device_name)
    light_control.add_argument("--state", choices=STATES, required=True)
    light_device.add_argument("--initial-state", choices=STATES, default="off")
    mqtt_commands = (simulator, monitor, device, watcher, discover, light_control, light_device, light_read)
    for command in (discover, card):
        command.add_argument("--sensor", type=sensor, required=True)
        command.add_argument("--name", type=device_name)
    discover.add_argument("--expire-after", type=lambda value: integer(value, 1, 86400), default=30)
    discover.add_argument("--preview", action="store_true", help="Илгээх discovery өгөгдлийг харуулах")
    for command in (broker, *mqtt_commands):
        command.add_argument("--port", type=lambda value: integer(value, 1, 65535), default=1883)
    for command in (simulator, monitor):
        command.add_argument("--count", type=lambda value: integer(value, 1, 1000), default=1)
    for command in mqtt_commands:
        command.add_argument("--timeout", type=lambda value: number(value, .1, 300), default=10)
        command.add_argument("--host", default=HOST, help="MQTT broker-ийн LAN IP эсвэл хостын нэр")
        command.add_argument("--ca-file", help="MQTT TLS-ийн CA гэрчилгээний зам")
    for command in (monitor, watcher):
        command.add_argument("--stale-after", type=lambda value: number(value, .1, 86400), default=15)
    simulator.add_argument("--sensor", type=sensor, default="living_room")
    simulator.add_argument("--temperature", type=lambda value: number(value, -50, 125), default=22.5)
    simulator.add_argument("--humidity", type=lambda value: number(value, 0, 100), default=45.0)
    simulator.add_argument("--interval", type=lambda value: number(value, .1, 3600), default=2)
    monitor.add_argument("--sensor", type=sensor, help="Нэг мэдрэгчийн ID")
    watcher.add_argument("--sensor", type=sensor, required=True)
    watcher.add_argument("--duration", type=lambda value: number(value, .1, 86400))
    device.add_argument("--sensor", type=sensor, default="pi_room")
    device.add_argument("--bus", type=lambda value: integer(value, 0, 255), default=1)
    device.add_argument("--address", type=address, default=0x44)
    device.add_argument("--count", type=lambda value: integer(value, 1, 1000))
    device.add_argument("--interval", type=lambda value: number(value, .1, 3600), default=5)

    args = parser.parse_args(argv)
    try:
        if args.command == "ha-dashboard":
            print(dashboard(args.sensor, args.name or args.sensor))
            return 0
        if args.command == "ha-discover":
            records = list(discovery(args.sensor, args.name or args.sensor, args.expire_after))
            if args.preview:
                show({"entries": records})
            else:
                with session(args.port, args.timeout, host=args.host, ca_file=args.ca_file) as mqtt:
                    for record in records:
                        mqtt.send(record["topic"], record["config"])
                show({"status": "published", "topics": [entry["topic"] for entry in records]})
            return 0
        if args.command == "broker":
            asyncio.run(serve(args.port))
            return 0
        if args.command == "watch":
            return watch(args, show, warn)
        if args.command == "sht31":
            return run_sensor(args, show)
        connect = partial(session, args.port, args.timeout, host=args.host, ca_file=args.ca_file)
        if args.command == "light-status":
            result = light_status(args, connect)
            show(result)
            return int(result["status"] != "observed")
        if args.command == "light-control":
            return control_light(args, connect, show, approve_light)
        with connect() as mqtt:
            if args.command == "light-device":
                serve_light(mqtt, args.device, args.initial_state, show)
            elif args.command == "monitor":
                for record in mqtt.observe(args.sensor, args.count, warn, args.stale_after):
                    show(record)
            else:
                for index in range(args.count):
                    reading = sample(args.sensor, args.temperature, args.humidity)
                    topic = mqtt.publish(reading)
                    mqtt.publish_availability(availability(args.sensor, "online"))
                    show({"status": "published", "topic": topic, "sample": reading})
                    if index + 1 < args.count:
                        mqtt.keep_alive(monotonic() + args.interval)
    except (BrokerError, TelemetryError) as error:
        parser.exit(1, f"Алдаа. {error}\n")
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
