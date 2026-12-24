"""
Tests for FridgeFusion recipe generation failures (utils.generate_recipe_with_fallback).

Run from the repo root:  python3 -m unittest tests.test_recipe_errors -v

The point of these tests is the bug that made the app say "API unavailable":
Groq retired llama-3.3-70b-versatile, every call returned 404 model_not_found,
and the exception was swallowed. Each test below pins one failure path to the
plain-language reason the user now sees, and pins the request parameters
(max_completion_tokens, not the deprecated max_tokens).
"""
import os
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

import httpx

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import groq  # noqa: E402
import utils  # noqa: E402

INGREDIENTS = ["Tomato", "Onion", "Rice", "Egg"]
GOOD_RECIPE = (
    "RECIPE_NAME: Tomato Egg Rice\nPREP_TIME: 25 minutes\nDIFFICULTY: Easy\n"
    "INGREDIENTS: 1 cup rice, 2 tomatoes, 1 onion, 2 eggs\n"
    "STEPS: 1. Cook the rice. 2. Fry onion and tomato. 3. Scramble the eggs in.\n"
    "TIPS: Cold cooked rice works best."
)
CANDIDATES = ("model-a", "model-b")


def groq_error(cls, status=None, message="boom", headers=None):
    """Build a real groq SDK exception, the way the SDK raises it."""
    request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    if cls in (groq.APITimeoutError, groq.APIConnectionError):
        return cls(request=request)
    response = httpx.Response(
        status, request=request, headers=headers or {}, json={"error": {"message": message}}
    )
    return cls(message, response=response, body=None)


