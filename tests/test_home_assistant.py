import unittest

from app.home_assistant import dashboard, discovery


class HomeAssistantTests(unittest.TestCase):
    def test_discovery_reuses_state_and_availability_topics(self):
        entries = list(discovery("pi-room", "Зочны өрөө", 25))
        self.assertEqual([row["topic"] for row in entries], [
            "homeassistant/sensor/jarvis_pi-room/temperature/config",
            "homeassistant/sensor/jarvis_pi-room/humidity/config",
        ])
        configs = [row["config"] for row in entries]
        expected = [("temperature", "temperature_c", "°C"), ("humidity", "humidity_percent", "%")]
        for config, (metric, field, unit) in zip(configs, expected, strict=True):
            self.assertEqual(config["state_topic"], "jarvis/sensors/pi-room/state")
            self.assertEqual(config["availability_topic"], "jarvis/sensors/pi-room/availability")
            self.assertEqual(config["default_entity_id"], f"sensor.jarvis_pi_room_{metric}")
            self.assertEqual(config["device_class"], metric)
            self.assertEqual(config["unit_of_measurement"], unit)
            self.assertEqual(config["expire_after"], 25)
            self.assertIn("value_json." + field, config["value_template"])
            self.assertIn("age < 25", config["value_template"])
            self.assertIn("'offline'", config["availability_template"])
        self.assertEqual(configs[0]["device"], configs[1]["device"])
        self.assertNotEqual(configs[0]["unique_id"], configs[1]["unique_id"])

    def test_dashboard_lists_the_discovery_entity_ids(self):
        entries = list(discovery("pi-room", 'Зочны "өрөө"', 30))
        content = dashboard("pi-room", 'Зочны "өрөө"')
        self.assertIn('Зочны \\"өрөө\\"', content)
        for entry in entries:
            self.assertIn("entity: " + entry["config"]["default_entity_id"], content)
