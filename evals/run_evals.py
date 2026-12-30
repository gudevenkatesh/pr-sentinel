"""Run the saved PR cases through the real model and report the results.

Usage, from the repository root: python -m evals.run_evals [--case CASE_ID]
[--no-verify] [--repeat N]
"""
import argparse
import json
import subprocess
import sys
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

from evals.datasets.loader import SnapshotSource, load_cases
from evals.datasets.schema import EvalCase
from evals.runners.paired import PairedRunner
from evals.scoring.metrics import Counts, score_locations
from pr_sentinel.agents.reviewer.agent import ReviewerAgent
from pr_sentinel.agents.verifier.agent import VerifierAgent
from pr_sentinel.application.review_service import ReviewService
from pr_sentinel.application.settings import Settings
from pr_sentinel.domain.errors import SentinelError
from pr_sentinel.observability.logging import configure_logging
from pr_sentinel.providers.factory import create_provider
from pr_sentinel.sandbox.docker import DockerTestRunner
from pr_sentinel.storage.sqlite import SQLiteReviewStore

DATABASE = Path("var/evals.sqlite3")
REPORTS = Path("var/evals")
CASE_ERRORS = (SentinelError, ValueError, OSError, RuntimeError, subprocess.SubprocessError)


def build_runner(settings: Settings) -> PairedRunner:
    """Assemble the application with saved cases in place of GitHub."""
    provider = create_provider(settings.provider, settings.model)
    return PairedRunner(ReviewService(
        source=SnapshotSource(),
        reviewer=ReviewerAgent(provider),
        verifier=VerifierAgent(provider),
        runner=DockerTestRunner(settings.sandbox_image),
        store=SQLiteReviewStore(DATABASE),
    ))


def evaluate(case: EvalCase, runner: PairedRunner, verify: bool = True,
             attempt: int = 1) -> dict:
    """Run one case; a failure is recorded so the other cases still run."""
    row: dict = {"case_id": case.case_id, "attempt": attempt,
                 "label_status": case.label_status}
    try:
        if case.false_claim is not None:
            verdict = runner.check_false_claim(case)
            return row | {"claim_rejected": not verdict.verified, "reasoning": verdict.reasoning}
        pair = runner.run(case, verify)
    except CASE_ERRORS as exc:
        return row | {"error": f"{type(exc).__name__}: {exc}"}

    before = pair.single.candidates
    row |= {
        "run_id": pair.single.run_id,
        "seconds": round(pair.single.elapsed_seconds, 1),
        "expected": [asdict(label) for label in case.expected],
        "candidates": [asdict(finding) for finding in before],
        "before": asdict(score_locations(before, case.expected)),
        "after": None,
    }
    if pair.verified is not None:
        row["verifications"] = [asdict(item) for item in pair.verified.verifications]
        row["after"] = asdict(score_locations(pair.verified.verified_findings, case.expected))
    return row


def _counts_text(counts: dict | None) -> str:
    if counts is None:
        return "(skipped)"
    return (f"{counts['true_positives']} correct, {counts['false_positives']} false, "
            f"{counts['false_negatives']} missed")


def _total_text(rows: list[dict], stage: str) -> str:
    total = Counts(*(sum(row[stage][name] for row in rows)
                     for name in ("true_positives", "false_positives", "false_negatives")))

    def ratio(value: float | None) -> str:
        return "n/a" if value is None else f"{value:.2f}"

    return (f"{_counts_text(asdict(total))} | precision {ratio(total.precision)}, "
            f"recall {ratio(total.recall)}")


def format_report(rows: list[dict]) -> str:
    lines = [f"{'Case':<28}{'Before verifier':<34}After verifier"]
    repeated = any(row["attempt"] > 1 for row in rows)
    for row in rows:
        name = f"{row['case_id']} #{row['attempt']}" if repeated else row["case_id"]
        if "error" in row:
            lines.append(f"{name:<28}FAILED: {row['error']}")
        elif "claim_rejected" in row:
            outcome = "PASS: rejected" if row["claim_rejected"] else "FAIL: accepted"
            lines.append(f"{name:<28}{'(verifier-only case)':<34}"
                         f"{outcome} the false claim")
        else:
            lines.append(f"{name:<28}{_counts_text(row['before']):<34}"
                         f"{_counts_text(row['after'])}")

    scored = [row for row in rows if "before" in row]
    if repeated:
        lines += ["", "Expected bug located by the reviewer"]
        for case_id in dict.fromkeys(row["case_id"] for row in scored if row["expected"]):
            runs = [row for row in scored if row["case_id"] == case_id]
            hits = sum(row["before"]["true_positives"] > 0 for row in runs)
            lines.append(f"  {case_id}: {hits} of {len(runs)} completed runs")
    groups = (
        ("Accepted labels", [r for r in scored if r["label_status"] != "provisional"]),
        ("Provisional labels", [r for r in scored if r["label_status"] == "provisional"]),
    )
    for name, group in groups:
        if group:
            lines += ["", f"{name} ({len(group)} run(s))",
                      f"  Before: {_total_text(group, 'before')}"]
            if all(row["after"] is not None for row in group):
                lines.append(f"  After:  {_total_text(group, 'after')}")
    if scored:
        lines += ["", "Matches are by location only; read the findings to confirm the reasoning."]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate PR Sentinel on the saved PR cases")
    parser.add_argument("--case", action="append", metavar="CASE_ID",
                        help="Run only this case; repeat for several (default: all)")
    parser.add_argument("--no-verify", action="store_false", dest="verify",
                        help="Evaluate the reviewer alone; skips verifier-only cases")
    parser.add_argument("--repeat", type=int, default=1, metavar="N",
                        help="Run each case N times to see how much results vary")
    parser.add_argument("--verbose", action="store_true", help="Enable verbose logging")
    args = parser.parse_args(argv)
    if args.repeat < 1:
        parser.error("--repeat must be at least 1")

    try:
        cases = load_cases()
        if args.case:
            unknown = set(args.case) - {case.case_id for case in cases}
            if unknown:
                parser.error(f"unknown case: {', '.join(sorted(unknown))}; choose from "
                             f"{', '.join(case.case_id for case in cases)}")
            cases = tuple(case for case in cases if case.case_id in args.case)
        if not args.verify:
            cases = tuple(case for case in cases if case.false_claim is None)
            if not cases:
                parser.error("the selected cases only test the verifier; remove --no-verify")
        load_dotenv(".env", encoding="utf-8-sig")
        configure_logging(args.verbose)
        settings = Settings.from_env()
        runner = build_runner(settings)
        REPORTS.mkdir(parents=True, exist_ok=True)
    except (SentinelError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    started = datetime.now()
    rows = []
    runs = [(case, attempt) for case in cases for attempt in range(1, args.repeat + 1)]
    for number, (case, attempt) in enumerate(runs, 1):
        print(f"[{number}/{len(runs)}] {case.case_id}", file=sys.stderr)
        rows.append(evaluate(case, runner, args.verify, attempt))

    report = REPORTS / f"{started:%Y-%m-%d_%H%M%S}.json"
    report.write_text(json.dumps({
        "started": started.isoformat(timespec="seconds"),
        "provider": settings.provider, "model": settings.model, "cases": rows,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(format_report(rows))
    print(f"\nDetails: {report}")
    return 1 if any("error" in row for row in rows) else 0


if __name__ == "__main__":
    raise SystemExit(main())
