import json
import unittest

from app.telemetry import TelemetryError, decode, sample, topic_for


class TelemetryTests(unittest.TestCase):
    def test_round_trip_preserves_sensor_and_units(self):
        reading = sample("living_room", 22.5, 45.0)
        self.assertEqual(decode(json.dumps(reading).encode(), topic_for("living_room")), reading)
        self.assertTrue(reading["simulated"])
        self.assertTrue(reading["observed_at"].endswith("+00:00"))

    def test_rejects_mismatched_topics_and_wildcard_sensor(self):
        reading = sample("living_room", 22.5, 45.0)
        with self.assertRaisesRegex(TelemetryError, "topic"):
            decode(json.dumps(reading).encode(), topic_for("outside"))
        for invalid in ("../room", "room/#", "+", ""):
            with self.subTest(invalid=invalid), self.assertRaises(TelemetryError):
                topic_for(invalid)

    def test_rejects_corrupt_and_unphysical_readings(self):
        reading = sample("room", 20, 45)
        bad = [
            {**reading, "humidity_percent": 120},
            {**reading, "temperature_c": float("nan")},
            {**reading, "temperature_c": True},
            {**reading, "observed_at": "2026-12-27T10:00:00"},
            {**reading, "schema": True},
        ]
        for payload in [b"fake", b"x" * 4097, *(json.dumps(reading).encode() for reading in bad)]:
            with self.subTest(payload=payload[:80]), self.assertRaises(TelemetryError):
                decode(payload, topic_for("room"))
