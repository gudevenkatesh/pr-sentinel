"""Validate agent output at the boundary before creating domain objects."""

import json

from pr_sentinel.domain.errors import InvalidAgentOutputError
from pr_sentinel.domain.models import Finding, Severity


def parse_object(raw: str) -> dict[str, object]:
    """Parse a JSON object, rejecting invalid JSON and other top-level values."""
    if not isinstance(raw, str):
        raise InvalidAgentOutputError("Agent response must be a JSON object")
    try:
        value = json.loads(raw)
    except ValueError as exc:
        raise InvalidAgentOutputError("Agent response must be valid JSON") from exc
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        raise InvalidAgentOutputError("Agent response must be a JSON object")
    return value


def parse_finding(value: object) -> Finding:
    """Convert one JSON finding object to a validated domain finding."""
    fields = {"file", "line", "severity", "title", "reasoning"}
    if not isinstance(value, dict) or set(value) != fields:
        raise InvalidAgentOutputError("Finding must contain exactly the required fields")
    if type(value["line"]) is not int:
        raise InvalidAgentOutputError("Finding line must be a positive integer")
    if any(not isinstance(value[field], str) for field in fields - {"line"}):
        raise InvalidAgentOutputError("Finding text fields must be strings")
    try:
        return Finding(
            file=value["file"],
            line=value["line"],
            severity=Severity(value["severity"]),
            title=value["title"],
            reasoning=value["reasoning"],
        )
    except ValueError as exc:
        raise InvalidAgentOutputError("Invalid finding fields") from exc
