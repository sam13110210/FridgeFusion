"""
Tests for FridgeFusion vision ingredient detection (utils.detect_ingredients_from_image).

Run from the repo root:  python3 -m unittest tests.test_vision_detection -v

Two kinds of test:
  * stubbed client  - checks the exact request Groq receives and every reply shape
  * real failures   - no key, a rejected key, a real timeout, a refused connection
"""
import os
import socket
import sys
import threading
import time
import unittest
from types import SimpleNamespace

import httpx

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import utils  # noqa: E402

FAKE_IMAGE = "A" * 400  # stands in for base64 image bytes


# ---------------------------------------------------------------------------
# Stub Groq client
# ---------------------------------------------------------------------------
class StubCompletions:
    def __init__(self, content=None, exc=None):
        self.calls = []
        self.content = content
        self.exc = exc

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.exc is not None:
            raise self.exc
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=self.content))]
        )


class StubClient:
    def __init__(self, content=None, exc=None):
        self.completions = StubCompletions(content, exc)
        self.chat = SimpleNamespace(completions=self.completions)


def groq_error(cls, status=None, message="boom"):
    request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    name = cls.__name__
    if name == "APITimeoutError":
        return cls(request=request)
    if name == "APIConnectionError":
        return cls(request=request)
    response = httpx.Response(status, request=request, json={"error": {"message": message}})
    return cls(message, response=response, body=None)


class SilentServer(threading.Thread):
    """Accepts a connection and never answers, so a real read timeout happens."""

    def __init__(self):
        super().__init__(daemon=True)
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        self.sock.listen(8)

    def run(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self._hold, args=(conn,), daemon=True).start()

    @staticmethod
    def _hold(conn):
        try:
            conn.recv(65536)
            time.sleep(30)
        except Exception:
            pass
        finally:
            conn.close()


# ---------------------------------------------------------------------------
# 1. The request Groq receives
# ---------------------------------------------------------------------------
class TestRequestShape(unittest.TestCase):
    def setUp(self):
        self.client = StubClient(content='{"items": [{"name": "Tomato", "confidence": 0.9}]}')
        self.result = utils.detect_ingredients_from_image(self.client, FAKE_IMAGE)

    def test_calls_vision_model(self):
        call = self.client.completions.calls[0]
        self.assertEqual(call["model"], "qwen/qwen3.8-27b")
        self.assertEqual(call["model"], utils.VISION_MODEL)

    def test_content_is_multimodal_parts(self):
        call = self.client.completions.calls[0]
        content = call["messages"][0]["content"]
        self.assertIsInstance(content, list, "image must not be sent as base64 text in a prompt")
        self.assertEqual(len(content), 2)

        text_part, image_part = content
        self.assertEqual(text_part["type"], "text")
        self.assertIn("JSON", text_part["text"])
        self.assertIn("confidence", text_part["text"])

        self.assertEqual(image_part["type"], "image_url")
        self.assertEqual(image_part["image_url"]["url"], "data:image/jpeg;base64," + FAKE_IMAGE)

    def test_asks_for_json_and_sets_timeout(self):
        call = self.client.completions.calls[0]
        self.assertEqual(call["response_format"], {"type": "json_object"})
        self.assertEqual(call["timeout"], utils.VISION_TIMEOUT_SECONDS)

    def test_existing_contract_keys_kept(self):
        for key in ("items", "confidence", "valid", "message"):
            self.assertIn(key, self.result)
        self.assertEqual(self.result["items"], ["Tomato"])
        self.assertTrue(self.result["valid"])

    def test_accepts_image_that_is_already_a_data_url(self):
        client = StubClient(content='{"items": []}')
        utils.detect_ingredients_from_image(client, "data:image/png;base64," + FAKE_IMAGE)
        url = client.completions.calls[0]["messages"][0]["content"][1]["image_url"]["url"]
        self.assertEqual(url, "data:image/png;base64," + FAKE_IMAGE)


