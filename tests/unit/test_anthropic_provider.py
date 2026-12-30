"""Contract tests for the Anthropic Messages tool conversation."""

import unittest
from types import SimpleNamespace

from pr_sentinel.domain.errors import ModelProviderError
from pr_sentinel.providers.anthropic.client import AnthropicProvider


def message(reason: str, *content) -> SimpleNamespace:
    return SimpleNamespace(stop_reason=reason, content=list(content))


class FakeMessages:
    def __init__(self, replies: list) -> None:
        self.replies = iter(replies)
        self.requests = []

    def create(self, **kwargs):
        self.requests.append({**kwargs, "messages": list(kwargs["messages"])})
        return next(self.replies)


class FakeTools:
    definitions = {
        "get_diff": {
            "description": "Read diff",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    }

    def __init__(self, *, fail: bool = False) -> None:
        self.calls = []
        self.fail = fail

    def execute(self, name, arguments):
        self.calls.append((name, arguments))
        if self.fail:
            raise ValueError("Invalid range")
        return "diff contents"


class AnthropicProviderTests(unittest.TestCase):
    def test_replays_tool_use_and_returns_final_json(self) -> None:
        preface = SimpleNamespace(type="text", text="Inspecting diff")
        call = SimpleNamespace(type="tool_use", name="get_diff", input={}, id="tool-1")
        final = SimpleNamespace(type="text", text='{"findings": []}')
        replies = FakeMessages([message("tool_use", preface, call),
                                message("end_turn", final)])
        tools = FakeTools()
        provider = AnthropicProvider("selected-model", SimpleNamespace(messages=replies))

        result = provider.generate(system="Review carefully", prompt="PR metadata", tools=tools)

        self.assertEqual(result, '{"findings": []}')
        self.assertEqual(tools.calls, [("get_diff", {})])
        first = replies.requests[0]
        self.assertEqual(first["model"], "selected-model")
        self.assertEqual(first["system"], "Review carefully")
        self.assertEqual(first["messages"], [{"role": "user", "content": "PR metadata"}])
        self.assertEqual(first["tools"], [{"name": "get_diff", "description": "Read diff",
                                           "input_schema": tools.definitions["get_diff"]["parameters"]}])
        self.assertTrue(first["tool_choice"]["disable_parallel_tool_use"])
        self.assertEqual(replies.requests[1]["messages"], [
            {"role": "user", "content": "PR metadata"},
            {"role": "assistant", "content": [preface, call]},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "tool-1",
                                          "content": "diff contents", "is_error": False}]},
        ])

    def test_tool_failure_is_marked_for_model_retry(self) -> None:
        call = SimpleNamespace(type="tool_use", name="get_diff", input={}, id="tool-2")
        replies = FakeMessages([message("tool_use", call), message(
            "end_turn", SimpleNamespace(type="text", text='{"error": "blocked"}'))])
        provider = AnthropicProvider("model", SimpleNamespace(messages=replies))

        self.assertEqual(provider.generate(system="system", prompt="prompt",
                                           tools=FakeTools(fail=True)),
                         '{"error": "blocked"}')
        result = replies.requests[1]["messages"][-1]["content"][0]
        self.assertTrue(result["is_error"])
        self.assertIn("Invalid range", result["content"])

    def test_unregistered_tool_is_never_dispatched(self) -> None:
        call = SimpleNamespace(type="tool_use", name="shell", input={"command": "whoami"},
                               id="tool-3")
        replies = FakeMessages([message("tool_use", call), message(
            "end_turn", SimpleNamespace(type="text", text='{"error": "blocked"}'))])
        tools = FakeTools()
        provider = AnthropicProvider("model", SimpleNamespace(messages=replies))

        provider.generate(system="system", prompt="prompt", tools=tools)

        self.assertEqual(tools.calls, [])
        result = replies.requests[1]["messages"][-1]["content"][0]
        self.assertTrue(result["is_error"])
        self.assertEqual(result["content"], "Unknown tool")

    def test_rejects_incomplete_or_empty_final_output(self) -> None:
        for reply in (message("max_tokens"), message("end_turn"),
                      message("tool_use")):
            with self.subTest(reply=reply):
                provider = AnthropicProvider("model", SimpleNamespace(
                    messages=FakeMessages([reply])))
                with self.assertRaises(ModelProviderError):
                    provider.generate(system="system", prompt="prompt", tools=FakeTools())

    def test_stops_repeated_tool_requests(self) -> None:
        replies = FakeMessages([
            message("tool_use", SimpleNamespace(type="tool_use", name="get_diff",
                                                 input={}, id=f"tool-{i}"))
            for i in range(8)
        ])
        provider = AnthropicProvider("model", SimpleNamespace(messages=replies))

        with self.assertRaisesRegex(ModelProviderError, "response limit"):
            provider.generate(system="system", prompt="prompt", tools=FakeTools())
        self.assertEqual(len(replies.requests), 8)


if __name__ == "__main__":
    unittest.main()
