import io
import json
import unittest
import urllib.error
from unittest.mock import patch

import signin


class FakeStream:
    status = 200

    def __init__(self, lines):
        self.lines = lines

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def __iter__(self):
        for line in self.lines:
            yield line.encode("utf-8")


def sse(*chunks):
    lines = []
    for chunk in chunks:
        lines.append("data: " + json.dumps(chunk, ensure_ascii=False))
    lines.append("data: [DONE]")
    return FakeStream(lines)


class ChatTaskTests(unittest.TestCase):
    def setUp(self):
        signin._start_budget("chat")

    def test_chat_uses_hy4_flash_free_and_reads_reply(self):
        stream = sse(
            {"choices": [{"delta": {"reasoning_content": "想想"}, "finish_reason": None}]},
            {"choices": [{"delta": {"content": "你好"}, "finish_reason": None}]},
            {"choices": [{"delta": {"content": "！"}, "finish_reason": "stop"}]},
        )
        with patch.object(signin.urllib.request, "urlopen", return_value=stream):
            code, out = signin.run_chat({}, "https://example.com")
        self.assertEqual(code, 0)
        self.assertEqual(out["result"], "CHAT_OK")
        self.assertEqual(out["model"], "hy4flash-free")
        self.assertEqual(out["reply_preview"], "你好！")
        self.assertIn("Hy4 flash", out["report"])

    def test_chat_auth_rejection_classified(self):
        err = urllib.error.HTTPError("https://example.com", 401, "no", {}, io.BytesIO(b"{}"))
        with patch.object(signin.urllib.request, "urlopen", side_effect=err):
            code, out = signin.run_chat({}, "https://example.com")
        self.assertEqual((code, out["result"]), (1, "AUTH_REJECTED"))

    def test_daily_runs_chat_only_when_requested(self):
        with patch.object(signin, "run_auto", return_value=(0, {"result": "CLAIMED", "report": "claimed"})), \
                patch.object(signin, "run_growth", return_value=(0, {"result": "GROWTH", "report": "g", "idle": True})), \
                patch.object(signin, "run_chat", return_value=(0, {"result": "CHAT_OK", "report": "chat ok"})) as chat:
            code, out, _ = signin.run_daily({}, "https://example.com", include_chat=True)
        self.assertEqual(code, 0)
        self.assertEqual(out["chat_result"], "CHAT_OK")
        self.assertIn("chat ok", out["report"])
        self.assertFalse(out["needs_attention"])
        chat.assert_called_once()

        with patch.object(signin, "run_auto", return_value=(0, {"result": "ALREADY", "report": "already"})), \
                patch.object(signin, "run_growth", return_value=(0, {"result": "GROWTH", "report": "g", "idle": True})), \
                patch.object(signin, "run_chat") as chat:
            code, out, quiet = signin.run_daily({}, "https://example.com")
        chat.assert_not_called()
        self.assertNotIn("chat_result", out)
        self.assertTrue(quiet)

    def test_chat_failure_keeps_signin_result_and_needs_attention(self):
        with patch.object(signin, "run_auto", return_value=(0, {"result": "CLAIMED", "report": "claimed"})), \
                patch.object(signin, "run_growth", return_value=(0, {"result": "GROWTH", "report": "g", "idle": True})), \
                patch.object(signin, "run_chat", return_value=(1, {"result": "NETWORK", "report": "chat down"})):
            code, out, _ = signin.run_daily({}, "https://example.com", include_chat=True)
        self.assertEqual(code, 1)
        self.assertEqual(out["result"], "CLAIMED")
        self.assertEqual(out["chat_result"], "NETWORK")
        self.assertTrue(out["needs_attention"])


if __name__ == "__main__":
    unittest.main()
