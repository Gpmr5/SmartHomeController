from datetime import datetime, timedelta, timezone
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch

from app.sht31 import SensorError, crc8, decode_reading, read_sht31
from app.telemetry import availability, availability_topic, decode_availability, freshness, sample


def reading(temperature, humidity):
    left, right = temperature.to_bytes(2, "big"), humidity.to_bytes(2, "big")
    return left + bytes([crc8(left)]) + right + bytes([crc8(right)])


class SHT31Tests(unittest.TestCase):
    def test_crc_and_measurement_conversion(self):
        self.assertEqual(crc8(bytes.fromhex("BEEF")), 0x92)
        raw = reading(26214, 32768)
        self.assertEqual(decode_reading(raw), (25.0, 50.0))
        with self.assertRaisesRegex(SensorError, "шалгах код"):
            decode_reading(raw[:-1] + bytes([raw[-1] ^ 1]))

    def test_single_shot_uses_two_i2c_transactions(self):
        bus = Mock()
        bus.__enter__ = Mock(return_value=bus)
        bus.__exit__ = Mock(return_value=False)
        smbus = Mock(return_value=bus)
        messages = Mock()
        messages.read.return_value = reading(26214, 32768)
        driver = SimpleNamespace(SMBus=smbus, i2c_msg=messages)
        with patch.dict("sys.modules", {"smbus2": driver}), patch("app.sht31.sleep") as wait:
            self.assertEqual(read_sht31(1, 0x44), (25.0, 50.0))
        smbus.assert_called_once_with(1)
        messages.write.assert_called_once_with(0x44, (0x24, 0x00))
        messages.read.assert_called_once_with(0x44, 6)
        self.assertEqual(bus.i2c_rdwr.call_args_list, [call(messages.write.return_value), call(messages.read.return_value)])
        wait.assert_called_once_with(.020)

    def test_missing_bus_and_corrupt_data_are_separate(self):
        with patch.dict("sys.modules", {"smbus2": SimpleNamespace(
            SMBus=Mock(side_effect=FileNotFoundError), i2c_msg=Mock(),
        )}):
            with self.assertRaises(SensorError) as error:
                read_sht31(1, 0x44)
        self.assertEqual(error.exception.code, "i2c_not_found")
        with self.assertRaises(SensorError) as error:
            decode_reading(b"\0" * 4)
        self.assertEqual(error.exception.code, "short_read")

    def test_freshness_uses_sensor_timestamp(self):
        now = datetime(2026, 12, 27, 8, tzinfo=timezone.utc)
        payload = {**sample("room", 20, 40, simulated=False), "observed_at": now.isoformat()}
        self.assertFalse(payload["simulated"])
        self.assertEqual(freshness(payload, 10, now=now + timedelta(seconds=2)), {
            "age_seconds": 2.0, "freshness": "fresh",
        })
        self.assertEqual(freshness(payload, 10, now=now + timedelta(seconds=10))["freshness"], "stale")
        self.assertEqual(freshness(payload, 10, now=now - timedelta(seconds=6))["freshness"], "clock_skew")

    def test_last_will_indicates_no_broker_generated_event_time(self):
        state = availability("room", "publisher_offline", "connection_lost", will=True)
        self.assertIsNone(state["reported_at"])
        self.assertEqual(decode_availability(json.dumps(state).encode(), availability_topic("room")), state)
