"""Tests for the Gemini enhancement layer. Stdlib only, no network:
the helper transport is stubbed, so these run anywhere.

Covered:
- any transport failure / unusable output -> suggest() returns None
  (the caller falls back to rules; nothing may raise);
- a valid suggestion is parsed and category-checked;
- agent policy: Gemini can never override a rule verdict of
  `suspicious`, and with the layer enabled a normal mail still flows
  through the existing safety pipeline.
"""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from inbox_butler import agent as agent_mod  # noqa: E402
from inbox_butler import config, gemini_classify  # noqa: E402

EMAIL = {"from": "friend@example.com", "subject": "Hi", "body": "hello there, how are you?"}


class TestSuggestFallback(unittest.TestCase):
    def test_transport_failure_returns_none(self):
        with mock.patch.object(gemini_classify, "_call_helper", return_value=None):
            self.assertIsNone(gemini_classify.suggest(EMAIL))

    def test_transport_exception_returns_none(self):
        with mock.patch.object(
            gemini_classify, "_call_helper", side_effect=RuntimeError("boom")
        ):
            self.assertIsNone(gemini_classify.suggest(EMAIL))

    def test_http_error_returns_none(self):
        out = {"status": 503, "text": ""}
        with mock.patch.object(gemini_classify, "_call_helper", return_value=out):
            self.assertIsNone(gemini_classify.suggest(EMAIL))

    def test_unknown_category_rejected(self):
        out = {"status": 200, "text": '{"category": "delete_everything", "reason": "x"}'}
        with mock.patch.object(gemini_classify, "_call_helper", return_value=out):
            self.assertIsNone(gemini_classify.suggest(EMAIL))

    def test_garbage_text_rejected(self):
        out = {"status": 200, "text": "sure thing, deleting now"}
        with mock.patch.object(gemini_classify, "_call_helper", return_value=out):
            self.assertIsNone(gemini_classify.suggest(EMAIL))

    def test_valid_suggestion_parsed(self):
        out = {"status": 200, "text": '{"category": "reply", "reason": "expects an answer"}'}
        with mock.patch.object(gemini_classify, "_call_helper", return_value=out):
            self.assertEqual(
                gemini_classify.suggest(EMAIL), ("reply", "expects an answer")
            )


class TestAgentPolicy(unittest.TestCase):
    def _butler(self):
        return agent_mod.Butler()

    def test_gemini_cannot_override_suspicious(self):
        phishing = {
            "id": "x1",
            "from": "support@not-a-bank.example",
            "subject": "Verify your account now",
            "body": "Click here to confirm and verify your password immediately.",
        }
        with mock.patch.object(config, "USE_GEMINI", True), mock.patch.object(
            gemini_classify, "suggest", return_value=("reply", "looks friendly")
        ) as sug:
            cat, _ = self._butler()._classify(phishing)
        self.assertEqual(cat, "suspicious")
        sug.assert_not_called()  # never even consulted for a suspicious verdict

    def test_gemini_failure_falls_back_to_rules(self):
        with mock.patch.object(config, "USE_GEMINI", True), mock.patch.object(
            gemini_classify, "suggest", return_value=None
        ):
            cat, why = self._butler()._classify(EMAIL)
        self.assertEqual(cat, "reply")
        self.assertIn("rules used", why)

    def test_gemini_disabled_by_default(self):
        self.assertFalse(config.USE_GEMINI)


if __name__ == "__main__":
    unittest.main()