# ---------------------------------------------------------------------------
# 2. Reply shapes
# ---------------------------------------------------------------------------
class TestParsing(unittest.TestCase):
    def detect(self, content):
        return utils.detect_ingredients_from_image(StubClient(content=content), FAKE_IMAGE)

    def test_plain_json_with_confidences(self):
        result = self.detect('{"items": [{"name": "Tomato", "confidence": 0.9}, {"name": "Milk", "confidence": 0.7}]}')
        self.assertEqual(result["items"], ["Tomato", "Milk"])
        self.assertAlmostEqual(result["confidence"], 0.8, places=2)
        self.assertEqual(result["item_details"][0], {"name": "Tomato", "confidence": 0.9})

    def test_json_in_markdown_fence(self):
        result = self.detect('```json\n{"items": [{"name": "Paneer", "confidence": 0.8}]}\n```')
        self.assertEqual(result["items"], ["Paneer"])

    def test_json_with_chatter_around_it(self):
        result = self.detect('Sure! {"items": [{"name": "Onion", "confidence": 0.75}]} Let me know.')
        self.assertEqual(result["items"], ["Onion"])

    def test_bare_list(self):
        result = self.detect('[{"name": "Egg", "confidence": 0.9}]')
        self.assertEqual(result["items"], ["Egg"])

    def test_items_as_plain_strings(self):
        result = self.detect('{"items": ["Tomato", "- Garlic", "  "] }')
        self.assertEqual(result["items"], ["Tomato", "Garlic"])
        self.assertEqual(result["item_details"][0]["confidence"], 0.6)

    def test_percent_and_whole_number_confidences(self):
        result = self.detect('{"items": [{"name": "Milk", "confidence": "92%"}, {"name": "Cheese", "confidence": 88}]}')
        self.assertEqual(result["item_details"][0]["confidence"], 0.92)
        self.assertEqual(result["item_details"][1]["confidence"], 0.88)

    def test_duplicates_and_short_names_dropped(self):
        result = self.detect('{"items": [{"name": "Tomato", "confidence": 0.9}, {"name": "tomato", "confidence": 0.8}, {"name": "x", "confidence": 0.9}]}')
        self.assertEqual(result["items"], ["Tomato"])

    def test_cap_keeps_the_most_confident(self):
        """A long reply must not lose confident items just because they came last."""
        items = ",".join(
            ['{"name": "Item%d", "confidence": 0.%d}' % (i, 60) for i in range(25)]
            + ['{"name": "Salsa", "confidence": 0.95}']
        )
        result = self.detect('{"items": [%s]}' % items)
        self.assertIn("Salsa", result["items"])
        self.assertLessEqual(len(result["items"]), utils.MAX_DETECTED_ITEMS)
        self.assertEqual(result["items"][0], "Salsa")

    def test_low_confidence_items_filtered(self):
        result = self.detect('{"items": [{"name": "Tomato", "confidence": 0.9}, {"name": "Mango", "confidence": 0.2}]}')
        self.assertEqual(result["items"], ["Tomato"])
        self.assertNotIn("Mango", result["items"])

    def test_all_low_confidence(self):
        result = self.detect('{"items": [{"name": "Tomato", "confidence": 0.1}]}')
        self.assertFalse(result["valid"])
        self.assertEqual(result["items"], [])
        self.assertEqual(result["error"], "low_confidence")

    def test_empty_items(self):
        result = self.detect('{"items": []}')
        self.assertFalse(result["valid"])
        self.assertEqual(result["error"], "no_items")
        self.assertTrue(result["message"])

    def test_non_json_reply(self):
        result = self.detect("I can see a tomato and some milk.")
        self.assertFalse(result["valid"])
        self.assertEqual(result["error"], "unparsable")
        self.assertEqual(result["items"], [])

    def test_truncated_json_reply(self):
        result = self.detect('{"items": [{"name": "Tomato", "confidence": 0.9}')
        self.assertFalse(result["valid"])
        self.assertEqual(result["error"], "unparsable")

    def test_empty_reply(self):
        result = self.detect("")
        self.assertFalse(result["valid"])
        self.assertEqual(result["error"], "empty_reply")

    def test_missing_choices(self):
        client = StubClient(content=None)
        client.completions.create = lambda **kw: SimpleNamespace(choices=[])
        result = utils.detect_ingredients_from_image(client, FAKE_IMAGE)
        self.assertFalse(result["valid"])
        self.assertEqual(result["error"], "empty_reply")


