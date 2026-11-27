"""Find candidate defects in a pull request using a model provider."""

import json
from importlib.resources import files

from pr_sentinel.agents.parsing import parse_finding, parse_object
from pr_sentinel.domain.errors import InvalidAgentOutputError
from pr_sentinel.domain.models import ChangeSet, Finding
from pr_sentinel.domain.ports import ModelProvider, ToolExecutor


class ReviewerAgent:
    """Turn a provider's JSON response into validated domain findings."""
    SYSTEM = files("pr_sentinel.agents.reviewer").joinpath("prompt.md").read_text(
        encoding="utf-8"
    )

    def __init__(self, provider: ModelProvider) -> None:
        self.provider = provider

    def review(self, change: ChangeSet, tools: ToolExecutor) -> tuple[Finding, ...]:
        """Return findings from the provider's strictly validated JSON response."""
        prompt = json.dumps({
            "title": change.title,
            "base_sha": change.base_sha,
            "head_sha": change.head_sha,
            "changed_files": change.changed_files,
        })
        raw = self.provider.generate(system=self.SYSTEM, prompt=prompt, tools=tools)
        payload = parse_object(raw)
        if set(payload) == {"error"}:
            message = payload["error"]
            if not isinstance(message, str) or not message.strip() or len(message) > 500:
                raise InvalidAgentOutputError("Review error must be a short nonempty string")
            raise InvalidAgentOutputError(message)
        if set(payload) != {"findings"}:
            raise InvalidAgentOutputError("Expected a JSON object with only 'findings'")
        values = payload["findings"]
        if not isinstance(values, list) or len(values) > 50:
            raise InvalidAgentOutputError("Expected a JSON array of at most 50 findings")

        findings = tuple(parse_finding(value) for value in values)
        changed_files = set(change.changed_files)
        if any(finding.file not in changed_files for finding in findings):
            raise InvalidAgentOutputError("Finding file must be in changed_files")
        return findings
