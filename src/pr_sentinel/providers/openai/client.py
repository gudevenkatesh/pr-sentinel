"""OpenAI Responses adapter for bounded model and repository-tool conversations."""

import json
import logging
import os

from openai import OpenAI, OpenAIError

from pr_sentinel.domain.errors import ModelProviderError
from pr_sentinel.domain.ports import ToolExecutor


MAX_MODEL_RESPONSES = 15
MAX_TOOL_CALLS = 20
logger = logging.getLogger(__name__)


class OpenAIProvider:
    def __init__(self, model: str, client: OpenAI | None = None) -> None:
        self.model = model
        # Application assembly should not require an API key.
        self._client = client

    def generate(self, *, system: str, prompt: str, tools: ToolExecutor) -> str:
        """Return final model text after executing only registered tool calls."""
        api_key = os.getenv("OPENAI_API_KEY", "")
        logger.debug(
            "OpenAI credentials: key_present=%s key_length=%d model=%s",
            bool(api_key),
            len(api_key),
            self.model,
        )
        try:
            client = self._client or OpenAI()
        except OpenAIError as exc:
            logger.exception("Could not initialize the OpenAI client")
            raise ModelProviderError("Could not initialize the OpenAI client") from exc

        definitions = tools.definitions
        api_tools = [
            {
                "type": "function",
                "name": name,
                "description": definition["description"],
                "parameters": definition["parameters"],
                # Repository tools have optional paging arguments.
                "strict": False,
            }
            for name, definition in definitions.items()
        ]
        conversation: list = [{"role": "user", "content": prompt}]
        tool_calls = 0

        for response_number in range(MAX_MODEL_RESPONSES):
            try:
                response = client.responses.create(
                    model=self.model,
                    instructions=system,
                    input=conversation,
                    tools=api_tools,
                    parallel_tool_calls=False,
                    store=False,
                )
            except OpenAIError as exc:
                logger.exception("OpenAI response request failed")
                raise ModelProviderError("OpenAI response request failed") from exc

            if response.status != "completed":
                raise ModelProviderError("OpenAI response did not complete")

            # Preserve reasoning and tool-call items in order for the next turn.
            conversation.extend(response.output)
            calls = [item for item in response.output if item.type == "function_call"]
            if not calls:
                final = response.output_text
                if not isinstance(final, str) or not final.strip():
                    raise ModelProviderError("OpenAI returned no final response")
                return final

            if response_number == MAX_MODEL_RESPONSES - 1:
                raise ModelProviderError("OpenAI exceeded the model response limit")
            for call in calls:
                tool_calls += 1
                if tool_calls > MAX_TOOL_CALLS:
                    raise ModelProviderError("OpenAI exceeded the tool call limit")
                if call.name not in definitions:
                    result = json.dumps({"error": "Unknown tool"})
                else:
                    try:
                        arguments = json.loads(call.arguments)
                        if not isinstance(arguments, dict):
                            raise ValueError("Tool arguments must be a JSON object")
                        result = tools.execute(call.name, arguments)
                    except (ValueError, OSError) as exc:
                        # A bad request is visible to the model so it can retry.
                        result = json.dumps({"error": str(exc)})
                conversation.append({
                    "type": "function_call_output",
                    "call_id": call.call_id,
                    "output": result,
                })

        raise ModelProviderError("OpenAI exceeded the model response limit")