class StubCompletions:
    """Records each request and replays a queue of replies or exceptions."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        reply = self.replies.pop(0) if self.replies else GOOD_RECIPE
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=reply))]
        )


def stub_client(*replies):
    completions = StubCompletions(replies)
    return SimpleNamespace(chat=SimpleNamespace(completions=completions)), completions.calls


class RecipeErrorTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(utils, "TEXT_MODEL_CANDIDATES", CANDIDATES)
        patcher.start()
        self.addCleanup(patcher.stop)
        sleep_patcher = mock.patch.object(utils.time, "sleep")
        self.sleep = sleep_patcher.start()
        self.addCleanup(sleep_patcher.stop)

    # -- the retired model, which is what actually broke the live app --------
    def test_retired_model_reports_model_not_found_and_tries_the_next_model(self):
        not_found = groq_error(
            groq.NotFoundError,
            404,
            "The model `model-a` does not exist or you do not have access to it.",
        )
        client, calls = stub_client(not_found, GOOD_RECIPE)

        result = utils.generate_recipe_with_fallback(client, INGREDIENTS)

        self.assertEqual(result["source"], "groq_api")
        self.assertEqual(result["model"], "model-b")
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0]["model"], "model-a")
        self.assertEqual(result["api_errors"][0]["kind"], "model_not_found")
        self.assertEqual(result["api_errors"][0]["status"], 404)
        self.assertIn("no longer available", result["api_errors"][0]["message"])

    def test_every_model_retired_falls_back_with_an_honest_message(self):
        retired = groq_error(groq.NotFoundError, 404, "model_not_found")
        client, calls = stub_client(retired, retired)

        result = utils.generate_recipe_with_fallback(client, INGREDIENTS)

        self.assertEqual(result["source"], "offline_database")
        self.assertEqual(len(calls), 2)
        self.assertEqual({e["kind"] for e in result["api_errors"]}, {"model_not_found"})
        self.assertIn("model-a", result["api_error_message"])
        self.assertIn("model-b", result["api_error_message"])
        self.assertIn("GROQ_TEXT_MODEL", result["api_error_message"])
        self.assertIn("recipe", result)

    # -- rate limiting: one retry, then an accurate message -----------------
    def test_rate_limit_is_retried_once_then_reported(self):
        limited = groq_error(
            groq.RateLimitError, 429, "Rate limit reached", headers={"retry-after": "2"}
        )
        client, calls = stub_client(limited, GOOD_RECIPE)

        result = utils.generate_recipe_with_fallback(client, INGREDIENTS)

        self.assertEqual(result["source"], "groq_api")
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0]["model"], calls[1]["model"])
        self.sleep.assert_called_once_with(2.0)

    def test_rate_limit_surviving_the_retry_moves_to_the_next_model(self):
        limited = groq_error(groq.RateLimitError, 429, "Rate limit reached")
        client, calls = stub_client(limited, limited, GOOD_RECIPE)

        result = utils.generate_recipe_with_fallback(client, INGREDIENTS)

        self.assertEqual(result["model"], "model-b")
        self.assertEqual(len(calls), 3)
        self.assertEqual(self.sleep.call_count, 1)
        self.assertEqual(result["api_errors"][0]["kind"], "rate_limit")
        self.assertIn("rate limiting", result["api_errors"][0]["message"])

    def test_daily_quota_is_named_as_a_quota_not_a_rate_limit(self):
        quota = groq_error(
            groq.RateLimitError,
            429,
            "Rate limit reached for model-a: tokens per day (TPD) limit exceeded",
        )
        client, _ = stub_client(quota, quota, quota, quota)

        result = utils.generate_recipe_with_fallback(client, INGREDIENTS)

        self.assertEqual(result["source"], "offline_database")
        self.assertEqual(result["api_error"]["kind"], "quota")
        self.assertIn("allowance", result["api_error_message"])

    # -- key, timeout, connection, empty reply -----------------------------
    def test_bad_key_is_reported_as_a_key_problem(self):
        bad_key = groq_error(groq.AuthenticationError, 401, "Invalid API Key")
        client, calls = stub_client(bad_key, bad_key)

        result = utils.generate_recipe_with_fallback(client, INGREDIENTS)

        self.assertEqual(result["source"], "offline_database")
        self.assertEqual(result["api_error"]["kind"], "auth")
        self.assertIn("API key", result["api_error_message"])
        self.assertEqual(len(calls), 2)  # one attempt per model, no retry on auth

    def test_timeout_is_reported_as_a_timeout(self):
        client, _ = stub_client(
            groq_error(groq.APITimeoutError), groq_error(groq.APITimeoutError)
        )

        result = utils.generate_recipe_with_fallback(client, INGREDIENTS)

        self.assertEqual(result["api_error"]["kind"], "timeout")
        self.assertIn("timed out", result["api_error_message"])

    def test_connection_failure_is_reported_as_a_connection_problem(self):
        client, _ = stub_client(
            groq_error(groq.APIConnectionError), groq_error(groq.APIConnectionError)
        )

        result = utils.generate_recipe_with_fallback(client, INGREDIENTS)

        self.assertEqual(result["api_error"]["kind"], "connection")

    def test_server_error_is_reported_with_its_status(self):
        client, _ = stub_client(
            groq_error(groq.InternalServerError, 500, "internal error"),
            groq_error(groq.InternalServerError, 500, "internal error"),
        )

        result = utils.generate_recipe_with_fallback(client, INGREDIENTS)

        self.assertEqual(result["api_error"]["kind"], "server_error")
        self.assertIn("500", result["api_error_message"])

    def test_empty_reply_is_not_treated_as_success(self):
        client, calls = stub_client("", GOOD_RECIPE)

        result = utils.generate_recipe_with_fallback(client, INGREDIENTS)

        self.assertEqual(result["api_errors"][0]["kind"], "empty_reply")
        self.assertEqual(result["model"], "model-b")
        self.assertEqual(len(calls), 2)

    def test_missing_client_explains_the_missing_key(self):
        result = utils.generate_recipe_with_fallback(None, INGREDIENTS)

        self.assertEqual(result["source"], "offline_database")
        self.assertEqual(result["api_error"]["kind"], "no_client")
        self.assertIn("GROQ_API_KEY", result["api_error_message"])

    # -- the request Groq actually receives --------------------------------
    def test_request_uses_max_completion_tokens_not_the_deprecated_max_tokens(self):
        client, calls = stub_client(GOOD_RECIPE)

        utils.generate_recipe_with_fallback(
            client, INGREDIENTS, health_mode="weight_loss", cuisine="Indian", budget="low"
        )

        sent = calls[0]
        self.assertIn("max_completion_tokens", sent)
        self.assertNotIn("max_tokens", sent)
        self.assertEqual(sent["temperature"], 0.7)
        self.assertIn("Tomato", sent["messages"][0]["content"])
        self.assertIn("weight loss", sent["messages"][0]["content"])
        self.assertIn("Indian cuisine", sent["messages"][0]["content"])

    def test_reasoning_effort_only_for_gpt_oss_models(self):
        gpt_oss = utils._recipe_request_kwargs("openai/gpt-oss-120b", "hi")
        qwen = utils._recipe_request_kwargs("qwen/qwen3.8-27b", "hi")

        self.assertEqual(gpt_oss["reasoning_effort"], "low")
        self.assertNotIn("reasoning_effort", qwen)
        self.assertIn("max_completion_tokens", qwen)

    def test_successful_call_carries_the_model_that_wrote_it(self):
        client, _ = stub_client(GOOD_RECIPE)

        result = utils.generate_recipe_with_fallback(client, INGREDIENTS)

        self.assertEqual(result["source"], "groq_api")
        self.assertEqual(result["model"], "model-a")
        self.assertIsNone(result["api_error"])
        self.assertIn("Tomato Egg Rice", result["recipe"])


if __name__ == "__main__":
    unittest.main()
