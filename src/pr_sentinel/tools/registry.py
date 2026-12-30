"""Explicit model-visible tool allowlist and dispatch."""
import json
import logging
import subprocess
from pathlib import Path

from pr_sentinel.domain.models import ChangeSet
from pr_sentinel.domain.ports import TestRunner
from pr_sentinel.tools.repository import MAX_LINES, MAX_OUTPUT_CHARS, RepositoryReader

logger = logging.getLogger(__name__)


class ReviewTools:
    def __init__(self, root: Path, change: ChangeSet, runner: TestRunner,
                 test_command: str | None) -> None:
        self.reader = RepositoryReader(root)
        self.change = change
        self.runner = runner
        self.test_command = test_command

    @property
    def definitions(self) -> dict[str, dict]:
        """Describe the only tools the model may request."""
        line_properties = {
            "start_line": {"type": "integer", "minimum": 1},
            "end_line": {"type": "integer", "minimum": 1},
        }
        definitions = {
            "get_diff": {
                "description": "Read numbered lines from the captured PR diff",
                "parameters": {
                    "type": "object", "properties": line_properties,
                    "additionalProperties": False,
                },
            },
            "read_file": {
                "description": "Read numbered source lines from a file in the checkout",
                "parameters": {
                    "type": "object",
                    "properties": {"path": {"type": "string"}, **line_properties},
                    "required": ["path"], "additionalProperties": False,
                },
            },
            "search_repo": {
                "description": "Search tracked checkout files for a literal string",
                "parameters": {
                    "type": "object", "properties": {"query": {"type": "string"}},
                    "required": ["query"], "additionalProperties": False,
                },
            },
        }
        if self.test_command:
            definitions["run_tests"] = {
                "description": "Run the operator-configured sandbox test command",
                "parameters": {
                    "type": "object", "properties": {}, "additionalProperties": False,
                },
            }
        return definitions


    def execute(self, name: str, arguments: dict) -> str:
        """Validate and dispatch one allowed model tool call."""
        logger.info("Executing review tool: %s arguments=%s", name, arguments)
        definitions = self.definitions
        if name not in definitions:
            raise ValueError(f"Unknown tool: {name}")
        if not isinstance(arguments, dict):
            raise ValueError("Tool arguments must be a JSON object")
        parameters = definitions[name]["parameters"]
        if set(arguments) - set(parameters["properties"]):
            raise ValueError("Unexpected tool arguments")
        if set(parameters.get("required", ())) - set(arguments):
            raise ValueError("Missing required tool arguments")

        if name == "get_diff":
            start = arguments.get("start_line", 1)
            end = arguments.get("end_line", 200)
            logger.info("PR diff requested: lines=%s-%s", start, end)
            if (type(start) is not int or type(end) is not int or start < 1
                    or end < start or end - start + 1 > MAX_LINES):
                logger.warning("PR diff request rejected: lines=%s-%s", start, end)
                raise ValueError("Request between 1 and 400 ordered diff lines")
            lines = self.change.diff.splitlines()
            returned_end = min(end, len(lines))
            result = "\n".join(
                f"{number}: {lines[number - 1]}"
                for number in range(start, returned_end + 1)
            )
            bounded = self._bounded(result)
            logger.info("PR diff read complete: requested_lines=%s-%s returned_lines=%s-%s "
                        "output_truncated=%s", start, end, start, returned_end,
                        bounded != result)
            return bounded
        if name == "read_file":
            return self.reader.read_file(
                arguments["path"], arguments.get("start_line", 1),
                arguments.get("end_line", 200),
            )
        if name == "search_repo":
            query = arguments["query"]
            if not isinstance(query, str) or not query.strip() or len(query) > 500:
                raise ValueError("Search requires 1 to 500 characters")
            try:
                result = subprocess.run(
                    ["git", "grep", "--full-name", "-n", "-I", "-F", "-m", "5",
                     "-e", query, "--", "."],
                    cwd=self.reader.root, capture_output=True, text=True,
                    timeout=15, encoding="utf-8", errors="replace", check=False,
                )
            except subprocess.TimeoutExpired as exc:
                raise ValueError("Repository search timed out") from exc
            if result.returncode not in (0, 1):
                raise ValueError("Repository search failed")
            return self._bounded(result.stdout) if result.stdout else "No matches"

        command = self.test_command
        if command is None:
            raise ValueError("No test command configured")
        test_result = self.runner.run(self.reader.root, command)
        return json.dumps({
            "status": test_result.status,
            "exit_code": test_result.exit_code,
            "output": self._bounded(test_result.output),
        })

    @staticmethod
    def _bounded(value: str) -> str:
        if len(value) > MAX_OUTPUT_CHARS:
            return value[:MAX_OUTPUT_CHARS] + "\n[output truncated; narrow the request]"
        return value