# ---------------------------------------------------------------------------
# 3. Error mapping
# ---------------------------------------------------------------------------
class TestErrorMapping(unittest.TestCase):
    def mapped(self, exc):
        return utils.detect_ingredients_from_image(StubClient(exc=exc), FAKE_IMAGE)

    def test_no_client(self):
        result = utils.detect_ingredients_from_image(None, FAKE_IMAGE)
        self.assertEqual(result["error"], "no_client")
        self.assertFalse(result["valid"])
        self.assertIn("GROQ_API_KEY", result["message"])

    def test_bad_image(self):
        result = utils.detect_ingredients_from_image(StubClient(content="{}"), "abc")
        self.assertEqual(result["error"], "bad_image")

    def test_bad_key(self):
        import groq
        result = self.mapped(groq_error(groq.AuthenticationError, 401, "Invalid API Key"))
        self.assertEqual(result["error"], "auth")
        self.assertIn("API key", result["message"])

    def test_permission_denied(self):
        import groq
        result = self.mapped(groq_error(groq.PermissionDeniedError, 403))
        self.assertEqual(result["error"], "auth")

    def test_rate_limit(self):
        import groq
        result = self.mapped(groq_error(groq.RateLimitError, 429))
        self.assertEqual(result["error"], "rate_limit")

    def test_timeout(self):
        import groq
        result = self.mapped(groq_error(groq.APITimeoutError))
        self.assertEqual(result["error"], "timeout")
        self.assertIn("timed out", result["message"])

    def test_connection(self):
        import groq
        result = self.mapped(groq_error(groq.APIConnectionError))
        self.assertEqual(result["error"], "connection")

    def test_image_too_large(self):
        import groq
        result = self.mapped(groq_error(groq.BadRequestError, 413))
        self.assertEqual(result["error"], "image_too_large")

    def test_bad_request(self):
        import groq
        result = self.mapped(groq_error(groq.BadRequestError, 400, "invalid image"))
        self.assertEqual(result["error"], "bad_request")

    def test_server_error(self):
        import groq
        result = self.mapped(groq_error(groq.InternalServerError, 500))
        self.assertEqual(result["error"], "server_error")

    def test_unexpected_exception(self):
        result = self.mapped(ValueError("something odd"))
        self.assertEqual(result["error"], "unexpected")
        self.assertEqual(result["items"], [])

    def test_every_failure_says_manual_entry(self):
        import groq
        cases = [
            utils.detect_ingredients_from_image(None, FAKE_IMAGE),
            self.mapped(groq_error(groq.AuthenticationError, 401)),
            self.mapped(groq_error(groq.RateLimitError, 429)),
            self.mapped(groq_error(groq.APITimeoutError)),
            self.mapped(groq_error(groq.APIConnectionError)),
            self.mapped(ValueError("odd")),
            utils.detect_ingredients_from_image(StubClient(content="not json"), FAKE_IMAGE),
            utils.detect_ingredients_from_image(StubClient(content='{"items": []}'), FAKE_IMAGE),
        ]
        for result in cases:
            self.assertFalse(result["valid"])
            self.assertEqual(result["items"], [], "a failure must never invent ingredients")
            self.assertIn("manually", result["message"].lower())


# ---------------------------------------------------------------------------
# 4. Real failures (no stub): network and credentials
# ---------------------------------------------------------------------------
class TestRealFailures(unittest.TestCase):
    def test_no_key_in_environment(self):
        saved = os.environ.pop("GROQ_API_KEY", None)
        try:
            client = utils.get_groq_client()
            self.assertIsNone(client)
            result = utils.detect_ingredients_from_image(client, FAKE_IMAGE)
            self.assertEqual(result["error"], "no_client")
            self.assertFalse(result["valid"])
        finally:
            if saved is not None:
                os.environ["GROQ_API_KEY"] = saved

    def test_rejected_key_against_live_api(self):
        """A real call to Groq with a junk key: expect a real 401 back."""
        import groq
        client = groq.Groq(api_key="gsk_invalid_key_for_fridgefusion_test", max_retries=0, timeout=20)
        result = utils.detect_ingredients_from_image(client, FAKE_IMAGE)
        self.assertEqual(result["error"], "auth", result.get("detail"))
        self.assertFalse(result["valid"])
        self.assertEqual(result["items"], [])

    def test_real_timeout_against_silent_server(self):
        import groq
        server = SilentServer()
        server.start()
        saved = utils.VISION_TIMEOUT_SECONDS
        utils.VISION_TIMEOUT_SECONDS = 2
        try:
            client = groq.Groq(
                api_key="test", base_url=f"http://127.0.0.1:{server.port}", max_retries=0
            )
            started = time.time()
            result = utils.detect_ingredients_from_image(client, FAKE_IMAGE)
            elapsed = time.time() - started
        finally:
            utils.VISION_TIMEOUT_SECONDS = saved
            server.sock.close()

        self.assertEqual(result["error"], "timeout", result.get("detail"))
        self.assertLess(elapsed, 15, "the timeout must actually cut the wait short")

    def test_real_connection_refused(self):
        import groq
        probe = socket.socket()
        probe.bind(("127.0.0.1", 0))
        dead_port = probe.getsockname()[1]
        probe.close()

        client = groq.Groq(
            api_key="test", base_url=f"http://127.0.0.1:{dead_port}", max_retries=0, timeout=5
        )
        result = utils.detect_ingredients_from_image(client, FAKE_IMAGE)
        self.assertEqual(result["error"], "connection", result.get("detail"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
