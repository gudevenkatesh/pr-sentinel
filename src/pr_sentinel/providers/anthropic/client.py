"""Anthropic Messages adapter for bounded repository-tool conversations."""

from anthropic import Anthropic, AnthropicError

from pr_sentinel.domain.errors import ModelProviderError
from pr_sentinel.domain.ports import ToolExecutor


MAX_MODEL_RESPONSES = 8
MAX_TOOL_CALLS = 20
MAX_OUTPUT_TOKENS = 8192


class AnthropicProvider:
    def __init__(self, model: str, client: Anthropic | None = None) -> None:
        self.model = model
        # Construct the SDK client only when a review starts.
        self._client = client

    def generate(self, *, system: str, prompt: str, tools: ToolExecutor) -> str:
        """Return final model text after executing registered client tools."""
        try:
            client = self._client or Anthropic()
        except AnthropicError as exc:
            raise ModelProviderError("Could not initialize the Anthropic client") from exc

        definitions = tools.definitions
        api_tools = [
            {"name": name, "description": definition["description"],
             "input_schema": definition["parameters"]}
            for name, definition in definitions.items()
        ]
        messages: list = [{"role": "user", "content": prompt}]
        tool_calls = 0

        for response_number in range(MAX_MODEL_RESPONSES):
            request = {
                "model": self.model,
                "max_tokens": MAX_OUTPUT_TOKENS,
                "system": system,
                "messages": messages,
            }
            if api_tools:
                request["tools"] = api_tools
                request["tool_choice"] = {
                    "type": "auto", "disable_parallel_tool_use": True,
                }
            try:
                response = client.messages.create(**request)
            except AnthropicError as exc:
                raise ModelProviderError("Anthropic message request failed") from exc

            if response.stop_reason == "end_turn":
                final = "".join(
                    block.text for block in response.content if block.type == "text"
                )
                if not final.strip():
                    raise ModelProviderError("Anthropic returned no final response")
                return final
            if response.stop_reason != "tool_use":
                raise ModelProviderError("Anthropic response did not complete")

            calls = [block for block in response.content if block.type == "tool_use"]
            if not calls:
                raise ModelProviderError("Anthropic requested tools without tool calls")
            if response_number == MAX_MODEL_RESPONSES - 1:
                raise ModelProviderError("Anthropic exceeded the model response limit")

            # The assistant's full content must immediately precede all tool results.
            messages.append({"role": "assistant", "content": response.content})
            results = []
            for call in calls:
                tool_calls += 1
                if tool_calls > MAX_TOOL_CALLS:
                    raise ModelProviderError("Anthropic exceeded the tool call limit")
                if call.name not in definitions:
                    result, is_error = "Unknown tool", True
                elif not isinstance(call.input, dict):
                    result, is_error = "Tool arguments must be a JSON object", True
                else:
                    try:
                        result = tools.execute(call.name, call.input)
                        is_error = False
                    except (ValueError, OSError) as exc:
                        result, is_error = str(exc), True
                results.append({
                    "type": "tool_result",
                    "tool_use_id": call.id,
                    "content": result,
                    "is_error": is_error,
                })
            messages.append({"role": "user", "content": results})

        raise ModelProviderError("Anthropic exceeded the model response limit")
