"""Contract tests for the OpenAI Responses tool conversation."""

import unittest
from types import SimpleNamespace

from pr_sentinel.domain.errors import ModelProviderError
from pr_sentinel.providers.openai.client import MAX_MODEL_RESPONSES, OpenAIProvider


def response(*output, text: str = "", status: str = "completed") -> SimpleNamespace:
    return SimpleNamespace(output=list(output), output_text=text, status=status)


class FakeResponses:
    def __init__(self, replies: list) -> None:
        self.replies = iter(replies)
        self.requests = []

    def create(self, **kwargs):
        self.requests.append({**kwargs, "input": list(kwargs["input"])})
        return next(self.replies)


class FakeTools:
    definitions = {
        "get_diff": {
            "description": "Read diff",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    }

    def __init__(self) -> None:
        self.calls = []

    def execute(self, name, arguments):
        self.calls.append((name, arguments))
        return "diff contents"


class OpenAIProviderTests(unittest.TestCase):
    def test_replays_tool_call_and_returns_final_json(self) -> None:
        call = SimpleNamespace(type="function_call", name="get_diff",
                               arguments="{}", call_id="call-1")
        replies = FakeResponses([response(call), response(text='{"findings": []}')])
        tools = FakeTools()
        provider = OpenAIProvider("selected-model", SimpleNamespace(responses=replies))

        result = provider.generate(system="Review carefully", prompt="PR metadata", tools=tools)

        self.assertEqual(result, '{"findings": []}')
        self.assertEqual(tools.calls, [("get_diff", {})])
        self.assertEqual(len(replies.requests), 2)
        first = replies.requests[0]
        self.assertEqual(first["model"], "selected-model")
        self.assertEqual(first["instructions"], "Review carefully")
        self.assertEqual(first["input"], [{"role": "user", "content": "PR metadata"}])
        self.assertFalse(first["store"])
        self.assertFalse(first["parallel_tool_calls"])
        self.assertFalse(first["tools"][0]["strict"])
        self.assertEqual(replies.requests[1]["input"], [
            {"role": "user", "content": "PR metadata"}, call,
            {"type": "function_call_output", "call_id": "call-1",
             "output": "diff contents"},
        ])

    def test_tool_argument_error_is_returned_to_model(self) -> None:
        call = SimpleNamespace(type="function_call", name="get_diff",
                               arguments="[1]", call_id="call-2")
        replies = FakeResponses([response(call), response(text='{"error": "blocked"}')])
        tools = FakeTools()
        provider = OpenAIProvider("model", SimpleNamespace(responses=replies))

        self.assertEqual(provider.generate(system="system", prompt="prompt", tools=tools),
                         '{"error": "blocked"}')
        self.assertEqual(tools.calls, [])
        self.assertIn("JSON object", replies.requests[1]["input"][-1]["output"])

    def test_rejects_incomplete_and_empty_responses(self) -> None:
        for reply in (response(status="incomplete"), response(text=" ")):
            with self.subTest(reply=reply):
                provider = OpenAIProvider("model", SimpleNamespace(
                    responses=FakeResponses([reply])))
                with self.assertRaises(ModelProviderError):
                    provider.generate(system="system", prompt="prompt", tools=FakeTools())

    def test_stops_repeated_tool_requests(self) -> None:
        calls = [response(SimpleNamespace(type="function_call", name="get_diff",
                                          arguments="{}", call_id=f"call-{i}"))
                 for i in range(MAX_MODEL_RESPONSES)]
        replies = FakeResponses(calls)
        provider = OpenAIProvider("model", SimpleNamespace(responses=replies))

        with self.assertRaisesRegex(ModelProviderError, "response limit"):
            provider.generate(system="system", prompt="prompt", tools=FakeTools())
        self.assertEqual(len(replies.requests), MAX_MODEL_RESPONSES)


if __name__ == "__main__":
    unittest.main()
