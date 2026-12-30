"""Independent skeptical pass with the same repository tools."""

import json
import logging
from dataclasses import asdict
from importlib.resources import files

from pr_sentinel.agents.parsing import parse_object
from pr_sentinel.domain.errors import InvalidAgentOutputError
from pr_sentinel.domain.models import Finding, Verification
from pr_sentinel.domain.ports import ModelProvider, ToolExecutor


class VerifierAgent:
    SYSTEM = files("pr_sentinel.agents.verifier").joinpath("prompt.md").read_text(
        encoding="utf-8"
    )

    def __init__(self, provider: ModelProvider) -> None:
        self.provider = provider

    def verify(self, finding: Finding, tools: ToolExecutor) -> Verification:
        """Independently assess a candidate and validate the model's verdict."""
        logger = logging.getLogger(__name__)
        logger.info("Verification started: file=%s line=%s", finding.file, finding.line)
        raw = self.provider.generate(
            system=self.SYSTEM,
            prompt=json.dumps({"finding": asdict(finding)}),
            tools=tools,
        )
        payload = parse_object(raw)
        if set(payload) == {"error"}:
            message = payload["error"]
            if not isinstance(message, str) or not message.strip() or len(message) > 500:
                raise InvalidAgentOutputError("Verification error must be a short nonempty string")
            raise InvalidAgentOutputError(message)
        if set(payload) != {"verified", "reasoning"}:
            raise InvalidAgentOutputError("Expected only verified and reasoning fields")
        verified = payload["verified"]
        reasoning = payload["reasoning"]
        if type(verified) is not bool:
            raise InvalidAgentOutputError("Verification verdict must be a JSON boolean")
        if not isinstance(reasoning, str) or not reasoning.strip():
            raise InvalidAgentOutputError("Verification reasoning must be a nonempty string")
        logger.info("Verification complete: file=%s line=%s verified=%s",
                    finding.file, finding.line, verified)
        return Verification(finding=finding, verified=verified, reasoning=reasoning)
