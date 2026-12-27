from contextlib import nullcontext
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from app.light import LightTimeout, control_light, exchange, packet, topic
from app.mqtt_session import BrokerTimeout
from app.telemetry import utc_now


class LightTests(unittest.TestCase):
    def setUp(self):
        self.args = SimpleNamespace(device="test_light", name="Туршилтын гэрэл", state="on")
        self.mqtt = Mock(timeout=.1)
        self.connect = Mock(return_value=nullcontext(self.mqtt))
        self.events = []
        self.current = {"state": "off", "observed_at": utc_now()}

    @patch("app.light.exchange")
    def test_rejection_never_sends_a_set_request(self, transfer):
        transfer.return_value = self.current
        result = control_light(self.args, self.connect, self.events.append, lambda: False)
        self.assertEqual(result, 0)
        self.assertEqual([event["status"] for event in self.events], ["proposed", "cancelled"])
        self.assertEqual(self.events[0]["device_name"], self.args.name)
        self.assertEqual((self.events[0]["current_state"], self.events[0]["desired_state"]), ("off", "on"))
        self.assertEqual(transfer.call_count, 1)
        self.assertEqual(transfer.call_args.args[2], "get")

    @patch("app.light.exchange")
    def test_approval_reports_conflict_or_timeout_without_retrying(self, transfer):
        for reply, expected in (
            ({"status": "conflict", "state": "on", "observed_at": utc_now()}, "conflict"),
            (LightTimeout("timeout"), "confirmation_timeout"),
        ):
            with self.subTest(expected=expected):
                self.events.clear()
                transfer.reset_mock(side_effect=True)
                transfer.side_effect = [self.current, reply]
                result = control_light(self.args, self.connect, self.events.append, lambda: True)
                self.assertEqual(result, 1)
                self.assertEqual(self.events[-1]["status"], expected)
                self.assertEqual(transfer.call_count, 2)
                self.assertEqual(transfer.call_args.args[2:], ("set", self.events[0]["proposal_id"]))
                self.assertEqual(transfer.call_args.kwargs, {"state": "on", "expected_state": "off"})

    def test_only_matching_live_device_reply_confirms_a_command(self):
        request_id = uuid4().hex
        response_topic = topic(self.args.device, "state")

        def wait_for_reply(condition, deadline, failure):
            callback = self.mqtt.subscribe.call_args.args[1]
            for device, reply_id, retained, status in (
                (self.args.device, request_id, True, "applied"),
                ("other_light", request_id, False, "applied"),
                (self.args.device, uuid4().hex, False, "applied"),
                (self.args.device, request_id, False, "observed"),
            ):
                reply = packet(device, reply_id, state="on", observed_at=utc_now(), status=status)
                callback(None, None, SimpleNamespace(topic=response_topic, retain=retained,
                                                      payload=json.dumps(reply).encode()))
                self.assertFalse(condition())
            raise BrokerTimeout(failure)

        self.mqtt.wait.side_effect = wait_for_reply
        with self.assertRaises(LightTimeout):
            exchange(self.mqtt, self.args.device, "set", request_id, state="on", expected_state="off")
        self.assertEqual(self.mqtt.send.call_args.kwargs, {"retain": False})


if __name__ == "__main__":
    unittest.main()
